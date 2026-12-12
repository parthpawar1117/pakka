"""Pakka server: browser <-> Gnani relay and the claim conversation.

Protocol on /ws (JSON text frames, plus binary PCM frames while talking):
  client -> {"type":"start","language":"hi-IN"} then 1,024-byte
            16 kHz s16le mono frames, then {"type":"stop"}
  client -> {"type":"resume","claim":{"fields":{...}}}   (after /ws?resume=1)
  client -> {"type":"text","text":"..."}   (typed turn: tests and fallback)
  server -> {"type":"transcript","text":...}
  server -> {"type":"reply","text","state","fields","match","audio"(base64 wav|null)}
  server -> {"type":"error","text":...}
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import secrets
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

load_dotenv()

from pakka import budget, gnani  # noqa: E402
from pakka.claim import Claim  # noqa: E402
from pakka.policy import PolicyBook  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BOOK = PolicyBook.load(ROOT / "data" / "policies.json")
FILED = ROOT / "data" / "claims.jsonl"

app = FastAPI(title="Pakka")


@app.get("/")
def page():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/api/policies")
def policies():
    """Synthetic demo cards, so judges can read real-format numbers aloud."""
    return json.loads((ROOT / "data" / "policies.json").read_text(encoding="utf-8"))


@app.get("/api/claims")
def claims(x_surveyor_token: str = Header("")):
    """Filed claims, for the surveyor only. With no token configured, nobody."""
    token = os.getenv("SURVEYOR_TOKEN")
    if not token or not secrets.compare_digest(x_surveyor_token.encode(), token.encode()):
        raise HTTPException(403, "surveyor token needed")
    if not FILED.exists():
        return []
    return [json.loads(line) for line in FILED.read_text(encoding="utf-8").splitlines() if line]


async def _reply(ws: WebSocket, claim: Claim, text: str) -> None:
    try:
        audio = await gnani.speak(text)
    except Exception:            # no voice is better than no reply: the text still shows
        audio = None
    await ws.send_json({"type": "reply", "text": text, "state": claim.state,
                        "fields": claim.fields, "match": claim.match,
                        "policy_status": claim.policy_status,
                        "audio": base64.b64encode(audio).decode() if audio else None})
    if claim.state == "filed" and not getattr(claim, "saved", False):
        claim.saved = True
        FILED.parent.mkdir(exist_ok=True)
        with FILED.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"),
                                 **claim.fields, "match": claim.match,
                                 "policy_status": claim.policy_status}) + "\n")


async def _turn(ws: WebSocket, claim: Claim, text: str, words: str = "") -> None:
    await ws.send_json({"type": "transcript", "text": text})
    reply = await asyncio.to_thread(claim.hear, text, words)   # Evon call is blocking
    await _reply(ws, claim, reply)


@app.websocket("/ws")
async def talk(ws: WebSocket):
    await ws.accept()
    claim = Claim(BOOK, extra_extract=gnani.evon_extract if gnani.key() else None)
    if "resume" not in ws.query_params:
        await _reply(ws, claim, claim.opening())
    stt: gnani.TwoHearings | None = None
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                if stt:
                    await stt.send(msg["bytes"])
                continue
            data = json.loads(msg.get("text") or "{}")
            kind = data.get("type")
            if kind == "text" and data.get("text"):
                await _turn(ws, claim, data["text"])
            elif kind == "resume":
                await _reply(ws, claim, claim.resume(data.get("claim") or {}))
            elif kind == "start":
                if not gnani.key():
                    await ws.send_json({"type": "error", "text": "Voice needs GNANI_API_KEY in .env on the server. Typed turns still work."})
                    continue
                if not budget.ok():
                    await ws.send_json({"type": "error", "text": "Voice has reached today's limit. Typed turns still work."})
                    continue
                stt = gnani.TwoHearings(data.get("language") or "hi-IN")
                try:
                    await stt.open()
                except Exception as e:  # handshake refused, network down
                    stt = None
                    await ws.send_json({"type": "error", "text": f"Speech service unavailable: {type(e).__name__}"})
            elif kind == "stop" and stt:
                text, words = await stt.finish()
                stt = None
                if text:
                    await _turn(ws, claim, text, words)
                else:
                    await ws.send_json({"type": "error", "text": "Kuch sunai nahi diya. Button dabakar dobara boliye."})
    except WebSocketDisconnect:
        pass
