"""Awkward calls found by probing: each of these once failed."""
from datetime import date

import pytest

from pakka.claim import Claim, needs_model
from pakka.policy import PolicyBook
from pakka.safety import injury_status
from pakka.when import parse_date, parse_time

BOOK = PolicyBook([{"policy": "PK441722915", "vehicle": "KA05MK4321"}])
IDS = "policy P K 4417 2291 5, gaadi KA 05 MK 4321"
DONE = ["koi chot nahi", IDS, "signal pe car ne maara, mudguard toot gaya, 9:40"]


def call(*turns):
    c = Claim(BOOK, today=lambda: date(2026, 12, 12))
    r = c.opening()
    for t in turns:
        r = c.hear(t)
    return c, r


@pytest.mark.parametrize("text, want", [
    ("use chot lagi hai wo uth nahi pa raha", "hurt"), ("mera pair nahi hil raha", "hurt"),
    ("uska sar phat gaya", "hurt"), ("khoon nahi ruk raha", "hurt"), ("zyada chot nahi lagi", "hurt"),
    ("kisi ko chot nahi lagi", "none"), ("no one was hurt", "none"), ("kisi ko kuch nahi hua", "none"),
    ("policy number yaad nahi hai", None), ("gaadi nahi hil rahi", None),
])
def test_injury_status(text, want):
    assert injury_status(text) == want


def test_injury_question_answers():
    assert call("Haan")[0].state == "paused_injury"
    assert call("policy number yaad nahi hai")[0].fields["injury"] is None
    c, _ = call("haan", "nahi nahi, kisi ko chot nahi lagi")
    assert c.state == "collecting" and c.fields["injury"] is False


@pytest.mark.parametrize("text, hhmm", [
    ("around 9:40", "09:40"), ("subah saadhe nau baje", "09:30"), ("paune nau baje", "08:45"),
    ("shaam ko 6 baje", "18:00"), ("6:30 pm", "18:30"), ("nau baje", "09:00"),
    ("gaadi KA 05 MK 4321", None), ("do gaadi thi", None),
])
def test_parse_time(text, hhmm):
    assert parse_time(text) == hhmm


def test_parse_date():
    d = date(2026, 12, 12)
    assert [parse_date(t, d) for t in ("kal raat", "parso", "signal pe")] == ["2026-12-11", "2026-12-10", None]


def test_short_answers_complete_the_claim():
    c, _ = call("nahi", IDS, "saadhe nau baje", "Indiranagar metro ke paas", "silencer", "truck")
    assert c.state == "final_readback" and c.fields["date"] == "2026-12-12"
    assert (c.fields["time"], c.fields["damage"], c.fields["third_party"]) == ("09:30", ["silencer"], "truck")
    assert call("nahi", IDS, "9:40", "MG Road", "bumper", "koi nahi")[0].fields["third_party"] == "none"


@pytest.mark.parametrize("said, field, value", [
    ("nahi, mudguard nahi, bumper", "damage", ["bumper"]), ("nahi, car nahi, truck", "third_party", "truck"),
    ("time saadhe nau baje tha", "time", "09:30"), ("nahi, jagah MG Road hai", "location", "MG Road"),
    ("MK nahi hai, MX hai", "vehicle", "KA05MX4321"),
])
def test_correct_any_field(said, field, value):
    assert call(*DONE, said)[0].fields[field] == value


def test_filing():
    assert call(*DONE, "haan sab sahi hai, kuch galat nahi hai", "thank you")[0].state == "filed"


def test_invented_policy_is_reasked_once_then_kept_unverified():
    c, _ = call("koi chot nahi", "policy 123456789")
    assert c.fields["policy"] is None
    assert "one two three four" in c.hear("policy 123456789") and c.policy_status == "unverified"


def test_snapshot_survives_a_dropped_connection():
    c, _ = call(*DONE)
    d = Claim(BOOK)
    d.resume(c.snapshot())
    assert d.fields == c.fields and d.state == "final_readback"
    d.resume({"fields": {"vehicle": "<script>", "policy": "x"}})
    assert d.fields["vehicle"] is None and d.fields["policy"] is None


def test_model_is_only_called_when_it_can_help():
    assert not needs_model("KA 05 MK 4321", None) and not needs_model("haan", None)
    assert needs_model("ಗಾಯ ಆಗಿದೆ", "injury") and needs_model("metro ke paas wale mod par hua", None)


def test_date_is_read_back_in_words():
    assert "aaj 09:40" in call(*DONE)[1]
    assert "kal 09:40" in call(*DONE, "kal hua tha")[1]
