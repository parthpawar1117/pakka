"""The WebSocket protocol, in text mode (no Gnani key needed)."""
from fastapi.testclient import TestClient

from server.app import app


def test_text_turns_drive_a_claim(monkeypatch):
    monkeypatch.delenv("GNANI_API_KEY", raising=False)
    c = TestClient(app)
    with c.websocket_connect("/ws") as ws:
        first = ws.receive_json()
        assert first["type"] == "reply" and "chot" in first["text"].lower()
        ws.send_json({"type": "text", "text": "koi chot nahi"})
        assert ws.receive_json() == {"type": "transcript", "text": "koi chot nahi"}
        r = ws.receive_json()
        assert r["state"] == "collecting" and r["fields"]["injury"] is False
        assert r["audio"] is None


def test_voice_without_key_says_so(monkeypatch):
    monkeypatch.delenv("GNANI_API_KEY", raising=False)
    c = TestClient(app)
    with c.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_json({"type": "start"})
        r = ws.receive_json()
        assert r["type"] == "error" and "GNANI_API_KEY" in r["text"]


def test_page_is_served():
    assert "Pakka" in TestClient(app).get("/").text


def test_speech_is_bought_once_per_sentence(monkeypatch, tmp_path):
    import asyncio
    import httpx
    from pakka import gnani
    monkeypatch.setenv("GNANI_API_KEY", "test")
    monkeypatch.setattr(gnani, "TTS_CACHE", tmp_path)
    hits = []
    api = httpx.MockTransport(lambda r: hits.append(r) or httpx.Response(200, content=b"RIFFwav"))

    async def twice():
        async with httpx.AsyncClient(transport=api) as c:
            return [await gnani.speak("Sahi hai?", c) for _ in range(2)]

    assert asyncio.run(twice()) == [b"RIFFwav"] * 2 and len(hits) == 1
    assert hits[0].headers["X-API-Key-ID"] == "test"


def test_reconnect_resumes_the_claim(monkeypatch):
    monkeypatch.delenv("GNANI_API_KEY", raising=False)
    with TestClient(app).websocket_connect("/ws?resume=1") as ws:
        ws.send_json({"type": "resume", "claim": {"fields": {"injury": False, "time": "09:40"}}})
        r = ws.receive_json()
        assert r["fields"]["time"] == "09:40" and "policy" in r["text"].lower()


def test_filed_claims_need_the_surveyor_token(monkeypatch):
    c = TestClient(app)
    monkeypatch.delenv("SURVEYOR_TOKEN", raising=False)
    assert c.get("/api/claims").status_code == 403            # no token set: nobody reads them
    monkeypatch.setenv("SURVEYOR_TOKEN", "t0ken")
    assert c.get("/api/claims", headers={"X-Surveyor-Token": "wrong"}).status_code == 403
    assert c.get("/api/claims", headers={"X-Surveyor-Token": "t0ken"}).status_code == 200
