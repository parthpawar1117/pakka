"""Send each filed claim to the insurer, and keep it until they have it.

A claim is written to the outbox before anything is sent and removed only
after the insurer says it was received. The reference makes a resend harmless.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
from datetime import datetime
from pathlib import Path

import httpx

OUTBOX = Path(__file__).resolve().parent.parent / "data" / "outbox"


def new_ref() -> str:
    tail = "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(5))
    return f"PKA-{datetime.now():%y%m%d}-{tail}"


def keep(claim: dict) -> None:
    OUTBOX.mkdir(parents=True, exist_ok=True)
    (OUTBOX / f"{claim['ref']}.json").write_text(json.dumps(claim, ensure_ascii=False), encoding="utf-8")


def waiting() -> list[dict]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(OUTBOX.glob("*.json"))]


def _key() -> str:
    from company.app import intake_key
    return intake_key()


def claim_key(ref: str) -> str:
    """Given only to the phone that filed the claim, so no one else can follow it or add photos."""
    return hmac.new(_key().encode(), ref.encode(), hashlib.sha256).hexdigest()[:32]


async def ask(method: str, url: str, path: str, **kw) -> httpx.Response:
    async with httpx.AsyncClient(timeout=10) as client:
        return await client.request(method, f"{os.getenv('COMPANY_URL') or url}/api/claims/{path}",
                                    headers={"X-Intake-Key": _key()}, **kw)


async def flush(url: str, client: httpx.AsyncClient | None = None) -> list[tuple[str, str]]:
    """Send everything waiting. Returns (reference, company) for each one received."""
    sent = []
    own = client is None
    client = client or httpx.AsyncClient(timeout=10)
    try:
        for claim in waiting():
            try:
                r = await client.post(f"{os.getenv('COMPANY_URL') or url}/api/claims", json=claim,
                                      headers={"X-Intake-Key": _key()})
                r.raise_for_status()
            except httpx.HTTPError as e:
                logging.getLogger("pakka").warning("claim %s waits: %s", claim["ref"], e)
                continue
            (OUTBOX / f"{claim['ref']}.json").unlink(missing_ok=True)
            sent.append((claim["ref"], r.json().get("company", "insurer")))
    finally:
        if own:
            await client.aclose()
    return sent
