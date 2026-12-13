"""The insurer's claims desk: receives claims from Pakka and shows them to staff.

A separate app with its own database. Pakka reaches it only over HTTP, so a
real insurer replaces it by changing COMPANY_URL. Everything here is synthetic.
"""
from __future__ import annotations

import json
import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from company.db import STATUSES, Store

NAME = "Suraksha Motor (Demo)"
HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
STORE = Store(DATA / "company.db")
SURVEYORS = {s["emp"]: s for s in json.loads((HERE / "surveyors.json").read_text(encoding="utf-8"))}
PHOTO_MAX = 800_000
Kind = Literal["plate", "damage", "vehicle"]
CODE_FILE = DATA / "company_code.txt"

app = FastAPI(title=NAME)


@lru_cache(maxsize=1)
def _own_code() -> str:
    """With no COMPANY_CODE set, make one and keep it on this machine."""
    if not CODE_FILE.exists():
        CODE_FILE.write_text(secrets.token_hex(3), encoding="utf-8")
    return CODE_FILE.read_text(encoding="utf-8").strip()


@lru_cache(maxsize=1)
def _own_key() -> str:
    return secrets.token_hex(16)            # Pakka runs in the same process, so it can read it


def access_code() -> str:
    return os.getenv("COMPANY_CODE") or _own_code()


def intake_key() -> str:
    return os.getenv("COMPANY_INTAKE_KEY") or _own_key()


def _need(given: str, wanted: str) -> None:
    if not secrets.compare_digest(given.encode(), wanted.encode()):
        raise HTTPException(403, "not allowed")


def _need_desk(given: str) -> None:
    """The private code, or the public demo code. Set COMPANY_DEMO_CODE to empty to turn that off."""
    demo = os.getenv("COMPANY_DEMO_CODE", "pakka-demo")
    if demo and secrets.compare_digest(given.encode(), demo.encode()):
        return
    _need(given, access_code())


class Fields(BaseModel):
    injury: bool | None = None
    policy: str | None = Field(None, max_length=20)
    vehicle: str | None = Field(None, max_length=12)
    date: str | None = Field(None, max_length=10)
    time: str | None = Field(None, max_length=10)
    location: str | None = Field(None, max_length=200)
    damage: list[str] | None = Field(None, max_length=20)
    third_party: str | None = Field(None, max_length=120)


class Checks(BaseModel):
    policy: str | None = Field(None, max_length=40)
    match: str | None = Field(None, max_length=40)
    hearing: str | None = Field(None, max_length=80)


class ClaimIn(BaseModel):
    ref: str = Field(pattern=r"^[A-Z0-9-]{6,24}$")
    filed_at: str = Field(max_length=32)
    language: str = Field(max_length=8)
    fields: Fields
    checks: Checks
    talk: list[tuple[Literal["caller", "agent"], str]] = Field(max_length=200)


class Step(BaseModel):
    status: Literal["New", "Surveyor assigned", "Closed"]


class Assign(BaseModel):
    emp: str = Field(max_length=12)


def suggest(language: str) -> str:
    """The least busy surveyor who speaks the caller's language. Staff decide."""
    busy = STORE.load()
    able = [s for s in SURVEYORS.values() if language in s["languages"]] or list(SURVEYORS.values())
    return min(able, key=lambda s: busy.get(s["emp"], 0))["emp"]


async def jpeg_body(request: Request) -> bytes:
    """A small JPEG or nothing. Read in pieces, so a huge upload is cut off early."""
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > PHOTO_MAX:
            raise HTTPException(413, "photo too large")
    if not (data.startswith(b"\xff\xd8\xff") and data.rstrip(b"\0").endswith(b"\xff\xd9")):
        raise HTTPException(415, "not a JPEG photo")
    return data


@lru_cache(maxsize=1)
def _register() -> dict:
    rows = json.loads((DATA / "policies.json").read_text(encoding="utf-8"))
    return {r["policy"]: {k: r[k] for k in ("holder", "vehicle", "type")} for r in rows}


@app.get("/")
def page():
    return FileResponse(HERE / "index.html")


@app.post("/api/claims")
def receive(claim: ClaimIn, x_intake_key: str = Header("")):
    _need(x_intake_key, intake_key())
    return {"ok": True, "company": NAME, "new": STORE.add(claim.model_dump())}


@app.get("/api/claims")
def listing(x_access_code: str = Header("")):
    _need_desk(x_access_code)
    return [{**{k: c[k] for k in ("ref", "received_at", "status", "fields", "checks", "sample")},
             "surveyor": SURVEYORS.get(c["surveyor"], {}).get("name"),
             "holder": _register().get(c["fields"]["policy"], {}).get("holder")} for c in STORE.all()]


@app.get("/api/claims/{ref}")
def detail(ref: str, x_access_code: str = Header("")):
    _need_desk(x_access_code)
    claim = STORE.get(ref)
    if not claim:
        raise HTTPException(404, "no such claim")
    return {**claim, "customer": _register().get(claim["fields"].get("policy")), "steps": STATUSES,
            "surveyor": SURVEYORS.get(claim["surveyor"]), "suggested": suggest(claim["language"])}


@app.post("/api/claims/{ref}/status")
def move(ref: str, step: Step, x_access_code: str = Header("")):
    _need_desk(x_access_code)
    if step.status == "Surveyor assigned":
        raise HTTPException(409, "choose a surveyor")
    if not STORE.move(ref, step.status):
        raise HTTPException(404, "no such claim")
    return {"ok": True}


@app.get("/api/surveyors")
def surveyors(x_access_code: str = Header("")):
    _need_desk(x_access_code)
    busy = STORE.load()
    return [{**s, "open": busy.get(s["emp"], 0)} for s in SURVEYORS.values()]


@app.post("/api/claims/{ref}/surveyor")
def assign(ref: str, who: Assign, x_access_code: str = Header("")):
    _need_desk(x_access_code)
    if who.emp not in SURVEYORS:
        raise HTTPException(422, "no such surveyor")
    if not STORE.move(ref, "Surveyor assigned", who.emp, f"{SURVEYORS[who.emp]['name']} ({who.emp})"):
        raise HTTPException(404, "no such claim")
    return {"ok": True}


@app.get("/api/claims/{ref}/update")
def update(ref: str, x_intake_key: str = Header("")):
    """What Pakka may tell the caller: the step, and who is coming."""
    _need(x_intake_key, intake_key())
    claim = STORE.get(ref)
    if not claim:
        raise HTTPException(404, "no such claim")
    return {"status": claim["status"], "surveyor": SURVEYORS.get(claim["surveyor"])}


@app.post("/api/claims/{ref}/photos/{kind}")
async def add_photo(ref: str, kind: Kind, request: Request, x_intake_key: str = Header("")):
    _need(x_intake_key, intake_key())
    if not STORE.add_photo(ref, kind, await jpeg_body(request)):
        raise HTTPException(404, "no such claim")
    return {"ok": True}


@app.get("/api/claims/{ref}/photos/{kind}")
def photo(ref: str, kind: Kind, x_access_code: str = Header("")):
    _need_desk(x_access_code)
    if not (jpeg := STORE.photo(ref, kind)):
        raise HTTPException(404, "no such photo")
    return Response(jpeg, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


def add_samples() -> None:
    """A few marked sample claims, so the desk is not empty on a fresh host."""
    for c in json.loads((HERE / "samples.json").read_text(encoding="utf-8")):
        STORE.add(c, sample=True)
