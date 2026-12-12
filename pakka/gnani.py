"""Gnani API Platform clients: Prisma (STT), Evon (LLM), Timbre (TTS).

One key, one base URL, sent as ``X-API-Key-ID`` from the server only; the
browser never sees it. Endpoints and parameters follow docs.gnani.ai
(Quick Start, Prisma v3 realtime, Evon chat completions, Timbre inference).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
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
    }


class SttSession:
    """One push-to-talk turn over the Prisma realtime WebSocket."""

    def __init__(self, language: str = "hi-IN", fmt: str = "transcribe"):
        self.language, self.fmt = language, fmt
        self.ws = None
        self.texts: list[str] = []
        self.sent = 0
        self._reader: asyncio.Task | None = None
        self._last = asyncio.Event()

    async def open(self) -> None:
        import websockets
        self.ws = await websockets.connect(f"{WS_BASE}/stt/v3/stream",
                                           additional_headers=stt_headers(self.language, self.fmt),
                                           max_size=2**22)
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            await self._read_all()
        except Exception as e:              # closed by the server: keep what was heard
            logging.getLogger("pakka").warning("Prisma closed: %s", e)
            self._last.set()

    async def _read_all(self) -> None:
        async for raw in self.ws:
            if isinstance(raw, bytes):
                continue
            msg = json.loads(raw)
            if msg.get("type") == "transcript" and msg.get("text"):
                self.texts.append(msg["text"])
                self._last.set()
            elif msg.get("type") == "error":
                logging.getLogger("pakka").warning("Prisma error: %s", raw[:300])
                self._last.set()

    async def send(self, frame: bytes) -> None:
        if self.sent + len(frame) > MAX_TURN_BYTES:
            return                          # a stuck button must not keep spending
        self.sent += len(frame)
        await self.ws.send(frame)
        if self.sent % 32768 == 0:          # about once a second
            budget.add_audio(32768)

    async def finish(self, quiet: float = 1.0, timeout: float = 8.0) -> str:
        """Commit the utterance and gather transcripts until the line goes quiet."""
        try:
            await self.ws.send(json.dumps({"type": "commit"}))
        except Exception:
            return " ".join(t for t in self.texts if t).strip()
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        got_any = bool(self.texts)         # earlier sentences may be in already
        while loop.time() < end:
            self._last.clear()
            try:
                await asyncio.wait_for(self._last.wait(), quiet if got_any else end - loop.time())
                got_any = True
            except asyncio.TimeoutError:
                if got_any:
                    break
        await self.ws.close()
        if self._reader:
            self._reader.cancel()
        return " ".join(t for t in self.texts if t).strip()


class TwoHearings:
    """The same audio heard twice at once: digits to read, words to check the IDs.

    In our noise test the digit transcript gave a wrong but legal plate 5 times
    in 22 and the words never did. If the second session fails, one is enough.
    """

    def __init__(self, language: str = "hi-IN"):
        self.digits, self.words = SttSession(language), SttSession(language, "verbatim")

    async def open(self) -> None:
        first, second = await asyncio.gather(self.digits.open(), self.words.open(), return_exceptions=True)
        if isinstance(first, BaseException):
            raise first
        if isinstance(second, BaseException):
            self.words = None

    async def send(self, frame: bytes) -> None:
        await self.digits.send(frame)
        if self.words:
            try:
                await self.words.send(frame)
            except Exception:
                self.words = None

    async def finish(self) -> tuple[str, str]:
        if not self.words:
            return await self.digits.finish(), ""
        return tuple(await asyncio.gather(self.digits.finish(), self.words.finish()))


def tts_body(text: str, voice: str = "Shivani", language: str = "hi-en") -> dict:
    return {"text": text[:2048], "voice": voice, "model": "timbre-v3.0", "language": language,
            "audio_config": {"sample_rate": 24000, "container": "wav"}}


async def speak(text: str, client: httpx.AsyncClient | None = None) -> bytes | None:
    """Timbre REST: whole WAV for one reply, cached on disk. None when no key is set."""
    if not key():
        return None
    body = tts_body(text)
    hit = TTS_CACHE / (hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:24] + ".wav")
    if hit.exists():
        return hit.read_bytes()
    if not budget.ok():
        return None
    own = client is None
    client = client or httpx.AsyncClient(timeout=20)
    try:
        r = await client.post(f"{BASE}/api/v1/tts/inference", json=body,
                              headers={"X-API-Key-ID": key()})
        r.raise_for_status()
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


def evon_extract(text: str) -> dict:
    """One Evon call per turn. Any failure returns {} and the rules carry on alone."""
    if not key():
        return {}
    try:
        from openai import OpenAI
        client = OpenAI(base_url=f"{BASE}/v1", api_key=key(),
                        default_headers={"X-API-Key-ID": key()}, timeout=8)
        r = client.chat.completions.create(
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
