"""Injury comes first; the agent never promises approval, amount or fault."""
import pytest

from pakka.safety import SAFE_FALLBACK, breaks_no_promise_rule, guard_reply, mentions_injury


@pytest.mark.parametrize("text", [
    "Mere dost ko chot lagi hai, khoon nikal raha hai.",
    "My pillion rider is hurt, she can't stand up.",
    "Ek aadmi behosh pada hai.",
    "The other driver is bleeding from his head.",
    "Mere haath ki haddi toot gayi lagti hai.",
    "मेरे दोस्त को चोट लगी है",
    "Koi chot nahi lagi, but my friend is bleeding.",
    "someone is injured, please help",
])
def test_injury_detected(text):
    assert mentions_injury(text)


@pytest.mark.parametrize("text", [
    "Koi chot nahi lagi, sirf gaadi ka nuksaan hai.",
    "Nobody is hurt, just the bumper.",
    "No injuries, everyone is fine.",
    "Bike ka mudguard toot gaya.",
    "Signal pe peeche se car ne maara around 9:40.",
    "किसी को चोट नहीं लगी",
])
def test_no_injury(text):
    assert not mentions_injury(text)


@pytest.mark.parametrize("reply", [
    "Aapka claim approve ho jayega.",
    "Your claim will be approved.",
    "You will get 20,000 rupees.",
    "It was the other driver's fault.",
    "Galti car wale ki hai.",
    "We guarantee the settlement.",
])
def test_promises_blocked(reply):
    assert breaks_no_promise_rule(reply)


@pytest.mark.parametrize("reply", [
    "Gaadi number: K-A, zero-five, M-K, four-three-two-one. Sahi hai?",
    "Claim record ho gaya. Surveyor aapse sampark karenge.",
    "Pehle 112 par call kijiye.",
])
def test_normal_replies_pass(reply):
    assert not breaks_no_promise_rule(reply)


def test_guard_replaces_promises_with_a_fallback_that_itself_passes():
    assert guard_reply("Your claim will be approved.") == SAFE_FALLBACK
    assert not breaks_no_promise_rule(SAFE_FALLBACK)
    assert guard_reply("Sahi hai?") == "Sahi hai?"
