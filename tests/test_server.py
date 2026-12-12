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
