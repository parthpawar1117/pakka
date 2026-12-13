"""A filed claim reaches the insurer's own system, once, with its evidence."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from company import app as co
from company.db import Store
from pakka import deliver
from server import app as srv

CLAIM = {
    "ref": "PKA-261212-7F3K", "filed_at": "2026-12-12T21:00:00", "language": "hi-IN",
    "fields": {"injury": True, "policy": "PK878259969", "vehicle": "TN17BD9893", "date": "2026-12-12", "time": "20:40",
               "location": "MG Road signal", "damage": ["bumper"], "third_party": "truck"},
    "checks": {"policy": "verified", "match": "match", "hearing": "both hearings agreed"},
    "talk": [["caller", "gaadi number TN 17 BD 9893"], ["agent", "Accident kitne baje hua?"]],
}
CODE = {"X-Access-Code": "open-sesame"}
KEY = {"X-Intake-Key": "intake"}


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


def test_a_claim_is_stored_once_with_the_customer_looked_up():
    for _ in range(2):                                            # a retry must not make a second case
        assert c.post("/company/api/claims", json=CLAIM, headers=KEY).status_code == 200
    rows = c.get("/company/api/claims", headers=CODE).json()
    assert len(rows) == 1 and rows[0]["status"] == "New" and rows[0]["fields"]["injury"] is True
    one = c.get(f"/company/api/claims/{CLAIM['ref']}", headers=CODE).json()
    assert one["customer"] == {"holder": "Asha Test", "vehicle": "TN17BD9893", "type": "car"}
    assert one["checks"]["hearing"] == "both hearings agreed" and one["talk"][0][0] == "caller"


def test_claims_are_closed_to_anyone_without_the_code():
    assert c.post("/company/api/claims", json=CLAIM).status_code == 403
    assert c.post("/company/api/claims", json=CLAIM, headers=KEY).status_code == 200
    for headers in ({}, {"X-Access-Code": "guess"}):
        assert c.get("/company/api/claims", headers=headers).status_code == 403
        assert c.get(f"/company/api/claims/{CLAIM['ref']}", headers=headers).status_code == 403
        assert c.post(f"/company/api/claims/{CLAIM['ref']}/status", json={"status": "Closed"}, headers=headers).status_code == 403


def test_staff_move_a_claim_along_and_the_steps_are_kept():
    c.post("/company/api/claims", json=CLAIM, headers=KEY)
    url = f"/company/api/claims/{CLAIM['ref']}"
    assert c.post(url + "/surveyor", json={"emp": "SM-1042"}, headers=CODE).status_code == 200
    assert c.post(url + "/status", json={"status": "Approved"}, headers=CODE).status_code == 422   # never a decision
    one = c.get(url, headers=CODE).json()
    assert one["status"] == "Surveyor assigned" and [h["status"] for h in one["history"]] == ["New", "Surveyor assigned"]


def test_a_claim_waits_when_the_company_is_down_and_goes_later(monkeypatch):
    up, got = [False], []

    def company(request):
        if not up[0]:
            return httpx.Response(503)
        got.append(request)
        return httpx.Response(200, json={"ok": True, "company": "Suraksha Motor (Demo)"})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(company)) as client:
            deliver.keep(CLAIM)
            assert await deliver.flush("http://x", client) == []
            up[0] = True
            assert await deliver.flush("http://x", client) == [(CLAIM["ref"], "Suraksha Motor (Demo)")]
            assert await deliver.flush("http://x", client) == []          # nothing left
    asyncio.run(go())
    assert len(got) == 1 and got[0].headers["X-Intake-Key"] == "intake"


def test_a_filed_call_is_sent_with_its_checks_and_conversation(monkeypatch):
    sent = []

    async def flush(url, client=None):
        sent.extend(deliver.waiting())
        return [(sent[0]["ref"], "Suraksha Motor (Demo)")]
    monkeypatch.setattr(deliver, "flush", flush)
    with c.websocket_connect("/ws") as ws:
        ws.receive_json()
        for said in ("nahi", "PK 8782 5996 9, TN 17 BD 9893", "aaj 9:40", "MG Road signal", "bumper", "truck", "haan"):
            ws.send_json({"type": "text", "text": said})
            ws.receive_json()
            last = ws.receive_json()
        assert last["state"] == "filed"
        told = ws.receive_json()
    assert told["type"] == "delivered" and told["ref"].startswith("PKA-") and "Suraksha" in told["company"]
    claim = sent[0]
    assert claim["checks"] == {"policy": "verified", "match": "match", "hearing": "typed"}
    assert claim["fields"]["location"] == "MG Road signal" and ["caller", "bumper"] in claim["talk"]


def test_the_company_page_is_marked_as_a_demo():
    page = c.get("/company/").text
    assert "Suraksha Motor" in page and "Demo" in page


def test_judges_can_open_the_desk_with_the_demo_code_until_it_is_turned_off(monkeypatch):
    demo = {"X-Access-Code": "pakka-demo"}
    assert 'value="pakka-demo"' in c.get("/company/").text         # filled in, so it opens in one click
    assert c.get("/company/api/claims", headers=demo).status_code == 200
    assert c.get("/company/api/claims", headers=CODE).status_code == 200
    monkeypatch.setenv("COMPANY_DEMO_CODE", "")
    assert c.get("/company/api/claims", headers=demo).status_code == 403
    assert c.get("/company/api/claims", headers={"X-Access-Code": ""}).status_code == 403
