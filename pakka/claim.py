"""The claim conversation.

Code owns the identifiers and the flow; a model (Evon) may only fill the
free-text fields (place, damage, other vehicle), through ``extra_extract``.
An ID is stored only after its grammar holds, and filed only after the caller
confirms the read-back. A policy and a vehicle that both parse are checked
against each other in the synthetic register before anything is read back.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Callable

from pakka.policy import PolicyBook, is_valid_policy
from pakka.prior.plate_validator import matches_format
from pakka.safety import guard_reply, injury_status
from pakka.script import to_roman
from pakka.spoken import FILLER, _chars_of, extract_other_id, extract_plate, extract_policy, to_chars
from pakka.when import parse_date, parse_time

CITY = {
    "A": "Agra", "B": "Bangalore", "C": "Chennai", "D": "Delhi", "E": "Erode",
    "F": "Faridabad", "G": "Goa", "H": "Hyderabad", "I": "Indore", "J": "Jaipur",
    "K": "Kolkata", "L": "Lucknow", "M": "Mumbai", "N": "Nagpur", "O": "Ooty",
    "P": "Pune", "Q": "Queen", "R": "Ranchi", "S": "Surat", "T": "Thane",
    "U": "Udaipur", "V": "Varanasi", "W": "Warangal", "X": "Xerox", "Y": "Yamuna",
    "Z": "Zebra",
}
_WORD = dict(zip("0123456789", "zero one two three four five six seven eight nine".split()))

PAUSE = "Pehle 112 par call kijiye. Claim yahin ruka hai. 112 se baat ho jaye to 'aage badho' boliye."
FIELDS = ["injury", "policy", "vehicle", "date", "time", "location", "damage", "third_party"]
ASK = {
    "injury": "Sabse pehle: kya kisi ko chot lagi hai?",
    "policy": "Apna policy number boliye.",
    "vehicle": "Apni gaadi ka number boliye.",
    "time": "Accident kitne baje hua?",
    "location": "Accident kahan hua? Jagah ya signal ka naam boliye.",
    "damage": "Gaadi ka kaunsa hissa toota ya kharab hua?",
    "third_party": "Kya koi doosri gaadi shaamil thi? Kaunsi?",
}

# Spoken often and word for word, so their audio is fetched before anyone calls.
COMMON = ["Namaste, main aapka claim likhunga.", *ASK.values(), PAUSE, "Theek hai.",
          "Pehle 112 par call kijiye.", "Baad mein 'aage badho' boliye.",
          "Policy aur gaadi number match karte hain.", "Kya ye sahi hai?", "Kya sab sahi hai?",
          "Ye is policy se match nahi karta.", "Kya number sahi hai?", "Kya galat hai?",
          "Sirf wahi hissa dobara boliye.", "Baaki sab wahi hai.", "Kya ab sab sahi hai?",
          "Policy number check mein sahi nahi baitha.", "Kripya policy number ek-ek digit karke dobara boliye.",
          "Main claim padhkar sunata hoon.", "Claim record ho gaya.",
          "Surveyor aapse jaldi sampark karenge.", "Dhanyavaad."]

_YES = re.compile(r"\b(haan|haa|ha|han|sahi|yes|yeah|correct|theek|thik|ok|okay|bilkul)\b|हाँ|हां|सही", re.I)
_NO_WORD = re.compile(r"\b(nahi|nahin|nai|no|not|galat|wrong)\b|नहीं", re.I)
_NOTHING_WRONG = re.compile(r"\b(?:kuch|koi)(?: bhi)? (?:galat|galti) nahi\b|\bnothing(?: is)? wrong\b", re.I)
_BARE = re.compile(r"^(?:\W|\b(?:nahi|nahin|nai|no|ji|sir|koi|kisi|ko|bhi|bilkul|hai|hua|नहीं|जी)\b)+$", re.I)
_UNKNOWN = re.compile(r"\b(pata nahi|yaad nahi|don'?t know|not sure)\b", re.I)
_PARTS = ["mudguard", "bumper", "headlight", "taillight", "side mirror", "mirror", "bonnet",
          "dikki", "door", "windshield", "indicator", "tyre", "wheel", "handle", "seat", "silencer"]
_VEHICLE = r"(car|truck|bus|auto|bike|scooter|scooty|tempo|taxi|van|tractor)"
_THIRD = re.compile(rf"\b{_VEHICLE}\s+(?:ne|wale ne|hit|rammed|crashed)\b", re.I)
_ANY_VEHICLE = re.compile(rf"\b{_VEHICLE}\b", re.I)
_NO_THIRD = re.compile(r"\b(koi doosri gaadi nahi|khud gir|no other vehicle|nobody else|akela)\b", re.I)
_PLACE_SAID = re.compile(r"\b(?:jagah|location|place)\W+(.+?)(?:\s+(?:hai|tha|thi))?\W*$", re.I)
_PLACE = re.compile(r"((?:[\w\u0900-\u0DFF-]+\s+){0,3}(?:signal|chowk|circle|road|highway|flyover|junction|toll|market|crossing|bridge)(?:\s+(?:signal|chowk|circle|flyover|junction|toll|bridge)\b)?)", re.I)
_NOT_PLACE = re.compile(r"^.*\b(?:at|near|on)\s+(?=\S+\s)|^(?:(?:baje|am|pm|aaj|kal|raat|par|pe|mein|at|near|on|the|tha|hua)\s+)+(?=\S+\s)", re.I)
# The claim stays paused unless the caller says 112 was reached. "Accident ho
# gaya" or "not called yet" must not restart it.
_CALLED = re.compile(r"\b(?:call|phone)\s+(?:kar\s+)?(?:liya|diya|kiya|ho gay[ai])\b|\bbaat\s+ho\s+gay[ai]\b"
                     r"|\b(?:i|we|already|have)\s+(?:\w+\s+)?(?:called|spoke|spoken)\b|\bcalled 112\b"
                     r"|\b(?:aage badho|continue)\b|^\W*(?:(?:haan|ji|yes|ok)\W+)*(?:ho gaya|done)\W*$", re.I)
_NOT_YET = re.compile(r"\b(?:nahi|nahin|nai|not|no|mat|yet|never|kya|should|can)\b|\?|n[o']?t\b", re.I)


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
    if not re.fullmatch(r"PK\d{9}", p):
        return " ".join(_WORD.get(c, c) for c in p)
    d = p[2:]
    return f"P K, {_say_digits(d[:4])}, {_say_digits(d[4:8])}, {_say_digits(d[8:])}"


def needs_model(text: str, asked: str | None) -> bool:
    """Spend a model call only on turns the rules may not cover.

    IDs, yes/no and bare times never need one. An unclear answer to the injury
    question, scripts the rules cover thinly, and real sentences always do.
    """
    if any("\u0980" <= c <= "\u0dff" for c in text):
        return True
    if asked == "injury" and injury_status(text) is None and not (_YES.search(to_roman(text)) or _BARE.match(to_roman(text))):
        return True
    words = [w.strip(".,!?") for w in to_roman(text).split()]
    return sum(_chars_of(w) is None and w.lower() not in FILLER for w in words) >= 3


class Claim:
    def __init__(self, book: PolicyBook,
                 extra_extract: Callable[[str], dict] | None = None,
                 today: Callable[[], date] = date.today):
        self.today = today
        self.asked: str | None = None
        self.policy_status: str | None = None      # verified | unverified
        self._bad_policies: list[str] = []
        self._words = ""
        self.hearing = "typed"                     # how sure the plate was, for the surveyor
        self.wants_model = False
        self.book = book
        self.extra_extract = extra_extract
        self.fields: dict = {f: None for f in FIELDS}
        self.state = "collecting"
        self.match: str | None = None
        self.log: list[tuple[str, str]] = []

    # ── public ──────────────────────────────────────────────────────────
    def opening(self) -> str:
        self.asked = "injury"
        return self._say("Namaste, main aapka claim likhunga. " + ASK["injury"])

    def hear(self, text: str, words: str | None = None) -> str:
        """One turn. ``words`` is a second, word-for-word hearing used only for IDs."""
        self._words = words or ""
        self.log.append(("caller", text))
        self._raw, text = text, to_roman(text)      # rules read Roman, the model reads the original
        use = self.extra_extract and needs_model(self._raw, self.asked)
        # When the rules understood the turn, reply now and let the model check
        # it afterwards (see late). Only an unclear turn waits for it.
        self.wants_model = bool(use) and self._rules_cover(text)
        self._extra = (self.extra_extract(self._raw) if use and not self.wants_model else {}) or {}
        hurt = injury_status(self._raw)
        if hurt is None and self.asked == "injury":
            if re.match(r"^\W*(haan|haa|han|ha|ji haan|yes|yeah|हाँ|हां)(\W|$)", text, re.I):
                hurt = "hurt"
            elif _BARE.match(text) or self._extra.get("someone_hurt") is False:
                hurt = "none"
        called = self.state == "paused_injury" and _CALLED.search(text) and not _NOT_YET.search(text)
        # "Called 112, the ambulance is coming" mentions an injury word but must not pause again.
        if not called and (hurt == "hurt" or self._extra.get("someone_hurt") is True):
            self.fields["injury"] = True
            self.state, self.asked = "paused_injury", None
            return self._say(PAUSE)
        if self.state == "paused_injury":
            if hurt == "none":
                self.fields["injury"] = False
            elif not called:
                return self._say("Pehle 112 par call kijiye. Baad mein 'aage badho' boliye.")
            self.state = "collecting"
            return self._say("Theek hai. " + self._next_question())
        if hurt == "none" and self.fields["injury"] is None:
            self.fields["injury"] = False
        if self.state == "filed":
            return self._say("Aapka claim record ho chuka hai. Dhanyavaad.")
        if self.state in ("check_plate", "confirm_vehicle", "confirm_policy", "final_readback"):
            return self._confirming(text)
        return self._collecting(text)

    def _rules_cover(self, text: str) -> bool:
        if self.state != "collecting" or injury_status(self._raw) == "hurt":
            return True
        if self.asked == "injury" and injury_status(self._raw):
            return True
        return bool(self.asked in ("location", "damage") or self._plate_in(text, None) or self._policy_in(text)
                    or parse_time(text) or self._parts(text) or _THIRD.search(text) or _PLACE.search(text)
                    or (self.asked == "third_party" and (_ANY_VEHICLE.search(text) or _NO_WORD.search(text))))

    def late(self, extra: dict) -> str | None:
        """The model's view of a turn already answered. It may fill a gap or
        stop the claim for an injury, never change a field the caller gave."""
        f = self.fields
        if self.state == "filed":
            return None
        if extra.get("someone_hurt") is True and f["injury"] is not True:
            f["injury"] = True
            self.state, self.asked = "paused_injury", None
            return self._say(PAUSE)
        for k in ("location", "damage", "third_party"):
            if f[k] is None and extra.get(k):
                f[k] = [extra[k]] if k == "damage" else extra[k]
        return None

    def snapshot(self) -> dict:
        return {"fields": self.fields}

    def resume(self, saved: dict) -> str:
        """Continue after a dropped connection. The phone's copy is re-checked."""
        got = (saved or {}).get("fields") or {}
        for k in FIELDS:
            v = got.get(k)
            if isinstance(v, str):
                v = v[:120]
            elif isinstance(v, list):
                v = [str(x)[:60] for x in v[:8]]
            elif not isinstance(v, bool):
                v = None
            self.fields[k] = v
        f = self.fields
        try:
            date.fromisoformat(f["date"] or "")
        except (TypeError, ValueError):
            f["date"] = None
        f["injury"] = f["injury"] if isinstance(f["injury"], bool) else None
        f["damage"] = f["damage"] if isinstance(f["damage"], list) else None
        if not (isinstance(f["vehicle"], str) and matches_format(f["vehicle"])):
            f["vehicle"] = None
        if not (isinstance(f["policy"], str) and re.fullmatch(r"[A-Z0-9]{5,16}", f["policy"])):
            f["policy"] = None
        if f["policy"]:
            self.policy_status = "verified" if is_valid_policy(f["policy"]) else "unverified"
        if f["policy"] and f["vehicle"]:
            self.match = self.book.cross_match(f["policy"], f["vehicle"])
        self.state = "collecting"
        return self._say("Aapka claim yahin se aage badhate hain. " + self._next_question())

    def _plate_in(self, text: str, policy: str | None) -> str | None:
        """The digit transcript can turn "double teen" into 22, so the word-for-word
        hearing wins, unless only the other one is the vehicle on this policy."""
        a, b = extract_plate(self._words), extract_plate(text)
        if a and b and a != b and policy and self.book.cross_match(policy, b) == "match":
            return b
        return a or b

    def _policy_in(self, text: str) -> str | None:
        heard = [p for p in (extract_policy(text), extract_policy(self._words)) if p]
        return next((p for p in heard if is_valid_policy(p)), heard[0] if heard else None)

    # ── collecting ─────────────────────────────────────────────────────
    def _collecting(self, text: str) -> str:
        f = self.fields
        asked = self.asked
        before = dict(f)
        prefix = ""
        policy = self._policy_in(text)
        plate = self._plate_in(text, policy or f["policy"])
        if plate:
            f["vehicle"] = plate
            if self._words:
                same = extract_plate(self._words) == extract_plate(text)
                self.hearing = "both hearings agreed" if same else "hearings differed, read back to the caller"
        if not policy and asked == "policy" and not plate:
            policy = extract_other_id(text)
        self._absorb(text)
        if policy:
            if is_valid_policy(policy):
                f["policy"], self.policy_status = policy, "verified"
            elif policy in self._bad_policies or len(self._bad_policies) >= 2:
                # Heard the same way twice: the caller means it. Keep it, marked.
                f["policy"], self.policy_status = policy, "unverified"
                prefix = (f"Policy number maine suna: {say_policy(policy)}. "
                          "Ye verify nahi hua, surveyor isse check karenge. ")
            else:
                self._bad_policies.append(policy)
                self.asked = "policy"
                return self._say("Policy number check mein sahi nahi baitha. Kripya policy number "
                                 "ek-ek digit karke dobara boliye.")
        if f == before and asked:
            self._raw_answer(asked, text)
        if f["policy"] and f["vehicle"] and self.match is None:
            self.match = self.book.cross_match(f["policy"], f["vehicle"])
            if self.match == "mismatch":
                self.state = "confirm_vehicle"
                return self._say(f"Gaadi number maine suna: {say_plate(f['vehicle'])}. "
                                 "Ye is policy se match nahi karta. Kya number sahi hai?")
            if self.match == "match":
                prefix = "Policy aur gaadi number match karte hain. "
        if plate and self._words and extract_plate(self._words) != extract_plate(text) and self.match != "match":
            self.state = "check_plate"          # the two hearings differ: ask now
            return self._say(f"Gaadi number maine suna: {say_plate(plate)}. Kya ye sahi hai?")
        return self._say(prefix + self._next_question())

    def _raw_answer(self, asked: str, text: str) -> None:
        """A short answer to the question just asked, taken as said."""
        f, said = self.fields, text.strip(" .,!?")
        if asked == "location":
            said = self._raw.strip(" .,!?\u0964")
        if asked == "third_party":
            if m := _ANY_VEHICLE.search(text):
                f[asked] = m.group(1).lower()
            elif _NO_WORD.search(text):
                f[asked] = "none"
        elif asked in ("time", "location", "damage") and _UNKNOWN.search(text):
            f[asked] = ["not known"] if asked == "damage" else "not known"
            f["date"] = f["date"] or (self.today().isoformat() if asked == "time" else None)
        elif asked == "location" and said:
            f[asked] = said[:120]
        elif asked == "damage" and said:
            f[asked] = [re.sub(r"\s+(toot|tut|kharab|damage|is broken|broken).*$", "", said, flags=re.I)[:60]]

    def _absorb(self, text: str) -> None:
        """Free-text fields: rules first, then whatever the model added."""
        f, extra = self.fields, self._extra
        if t := parse_time(text):
            f["time"] = t
        if d := parse_date(text, self.today()):
            f["date"] = d
        elif t and not f["date"]:
            f["date"] = self.today().isoformat()      # read back, so it can be corrected
        parts = self._parts(text) or ([extra["damage"]] if extra.get("damage") else [])
        if parts:
            f["damage"] = sorted(set((f["damage"] or []) + parts))
        if m := _THIRD.search(text):
            f["third_party"] = m.group(1).lower()
        elif _NO_THIRD.search(text):
            f["third_party"] = "none"
        elif extra.get("third_party"):
            f["third_party"] = extra["third_party"]
        if extra.get("location"):
            f["location"] = extra["location"]
        elif m := _PLACE.search(text):
            place = _NOT_PLACE.sub("", m.group(1).strip())
            at = len(text[:m.end() - len(place)].split())       # same words, in the caller's script
            f["location"] = " ".join(self._raw.split()[at:at + len(place.split())]).strip(" .,!?\u0964") or place

    @staticmethod
    def _parts(text: str) -> list[str]:
        found = [p for p in _PARTS if re.search(rf"\b{p}\b", text, re.I)]
        return [p for p in found if not (p == "mirror" and "side mirror" in found)]

    def _next_question(self) -> str:
        for name in FIELDS:
            if self.fields[name] is None:
                self.asked = "time" if name == "date" else name
                if name == "date" and self.fields["time"]:
                    self.fields["date"] = self.today().isoformat()
                    continue
                return ASK[self.asked]
        self.asked = None
        self.state = "final_readback"
        return self._readback()

    def _when(self) -> str:
        day = date.fromisoformat(self.fields["date"])
        ago = (self.today() - day).days
        return f"{ {0: 'aaj', 1: 'kal'}.get(ago) or f'{day.day} {day:%B} ko' } {self.fields['time']}"

    def _readback(self) -> str:
        f = self.fields
        third = "koi nahi" if f["third_party"] == "none" else f["third_party"]
        return (f"Main claim padhkar sunata hoon. Policy: {say_policy(f['policy'])}. "
                f"Gaadi: {say_plate(f['vehicle'])}. Samay: {self._when()}. Jagah: {f['location']}. "
                f"Nuksaan: {', '.join(f['damage'])}. Doosri gaadi: {third}. "
                f"Chot: {'haan' if f['injury'] else 'nahi'}. Kya sab sahi hai?")

    # ── confirming and correcting ──────────────────────────────────────
    def _confirming(self, text: str) -> str:
        changed = self._correct(text)
        if changed:
            return self._say(changed)
        if _NO_WORD.search(_NOTHING_WRONG.sub(" ", text)):
            return self._say("Kya galat hai? Sirf wahi hissa dobara boliye.")
        if not (_YES.search(text) or _NOTHING_WRONG.search(text)):
            return self._say("Kripya 'haan' boliye, ya jo galat hai sirf wahi boliye.")
        if self.state == "check_plate":
            self.state = "collecting"
            return self._say("Theek hai. " + self._next_question())
        if self.state == "confirm_vehicle":
            # The plate is right, so the policy number is the suspect.
            self.state = "confirm_policy"
            return self._say(f"Theek hai. Policy number maine suna: {say_policy(self.fields['policy'])}. Kya ye sahi hai?")
        if self.state == "confirm_policy":
            self.state = "collecting"
            return self._say("Theek hai, surveyor dono number check karenge. " + self._next_question())
        self.state = "filed"
        return self._say("Claim record ho gaya. Surveyor aapse jaldi sampark karenge. Dhanyavaad.")

    def _correct(self, text: str) -> str | None:
        f = self.fields
        body = re.sub(r"^\W*(nahi|nahin|no|galat)\W+", "", text.strip(), flags=re.I)
        m = re.match(r"(.+?)\s+(?:nahi|nahin|not)\b\W*(.+)", body, re.I)
        if m:
            if (v := _ANY_VEHICLE.search(m.group(2))) and _ANY_VEHICLE.search(m.group(1)):
                f["third_party"] = v.group(1).lower()
                return self._after_fix(f"Doosri gaadi ab: {f['third_party']}.")
            if new_parts := self._parts(m.group(2)):
                gone = self._parts(m.group(1))
                f["damage"] = sorted({p for p in f["damage"] or [] if p not in gone} | set(new_parts))
                return self._after_fix(f"Nuksaan ab: {', '.join(f['damage'])}.")
            old, new = to_chars(m.group(1)), to_chars(m.group(2))
            if old and new and f["vehicle"] and "policy" not in text.lower() and old in f["vehicle"]:
                cand = f["vehicle"].replace(old, new, 1)
                fixed = extract_plate(cand)
                if fixed:
                    return self._vehicle_changed(fixed)
            if old and new and f["policy"] and old in f["policy"]:
                cand = f["policy"].replace(old, new, 1)
                if is_valid_policy(cand):
                    return self._policy_changed(cand)
                return "Ye policy number check mein sahi nahi baitha. Policy number poora dobara boliye."
        plate = self._plate_in(text, f["policy"])
        if plate and plate != f["vehicle"]:
            return self._vehicle_changed(plate)
        pol = self._policy_in(text)
        if pol and pol != f["policy"]:
            if not is_valid_policy(pol):
                return "Ye policy number check mein sahi nahi baitha. Ek-ek digit karke dobara boliye."
            return self._policy_changed(pol)
        t, d = parse_time(text) or f["time"], parse_date(text, self.today()) or f["date"]
        if (t, d) != (f["time"], f["date"]):
            f["time"], f["date"] = t, d
            return self._after_fix(f"Samay ab: {self._when()}.")
        if m := _PLACE_SAID.search(body):
            f["location"] = m.group(1).strip()[:120]
            return self._after_fix(f"Jagah ab: {f['location']}.")
        return None

    def _policy_changed(self, policy: str) -> str:
        f = self.fields
        f["policy"], self.policy_status = policy, "verified"
        head = f"Policy ab: {say_policy(policy)}."
        if f["vehicle"]:
            self.match = self.book.cross_match(policy, f["vehicle"])
            head += {"match": " Ye gaadi number se match karta hai.",
                     "mismatch": " Ye gaadi number se match nahi karta.", "unknown_policy": ""}[self.match]
        return self._after_fix(head)

    def _vehicle_changed(self, plate: str) -> str:
        f = self.fields
        f["vehicle"] = plate
        self.hearing = "corrected by the caller"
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
