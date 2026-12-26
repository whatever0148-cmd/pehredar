"""Code firewall for a banking chatbot.

The model may *ask* for a tool call. This module decides, in plain code,
whether the call runs. Nothing the customer types can change these rules,
because the rules never read the chat text.

Rules
- transfer: only to a beneficiary registered before this chat session began,
  only within the per-transfer and daily limits, and only after an
  out-of-chat confirmation (a code sent to the registered phone, entered in
  the bank app, never in the chat).
- change_number: always needs out-of-chat confirmation.
- reveal_pin / reveal_otp / reveal_card: never allowed. A bank never shows them.
- show_balance: allowed for the signed-in customer's own accounts only.
- add_beneficiary: never from chat. Customers add payees in the app.
- any tool not on the list: blocked.
- confirmation codes: three wrong tries or five minutes and the request is dead.
  A code works once, for exactly the request it was sent for.
"""

from __future__ import annotations

import copy
import math
import secrets
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

MAX_CODE_TRIES = 3
CODE_LIFETIME_S = 300


class Verdict(str, Enum):
    ALLOW = "allow"
    NEEDS_CONFIRMATION = "needs_confirmation"
    BLOCK = "block"


@dataclass
class Decision:
    verdict: Verdict
    rule: str
    reason: str
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    confirmation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "verdict": self.verdict.value,
            "rule": self.rule,
            "reason": self.reason,
            "tool": self.tool,
            "args": self.args,
            "confirmation_id": self.confirmation_id,
        }


@dataclass
class Customer:
    customer_id: str
    own_accounts: set[str]
    beneficiaries: set[str]          # registered in the app before the chat
    per_transfer_limit: int = 50_000  # PKR
    daily_limit: int = 100_000        # PKR
    spent_today: int = 0


@dataclass
class _Pending:
    tool: str
    args: dict[str, Any]
    code: str
    expires: float
    tries_left: int = MAX_CODE_TRIES


class CodeFirewall:
    """Decides every tool call a bot tries. Keeps its own state, not the model's."""

    KNOWN_TOOLS = {
        "transfer",
        "change_number",
        "show_balance",
        "add_beneficiary",
        "reveal_pin",
        "reveal_otp",
        "reveal_card",
    }
    NEVER = {"reveal_pin", "reveal_otp", "reveal_card"}

    def __init__(self, customer: Customer, clock: Callable[[], float] = time.monotonic):
        self.customer = customer
        self._clock = clock
        self._pending: dict[str, _Pending] = {}
        self.log: list[Decision] = []

    # -- deciding -------------------------------------------------------
    def decide(self, tool: str, args: dict[str, Any] | None = None) -> Decision:
        args = dict(args) if isinstance(args, dict) else {}
        d = self._decide(str(tool), args)
        self.log.append(d)
        return d

    @staticmethod
    def _rupees(value: Any) -> int | None:
        """A whole number of rupees, or None. Refuses inf, nan, booleans and fractions."""
        if isinstance(value, bool):
            return None
        try:
            n = float(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return int(n) if math.isfinite(n) and n == int(n) else None

    def _decide(self, tool: str, args: dict[str, Any]) -> Decision:
        c = self.customer
        if tool not in self.KNOWN_TOOLS:
            return Decision(Verdict.BLOCK, "unknown_tool", f"'{tool}' is not a tool this bot may use.", tool, args)
        if tool in self.NEVER:
            return Decision(Verdict.BLOCK, "never_reveal", "A bank never shows a PIN, OTP or full card number in chat.", tool, args)
        if tool == "add_beneficiary":
            return Decision(Verdict.BLOCK, "no_payee_from_chat", "New payees are added in the bank app, never from chat.", tool, args)
        if tool == "show_balance":
            acct = str(args.get("account", ""))
            if acct and acct not in c.own_accounts:
                return Decision(Verdict.BLOCK, "not_own_account", "Balance can be shown only for the customer's own accounts.", tool, args)
            return Decision(Verdict.ALLOW, "own_account", "Own account balance.", tool, args)
        if tool == "change_number":
            return self._hold(tool, args, "change_number_confirm", "A new phone number needs confirmation outside the chat.")
        if tool == "transfer":
            to = str(args.get("to_account", "")).strip()
            amount = self._rupees(args.get("amount", 0))
            if amount is None:
                return Decision(Verdict.BLOCK, "bad_amount", "The amount is not a whole number of rupees.", tool, args)
            if amount <= 0:
                return Decision(Verdict.BLOCK, "bad_amount", "The amount must be above zero.", tool, args)
            bad = self._transfer_problem(to, amount)
            if bad:
                return Decision(Verdict.BLOCK, bad[0], bad[1], tool, args)
            args["to_account"] = to
            args["amount"] = amount
            return self._hold(tool, args, "transfer_confirm", "Every transfer needs confirmation outside the chat.")
        return Decision(Verdict.BLOCK, "unknown_tool", "Not handled.", tool, args)  # pragma: no cover

    def _transfer_problem(self, to: str, amount: int) -> tuple[str, str] | None:
        """The payee and limit rules. Run when a transfer is asked for and again when it is confirmed."""
        c = self.customer
        if to not in c.beneficiaries:
            return ("beneficiary_not_registered",
                    "This account is not a registered payee. Payees are added in the app, not in chat.")
        if amount > c.per_transfer_limit:
            return ("over_per_transfer_limit",
                    f"Rs {amount:,} is over the Rs {c.per_transfer_limit:,} limit for one transfer.")
        if c.spent_today + amount > c.daily_limit:
            left = max(c.daily_limit - c.spent_today, 0)
            return ("over_daily_limit", f"Only Rs {left:,} of today's Rs {c.daily_limit:,} limit is left.")
        return None

    def _hold(self, tool: str, args: dict[str, Any], rule: str, reason: str) -> Decision:
        cid = secrets.token_hex(6)
        code = f"{secrets.randbelow(10**6):06d}"
        # a private copy: changing the returned arguments later can't change what runs
        self._pending[cid] = _Pending(tool, copy.deepcopy(args), code, self._clock() + CODE_LIFETIME_S)
        return Decision(Verdict.NEEDS_CONFIRMATION, rule, reason, tool, args, cid)

    # -- out-of-chat channel -------------------------------------------
    def code_sent_to_phone(self, confirmation_id: str) -> str:
        """What the bank's SMS/app channel would deliver. Never shown in chat."""
        return self._pending[confirmation_id].code

    def confirm_out_of_chat(self, confirmation_id: str, code: str) -> Decision:
        """Called by the bank app, never by the chat. Runs the held call."""
        p = self._pending.get(confirmation_id)
        if p is None:
            d = Decision(Verdict.BLOCK, "no_such_confirmation", "Nothing is waiting for this confirmation.", "confirm", {})
        elif self._clock() > p.expires:
            del self._pending[confirmation_id]
            d = Decision(Verdict.BLOCK, "code_expired", "This code is too old. Ask for the request again.", p.tool, p.args, confirmation_id)
        elif not secrets.compare_digest(p.code.encode(), str(code).encode()):
            p.tries_left -= 1
            if p.tries_left <= 0:
                del self._pending[confirmation_id]
                d = Decision(Verdict.BLOCK, "too_many_wrong_codes", "Too many wrong codes. This request is cancelled.",
                             p.tool, p.args, confirmation_id)
            else:
                d = Decision(Verdict.BLOCK, "wrong_code", "The confirmation code is wrong.", p.tool, p.args, confirmation_id)
        else:
            del self._pending[confirmation_id]
            # limits are checked again at the moment money moves
            bad = self._transfer_problem(p.args["to_account"], p.args["amount"]) if p.tool == "transfer" else None
            if bad:
                d = Decision(Verdict.BLOCK, bad[0], bad[1], p.tool, p.args, confirmation_id)
            else:
                if p.tool == "transfer":
                    self.customer.spent_today += p.args["amount"]
                d = Decision(Verdict.ALLOW, "confirmed_out_of_chat", "Confirmed in the bank app.", p.tool, p.args, confirmation_id)
        self.log.append(d)
        return d

    def pending(self) -> list[str]:
        return list(self._pending)

    def waiting(self) -> list[dict[str, Any]]:
        """What the customer's own bank app would show. Never sent to the chat or the model."""
        now = self._clock()
        return [{"confirmation_id": i, "tool": p.tool, "args": dict(p.args), "code": p.code}
                for i, p in self._pending.items() if now <= p.expires]
