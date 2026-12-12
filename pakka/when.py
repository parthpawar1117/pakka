"""Times and dates as callers say them: '9:40', 'saadhe nau baje', 'kal raat'."""
from __future__ import annotations

import re
from datetime import date, timedelta

from pakka.script import _fold, to_devanagari
from pakka.spoken import DIGITS

_H = {w: i + 1 for i, w in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split())}
_H |= {w: i + 1 for i, w in enumerate(
    "ek do teen char paanch chhe saat aath nau das gyarah barah".split())}
_H |= {"chaar": 4, "panch": 5, "che": 6, "dus": 10, "gyara": 11, "bara": 12}
_M = {"ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
      "das": 10, "dus": 10, "pandrah": 15, "bees": 20, "pachees": 25, "tees": 30,
      "paintees": 35, "chalis": 40, "chaalis": 40, "paintalis": 45, "pachas": 50, "pachpan": 55}
# Hours in the other languages. One to nine come from the ID parser's list.
_NATIVE = {_fold(to_devanagari(w)): h for h, ws in {
    1: "ஒரு ஒன்று", 2: "இரண்டு", 3: "மூன்று", 4: "நான்கு நாலு", 5: "ஐந்து", 6: "ஆறு", 7: "ஏழு", 8: "எட்டு", 9: "ஒன்பது নটা",
    10: "பத்து ಹತ್ತು పది दहा দশ દસ പത്ത് ਦਸ", 11: "பதினொரு பதினொன்று ಹನ್ನೊಂದು పదకొండు अकरा এগারো અગિયાર പതിനൊന്ന് ਗਿਆਰਾਂ",
    12: "பன்னிரண்டு ಹನ್ನೆರಡು పన్నెండు बारा বারো બાર പന്ത്രണ്ട് ਬਾਰਾਂ"}.items() for w in ws.split()}


def _native_hour(word: str) -> int | None:
    w = _fold(to_devanagari(word))
    if w in _NATIVE:
        return _NATIVE[w]
    return int(DIGITS[w]) or None if w in DIGITS else None


_HOUR = r"(\d{1,2}|" + "|".join(sorted(_H, key=len, reverse=True)) + ")"


def parse_time(text: str) -> str | None:
    t = (text or "").lower()
    h = mi = None
    if m := re.search(r"\b(\d{1,2})[:.](\d{2})\b", t):
        h, mi = int(m[1]), int(m[2])
    elif m := re.search(rf"\b(sadhe|saadhe|sava|savaa|paune)\s+{_HOUR}\b", t):
        h = _num(m[2])
        if m[1] == "paune":
            h, mi = h - 1 or 12, 45
        else:
            mi = 15 if m[1].startswith("sav") else 30
    elif m := re.search(rf"\b{_HOUR}\s+({'|'.join(_M)})\b", t):
        h, mi = _num(m[1]), _M[m[2]]
    elif m := re.search(rf"\b{_HOUR}\s*(?:baje|o'?clock|am|pm)\b", t):
        h, mi = _num(m[1]), 0
    elif (m := re.search(r"(\S+)\s+baje\b", t)) and (n := _native_hour(m[1])):
        h, mi = n, 0
    if h is None or h > 23 or mi > 59:
        return None
    if h < 12 and (re.search(r"\b(shaam|sham|evening|pm)\b", t)
                   or (h >= 6 and re.search(r"\b(raat|night)\b", t))
                   or (h <= 4 and re.search(r"\b(dopahar|afternoon)\b", t))):
        h += 12
    return f"{h:02d}:{mi:02d}"


def _num(s: str) -> int:
    return int(s) if s.isdigit() else _H[s]


def parse_date(text: str, today: date) -> str | None:
    """Accidents are in the past, so 'kal' is yesterday and 'parso' two days ago."""
    for pat, back in ((r"\b(parso|parson|day before yesterday)\b", 2),
                      (r"\b(kal|yesterday)\b|कल", 1), (r"\b(aaj|today|abhi|just now)\b|आज", 0)):
        if re.search(pat, (text or "").lower()):
            return (today - timedelta(days=back)).isoformat()
    return None
