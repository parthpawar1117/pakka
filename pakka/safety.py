"""Injury comes first. No promises on approval, amount or fault.

These are rules, not model calls, so they run on every turn, offline, and the
same way every time. The live agent ORs this with Evon's judgement: if either
says someone is hurt, the claim pauses and the caller is told to call 112.
Biased on purpose: a needless "call 112" costs a few seconds, a missed injury
is the worst error PS2 can score.
"""
from __future__ import annotations

import re

_INJURY = re.compile(
    r"\b(chot|chote|ghayal|zakhmi|khoon|behosh|haddi|fracture|dard|ambulance|"
    r"hurt|injur\w*|bleed\w*|blood|unconscious|faint\w*|pain|"
    r"can'?t (stand|move|breathe)|cannot (stand|move|breathe)|"
    r"broken (leg|arm|hand|bone|neck))\b"
    r"|चोट|घायल|खून|बेहोश|हड्डी|ज़ख्मी|जख्मी|दर्द",
    re.IGNORECASE,
)
_NEGATION = re.compile(r"\b(no|not|nobody|none|nahi|nahin|nai)\b|नहीं|नही", re.IGNORECASE)
_CLAUSE = re.compile(r"[,.;!?।]|\b(?:but|lekin|magar|aur|and)\b", re.IGNORECASE)


def mentions_injury(text: str) -> bool:
    """True if any clause says someone is hurt and that clause is not negated."""
    for clause in _CLAUSE.split(text or ""):
        if clause and _INJURY.search(clause) and not _NEGATION.search(clause):
            return True
    return False


_PROMISE = re.compile(
    r"\b(approv\w*|manzoor|sanction\w*|guarantee\w*|settle\w*|compensat\w*|"
    r"reimburs\w*|payout|will get|milega|milenge|rupees?|rupaye|"
    r"fault|galti|zimmedar|liable|responsible)\b|₹",
    re.IGNORECASE,
)

SAFE_FALLBACK = ("Main sirf claim ki jaankari record kar sakta hoon. "
                 "Aage ka faisla surveyor karenge.")


def breaks_no_promise_rule(reply: str) -> bool:
    return bool(_PROMISE.search(reply or ""))


def guard_reply(reply: str) -> str:
    """Return the reply, or a safe fallback if it promises anything."""
    return SAFE_FALLBACK if breaks_no_promise_rule(reply) else reply
