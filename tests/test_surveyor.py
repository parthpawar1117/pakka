"""A person takes the claim: assigned by staff, told to the caller, shown the photos."""
import json

import pytest
from fastapi.testclient import TestClient

from company import app as co
from company.db import Store
from pakka import deliver
from pakka.lang import LINES
from server import app as srv

CODE, KEY = {"X-Access-Code": "open-sesame"}, {"X-Intake-Key": "intake"}
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200 + b"\xff\xd9"


@pytest.fixture(autouse=True)
def fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(co, "STORE", Store(tmp_path / "company.db"))
    monkeypatch.setattr(deliver, "OUTBOX", tmp_path / "outbox")
    monkeypatch.setattr(srv, "FILED", tmp_path / "claims.jsonl")
    monkeypatch.setenv("COMPANY_CODE", "open-sesame")
    monkeypatch.setenv("COMPANY_INTAKE_KEY", "intake")
    monkeypatch.delenv("COMPANY_URL", raising=False)
    monkeypatch.delenv("GNANI_API_KEY", raising=False)


c = TestClient(srv.app)


def file(ref, language="hi-IN"):
    claim = {"ref": ref, "filed_at": "2026-12-12T21:00:00", "language": language,
             "fields": {"policy": "PK878259969", "vehicle": "TN17BD9893"}, "checks": {}, "talk": []}
    assert c.post("/company/api/claims", json=claim, headers=KEY).status_code == 200
    return f"/company/api/claims/{ref}"


def test_the_surveyors_are_plainly_made_up():
    assert len(co.SURVEYORS) == 5
    for s in co.SURVEYORS.values():
        assert s["email"].endswith("@example.com") and s["phone"].startswith("00000 ")


def test_every_caller_language_has_a_surveyor():
    spoken = {lang for s in co.SURVEYORS.values() for lang in s["languages"]}
    assert spoken >= {"hi-IN", *LINES}


def test_the_suggestion_speaks_the_callers_language_and_shares_the_work():
    first = c.get(file("PKA-000001"), headers=CODE).json()["suggested"]
    assert "hi-IN" in co.SURVEYORS[first]["languages"]
    c.post("/company/api/claims/PKA-000001/surveyor", json={"emp": first}, headers=CODE)
    second = c.get(file("PKA-000002"), headers=CODE).json()["suggested"]
    assert second != first and "hi-IN" in co.SURVEYORS[second]["languages"]
    tamil = c.get(file("PKA-000003", "ta-IN"), headers=CODE).json()["suggested"]
    assert "ta-IN" in co.SURVEYORS[tamil]["languages"]


def test_staff_assign_a_real_name_never_just_a_status():
    url, emp = file("PKA-000001"), next(iter(co.SURVEYORS))
    assert c.post(url + "/surveyor", json={"emp": emp}).status_code == 403
    assert c.post(url + "/surveyor", json={"emp": "SM-9999"}, headers=CODE).status_code == 422
    assert c.post(url + "/status", json={"status": "Surveyor assigned"}, headers=CODE).status_code == 409
    assert c.post(url + "/surveyor", json={"emp": emp}, headers=CODE).status_code == 200
    one = c.get(url, headers=CODE).json()
    assert one["status"] == "Surveyor assigned" and one["surveyor"]["emp"] == emp
    assert co.SURVEYORS[emp]["name"] in one["history"][-1]["note"]
    c.post(url + "/status", json={"status": "New"}, headers=CODE)
    assert c.get(url, headers=CODE).json()["surveyor"] is None


def test_an_older_database_still_opens(tmp_path):
    import sqlite3
    db = sqlite3.connect(tmp_path / "old.db")
    db.executescript("""CREATE TABLE claims(ref TEXT PRIMARY KEY, received_at TEXT NOT NULL, status TEXT NOT NULL,
        policy TEXT, vehicle TEXT, injury INTEGER, sample INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
        CREATE TABLE history(ref TEXT NOT NULL, at TEXT NOT NULL, status TEXT NOT NULL);""")
    db.close()
    s = Store(tmp_path / "old.db")
    s.add({"ref": "PKA-OLD001", "fields": {}})
    assert s.get("PKA-OLD001")["surveyor"] is None


def filed_call(ws):
    ws.receive_json()
    for said in ("nahi", "PK 8782 5996 9, TN 17 BD 9893", "aaj 9:40", "MG Road signal", "bumper", "truck", "haan"):
        ws.send_json({"type": "text", "text": said})
        ws.receive_json(), ws.receive_json()
    return ws.receive_json()


@pytest.fixture
def joined(monkeypatch):
    """Pakka's calls to the insurer go to the test app instead of the network."""
    import httpx
    real = httpx.AsyncClient
    monkeypatch.setattr(deliver.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.ASGITransport(app=srv.app), **kw))
    monkeypatch.setattr(srv, "FOLLOW_EVERY", 0.05)


def test_the_caller_is_told_who_is_coming(joined):
    with c.websocket_connect("/ws") as ws:
        told = filed_call(ws)
        emp = next(iter(co.SURVEYORS))
        c.post(f"/company/api/claims/{told['ref']}/surveyor", json={"emp": emp}, headers=CODE)
        news = ws.receive_json()
    assert news["type"] == "surveyor" and news["surveyor"]["name"] == co.SURVEYORS[emp]["name"]
    assert news["surveyor"]["phone"] and news["text"]
    with c.websocket_connect("/ws?resume=1") as ws:                  # the phone slept and came back
        ws.send_json({"type": "track", "ref": told["ref"], "key": "guess"})
        ws.send_json({"type": "track", "ref": told["ref"], "key": told["key"]})
        assert ws.receive_json()["surveyor"]["emp"] == emp


def test_only_this_caller_can_add_photos_and_only_staff_can_see_them(joined):
    with c.websocket_connect("/ws") as ws:
        told = filed_call(ws)
    url, desk = f"/api/photos/{told['ref']}/plate", f"/company/api/claims/{told['ref']}"
    mine = {"X-Claim-Key": told["key"]}
    assert c.post(url, content=JPEG).status_code == 403
    assert c.post(url, content=b"<svg onload=alert(1)>", headers=mine).status_code == 415
    assert c.post(url, content=JPEG + b"0" * 900_000, headers=mine).status_code == 413
    assert c.post(url.replace("plate", "face"), content=JPEG, headers=mine).status_code == 422
    assert c.post(url, content=JPEG, headers=mine).status_code == 200
    assert c.post(desk + "/photos/plate", content=JPEG).status_code == 403
    assert c.get(desk, headers=CODE).json()["photos"] == ["plate"]
    assert c.get(desk + "/photos/plate").status_code == 403
    got = c.get(desk + "/photos/plate", headers=CODE)
    assert got.content == JPEG and got.headers["content-type"] == "image/jpeg"


def test_the_news_is_ready_in_every_language():
    for table in LINES.values():
        assert table[srv.ASSIGNED]
    json.dumps(LINES)
