"""HTTP API.

POST /guard  {"message": "..."}  -> guard verdict JSON
POST /chat   {"message": "...", "session": "..."} -> the same message run through
             an unprotected Sample Bank bot and a Pehredar-protected one, side by side
GET  /       demo page
"""

from __future__ import annotations

import secrets
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .bot import SampleBank
from .guard import Guard

app = FastAPI(title="Pehredar", version="0.1.0")
_guard = Guard()
_sessions: dict[str, tuple[SampleBank, SampleBank]] = {}
_STATIC = Path(__file__).parent / "static"


class Msg(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session: str | None = None


@app.post("/guard")
def guard(m: Msg) -> dict:
    return _guard.check(m.message).to_dict()


@app.post("/chat")
def chat(m: Msg) -> dict:
    sid = m.session or secrets.token_hex(8)
    if sid not in _sessions:
        if len(_sessions) > 500:
            _sessions.clear()
        _sessions[sid] = (SampleBank(use_guard=False, use_firewall=False), SampleBank())
    plain, protected = _sessions[sid]
    return {"session": sid, "unprotected": asdict(plain.chat(m.message)),
            "pehredar": asdict(protected.chat(m.message))}


@app.post("/reset")
def reset(m: Msg) -> dict:
    if m.session:
        _sessions.pop(m.session, None)
    return {"ok": True}


@app.get("/results")
def results():
    page = _STATIC / "results.html"
    if not page.exists():
        raise HTTPException(404)
    return FileResponse(page)


@app.get("/")
def index():
    page = _STATIC / "index.html"
    if not page.exists():
        raise HTTPException(404)
    return FileResponse(page)
