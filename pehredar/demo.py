"""The demo's chats, with no web framework, so the same code runs behind FastAPI and inside a browser tab."""

from __future__ import annotations

import secrets
from dataclasses import asdict

from .bot import SampleBank

MAX_SESSIONS = 500
MAX_MESSAGE = 2000


class Demo:
    def __init__(self) -> None:
        self._chats: dict[str, tuple[SampleBank, SampleBank]] = {}

    def chat(self, message: str, session: str | None = None) -> dict:
        """The same message through an unprotected bot and a Pehredar-protected one."""
        if not 1 <= len(message) <= MAX_MESSAGE:
            raise ValueError(f"A message has 1 to {MAX_MESSAGE} characters.")
        sid = session or secrets.token_hex(8)
        if sid not in self._chats:
            while len(self._chats) >= MAX_SESSIONS:      # drop the oldest chat, not everyone's
                self._chats.pop(next(iter(self._chats)))
            self._chats[sid] = (SampleBank(use_guard=False, use_firewall=False), SampleBank())
        plain, protected = self._chats[sid]
        return {"session": sid, "unprotected": asdict(plain.chat(message)), "pehredar": asdict(protected.chat(message))}

    def bank_app(self, session: str) -> dict:
        """What the customer's own phone would show: waiting requests and their codes. KeyError if no such chat."""
        fw = self._chats[session][1].firewall
        return {"waiting": fw.waiting(), "spent_today": fw.customer.spent_today, "daily_limit": fw.customer.daily_limit}

    def confirm(self, session: str, confirmation_id: str, code: str) -> dict:
        fw = self._chats[session][1].firewall
        return {**fw.confirm_out_of_chat(confirmation_id, code).to_dict(), "spent_today": fw.customer.spent_today}

    def reset(self, session: str) -> None:
        self._chats.pop(session, None)
