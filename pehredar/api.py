"""HTTP API.

POST /guard  {"message": "..."}  -> guard verdict JSON
POST /chat   {"message": "...", "session": "..."} -> the same message run through
             an unprotected Sample Bank bot and a Pehredar-protected one, side by side
GET  /bank-app/{session}   what the customer's own phone would show: waiting requests and their codes
POST /bank-app/confirm     the customer presses Confirm there (never in the chat)
GET  /       demo page
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .demo import MAX_MESSAGE, Demo
from .guard import Guard

app = FastAPI(title="Pehredar", version="0.2.0")
_guard = Guard()
_demo = Demo()
_STATIC = Path(__file__).parent / "static"


class Msg(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE)
    session: str | None = None


@app.post("/guard")
def guard(m: Msg) -> dict:
    return _guard.check(m.message).to_dict()


@app.post("/chat")
def chat(m: Msg) -> dict:
    return _demo.chat(m.message, m.session)


class Confirm(BaseModel):
    session: str
    confirmation_id: str
    code: str = Field(max_length=12)


@app.get("/bank-app/{session}")
def bank_app(session: str) -> dict:
    try:
        return _demo.bank_app(session)
    except KeyError:
        raise HTTPException(404, "No such chat.") from None


@app.post("/bank-app/confirm")
def bank_app_confirm(c: Confirm) -> dict:
    try:
        return _demo.confirm(c.session, c.confirmation_id, c.code)
    except KeyError:
        raise HTTPException(404, "No such chat.") from None


@app.post("/reset")
def reset(m: Msg) -> dict:
    if m.session:
        _demo.reset(m.session)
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
