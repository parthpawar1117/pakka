"""Synthetic policy numbers: PK + 8 digits + 1 Luhn check digit."""
from pakka.policy import PolicyBook, check_digit, is_valid_policy


def test_check_digit_known_value():
    assert check_digit("44172291") == "3"


def test_valid_and_invalid():
    assert is_valid_policy("PK441722915")
    assert not is_valid_policy("PK441722916")
    assert not is_valid_policy("PK44172291")      # too short
    assert not is_valid_policy("XX441722915")     # wrong prefix


def test_every_single_digit_mishearing_is_caught():
    good = "PK441722915"
    for i in range(2, len(good)):
        for d in "0123456789":
            if d != good[i]:
                assert not is_valid_policy(good[:i] + d + good[i + 1:])


def test_cross_match():
    book = PolicyBook([
        {"policy": "PK441722915", "vehicle": "KA05MK4321", "holder": "Test Holder"},
    ])
    assert book.cross_match("PK441722915", "KA05MK4321") == "match"
    assert book.cross_match("PK441722915", "KA05MX4321") == "mismatch"
    assert book.cross_match("PK000000000", "KA05MK4321") == "unknown_policy"
    assert book.vehicle_for("PK441722915") == "KA05MK4321"
