"""Fast replies: nothing waits for work the caller does not need yet."""
import asyncio
import json
import time

from fastapi.testclient import TestClient

from pakka import gnani
from pakka.claim import Claim
from pakka.policy import PolicyBook
from server import app as srv

BOOK = PolicyBook([{"policy": "PK441722915", "vehicle": "KA05MK4321"}])


def claim(answer):
    calls = []
    c = Claim(BOOK, extra_extract=lambda t: calls.append(t) or answer)
    c.opening()
    return c, calls


# ── Evon off the critical path ─────────────────────────────────────────
def test_rules_answer_without_waiting_for_the_model():
    c, calls = claim({"location": "metro ke paas"})
    c.hear("nahi")
    c.hear("KA 05 MK 4321 scooty ka silencer toot gaya metro ke paas wale mod par")
    assert calls == [] and c.wants_model
    assert c.late({"location": "metro ke paas", "someone_hurt": None}) is None
    assert c.fields["location"] == "metro ke paas"


def test_the_model_is_waited_for_when_the_rules_understood_nothing():
    c, calls = claim({"someone_hurt": True})
    c.hear("wo zameen par pada hua hai aur jawab nahi de raha")
    assert len(calls) == 1 and c.state == "paused_injury"


def test_an_injury_the_model_finds_late_still_stops_the_claim():
    c, _ = claim({})
    c.hear("nahi")
    c.hear("KA 05 MK 4321 pillion wala zameen par pada hua hai")
    assert "112" in c.late({"someone_hurt": True}) and c.state == "paused_injury"
    assert c.fields["injury"] is True


def test_late_answers_never_change_what_was_heard_or_read_back():
    c, _ = claim({})
    c.fields.update(location="MG Road", damage=["bumper"])
    c.late({"location": "elsewhere", "damage": "door", "third_party": "truck"})
    assert (c.fields["location"], c.fields["damage"], c.fields["third_party"]) == ("MG Road", ["bumper"], "truck")


# ── Prisma kept open, and no idle waiting ──────────────────────────────
class FakeWs:
    """Answers a commit with the queued transcript after 50 ms."""

    def __init__(self, text):
        self.text, self.out, self.closed = text, asyncio.Queue(), False

    async def send(self, m):
        if isinstance(m, str):
            await asyncio.sleep(.05)
            if self.text:
                await self.out.put(json.dumps({"type": "transcript", "text": self.text}))
        elif self.text and self.out.empty():
            await self.out.put(json.dumps({"type": "speech_start"}))

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.out.get()

    async def close(self):
        self.closed = True


def test_finish_returns_as_soon_as_the_transcript_lands_and_stays_open(monkeypatch):
    async def go():
        ws, opened = FakeWs("haan"), []

        async def connect(*a, **k):
            opened.append(1)
            return ws
        monkeypatch.setattr("websockets.connect", connect)
        s = gnani.SttSession()
        out = []
        for _ in range(2):
            await s.begin()
            await s.send(b"\0" * 1024)
            await asyncio.sleep(.01)
            t = time.perf_counter()
            out.append(await s.finish())
            assert time.perf_counter() - t < .3
        assert out == ["haan", "haan"] and len(opened) == 1 and not ws.closed
    asyncio.run(go())


# ── Voice arrives sentence by sentence after the text ──────────────────
def test_text_first_then_speech_in_order(monkeypatch):
    async def speak(s, language):
        return s.encode()
    monkeypatch.setattr(srv.gnani, "speak", speak)
    monkeypatch.setattr(srv.gnani, "key", lambda: None)
    with TestClient(srv.app).websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["type"] == "reply"
        import base64
        said = [ws.receive_json() for _ in range(2)]
        assert [m["type"] for m in said] == ["audio", "audio"] and said[0]["turn"] == first["turn"]
        assert " ".join(base64.b64decode(m["audio"]).decode() for m in said) == first["text"]


def test_a_dropped_connection_replays_the_turn(monkeypatch):
    """Live Prisma closed sessions with 1012 'service restart' during our tests."""
    class Dead(FakeWs):
        async def send(self, m):
            raise ConnectionError("1012")

    async def go():
        good, opened = FakeWs("haan ji"), []

        async def connect(*a, **k):
            opened.append(1)
            return Dead("") if len(opened) == 1 else good
        monkeypatch.setattr("websockets.connect", connect)
        s = gnani.SttSession()
        await s.begin()
        for _ in range(5):
            await s.send(b"\0" * 1024)          # must not raise
        assert await s.finish() == "haan ji" and len(opened) == 2
    asyncio.run(asyncio.wait_for(go(), 5))


def test_speech_detected_but_never_transcribed_is_retried(monkeypatch):
    class Stuck(FakeWs):
        async def send(self, m):
            if not isinstance(m, str) and self.out.empty():
                await self.out.put(json.dumps({"type": "speech_start"}))

    async def go():
        opened = []

        async def connect(*a, **k):
            opened.append(1)
            return Stuck("x") if len(opened) == 1 else FakeWs("theek hai")
        monkeypatch.setattr("websockets.connect", connect)
        s = gnani.SttSession()
        await s.begin()
        await s.send(b"\0" * 1024)
        await asyncio.sleep(.02)
        assert await s.finish(timeout=.3) == "theek hai" and len(opened) == 2
    asyncio.run(asyncio.wait_for(go(), 5))


def test_a_failed_sentence_is_bought_again(monkeypatch, tmp_path):
    import httpx
    monkeypatch.setenv("GNANI_API_KEY", "test")
    monkeypatch.setattr(gnani, "TTS_CACHE", tmp_path)
    replies = [httpx.Response(429, text="slow down"), httpx.Response(200, content=b"wav")]
    api = httpx.MockTransport(lambda r: replies.pop(0))

    async def go():
        async with httpx.AsyncClient(transport=api) as c:
            return await gnani.speak("Policy: P K.", c)
    assert asyncio.run(go()) == b"wav"
