"""Pakka server: browser <-> Gnani relay and the claim conversation.

Protocol on /ws (JSON text frames, plus binary PCM frames while talking):
  client -> {"type":"start","language":"hi-IN"} then 1,024-byte
            16 kHz s16le mono frames, then {"type":"stop"}
  client -> {"type":"resume","claim":{"fields":{...}}}   (after /ws?resume=1)
  client -> {"type":"text","text":"..."}   (typed turn: tests and fallback)
  server -> {"type":"transcript","text":...}
  server -> {"type":"reply","text","state","fields","match","turn"}   (text at once)
  server -> {"type":"audio","turn":n,"audio":base64 wav}   (one sentence each, in order)
  server -> {"type":"error","text":...}
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

load_dotenv()

from company import app as company  # noqa: E402
from pakka import budget, deliver, gnani  # noqa: E402
from pakka.claim import COMMON, Claim  # noqa: E402
from pakka.lang import LINES, say  # noqa: E402
from pakka.policy import PolicyBook  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BOOK = PolicyBook.load(ROOT / "data" / "policies.json")
FILED = ROOT / "data" / "claims.jsonl"


_fetched: set[str] = set()


async def fetch(language: str) -> None:
    """Buy the fixed sentences of one language once; they are replayed from disk."""
    if language in _fetched or not gnani.key():
        return
    _fetched.add(language)
    for line in COMMON:
        for s in gnani.sentences(say(line, language)):
            try:
                await gnani.speak(s, language=language)
            except BaseException as e:
                _fetched.discard(language)
                if isinstance(e, asyncio.CancelledError):
                    raise
                return                      # no credits or no network: fetched when needed


@asynccontextmanager
async def ready(app: FastAPI):
    """Fetch the fixed sentences once, in the background, so even the first is instant."""
    task = asyncio.create_task(fetch("hi-IN"))
    company.add_samples()
    logging.getLogger("uvicorn.error").info("Company page: /company/")
    yield
    task.cancel()


app = FastAPI(title="Pakka", lifespan=ready)
app.mount("/company", company.app)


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


class Call:
    """One phone's connection: its claim, its two hearings, and what is playing."""

    def __init__(self, ws: WebSocket):
        self.ws = ws
        self.claim = Claim(BOOK, extra_extract=gnani.evon_extract if gnani.key() else None)
        self.stt: gnani.TwoHearings | None = None
        self.turn = 0
        self.language = "hi-IN"
        self.last = ""                      # last reply, before translation
        self.talk: list[list[str]] = []     # as said and shown, for the insurer
        self.voice: asyncio.Task | None = None
        self.jobs: set[asyncio.Task] = set()
        self.lock = asyncio.Lock()          # one change to the claim at a time

    def later(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)
        return task

    def hush(self) -> None:
        if self.voice:
            self.voice.cancel()

    def speaks(self, language: str | None) -> None:
        if language == "hi-IN" or language in LINES:
            self.language = language
            self.later(fetch(language))

    async def reply(self, text: str) -> None:
        """Text at once; speech follows, one sentence at a time."""
        self.hush()
        self.turn += 1
        self.last, text = text, say(text, self.language)
        claim = self.claim
        self.talk.append(["agent", text[:2000]])
        await self.ws.send_json({"type": "reply", "turn": self.turn, "text": text, "state": claim.state,
                                 "fields": claim.fields, "match": claim.match,
                                 "policy_status": claim.policy_status, "audio": None})
        self.voice = self.later(self.say(text, self.turn))
        if self.stt and not self.listening and not (self.stt.digits.alive and self.stt.words.alive):
            self.later(self.stt.warm())     # Gnani dropped the line: be ready for the next press
        if claim.state == "filed" and not getattr(claim, "saved", False):
            claim.saved = True
            FILED.parent.mkdir(exist_ok=True)
            with FILED.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"),
                                     **claim.fields, "match": claim.match,
                                     "policy_status": claim.policy_status}) + "\n")
            ref = deliver.new_ref()
            deliver.keep({"ref": ref, "filed_at": datetime.now().isoformat(timespec="seconds"),
                          "language": self.language, "fields": claim.fields, "talk": self.talk[-200:],
                          "checks": {"policy": claim.policy_status, "match": claim.match, "hearing": claim.hearing}})
            asyncio.create_task(self.hand_over(ref))        # carries on if the phone hangs up

    async def hand_over(self, ref: str) -> None:
        port = (self.ws.scope.get("server") or ("", 8000))[1]
        for wait in (0, 3, 10, 30, 120, 600):
            await asyncio.sleep(wait)
            got = dict(await deliver.flush(f"http://127.0.0.1:{port}/company"))
            if ref in got or ref not in {c["ref"] for c in deliver.waiting()}:
                try:
                    await self.ws.send_json({"type": "delivered", "ref": ref, "company": got.get(ref, company.NAME)})
                except Exception:
                    pass                    # the caller has gone; the claim has arrived
                return

    async def say(self, text: str, turn: int) -> None:
        # Bought in parallel (spaced to Gnani's limit), sent in order.
        parts = [self.later(gnani.speak(s, language=self.language)) for s in gnani.sentences(text)]
        for part in parts:
            try:
                audio = await part
            except asyncio.CancelledError:
                for p in parts:
                    p.cancel()
                raise
            except Exception:        # no voice is better than no reply: the text shows
                continue
            if audio:
                await self.ws.send_json({"type": "audio", "turn": turn, "audio": base64.b64encode(audio).decode()})

    async def hear(self, text: str, words: str = "") -> None:
        self.talk.append(["caller", text[:2000]])
        await self.ws.send_json({"type": "transcript", "text": text})
        async with self.lock:
            reply = await asyncio.to_thread(self.claim.hear, text, words)   # may call Evon, which blocks
            await self.reply(reply)
        if self.claim.wants_model:
            self.later(self.second_opinion(text))

    async def second_opinion(self, text: str) -> None:
        extra = await asyncio.to_thread(self.claim.extra_extract, text)
        async with self.lock:
            if urgent := self.claim.late(extra or {}):
                await self.reply(urgent)

    async def close(self) -> None:
        for job in list(self.jobs):
            job.cancel()
        if self.stt:
            await self.stt.close()

    async def listen(self) -> None:
        self.hush()
        language = self.language
        if not gnani.key():
            await self.ws.send_json({"type": "error", "text": "Voice needs GNANI_API_KEY in .env on the server. Typed turns still work."})
            return
        if not budget.ok():
            await self.ws.send_json({"type": "error", "text": "Voice has reached today's limit. Typed turns still work."})
            return
        if self.stt and self.stt.language != language:
            self.later(self.stt.close())
            self.stt = None
        self.stt = self.stt or gnani.TwoHearings(language)
        try:
            await self.stt.begin()
            self.listening = True
        except Exception as e:  # handshake refused, network down
            await self.ws.send_json({"type": "error", "text": f"Speech service unavailable: {type(e).__name__}"})

    listening = False


@app.websocket("/ws")
async def talk(ws: WebSocket):
    await ws.accept()
    call = Call(ws)
    call.speaks(ws.query_params.get("lang"))
    if "resume" not in ws.query_params:
        await call.reply(call.claim.opening())
    if gnani.key() and budget.ok():
        call.stt = gnani.TwoHearings(call.language)
        call.later(call.stt.warm())
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes") is not None:
                if call.listening:
                    await call.stt.send(msg["bytes"])
                continue
            data = json.loads(msg.get("text") or "{}")
            kind = data.get("type")
            if kind == "text" and data.get("text"):
                await call.hear(data["text"])
            elif kind == "resume":
                await call.reply(call.claim.resume(data.get("claim") or {}))
            elif kind == "start":
                call.speaks(data.get("language"))
                await call.listen()
            elif kind == "language":
                call.speaks(data.get("language"))
                await call.reply(call.last)     # say the open question again, in the new language
            elif kind == "stop" and call.listening:
                call.listening = False
                text, words = await call.stt.finish()
                if text:
                    await call.hear(text, words)
                else:
                    await ws.send_json({"type": "error", "text": "Kuch sunai nahi diya. Button dabakar dobara boliye."})
    except WebSocketDisconnect:
        pass
    finally:
        await call.close()
