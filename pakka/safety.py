"""Injury comes first. No promises on approval, amount or fault.

These are rules, not model calls, so they run on every turn, offline, and the
same way every time. The live agent ORs this with Evon's judgement: if either
says someone is hurt, the claim pauses and the caller is told to call 112.
Biased on purpose: a needless "call 112" costs a few seconds, a missed injury
is the worst error PS2 can score.
"""
from __future__ import annotations

import re

from pakka.script import to_devanagari, to_roman

_BODY = r"(?:pair|paon|haath|hath|sar|sir|gardan|kamar|ungli|tang|leg|arm|hand|head|neck)"
_HURT = re.compile(
    r"\b(chot|chote|ghayal|zakhmi|khoon|behosh|haddi|fracture|dard|ambulance|"
    r"hurt|injur\w*|bleed\w*|blood|unconscious|faint\w*|pain|died|mar gay[ai]|"
    r"can'?t (?:stand|move|breathe|feel)|cannot (?:stand|move|breathe)|"
    r"uth nahi|saans nahi|hosh nahi|hospital (?:le|ja)|"
    r"(?:broke|broken) (?:\w+ )?(?:leg|arm|hand|bone|neck))\b"
    rf"|\b{_BODY}\s+(?:\w+\s+)?(?:toot|phat|kat|sooj|nahi hil|hil nahi)"
    r"|चोट|घायल|खून|बेहोश|हड्डी|ज़ख्मी|जख्मी|दर्द"
    # Words for injury and blood in the other Prisma languages. Not yet
    # checked by native speakers; Evon's verdict is ORed with these.
    r"|ಗಾಯ|ರಕ್ತ|காயம்|ரத்தம்|గాయ|రక్తం|আঘাত|রক্ত|जखम|रक्त|ઈજા|લોહી|പരിക്ക|രക്തം|ਸੱਟ|ਖੂਨ",
    re.IGNORECASE)
_NATIVE_HURT = re.compile("ಗಾಯ|ரத்தம்|காயம்|గాయ|আঘাত|ઈજા|പരിക്ക|ਸੱਟ")
# "No injury" in those languages. The negation must be the very next word (or
# joined to it), so "hurt, cannot walk" stays an injury.
_NATIVE_NOT_HURT = re.compile(
    r"ಗಾಯ\S*\s+(?:ಆಗಿಲ್ಲ|ಇಲ್ಲ|ಆಗಲಿಲ್ಲ)|காயம்\s+(?:இல்லை|இல்ல|ஏற்படவில்லை|படவில்லை)"
    r"|గాయ\S*\s+(?:కాలేదు|లేదు|లేవు|తగలలేదు)|আঘাত\s+(?:লাগেনি|পায়নি|নেই|হয়নি)"
    r"|ઈજા\s+(?:થઈ\s+)?નથી|പരിക്ക(?:ില്ല|്\s+(?:ഇല്ല|പറ്റിയിട്ടില്ല|പറ്റിയില്ല)|ുകളില്ല)|ਸੱਟ\s+ਨਹੀਂ")
# "thodi / zyada chot nahi" still means someone has some injury.
_DEGREE = re.compile(r"\b(zyada|jyada|bahut|thodi|halki|serious\w*|badly|minor|major)\b", re.I)
# Only a negation bound to the injury word counts. "chot lagi hai wo uth nahi
# pa raha" has a "nahi", but it is about standing up.
_NOT_HURT = re.compile(
    r"\b(?:chot|ghayal|zakhmi|dard)(?:\s+(?:lagi|bhi|to|toh|aayi|hua))?\s+(?:nahi|nahin|nai)\b"
    r"(?!\s+(?:ruk|rok|band|kam))"
    r"|\b(?:nobody|no ?one|none of us|not|isn'?t|wasn'?t|aren'?t)\s+(?:is\s+|was\s+|got\s+)?(?:hurt|injured|bleeding)\b"
    r"|\bno\s+(?:injur\w*|blood|bleeding|pain)\b"
    r"|\b(?:kisi ko )?kuch nahi hua\b|\b(?:everyone|everybody|all|we) (?:is|are) (?:fine|ok|okay|safe)\b"
    r"|\bsab (?:theek|thik|safe)\b|चोट (?:नहीं|नही)",
    re.IGNORECASE)

# "I'm not hurt but my friend is": one person is safe, another is not.
_SOMEONE_ELSE = re.compile(
    r"\b(?:par|lekin|magar|but)\b(?:(?!\bnah?i\b|\bnahin\b).)*\blagi\b(?!\s+nah?i)"
    r"|\bbut\b.*\b(?:friend|wife|husband|son|daughter|brother|sister|mother|father|child|kid|passenger|"
    r"driver|rider|he|she|they)\s+(?:is|was|are|has|did|got)\b(?!\s+(?:not|fine|ok|okay|safe|all right))", re.I)


def injury_status(text: str) -> str | None:
    """``hurt``, ``none`` (said nobody is hurt) or ``None`` (not mentioned)."""
    if _NATIVE_HURT.search(text or ""):
        return "hurt" if _HURT.search(_NATIVE_NOT_HURT.sub(" ", text)) else "none"
    other = to_devanagari(text)
    if other != (text or "") and (found := _status(to_roman(other))):
        return found                    # Hindi words written in another script
    return _status(to_roman(text))


def _status(text: str) -> str | None:
    if _HURT.search(text) and _DEGREE.search(text):
        return "hurt"
    rest, denied = _NOT_HURT.subn(" ", text)
    if _HURT.search(rest) or (denied and _SOMEONE_ELSE.search(text)):
        return "hurt"
    return "none" if denied else None


def mentions_injury(text: str) -> bool:
    return injury_status(text) == "hurt"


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
