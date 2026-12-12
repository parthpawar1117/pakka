"""The claim conversation.

Code owns the identifiers and the flow; a model (Evon) may only fill the
free-text fields (place, damage, other vehicle), through ``extra_extract``.
An ID is stored only after its grammar holds, and filed only after the caller
confirms the read-back. A policy and a vehicle that both parse are checked
against each other in the synthetic register before anything is read back.
"""
from __future__ import annotations

import re
from typing import Callable

from pakka.policy import PolicyBook, is_valid_policy
from pakka.safety import guard_reply, mentions_injury
from pakka.spoken import extract_plate, extract_policy, to_chars

CITY = {
    "A": "Agra", "B": "Bangalore", "C": "Chennai", "D": "Delhi", "E": "Erode",
    "F": "Faridabad", "G": "Goa", "H": "Hyderabad", "I": "Indore", "J": "Jaipur",
    "K": "Kolkata", "L": "Lucknow", "M": "Mumbai", "N": "Nagpur", "O": "Ooty",
    "P": "Pune", "Q": "Queen", "R": "Ranchi", "S": "Surat", "T": "Thane",
    "U": "Udaipur", "V": "Varanasi", "W": "Warangal", "X": "Xerox", "Y": "Yamuna",
    "Z": "Zebra",
}
_WORD = dict(zip("0123456789", "zero one two three four five six seven eight nine".split()))

FIELDS = ["injury", "policy", "vehicle", "time", "location", "damage", "third_party"]
ASK = {
    "injury": "Sabse pehle: kya kisi ko chot lagi hai?",
    "policy": "Apna policy number boliye.",
    "vehicle": "Apni gaadi ka number boliye.",
    "time": "Accident kitne baje hua?",
    "location": "Accident kahan hua? Jagah ya signal ka naam boliye.",
    "damage": "Gaadi ka kaunsa hissa toota ya kharab hua?",
    "third_party": "Kya koi doosri gaadi shaamil thi? Kaunsi?",
}

_YES = re.compile(r"\b(haan|haa|ha|han|sahi|yes|correct|theek|thik|ok|okay|bilkul)\b|हाँ|हां|सही", re.I)
_NO_WORD = re.compile(r"\b(nahi|nahin|nai|no|not|galat|wrong)\b|नहीं", re.I)
_TIME = re.compile(r"\b(\d{1,2})[:.](\d{2})\b")
_PARTS = ["mudguard", "bumper", "headlight", "taillight", "side mirror", "mirror", "bonnet",
          "dikki", "door", "windshield", "indicator", "tyre", "wheel", "handle", "seat"]
_THIRD = re.compile(r"\b(car|truck|bus|auto|bike|scooter|scooty|tempo|taxi|van)\s+(?:ne|wale ne|hit|rammed|crashed)", re.I)
_NO_THIRD = re.compile(r"\b(koi doosri gaadi nahi|khud gir|no other vehicle|nobody else|akela)\b", re.I)
_PLACE = re.compile(r"((?:[\w-]+\s+){0,3}(?:signal|chowk|circle|road|highway|flyover|junction|toll|market|crossing|bridge))", re.I)
_RESUME = re.compile(r"\b(call kar (liya|diya)|ho gaya|done|aage badho|continue)\b", re.I)


def _say_digits(ds: str) -> str:
    return " ".join(_WORD[d] for d in ds)


def say_plate(p: str) -> str:
    m = re.match(r"^([A-Z]{2})(\d{1,2})([A-Z]{1,3})(\d{1,4})$", p)
    if not m:
        return " ".join(p)
    st, rto, series, num = m.groups()
    letters = ", ".join(f"{c} jaise {CITY[c]}" for c in series)
    return f"{st[0]} {st[1]}, {_say_digits(rto)}, {letters}, {_say_digits(num)}"


def say_policy(p: str) -> str:
    d = p[2:]
    return f"P K, {_say_digits(d[:4])}, {_say_digits(d[4:8])}, {_say_digits(d[8:])}"


class Claim:
    def __init__(self, book: PolicyBook,
                 extra_extract: Callable[[str], dict] | None = None):
        self.book = book
        self.extra_extract = extra_extract
        self.fields: dict = {f: None for f in FIELDS}
        self.state = "collecting"
        self.match: str | None = None
        self.log: list[tuple[str, str]] = []

    # ── public ──────────────────────────────────────────────────────────
    def opening(self) -> str:
        return self._say("Namaste, main aapka claim likhunga. " + ASK["injury"])

    def hear(self, text: str) -> str:
        self.log.append(("caller", text))
        self._extra = self.extra_extract(text) if self.extra_extract else {}
        if mentions_injury(text) or self._extra.get("someone_hurt") is True:
            self.fields["injury"] = True
            self.state = "paused_injury"
            return self._say("Pehle 112 par call kijiye. Claim yahin ruka hai. "
                             "112 se baat ho jaye to 'aage badho' boliye.")
        if self.state == "paused_injury":
            if _RESUME.search(text):
                self.state = "collecting"
                return self._say("Theek hai. " + self._next_question())
            return self._say("Pehle 112 par call kijiye. Baad mein 'aage badho' boliye.")
        if self.state in ("confirm_vehicle", "final_readback"):
            return self._confirming(text)
        return self._collecting(text)

    # ── collecting ─────────────────────────────────────────────────────
    def _collecting(self, text: str) -> str:
        f = self.fields
        if f["injury"] is None and _NO_WORD.search(text):
            f["injury"] = False
        prefix = ""
        policy = extract_policy(text)
        if policy:
            if is_valid_policy(policy):
                f["policy"] = policy
            else:
                self._absorb(text)
                return self._say("Policy number poora nahi mila. Kripya policy number "
                                 "ek-ek digit karke dobara boliye.")
        plate = extract_plate(text)
        if plate:
            f["vehicle"] = plate
        self._absorb(text)
        if f["policy"] and f["vehicle"] and self.match is None:
            self.match = self.book.cross_match(f["policy"], f["vehicle"])
            if self.match == "mismatch":
                self.state = "confirm_vehicle"
                return self._say(f"Gaadi number maine suna: {say_plate(f['vehicle'])}. "
                                 "Ye is policy se match nahi karta. Kya number sahi hai?")
            if self.match == "match":
                prefix = "Policy aur gaadi number match karte hain. "
        return self._say(prefix + self._next_question())

    def _absorb(self, text: str) -> None:
        """Free-text fields: Evon if wired in, keyword rules otherwise."""
        f = self.fields
        extra = getattr(self, "_extra", {}) or {}
        m = _TIME.search(text)
        if m and int(m.group(1)) < 24:
            f["time"] = f"{int(m.group(1)):02d}:{m.group(2)}"
        parts = [p for p in _PARTS if re.search(rf"\b{p}\b", text, re.I)]
        if extra.get("damage"):
            parts = parts or [extra["damage"]]
        if parts:
            f["damage"] = sorted(set((f["damage"] or []) + parts))
        t = _THIRD.search(text)
        if t:
            f["third_party"] = t.group(1).lower()
        elif _NO_THIRD.search(text):
            f["third_party"] = "none"
        elif extra.get("third_party"):
            f["third_party"] = extra["third_party"]
        p = _PLACE.search(text)
        if p:
            f["location"] = p.group(1).strip()
        elif extra.get("location"):
            f["location"] = extra["location"]
        elif self._asked("location") and not (extract_plate(text) or extract_policy(text)):
            f["location"] = text.strip()     # an answer to "kahan hua?"

    def _asked(self, field: str) -> bool:
        return bool(self.log) and len(self.log) >= 2 and self.log[-2] == ("agent", ASK[field])

    def _next_question(self) -> str:
        for name in FIELDS:
            if self.fields[name] is None:
                self.log.append(("agent", ASK[name]))
                return ASK[name]
        self.state = "final_readback"
        return self._readback()

    def _readback(self) -> str:
        f = self.fields
        third = "koi nahi" if f["third_party"] == "none" else f["third_party"]
        return (f"Main claim padhkar sunata hoon. Policy: {say_policy(f['policy'])}. "
                f"Gaadi: {say_plate(f['vehicle'])}. Samay: {f['time']}. Jagah: {f['location']}. "
                f"Nuksaan: {', '.join(f['damage'])}. Doosri gaadi: {third}. "
                f"Chot: {'haan' if f['injury'] else 'nahi'}. Kya sab sahi hai?")

    # ── confirming and correcting ──────────────────────────────────────
    def _confirming(self, text: str) -> str:
        if _NO_WORD.search(text) or extract_plate(text) or extract_policy(text) or _TIME.search(text):
            changed = self._correct(text)
            if changed:
                return self._say(changed)
            if _NO_WORD.search(text):
                return self._say("Kya galat hai? Sirf wahi hissa dobara boliye.")
        if _YES.search(text):
            if self.state == "confirm_vehicle":
                self.state = "collecting"
                return self._say("Theek hai. " + self._next_question())
            self.state = "filed"
            return self._say("Claim record ho gaya. Surveyor aapse jaldi sampark karenge. Dhanyavaad.")
        return self._say("Kripya 'haan' boliye, ya jo galat hai sirf wahi boliye.")

    def _correct(self, text: str) -> str | None:
        f = self.fields
        body = re.sub(r"^\W*(nahi|nahin|no|galat)\W+", "", text.strip(), flags=re.I)
        m = re.match(r"(.+?)\s+(?:nahi|nahin|not)\b\W*(.+)", body, re.I)
        if m:
            old, new = to_chars(m.group(1)), to_chars(m.group(2))
            if old and new and f["vehicle"] and old in f["vehicle"]:
                cand = f["vehicle"].replace(old, new, 1)
                fixed = extract_plate(cand)
                if fixed:
                    return self._vehicle_changed(fixed)
            if old and new and f["policy"] and old in f["policy"]:
                cand = f["policy"].replace(old, new, 1)
                if is_valid_policy(cand):
                    f["policy"] = cand
                    return self._after_fix(f"Policy ab: {say_policy(cand)}.")
                return "Ye policy number check mein sahi nahi baitha. Policy number poora dobara boliye."
        plate = extract_plate(text)
        if plate and plate != f["vehicle"]:
            return self._vehicle_changed(plate)
        pol = extract_policy(text)
        if pol and pol != f["policy"]:
            if not is_valid_policy(pol):
                return "Ye policy number check mein sahi nahi baitha. Ek-ek digit karke dobara boliye."
            f["policy"] = pol
            self.match = None
            return self._after_fix(f"Policy ab: {say_policy(pol)}.")
        t = _TIME.search(text)
        if t:
            f["time"] = f"{int(t.group(1)):02d}:{t.group(2)}"
            return self._after_fix(f"Samay ab: {f['time']}.")
        return None

    def _vehicle_changed(self, plate: str) -> str:
        f = self.fields
        f["vehicle"] = plate
        note = ""
        if f["policy"]:
            self.match = self.book.cross_match(f["policy"], plate)
            note = {"match": " Ye policy se match karta hai.",
                    "mismatch": " Ye abhi bhi policy se match nahi karta.",
                    "unknown_policy": ""}[self.match]
        head = f"Gaadi number ab: {say_plate(plate)}.{note}"
        if self.match == "mismatch":
            self.state = "confirm_vehicle"
            return head + " Kya ye sahi hai?"
        return self._after_fix(head)

    def _after_fix(self, head: str) -> str:
        if self.state == "final_readback":
            return head + " Baaki sab wahi hai. Kya ab sab sahi hai?"
        self.state = "collecting"
        return head + " " + self._next_question()

    def _say(self, reply: str) -> str:
        reply = guard_reply(reply)
        if not self.log or self.log[-1] != ("agent", reply):
            self.log.append(("agent", reply))
        return reply
