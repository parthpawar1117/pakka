"""Letters spelled by a word, and numbers said as thousands, as Prisma really wrote them."""
import pytest

from pakka.spoken import extract_plate, extract_policy


@pytest.mark.parametrize("heard,plate", [
    ("Vehicle DL 29 Q, jaise Queen ke, jaise Kolkata 9888. The mudguard is broken.", "DL29QK9888"),
    ("Vehicle DL twenty nine Q, jaise Queen ke, jaise Kolkata nine thousand eight hundred eighty eight.", "DL29QK9888"),
    ("Vehicle TN seventeen B, jaise Bangalore D, jaise Delhi nine thousand eight hundred ninety three.", "TN17BD9893"),
    ("Vehicle TN 17 V, jaise Bangalore D, jaise Delhi 9893.", "TN17BD9893"),          # the word beats the letter
    ("मेरा गाड़ी नंबर है GJ 140 जैसे Thane B जैसे Bangalore 7,500 टू mudguard डैमेज हुआ", "GJ14TB7502"),
    ("मेरा गाड़ी नंबर है जी जे वन फ़ोर टी, जैसे थाने बी जैसे बैंगलोर सेवन थाउजेंड फाइव हंड्रेड टू, मडगार्ड", "GJ14TB7502"),
    ("என் வண்டி number TN 6 meters, jaise Mumbai X, jaise Xerox 7548, bonnet", "TN06MX7548"),
    ("My car number is UP 29D, Jase Delhi T Jase Thane 2324, hit by a truck.", "UP29DT2324"),
    ("number is KA 5 M for Mumbai K for Kolkata 4521", "KA05MK4521"),
    ("गाड़ी नंबर डी एल दो नौ क्यू के नौ ट्रिपल आठ।", "DL29QK9888"),
])
def test_spelled_letters_and_thousands(heard, plate):
    assert extract_plate(heard) == plate


def test_a_one_digit_office_code_is_the_same_vehicle():
    assert extract_plate("TN 6 MX 7548") == "TN06MX7548" and extract_plate("DL 5 CA 1234") == "DL5CA1234"


@pytest.mark.parametrize("heard", [
    "TN-66, jaise Mumbai X, jaise Xerox 7548",           # 6 6, or 6 and "em"? never guess
    "gaadi bilkul jaise Mumbai mein 7548 thi",
    "It happened around nine forty, two cars",
])
def test_unclear_spelling_is_asked_again(heard):
    assert extract_plate(heard) is None


def test_policy_numbers_are_untouched():
    assert extract_policy("My policy number is P K eight four one seven one zero five double seven") == "PK841710577"
    assert extract_policy("PK 8700 5 1 2 3 4") == "PK870051234"
