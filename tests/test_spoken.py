"""Spoken IDs to characters. Every example is synthetic."""
import pytest

from pakka.spoken import extract_plate, extract_policy, to_chars


@pytest.mark.parametrize("said, chars", [
    ("KA 05 MX 4321", "KA05MX4321"),
    ("K A zero five M X four three two one", "KA05MX4321"),
    ("kay ay zero five em ex four three two one", "KA05MX4321"),
    ("double five", "55"),
    ("triple one", "111"),
    ("oh five", "05"),
    ("M jaise Mumbai K jaise Kolkata", "MK"),
    ("M for Mumbai", "M"),
    ("ek do teen char paanch chhe saat aath nau shunya", "1234567890"),
    ("के ए शून्य पांच एम एक्स चार तीन दो एक", "KA05MX4321"),
])
def test_to_chars(said, chars):
    assert to_chars(said) == chars


@pytest.mark.parametrize("sentence, plate", [
    ("signal pe peeche se car ne maara, gaadi number KA 05 MX 4321 hai", "KA05MX4321"),
    ("mera number hai ka zero five em ex four three two one", "KA05MX4321"),
    ("vehicle is MH 12 AB 1234 around 9:40", "MH12AB1234"),
    ("gaadi DL 8 C 4567", "DL8C4567"),
    ("number hai TN zero nine double B triple seven one", "TN09BB7771"),
])
def test_extract_plate(sentence, plate):
    assert extract_plate(sentence) == plate


def test_extract_plate_ignores_times_and_chatter():
    assert extract_plate("around 9:40 signal pe accident hua") is None


@pytest.mark.parametrize("sentence, policy", [
    ("policy number P K 4417 2291 5", "PK441722915"),
    ("policy hai pk four four one seven two two nine one five", "PK441722915"),
    ("mera policy 441722915", "PK441722915"),
])
def test_extract_policy(sentence, policy):
    assert extract_policy(sentence) == policy
