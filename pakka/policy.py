"""Synthetic policy numbers and the policy-to-vehicle cross-match.

Format: ``PK`` + 8 digits + 1 Luhn check digit, e.g. ``PK441722915``.
The team designs the synthetic format, so it carries a check digit: Luhn
catches every single-digit change, which is the commonest way a spoken
number goes wrong.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_POLICY = re.compile(r"^PK(\d{8})(\d)$")


def check_digit(payload: str) -> str:
    """Luhn check digit for a string of digits."""
    total = 0
    for i, ch in enumerate(reversed(payload)):
        d = int(ch)
        if i % 2 == 0:          # rightmost payload digit is doubled
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def make_policy(payload: str) -> str:
    return f"PK{payload}{check_digit(payload)}"


def is_valid_policy(policy: str | None) -> bool:
    m = _POLICY.match(policy or "")
    return bool(m) and check_digit(m.group(1)) == m.group(2)


class PolicyBook:
    """The synthetic policy register the agent checks IDs against."""

    def __init__(self, records: list[dict]):
        self._by_policy = {r["policy"]: r for r in records}

    @classmethod
    def load(cls, path: str | Path) -> "PolicyBook":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def get(self, policy: str) -> dict | None:
        return self._by_policy.get(policy)

    def vehicle_for(self, policy: str) -> str | None:
        r = self.get(policy)
        return r["vehicle"] if r else None

    def cross_match(self, policy: str, vehicle: str) -> str:
        """``match``, ``mismatch`` or ``unknown_policy``."""
        r = self.get(policy)
        if r is None:
            return "unknown_policy"
        return "match" if r["vehicle"] == vehicle else "mismatch"
