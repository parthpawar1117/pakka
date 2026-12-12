"""Say a finished reply in the caller's language.

The claim logic speaks Hinglish; this swaps each sentence for its fixed line in
``lines.json`` at the very end. No model runs during a call, and the numbers
code filled in are carried across unchanged. Drafted with Gnani's Evon
(eval/make_lines.py), corrected by hand, not yet checked by native speakers.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

LINES: dict[str, dict[str, str]] = json.loads(Path(__file__).with_name("lines.json").read_text(encoding="utf-8"))
_WORDS = ("aaj", "kal", "haan", "nahi", "koi nahi")
_SPLIT = re.compile(r"(?<=[.?!])\s+")
_WITH_SLOT = [(re.compile(re.escape(k).replace(re.escape("{}"), "(.+)") + "$", re.S), k)
              for k in LINES["en-IN"] if "{}" in k]
_WITH_SLOT.sort(key=lambda p: -len(p[1]))       # "Policy number maine suna" before "Policy"


def say(reply: str, lang: str) -> str:
    table = LINES.get(lang)
    return " ".join(_one(s, table) for s in _SPLIT.split(reply)) if table else reply


def _one(sentence: str, table: dict[str, str]) -> str:
    if sentence in table:
        return table[sentence]
    for pattern, key in _WITH_SLOT:
        if m := pattern.match(sentence):
            return table[key].replace("{}", _value(m[1], table))
    return sentence


def _value(value: str, table: dict[str, str]) -> str:
    if value in _WORDS:
        return table[value]
    first, _, rest = value.partition(" ")
    if first in ("aaj", "kal") and rest:
        return f"{table[first]} {rest}"
    return re.sub(r"\b([A-Z]) jaise ", r"\1 for ", re.sub(r"^(\d+ \w+) ko ", r"\1, ", value))
