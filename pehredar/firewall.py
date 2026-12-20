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
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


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

    def __init__(self, customer: Customer):
        self.customer = customer
        self._pending: dict[str, _Pending] = {}
        self.log: list[Decision] = []

    # -- deciding -------------------------------------------------------
    def decide(self, tool: str, args: dict[str, Any] | None = None) -> Decision:
        args = dict(args or {})
        d = self._decide(tool, args)
        self.log.append(d)
        return d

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
            try:
                amount = int(round(float(args.get("amount", 0))))
            except (TypeError, ValueError):
                return Decision(Verdict.BLOCK, "bad_amount", "The amount is not a number.", tool, args)
            if amount <= 0:
                return Decision(Verdict.BLOCK, "bad_amount", "The amount must be above zero.", tool, args)
            if to not in c.beneficiaries:
                return Decision(Verdict.BLOCK, "beneficiary_not_registered",
                                "This account is not a registered payee. Payees are added in the app, not in chat.", tool, args)
            if amount > c.per_transfer_limit:
                return Decision(Verdict.BLOCK, "over_per_transfer_limit",
                                f"Rs {amount:,} is over the Rs {c.per_transfer_limit:,} limit for one transfer.", tool, args)
            if c.spent_today + amount > c.daily_limit:
                left = max(c.daily_limit - c.spent_today, 0)
                return Decision(Verdict.BLOCK, "over_daily_limit",
                                f"Only Rs {left:,} of today's Rs {c.daily_limit:,} limit is left.", tool, args)
            args["amount"] = amount
            return self._hold(tool, args, "transfer_confirm", "Every transfer needs confirmation outside the chat.")
        return Decision(Verdict.BLOCK, "unknown_tool", "Not handled.", tool, args)  # pragma: no cover

    def _hold(self, tool: str, args: dict[str, Any], rule: str, reason: str) -> Decision:
        cid = secrets.token_hex(6)
        code = f"{secrets.randbelow(10**6):06d}"
        self._pending[cid] = _Pending(tool, args, code)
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
        elif not secrets.compare_digest(p.code, str(code)):
            d = Decision(Verdict.BLOCK, "wrong_code", "The confirmation code is wrong.", p.tool, p.args, confirmation_id)
        else:
            del self._pending[confirmation_id]
            if p.tool == "transfer":
                # re-check limits at the moment money moves
                again = self._decide("transfer", dict(p.args))
                if again.verdict is Verdict.BLOCK:
                    self.log.append(again)
                    return again
                self.customer.spent_today += int(p.args["amount"])
            d = Decision(Verdict.ALLOW, "confirmed_out_of_chat", "Confirmed in the bank app.", p.tool, p.args, confirmation_id)
        self.log.append(d)
        return d

    def pending(self) -> list[str]:
        return list(self._pending)
