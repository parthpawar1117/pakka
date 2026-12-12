"""What live Prisma actually returned for our clips on 12 Dec, kept as tests."""
import pytest

from pakka import gnani
from pakka.spoken import extract_plate, extract_policy


@pytest.mark.parametrize("heard, plate", [
    ("गाड़ी नंबर टी एन वन सेवन बी डी नाइन एट नाइन थ्री।", "TN17BD9893"),
    ("मेरा गाड़ी नंबर है के ए वन फोर एन एम नाइन टू थ्री फोर, बंपर डैमेज हुआ है।", "KA14NM9234"),
    ("माई व्हीकल नंबर इज़ डब्ल्यू बी एक सात ए एच डबलटीन एक शून्य।", "WB17AH3310"),
    ("मेरा गाडि नंबर है KA-14NM9234, बम्पर डैमेज हुआ है।", "KA14NM9234"),
])
def test_verbatim_hindi_script_ids(heard, plate):
    assert extract_plate(heard) == plate


def test_policy_in_hindi_script_english():
    assert extract_policy("पी के फोर फोर वन सेवन टू टू नाइन वन फाइव") == "PK441722915"


def test_one_language_is_sent():
    """The live socket closes with 1008 on a list, whatever the docs say."""
    assert gnani.stt_headers("hi-IN,en-IN")["language_code"] == "hi-IN"
    assert gnani.stt_headers("ta-IN")["language_code"] == "ta-IN"
    assert gnani.stt_headers("hi-IN", "verbatim")["format"] == "verbatim"
