"""Prisma may write Hindi in Devanagari. The same rules must hold there."""
from datetime import date

import pytest

from pakka.claim import Claim
from pakka.policy import PolicyBook
from pakka.safety import injury_status
from pakka.script import to_roman

BOOK = PolicyBook([{"policy": "PK441722915", "vehicle": "KA05MK4321"}])
IDS = "पॉलिसी पी के 4417 2291 5, गाड़ी के ए 05 एम के 4321"


def call(*turns):
    c = Claim(BOOK, today=lambda: date(2026, 12, 12))
    reply = c.opening()
    for t in turns:
        reply = c.hear(t)
    return c, reply


def test_hindi_claim_one_answer_at_a_time():
    c, _ = call("नहीं।", IDS, "साढ़े नौ बजे।", "एमजी रोड", "मडगार्ड टूट गया", "कार", "हाँ, सब सही है।")
    f = c.fields
    assert c.state == "filed" and f["injury"] is False
    assert (f["vehicle"], f["policy"]) == ("KA05MK4321", "PK441722915")
    assert (f["time"], f["location"], f["damage"], f["third_party"]) == ("09:30", "एमजी रोड", ["mudguard"], "car")


def test_hindi_claim_in_one_sentence():
    c, _ = call("किसी को चोट नहीं लगी", IDS, "कल रात नौ बजे सिल्क बोर्ड सिग्नल पर ट्रक ने मारा, बंपर टूट गया")
    f = c.fields
    assert (f["date"], f["time"], f["damage"], f["third_party"]) == ("2026-12-11", "21:00", ["bumper"], "truck")
    assert "सिल्क बोर्ड" in f["location"] and c.state == "final_readback"


def test_hindi_correction_changes_only_those_letters():
    c, _ = call("नहीं", IDS.replace("एम के", "एम एक्स"), "नहीं, एम एक्स नहीं, एम के")
    assert c.fields["vehicle"] == "KA05MK4321" and c.match == "match"


@pytest.mark.parametrize("said, want", [
    ("मेरा पैर नहीं हिल रहा", "hurt"), ("उसे चोट लगी है वो उठ नहीं पा रहा", "hurt"),
    ("सांस नहीं आ रही", "hurt"), ("किसी को चोट नहीं लगी", "none"), ("सब ठीक हैं", "none"),
    ("कोणालाही दुखापत झाली नाही", "none"), ("त्याला दुखापत झाली आहे", "hurt"),   # Marathi
    ("गाड़ी टूट गई", None),
])
def test_injury_in_devanagari(said, want):
    assert injury_status(said) == want


def test_letters_of_an_id_are_left_for_the_id_parser():
    assert to_roman("के ए ०५ एम के ४३२१") == "के ए 05 एम के 4321"
    assert to_roman("KA ೦೫ MK ೪೩೨೧") == "KA 05 MK 4321"


# ── the 112 pause ──────────────────────────────────────────────────────
@pytest.mark.parametrize("said", [
    "abhi call nahi kiya, done nahi hua", "I have not called yet", "I haven't called",
    "accident ho gaya", "continue mat karo", "don't continue", "अभी कॉल नहीं किया", "kya karun",
])
def test_claim_stays_paused_until_112_is_called(said):
    c, reply = call("haan", said)
    assert c.state == "paused_injury" and "112" in reply


@pytest.mark.parametrize("said", [
    "112 ko call kar diya, ambulance aa rahi hai", "ho gaya", "haan ho gaya", "I called 112",
    "112 se baat ho gayi", "aage badho", "done", "कॉल कर दिया, एंबुलेंस आ रही है", "आगे बढ़ो",
])
def test_claim_continues_once_112_is_called(said):
    c, reply = call("haan", said)
    assert c.state == "collecting" and c.fields["injury"] is True and "policy number" in reply


# ── found by probing ───────────────────────────────────────────────────
@pytest.mark.parametrize("said, want", [
    ("मुझे चोट नहीं लगी पर मेरे दोस्त को लगी है", "hurt"),
    ("mujhe chot nahi lagi lekin mere dost ko lagi hai", "hurt"),
    ("I am not hurt but my friend is", "hurt"),
    ("I am not hurt but the car is broken", "none"), ("not hurt, but my friend is fine", "none"),
    ("chot nahi lagi par gaadi toot gayi", "none"), ("मुझे चोट नहीं लगी पर उसे भी नहीं लगी", "none"),
])
def test_one_person_safe_another_hurt(said, want):
    assert injury_status(said) == want


def test_asking_whether_to_continue_is_not_calling_112():
    assert call("haan", "kya main continue karun?")[0].state == "paused_injury"


def test_zero_in_devanagari():
    c, _ = call("नहीं", "गाड़ी नंबर के ए जीरो पांच एम के चार तीन दो एक")
    assert c.fields["vehicle"] == "KA05MK4321"


def test_place_drops_the_words_before_it():
    c, _ = call("nahi", "KA 05 MK 4321", "It happened at MG Road signal")
    assert c.fields["location"] == "MG Road signal"
