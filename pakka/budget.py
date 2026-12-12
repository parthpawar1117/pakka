"""A daily cap on Gnani credits, so a public link cannot drain the account.

Estimated from list prices (20 credits per audio hour, 18 per 10,000
characters), not read from Gnani's billing. Over the cap, voice stops and
typed turns carry on. Set GNANI_DAILY_CREDITS to change the cap.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

LEDGER = Path(__file__).resolve().parent.parent / "data" / "spend.json"
BYTES_PER_HOUR = 32000 * 3600       # 16 kHz, 16-bit, mono


def spent() -> float:
    try:
        return float(json.loads(LEDGER.read_text()).get(date.today().isoformat(), 0))
    except (OSError, ValueError):
        return 0.0


def ok() -> bool:
    return spent() < float(os.getenv("GNANI_DAILY_CREDITS") or 100)


def _add(credits: float) -> None:
    LEDGER.parent.mkdir(exist_ok=True)
    LEDGER.write_text(json.dumps({date.today().isoformat(): spent() + credits}))


def add_audio(n_bytes: int) -> None:
    _add(n_bytes / BYTES_PER_HOUR * 20)


def add_speech(chars: int) -> None:
    _add(chars * 18 / 10000)
