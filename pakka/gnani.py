"""Gnani API Platform clients: Prisma (STT), Evon (LLM), Timbre (TTS).

One key, one base URL, sent as ``X-API-Key-ID`` from the server only; the
browser never sees it. Endpoints and parameters follow docs.gnani.ai
(Quick Start, Prisma v3 realtime, Evon chat completions, Timbre inference).
"""
from __future__ import annotations

import asyncio
import functools
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path

import httpx

from pakka import budget

BASE = os.getenv("GNANI_BASE_URL", "https://api.vachana.ai")
WS_BASE = BASE.replace("https://", "wss://")

# Words Prisma should expect: car parts in Hinglish, number and letter words.
KEYTERMS = [
    "mudguard", "bumper", "headlight", "taillight", "side mirror", "bonnet", "dikki",
    "windshield", "indicator", "scooty", "policy number", "gaadi number",
    "double", "triple", "shunya", "jaise", "signal", "chowk", "flyover",
    "Mumbai", "Kolkata", "Delhi", "Pune", "Surat", "Agra", "Bangalore", "Chennai",
]
TOPIC = ("Motor insurance claim after a road accident: policy number, vehicle "
         "registration, time, place, damaged parts, other vehicle, injury.")


# Most replies are fixed prompts, so each sentence is bought from Timbre once.
MAX_TURN_BYTES = 32000 * 30         # 30 seconds of speech per button press
TTS_CACHE = Path(__file__).resolve().parent.parent / "data" / "tts"


def key() -> str | None:
    k = (os.getenv("GNANI_API_KEY") or "").strip()
    return k if k and not k.startswith("your-") else None      # the template's text is not a key


def stt_headers(language: str = "hi-IN", fmt: str = "transcribe") -> dict[str, str]:
    return {
        "x-api-key-id": key() or "",
        "model": "prisma-v3.0",            # default is v2.5: set it explicitly
        "language_code": language.split(",")[0],   # the live socket refuses a list
        "x-sample-rate": "16000",
        "format": fmt,                     # transcribe: digits. verbatim: the words spoken
        "keyterms": json.dumps(KEYTERMS),
        "topic": TOPIC,
        "x-min-silence-ms": "700",         # roadside pauses run long
        "x-idle-timeout-sec": "300",       # stay ready while the caller thinks
    }


class SttSession:
    """One Prisma realtime WebSocket, kept open between push-to-talk turns.

    Opening takes over a second and closing about one more, so a turn only
    begins and commits. Gnani drops an idle session; begin() then reopens it.
    """

    def __init__(self, language: str = "hi-IN", fmt: str = "transcribe"):
        self.language, self.fmt = language, fmt
        self.ws = None
        self.alive = False
        self._reader: asyncio.Task | None = None
        self._reset()

    def _reset(self) -> None:
        self.texts: list[str] = []
        self.sent = 0
        self._audio: list[bytes] = []      # this turn, until it is understood
        self._segments = 0                 # speech started but not yet transcribed
        self._news = asyncio.Event()

    async def open(self) -> None:
        import websockets
        self._reset()
        self.ws = await websockets.connect(f"{WS_BASE}/stt/v3/stream",
                                           additional_headers=stt_headers(self.language, self.fmt),
                                           max_size=2**22)
        self.alive = True
        self._reader = asyncio.create_task(self._read())

    async def begin(self) -> None:
        if self.alive:
            self._reset()
        else:
            await self.open()

    async def _read(self) -> None:
        try:
            async for raw in self.ws:
                if not isinstance(raw, bytes):
                    self._on(json.loads(raw))
        except Exception as e:              # closed by the server: keep what was heard
            logging.getLogger("pakka").info("Prisma closed: %s", e)
        self.alive = False
        self._news.set()

    def _on(self, msg: dict) -> None:
        kind = msg.get("type")
        if kind == "speech_start":
            self._segments += 1
        elif kind == "transcript":
            self._segments = max(0, self._segments - 1)
            if msg.get("text"):
                self.texts.append(msg["text"])
        elif kind == "error":
            logging.getLogger("pakka").warning("Prisma error: %s", str(msg)[:300])
        else:
            return
        self._news.set()

    async def send(self, frame: bytes) -> None:
        if self.sent + len(frame) > MAX_TURN_BYTES:
            return                          # a stuck button must not keep spending
        self.sent += len(frame)
        self._audio.append(frame)
        if self.alive:
            try:
                await self.ws.send(frame)
            except Exception:
                self.alive = False          # finish() will replay the turn
        if self.sent % 32768 == 0:          # about once a second
            budget.add_audio(32768)

    async def finish(self, timeout: float = 3.0) -> str:
        """The turn's text. If Gnani dropped the line or never answered, the
        kept audio is sent once more on a fresh connection."""
        text = await self._commit(timeout)
        if not self._audio or (self.alive and not self._segments):
            return text
        audio = self._audio
        try:
            self._reader.cancel()
            await self.open()
            for frame in audio:
                await self.ws.send(frame)
                await asyncio.sleep(0.002)
            return await self._commit(timeout) or text
        except Exception as e:
            logging.getLogger("pakka").warning("Prisma retry failed: %s", e)
            self.alive = False
            return text

    async def _commit(self, timeout: float) -> str:
        """Return the moment every started segment has its text."""
        try:
            await self.ws.send(json.dumps({"type": "commit"}))
        except Exception:
            return self.heard()
        loop = asyncio.get_running_loop()
        start = loop.time()
        while self.alive:
            if self.texts and not self._segments:
                break
            # Nothing detected at all: give a very short word a little longer.
            left = start + (timeout if self._segments else 1.5) - loop.time()
            if left <= 0:
                break
            self._news.clear()
            try:
                await asyncio.wait_for(self._news.wait(), left)
            except asyncio.TimeoutError:
                break
        return self.heard()

    def heard(self) -> str:
        return " ".join(self.texts).strip()

    async def close(self) -> None:
        self.alive = False
        if self._reader:
            self._reader.cancel()
        if self.ws:
            await self.ws.close()


class TwoHearings:
    """The same audio heard twice at once: digits to read, words to check the IDs.

    In our noise test the digit transcript gave a wrong but legal plate 5 times
    in 22 and the words never did. If the second session fails, one is enough.
    """

    def __init__(self, language: str = "hi-IN"):
        self.language = language
        self.digits, self.words = SttSession(language), SttSession(language, "verbatim")
        self._opening = asyncio.Lock()      # warming and a button press may meet

    async def begin(self) -> None:
        async with self._opening:
            first, _ = await asyncio.gather(self.digits.begin(), self.words.begin(), return_exceptions=True)
        if isinstance(first, BaseException):
            raise first

    async def warm(self) -> None:
        """Open ahead of time, so the first press does not wait."""
        try:
            await self.begin()
        except Exception:
            pass                            # the press will try again and report it

    async def send(self, frame: bytes) -> None:
        await asyncio.gather(self.digits.send(frame), self.words.send(frame))

    async def finish(self) -> tuple[str, str]:
        words = asyncio.create_task(self.words.finish())
        text = await self.digits.finish()
        if sum(c.isdecimal() for c in text) < 4:
            words.add_done_callback(lambda t: t.cancelled() or t.exception())
            return text, ""                 # no ID in this turn: nothing to check
        return text, await words

    async def close(self) -> None:
        await asyncio.gather(self.digits.close(), self.words.close(), return_exceptions=True)


def tts_body(text: str, voice: str = "Shivani", language: str = "hi-en") -> dict:
    return {"text": text[:2048], "voice": voice, "model": "timbre-v3.0", "language": language,
            "audio_config": {"sample_rate": 24000, "container": "wav"}}


_next_call = 0.0


async def _turnstile() -> None:
    """Gnani allows one request a second: space our calls instead of failing."""
    global _next_call
    now = time.monotonic()
    wait, _next_call = max(0.0, _next_call - now), max(now, _next_call) + 1.05
    await asyncio.sleep(wait)


def sentences(text: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.?!\u0964])\s+", text.strip()) if x]


async def speak(text: str, client: httpx.AsyncClient | None = None, language: str = "hi-IN") -> bytes | None:
    """Timbre REST: whole WAV for one reply, cached on disk. None when no key is set."""
    if not key():
        return None
    body = tts_body(text, language="hi-en" if language == "hi-IN" else language)
    hit = TTS_CACHE / (hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:24] + ".wav")
    if hit.exists():
        return hit.read_bytes()
    if not budget.ok():
        return None
    own = client is None
    client = client or httpx.AsyncClient(timeout=20)
    try:
        for last in (False, False, True):      # a read-back must not lose a sentence
            await _turnstile()
            try:
                r = await client.post(f"{BASE}/api/v1/tts/inference", json=body,
                                      headers={"X-API-Key-ID": key()})
                r.raise_for_status()
                break
            except httpx.HTTPError as e:
                logging.getLogger("pakka").warning("Timbre: %s", getattr(e, "response", None) or type(e).__name__)
                refused = getattr(getattr(e, "response", None), "status_code", 500) in (400, 401, 402, 403, 422)
                if last or refused:
                    raise
        TTS_CACHE.mkdir(parents=True, exist_ok=True)
        hit.write_bytes(r.content)
        budget.add_speech(len(body["text"]))
        return r.content
    finally:
        if own:
            await client.aclose()


EXTRACT_SCHEMA = {
    "name": "claim_turn",
    "schema": {
        "type": "object",
        "properties": {
            "someone_hurt": {"type": ["boolean", "null"]},
            "location": {"type": ["string", "null"]},
            "damage": {"type": ["string", "null"]},
            "third_party": {"type": ["string", "null"]},
        },
        "required": ["someone_hurt", "location", "damage", "third_party"],
        "additionalProperties": False,
    },
}
EXTRACT_PROMPT = (
    "You read one turn of a caller reporting a road accident for an insurance claim, in any "
    "Indian language mixed with English. Return JSON only. someone_hurt: true if the caller says "
    "any person is hurt, bleeding, unconscious or cannot move; false if they say nobody is hurt; "
    "null if not mentioned. location: the place of the accident in a few words, or null. "
    "damage: the damaged vehicle part, or null. third_party: the other vehicle type "
    "(car, truck, bus, auto, bike) or 'none', or null. Never output policy or vehicle numbers."
)


@functools.lru_cache(maxsize=1)
def _evon():
    """One client for the whole run, so its connection stays warm."""
    from openai import OpenAI
    return OpenAI(base_url=f"{BASE}/v1", api_key=key(),
                  default_headers={"X-API-Key-ID": key()}, timeout=5, max_retries=0)


def evon_extract(text: str) -> dict:
    """One Evon call per turn. Any failure returns {} and the rules carry on alone."""
    if not key():
        return {}
    try:
        r = _evon().chat.completions.create(
            model="evon-v3.5",
            messages=[{"role": "system", "content": EXTRACT_PROMPT},
                      {"role": "user", "content": text}],
            response_format={"type": "json_schema", "json_schema": EXTRACT_SCHEMA},
            temperature=0, max_tokens=200,
            extra_body={"reasoning_effort": "none"},   # thinking eats the 100k/day quota
        )
        return json.loads(r.choices[0].message.content or "{}")
    except Exception:
        return {}
