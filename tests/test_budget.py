"""A public link must not be able to drain the Gnani credits."""
import asyncio

import pytest

from pakka import budget, gnani


@pytest.fixture(autouse=True)
def ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(budget, "LEDGER", tmp_path / "spend.json")
    monkeypatch.setenv("GNANI_DAILY_CREDITS", "1")


def test_spend_adds_up_and_survives_a_restart():
    budget.add_audio(32000 * 90)            # 90 s at 20 credits an hour
    budget.add_speech(1000)                 # 18 credits per 10,000 characters
    assert budget.spent() == pytest.approx(0.5 + 1.8)
    assert not budget.ok()


def test_no_speech_is_bought_over_the_cap(monkeypatch, tmp_path):
    monkeypatch.setenv("GNANI_API_KEY", "x")
    monkeypatch.setattr(gnani, "TTS_CACHE", tmp_path)
    budget.add_speech(1000)
    assert asyncio.run(gnani.speak("namaste")) is None      # a network call would raise here


def test_one_turn_sends_at_most_thirty_seconds():
    sent = []

    class Ws:
        async def send(self, frame):
            sent.append(len(frame))

    s = gnani.SttSession()
    s.ws, s.alive = Ws(), True

    async def talk():
        for _ in range(2000):               # 64 s
            await s.send(b"\0" * 1024)
    asyncio.run(talk())
    assert sum(sent) <= 32000 * 30 and budget.spent() == pytest.approx(sum(sent) / 32000 / 3600 * 20, abs=.01)


def test_the_template_key_counts_as_no_key(monkeypatch):
    monkeypatch.setenv("GNANI_API_KEY", "your-gnani-key-here")
    assert gnani.key() is None
    monkeypatch.setenv("GNANI_API_KEY", " abc ")
    assert gnani.key() == "abc"
