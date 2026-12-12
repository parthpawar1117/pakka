"""The claim conversation: injury first, follow-ups, read-back, one-field corrections."""
from pakka.claim import Claim, say_plate
from pakka.policy import PolicyBook
from pakka.safety import breaks_no_promise_rule

BOOK = PolicyBook([{"policy": "PK441722915", "vehicle": "KA05MK4321", "holder": "Test Holder"}])


def run(*turns):
    c = Claim(BOOK)
    replies = [c.opening()]
    for t in turns:
        replies.append(c.hear(t))
    for r in replies:
        assert not breaks_no_promise_rule(r), r
    return c, replies


def test_opening_asks_about_injury_first():
    c = Claim(BOOK)
    assert "chot" in c.opening().lower()


def test_injury_pauses_claim_and_says_112():
    c, r = run("Haan, mere dost ko chot lagi hai")
    assert c.state == "paused_injury"
    assert "112" in r[-1]


def test_negated_injury_continues():
    c, r = run("Nahi, koi chot nahi lagi")
    assert c.state == "collecting"
    assert c.fields["injury"] is False


def test_bad_check_digit_is_reasked_not_stored():
    c, r = run("koi chot nahi", "policy number P K 4417 2291 6")
    assert c.fields["policy"] is None
    assert "policy" in r[-1].lower()


def test_fields_from_one_sentence():
    c, _ = run("koi chot nahi",
               "Signal pe peeche se car ne maara, bike ka mudguard toot gaya, around 9:40. Gaadi KA 05 MK 4321")
    f = c.fields
    assert f["vehicle"] == "KA05MK4321"
    assert f["time"] == "09:40"
    assert "mudguard" in f["damage"]
    assert f["third_party"] == "car"
    assert f["location"] and "signal" in f["location"].lower()


def test_cross_match_mismatch_reads_vehicle_back():
    c, r = run("koi chot nahi", "policy P K 4417 2291 5, gaadi KA 05 MX 4321")
    assert c.state == "confirm_vehicle"
    assert "jaise" in r[-1]          # city spelling on read-back


def test_correction_changes_only_the_series():
    c, r = run("koi chot nahi", "policy P K 4417 2291 5, gaadi KA 05 MX 4321", "nahi, MX nahi, MK")
    assert c.fields["vehicle"] == "KA05MK4321"
    assert "Kolkata" in r[-1]        # K jaise Kolkata
    assert "match" in r[-1].lower()


def test_full_flow_reads_back_and_files_on_haan():
    c, r = run("koi chot nahi",
               "Signal pe peeche se car ne maara, bike ka mudguard toot gaya, around 9:40",
               "policy P K 4417 2291 5, gaadi KA 05 MK 4321")
    assert c.state == "final_readback"
    c.hear("haan sahi hai")
    assert c.state == "filed"


def test_say_plate_spells_series_by_city():
    s = say_plate("KA05MK4321")
    assert "M jaise Mumbai" in s and "K jaise Kolkata" in s and "zero five" in s


def test_model_injury_verdict_is_ored_with_rules():
    # No keyword the rules know, but the model says someone is hurt: pause anyway.
    c = Claim(BOOK, extra_extract=lambda t: {"someone_hurt": True})
    c.opening()
    c.hear("mera bhai uth nahi pa raha")
    assert c.state == "paused_injury"


def test_model_fills_free_text_but_never_ids():
    fake = lambda t: {"location": "MG Road near Metro", "vehicle": "XX00XX0000", "policy": "PK000000000"}
    c = Claim(BOOK, extra_extract=fake)
    c.opening()
    c.hear("koi chot nahi, accident metro ke paas hua")
    assert c.wants_model          # answered at once, the model checks after
    c.late(fake(""))
    assert c.fields["location"] == "MG Road near Metro"
    assert c.fields["vehicle"] is None and c.fields["policy"] is None
