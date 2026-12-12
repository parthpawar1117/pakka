"""Turn spoken IDs into characters, and find plates and policy numbers in speech.

Speech goes wrong differently from a camera. A caller says letters by name
("em ex"), digits as English or Hindi words, "double five", or spells a letter
by a city ("K jaise Kolkata"). This module only turns those words into
characters. Deciding whether the result is a real registration is left to the
plate grammar in ``pakka.prior``, and only one swap is allowed: O and 0,
which people say the same way ("oh").
"""
from __future__ import annotations

import re

from pakka.prior import plate_validator as pv
from pakka.prior import rto
from pakka.script import _fold, to_devanagari

DIGITS = {
    "zero": "0", "shunya": "0", "sunya": "0", "oh": "0", "o": "0",
    "one": "1", "ek": "1", "two": "2", "do": "2", "three": "3", "teen": "3",
    "four": "4", "char": "4", "chaar": "4", "five": "5", "paanch": "5", "panch": "5",
    "six": "6", "chhe": "6", "chhah": "6", "che": "6", "seven": "7", "saat": "7",
    "eight": "8", "aath": "8", "nine": "9", "nau": "9",
    "शून्य": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
    "छह": "6", "छः": "6", "छे": "6", "सात": "7", "आठ": "8", "नौ": "9",
}
# English number words as Prisma writes them in Hindi script. "टीन" is "teen".
DIGITS |= {"जीरो": "0", "ओह": "0", "वन": "1", "टू": "2", "थ्री": "3", "टीन": "3", "फोर": "4", "फाइव": "5",
           "सिक्स": "6", "सेवन": "7", "एट": "8", "नाइन": "9", "नाईन": "9"}
# Number words of the other languages, in Devanagari letters (see to_devanagari).
for _digit, _words in {
    "0": "सोन्ने सुन्ना सिफर पूज्यम", "1": "ओंदु ओकटि इक ओन्न", "2": "एरडु रेंडु दुइ बे दोन रण्ड",
    "3": "मूरु मूडु तिन त्रण मून्न", "4": "नाल्कु नालुगु नाल", "5": "ऐदु पाच पंज अञ्च",
    "6": "आरु छय सहा", "7": "एळु एडु सत्त एऴ", "8": "एंटु एनिमिदि आट अट्ठ एट्ट",
    "9": "नौं ओंबत्तु तोम्मिदि नय नव नऊ ओम्पत"}.items():
    DIGITS |= {w: _digit for w in _words.split()}
for _i, _d in enumerate("०१२३४५६७८९"):
    DIGITS[_d] = str(_i)

LETTERS = {
    "ay": "A", "bee": "B", "see": "C", "sea": "C", "dee": "D", "ee": "E",
    "ef": "F", "eff": "F", "gee": "G", "aitch": "H", "ech": "H", "eye": "I",
    "jay": "J", "kay": "K", "el": "L", "em": "M", "en": "N", "pee": "P",
    "queue": "Q", "cue": "Q", "ar": "R", "are": "R", "es": "S", "ess": "S",
    "tee": "T", "you": "U", "vee": "V", "ex": "X", "why": "Y", "zed": "Z", "zee": "Z",
    "ए": "A", "बी": "B", "सी": "C", "डी": "D", "ई": "E", "एफ": "F", "जी": "G",
    "एच": "H", "आई": "I", "जे": "J", "के": "K", "एल": "L", "एम": "M", "एन": "N",
    "ओ": "O", "पी": "P", "क्यू": "Q", "आर": "R", "एस": "S", "टी": "T", "यू": "U",
    "वी": "V", "डब्ल्यू": "W", "एक्स": "X", "वाई": "Y", "जेड": "Z",
}
LETTERS |= {"जेड": "Z", "डब्लू": "W", "व्ही": "V", "ऐ": "A", "एं": "M"}
REPEAT = {"double": 2, "triple": 3, "डबल": 2, "ट्रिपल": 3}
CITY_LINK = {"jaise", "jaisa", "as", "for", "जैसे"}

# Short everyday words that would otherwise look like letters. Upper case is
# exempt: STT writes plate letters in capitals.
FILLER = set("hai hain tha thi ho se pe ne to toh is it my the and aur ye wo ko ki ke bhi "
             "was at on in car bus van auto par sab".split())

_TOKEN = re.compile(r"[A-Za-z]+|[0-9]+|[०-९]+|[ऀ-ॿ]+")


DIGITS = {_fold(k): v for k, v in DIGITS.items()}
LETTERS = {_fold(k): v for k, v in LETTERS.items()}
_JOINED = re.compile(r"(डबल|ट्रिपल)(?=[\u0900-\u0963])")      # "डबलटीन" is "double teen"


def _tokens(text: str) -> list[str]:
    text = re.sub("[\u0964\u0965]", " ", to_devanagari(text))
    return _TOKEN.findall(_JOINED.sub(r"\1 ", text))


def _chars_of(tok: str) -> str | None:
    """Characters one word stands for, or None if it is not part of an ID."""
    low = _fold(tok.lower())
    if tok.isdigit() and tok.isascii():
        return tok
    if low in DIGITS:
        return DIGITS[low]
    if low in LETTERS:
        return LETTERS[low]
    if tok in FILLER:
        return None
    if tok.isascii() and tok.isalpha() and len(tok) <= 3:
        return tok.upper()          # "KA", "MX", "pk", single letters
    return None


def _items(text: str) -> list[str | None]:
    """One entry per spoken unit: its characters, or None for a non-ID word."""
    toks = _tokens(text)
    out: list[str | None] = []
    i = 0
    while i < len(toks):
        low = toks[i].lower()
        if low in REPEAT and i + 1 < len(toks):
            nxt = _chars_of(toks[i + 1])
            if nxt is not None:
                out.append(nxt * REPEAT[low])
                i += 2
                continue
        chars = _chars_of(toks[i])
        # City spelling: "K jaise Kolkata", "M for Mumbai", "S as in Surat".
        if chars and len(chars) == 1 and chars.isalpha() and i + 2 < len(toks) + 1:
            j = i + 1
            if j < len(toks) and toks[j].lower() in CITY_LINK:
                k = j + 1
                if k < len(toks) and toks[k].lower() == "in":
                    k += 1
                if k < len(toks) and _chars_of(toks[k]) is None:
                    out.append(chars)
                    i = k + 1
                    continue
        if chars is None and low == "for":
            chars = "4"             # "two for three": STT often writes four as "for"
        out.append(chars)
        i += 1
    return out


def to_chars(text: str) -> str:
    """All ID characters in a phrase, in order, ignoring other words."""
    return "".join(c for c in _items(text) if c)


def _runs(text: str) -> list[list[str]]:
    runs, cur = [], []
    for c in _items(text):
        if c is None:
            if cur:
                runs.append(cur)
            cur = []
        else:
            cur.append(c)
    if cur:
        runs.append(cur)
    return runs


def _spans(text: str):
    for run in _runs(text):
        for a in range(len(run)):
            for b in range(a + 1, len(run) + 1):
                yield "".join(run[a:b])


def _fit_plate(chars: str) -> str | None:
    """Fit to a registration shape, allowing only the O/0 swap."""
    for shape in rto.SHAPES:
        if len(shape) != len(chars):
            continue
        out = []
        for ch, kind in zip(chars, shape):
            if kind == "D":
                ch = "0" if ch == "O" else ch
                if not ch.isdigit():
                    break
            else:
                ch = "O" if ch == "0" else ch
                if not ch.isalpha():
                    break
            out.append(ch)
        else:
            plate = "".join(out)
            if pv.matches_format(plate):
                return plate
    return None


def extract_plate(text: str) -> str | None:
    """The most plate-like registration spoken in a sentence, or None."""
    best: tuple[float, int, str] | None = None
    for span in _spans(text):
        plate = _fit_plate(span)
        if not plate:
            continue
        m = re.match(r"^([A-Z]{2})(\d{1,2})", plate)
        score = pv.format_typicality(plate) * rto.rto_plausibility(m.group(1), m.group(2))
        key = (score, len(plate), plate)
        if best is None or key[:2] > best[:2]:
            best = key
    return best[2] if best else None


def extract_policy(text: str) -> str | None:
    """A spoken policy number, normalised to ``PK`` + 9 digits, or None.

    Returned as heard: whether the check digit holds is a separate question
    (``pakka.policy.is_valid_policy``), so a mishearing can be caught rather
    than hidden.
    """
    found = None
    for span in _spans(text):
        if re.fullmatch(r"PK\d{9}", span):
            return span
        if found is None and re.fullmatch(r"\d{9}", span):
            found = "PK" + span
    return found


def extract_other_id(text: str) -> str | None:
    """Longest ID-like span in another format (5-16 characters, 4+ digits)."""
    spans = [s for s in _spans(text) if 5 <= len(s) <= 16
             and sum(c.isdigit() for c in s) >= 4 and not _fit_plate(s)]
    return max(spans, key=len, default=None)
