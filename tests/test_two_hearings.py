"""Each turn is heard twice: digits for reading, words for checking the IDs."""
from datetime import date

import pytest

from pakka.claim import Claim
from pakka.policy import PolicyBook
from pakka.safety import injury_status
from pakka.spoken import extract_plate

BOOK = PolicyBook([{"policy": "PK441722915", "vehicle": "WB17AH3310"}])


def start():
    c = Claim(BOOK, today=lambda: date(2026, 12, 12))
    c.opening()
    c.hear("nahi")
    return c


def test_words_beat_a_wrong_digit_transcript():
    c = start()
    c.hear("my vehicle number is WB-17AH2210.", "नंबर डब्ल्यू बी एक सात ए एच डबलटीन एक शून्य।")
    assert c.fields["vehicle"] == "WB17AH3310"


def test_the_policy_settles_a_disagreement():
    c = start()
    c.hear("policy PK 4417 2291 5")
    c.hear("WB 17 AH 3310", "डब्ल्यू बी एक सात ए एच डबल दो एक शून्य")
    assert c.fields["vehicle"] == "WB17AH3310" and c.match == "match"


def test_digits_are_used_when_the_words_give_no_plate():
    c = start()
    c.hear("WB-17 AH-3310", "ஒன் செவன்")
    assert c.fields["vehicle"] == "WB17AH3310"


def test_valid_policy_wins_over_an_invalid_hearing():
    c = start()
    c.hear("policy PK 4417 2291 4", "पॉलिसी पी के चार चार एक सात दो दो नौ एक पांच")
    assert c.fields["policy"] == "PK441722915" and c.policy_status == "verified"


@pytest.mark.parametrize("heard, plate", [
    ("ನನ್ನ ಗಾಡಿ ನಂಬರ್ ಕೆ ಎ ಒಂದು ನಾಲ್ಕು ಎನ್ ಎಮ್ ಒಂಬತ್ತು ಎರಡು ಮೂರು ನಾಲ್ಕು ಸೈಡ್ ಮಿರರ್", "KA14NM9234"),
    ("ನನ್ನ ಗಾಡಿ ನಂಬರ್ ಕೆ ಎ ಒಂದು ಆರು ಕ್ಯೂ ಕೆ ಒಂಬತ್ತು ಏಳು ಏಳು ಏಳು ಬಾನೆಟ್", "KA16QK9777"),
    ("కె ఎ సున్నా ఐదు ఎం కె నాలుగు మూడు రెండు ఒకటి", "KA05MK4321"),
    ("কে এ শূন্য পাঁচ এম কে চার তিন দুই এক", "KA05MK4321"),
    ("एम एच एक दोन ए बी पाच सहा नऊ आठ", "MH12AB5698"),
])
def test_ids_in_other_scripts(heard, plate):
    assert extract_plate(heard) == plate


def test_injury_words_in_another_script():
    assert injury_status("ಏಕ ಆದ್ಮಿ ಬಿಹೂಶ್ ಪಡಾ ಹೈ") == "hurt"
    assert injury_status("ಗಾಯ ಆಗಿದೆ") == "hurt"
