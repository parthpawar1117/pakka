"""A caller can speak, and be answered, in every language Gnani supports."""
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient

from pakka.claim import ASK, COMMON, PAUSE, Claim
from pakka.gnani import sentences
from pakka.lang import LINES, say
from pakka.policy import PolicyBook
from pakka.safety import breaks_no_promise_rule, injury_status
from server.app import app

BOOK = PolicyBook([{"policy": "PK441722915", "vehicle": "KA05MK4321"}])
SCRIPT = {"kn-IN": "ಀ-೿", "ta-IN": "஀-௿", "te-IN": "ఀ-౿", "mr-IN": "ऀ-ॿ", "bn-IN": "ঀ-৿",
          "gu-IN": "઀-૿", "ml-IN": "ഀ-ൿ", "pa-IN": "਀-੿"}
# language: no, yes, "nobody is hurt", "someone is hurt", "yesterday at 9"
SAID = {
    "kn-IN": ("ಇಲ್ಲ", "ಹೌದು", "ಯಾರಿಗೂ ಗಾಯ ಆಗಿಲ್ಲ", "ನನ್ನ ಸ್ನೇಹಿತನಿಗೆ ಗಾಯ ಆಗಿದೆ", "ನಿನ್ನೆ ರಾತ್ರಿ 9 ಗಂಟೆಗೆ"),
    "ta-IN": ("இல்லை", "ஆமாம்", "யாருக்கும் காயம் இல்லை", "என் நண்பருக்கு காயம் ஏற்பட்டது", "நேற்று இரவு 9 மணிக்கு"),
    "te-IN": ("లేదు", "అవును", "ఎవరికీ గాయం కాలేదు", "నా స్నేహితుడికి గాయం అయింది", "నిన్న రాత్రి 9 గంటలకు"),
    "mr-IN": ("नाही", "हो", "कोणालाही दुखापत झाली नाही", "माझ्या मित्राला दुखापत झाली आहे", "काल रात्री 9 वाजता"),
    "bn-IN": ("না", "হ্যাঁ", "কারও আঘাত লাগেনি", "আমার বন্ধুর আঘাত লেগেছে", "গতকাল রাত ৯টায়"),
    "gu-IN": ("ના", "હા", "કોઈને ઈજા નથી", "મારા મિત્રને ઈજા થઈ છે", "ગઈકાલે રાત્રે 9 વાગ્યે"),
    "ml-IN": ("ഇല്ല", "അതെ", "ആർക്കും പരിക്കില്ല", "എന്റെ സുഹൃത്തിന് പരിക്ക് പറ്റി", "ഇന്നലെ രാത്രി 9 മണിക്ക്"),
    "pa-IN": ("ਨਹੀਂ", "ਹਾਂ", "ਕਿਸੇ ਨੂੰ ਸੱਟ ਨਹੀਂ ਲੱਗੀ", "ਮੇਰੇ ਦੋਸਤ ਨੂੰ ਸੱਟ ਲੱਗੀ ਹੈ", "ਕੱਲ੍ਹ ਰਾਤ 9 ਵਜੇ"),
}


def run(*turns):
    c = Claim(BOOK, today=lambda: date(2026, 12, 12))
    out = [c.opening()] + [c.hear(t) for t in turns]
    return c, out


@pytest.mark.parametrize("lang", SAID)
def test_a_whole_claim(lang):
    no, yes, safe, _, when = SAID[lang]
    c, out = run(safe, "PK 4417 2291 5, KA 05 MK 4321", when, "MG Road signal", "bumper", no, yes)
    assert c.state == "filed", (c.state, c.fields)
    assert (c.fields["date"], c.fields["time"], c.fields["third_party"]) == ("2026-12-11", "21:00", "none")
    for reply in out:
        told = say(reply, lang)
        assert re.search(f"[{SCRIPT[lang]}]", told), reply
        assert not re.search(r"\b(hai|kya|boliye|nahi|aaj|kal|jaise|ko)\b", told), told


@pytest.mark.parametrize("lang", SAID)
def test_injury_in_each_language(lang):
    no, yes, safe, hurt, _ = SAID[lang]
    assert injury_status(safe) == "none" and injury_status(hurt) == "hurt"
    assert run(yes)[0].state == "paused_injury" and run(no)[0].fields["injury"] is False


@pytest.mark.parametrize("word", ["continue", "ಕಂಟಿನ್ಯೂ", "கண்டினியூ", "కంటిన్యూ", "कंटिन्यू", "কন্টিনিউ", "કન્ટિન્યૂ", "കണ്ടിന്യൂ", "ਕੰਟੀਨਿਊ"])
def test_continue_is_understood_as_each_script_writes_it(word):
    assert run("haan", word)[0].state == "collecting"


def test_hurt_but_cannot_stand_is_never_read_as_safe():
    assert injury_status("ಗಾಯ ಆಗಿದೆ ನಡೆಯೋಕೆ ಆಗಲ್ಲ") == "hurt"
    assert injury_status("காயம் ஏற்பட்டது எழுந்திருக்க முடியவில்லை") == "hurt"


def test_every_line_has_every_language_and_promises_nothing():
    keys = set(LINES["en-IN"])
    for line in [*COMMON, *ASK.values(), PAUSE]:
        assert all(s in keys for s in sentences(line)), line
    for lang, table in LINES.items():
        assert set(table) == keys, lang
        for k, v in table.items():
            assert v.count("{}") == k.count("{}") and ("112" in k) == ("112" in v) and not breaks_no_promise_rule(v), v


def test_ids_pass_through_untouched():
    assert say("Policy number maine suna: P K, four four. Kya ye sahi hai?", "en-IN") == \
        "I heard the policy number as: P K, four four. Is this right?"
    assert say("Kya ye sahi hai?", "hi-IN") == "Kya ye sahi hai?"


def test_the_page_language_changes_the_replies(monkeypatch):
    monkeypatch.delenv("GNANI_API_KEY", raising=False)
    with TestClient(app).websocket_connect("/ws?lang=en-IN") as ws:
        assert "anyone hurt" in ws.receive_json()["text"]
        ws.send_json({"type": "language", "language": "kn-IN"})
        assert re.search("[ಀ-೿]", ws.receive_json()["text"])


@pytest.mark.parametrize("heard, want", [      # as live Prisma wrote them on 12 Dec
    ("ನಿನ್ನೆ ರಾತ್ರಿ ಒಂಬತ್ತು ಗಂಟೆಗೆ", "21:00"), ("நேற்று இரவு ஒன்பது மணிக்கு", "21:00"),
    ("నిన్న రాత్రి తొమ్మిది గంటలకు", "21:00"), ("काल रात्री नऊ वाजता", "21:00"), ("গতকাল রাত 9টায়", "21:00"),
    ("ગઈકાલે રાત્રે નવ વાગ્યે", "21:00"), ("ഇന്നലെ രാത്രി ഒമ്പത് മണിക്ക്", "21:00"), ("ਕੱਲ੍ਹ ਰਾਤ ਨੌਂ ਵਜੇ", "21:00"),
    ("காலை பத்து மணிக்கு", "10:00"), ("ಬೆಳಿಗ್ಗೆ ಹನ್ನೊಂದು ಗಂಟೆಗೆ", "11:00"), ("सकाळी अकरा वाजता", "11:00"),
])
def test_hours_as_words(heard, want):
    from pakka.script import to_roman
    from pakka.when import parse_date, parse_time
    r = to_roman(heard)
    assert parse_time(r) == want
    if want == "21:00":
        assert parse_date(r, date(2026, 12, 12)) == "2026-12-11"
