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
LIKE = {"jaise", "jaisa", "jase", "जैसे", "जेसे"}           # "Q jaise Queen"
CITY_LINK = LIKE | {"as", "for"}
# First letters of the words people spell with, in Hindi script.
SPELLERS = {word: letter for letter, words in {
    "A": "आगरा", "B": "बैंगलोर बेंगलोर बेंगलुरु", "C": "चेन्नई", "D": "दिल्ली डेल्ही", "E": "इरोड", "F": "फरीदाबाद",
    "G": "गुजरात गोवा", "H": "हैदराबाद", "I": "इंदौर", "J": "जयपुर", "K": "कोलकाता", "L": "लखनऊ", "M": "मुंबई",
    "N": "नागपुर", "O": "ओडिशा", "P": "पुणे पुने", "Q": "क्वीन क्वीन्स", "R": "राजकोट रांची", "S": "सूरत",
    "T": "थाने ठाणे", "V": "वाराणसी", "X": "जेरॉक्स जीराक्स"}.items() for word in words.split()}

# "nine thousand eight hundred ninety three", as the word-for-word hearing writes 9893.
TEENS = {w: str(10 + i) for row in (
    "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen",
    "टेन इलेवन ट्वेल्व थर्टीन फोर्टीन फिफ्टीन सिक्सटीन सेवेंटीन एटीन नाइंटीन") for i, w in enumerate(row.split())}
TENS = {w: str(2 + i) for row in (
    "twenty thirty forty fifty sixty seventy eighty ninety",
    "ट्वेंटी थर्टी फोर्टी फिफ्टी सिक्सटी सेवेंटी एटी नाइंटी") for i, w in enumerate(row.split())}
THOUSAND = {"thousand", "hazaar", "थाउजेंड", "थाउजैंड", "हजार"}
HUNDRED = {"hundred", "हंड्रेड"}

# Short everyday words that would otherwise look like letters. Upper case is
# exempt: STT writes plate letters in capitals.
FILLER = set("hai hain tha thi ho se pe ne to toh is it my the and aur ye wo ko ki ke bhi "
             "was at on in car bus van auto par sab".split())

_TOKEN = re.compile(r"[A-Za-z]+|[0-9]+|[०-९]+|[ऀ-ॿ]+")


DIGITS = {_fold(k): v for k, v in DIGITS.items()}
LETTERS = {_fold(k): v for k, v in LETTERS.items()}
SPELLERS, TEENS, TENS = ({_fold(k): v for k, v in d.items()} for d in (SPELLERS, TEENS, TENS))
REPEAT = {_fold(k): v for k, v in REPEAT.items()}
CITY_LINK, LIKE, THOUSAND, HUNDRED = ({_fold(w) for w in d} for d in (CITY_LINK, LIKE, THOUSAND, HUNDRED))
_COMMA = re.compile(r"(?<![\d,])(\d),(\d)(\d\d)(?![\d,])(?:\s+([^\s\d.,]+))?")     # "7,502", and "7,500 two"
_JOINED = re.compile(r"(डबल|ट्रिपल)(?=[\u0900-\u0963])")      # "डबलटीन" is "double teen"


def _join_comma(m: re.Match) -> str:
    a, b, rest, word = m.groups()
    unit = DIGITS.get(_fold(word.lower())) if word and rest == "00" else None
    return f"{a}{b}0{unit}" if unit else f"{a}{b}{rest}" + (f" {word}" if word else "")


def _number(words: list[str], i: int) -> tuple[str, int] | None:
    """A number said in thousands, hundreds, tens or teens: its digits and the next position."""
    def at(k, table):
        return table.get(words[k]) if k < len(words) else None

    def below_100(k):
        if t := at(k, TEENS):
            return t, k + 1
        if t := at(k, TENS):
            unit = at(k + 1, DIGITS)
            return (t + unit, k + 2) if unit and unit != "0" else (t + "0", k + 1)
        return None

    def is_in(k, names):
        return k < len(words) and words[k] in names

    head, k = "", i
    if at(k, DIGITS) and is_in(k + 1, THOUSAND):
        head, k = at(k, DIGITS), k + 2
    if at(k, DIGITS) and is_in(k + 1, HUNDRED):
        head, k = head + at(k, DIGITS), k + 2
    elif head:
        head += "0"
    if not head:
        return below_100(i)
    if rest := below_100(k):
        return head + rest[0], rest[1]
    if unit := at(k, DIGITS):
        return head + "0" + unit, k + 1
    return head + "00", k


def _spelled_by(word: str) -> str | None:
    """The letter a spelling word stands for: "Queen" is Q."""
    if word.isascii() and word.isalpha() and len(word) >= 4:
        return word[0].upper()
    return SPELLERS.get(_fold(word))


def _tokens(text: str) -> list[str]:
    text = _COMMA.sub(_join_comma, re.sub("[\u0964\u0965]", " ", to_devanagari(text)))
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
    low = [_fold(t.lower()) for t in toks]
    out: list[str | None] = []
    i = 0
    while i < len(toks):
        if low[i] in REPEAT and i + 1 < len(toks):
            nxt = _chars_of(toks[i + 1])
            if nxt is not None:
                out.append(nxt * REPEAT[low[i]])
                i += 2
                continue
        if number := _number(low, i):
            chars, after = number
        else:
            chars, after = _chars_of(toks[i]), i + 1
        # City spelling: "K jaise Kolkata", "M for Mumbai", "S as in Surat".
        if after < len(toks) and low[after] in CITY_LINK:
            k = after + 1
            if k < len(toks) and low[k] == "in":
                k += 1
            if k < len(toks) and _chars_of(toks[k]) is None:
                letter = _spelled_by(toks[k])
                if chars and len(chars) == 1 and chars.isalpha():
                    out.append(letter or chars)     # the word is clearer than the letter
                    i = k + 1
                    continue
                if letter and low[after] in LIKE:
                    if chars is None:               # "ke jaise Kolkata": the letter was written as a word
                        out.append(letter)
                        i = k + 1
                        continue
                    if len(chars) == 3 and chars.isdigit():     # "140 jaise Thane" is 14, T
                        out += [chars[:2], letter]
                        i = k + 1
                        continue
                    out += [chars, None]            # a letter is missing: ask, never guess
                    i = k + 1
                    continue
        if chars is None and low[i] == "for":
            chars = "4"             # "two for three": STT often writes four as "for"
        out.append(chars)
        i = after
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
    if not best:
        return None
    # "TN 6" is TN 06. Delhi really does write one digit (DL 5 C ...).
    return re.sub(r"^(?!DL)([A-Z]{2})(\d)(?=[A-Z])", r"\g<1>0\2", best[2])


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
