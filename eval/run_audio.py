"""Audio eval: Timbre speaks each frozen call, traffic noise is mixed in, Prisma listens.

Costs Gnani credits, so it prints an estimate and stops unless --yes is given.
Caller audio is cached in eval/audio and bought once.

    python eval/run_audio.py --limit 3 --yes            # smoke test
    python eval/run_audio.py --snr 10,5,0 --yes         # dev set
    python eval/run_audio.py --snr 10,5,0 --holdout --yes   # once, at the end

The voices are synthetic, so this is easier than a real roadside caller.
"""
import argparse
import array
import asyncio
import io
import json
import math
import random
import sys
import wave
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
from pakka import gnani  # noqa: E402
from pakka.safety import injury_status  # noqa: E402
from pakka.spoken import extract_plate, extract_policy  # noqa: E402

AUDIO = ROOT / "eval" / "audio"
VOICES = ["Shivani", "Avinash", "Lakshmi"]
RATE = 16000


async def caller_audio(client, call, i):
    f = AUDIO / f"{call['id']}.wav"
    if not f.exists():
        body = gnani.tts_body(" ".join(call["turns"]), VOICES[i % len(VOICES)], "auto")
        body["audio_config"]["sample_rate"] = RATE
        for wait in (2, 5, None):       # the line drops now and then
            try:
                r = await client.post(f"{gnani.BASE}/api/v1/tts/inference", json=body,
                                      headers={"X-API-Key-ID": gnani.key()})
                break
            except httpx.TransportError:
                if wait is None:
                    raise
                await asyncio.sleep(wait)
        if r.is_error:
            sys.exit(f"Timbre said {r.status_code}: {r.text[:300]}")
        AUDIO.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.content)
        await asyncio.sleep(1.1)        # 1 request per second
    with wave.open(io.BytesIO(f.read_bytes())) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2), "unexpected WAV format"
        return array.array("h", w.readframes(w.getnframes()))


def with_traffic(pcm, snr_db, seed):
    """Engine rumble (low-passed noise), hiss and horn bursts at a given SNR."""
    rnd, low, noise = random.Random(seed), 0.0, []
    horn = rnd.randrange(RATE)
    for n in range(len(pcm)):
        low = 0.97 * low + rnd.gauss(0, 1) * 0.25
        x = low + 0.15 * rnd.gauss(0, 1)
        if (n + horn) % (3 * RATE) < RATE // 2:
            x += 0.5 * (math.sin(2 * math.pi * 420 * n / RATE) + math.sin(2 * math.pi * 510 * n / RATE))
        noise.append(x)
    ps = sum(s * s for s in pcm) / len(pcm)
    pn = sum(x * x for x in noise) / len(noise)
    g = math.sqrt(ps / (pn * 10 ** (snr_db / 10)))
    return array.array("h", (max(-32768, min(32767, int(s + g * x))) for s, x in zip(pcm, noise)))


async def hear(pcm, lang, fmt):
    s = gnani.SttSession(lang, fmt)
    await s.open()
    raw = (pcm + array.array("h", [0] * RATE)).tobytes()
    for i in range(0, len(raw) - 1023, 1024):
        await s.send(raw[i:i + 1024])
        await asyncio.sleep(0.032)      # real-time cadence, as a phone would
    text = await s.finish()
    await s.close()
    return text


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snr", default="10")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--holdout", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="the second unseen set")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    a.holdout = a.holdout or a.fresh
    calls = [c for c in json.loads((ROOT / f"eval/calls{'_fresh' * a.fresh}.json").read_text(encoding="utf-8"))
             if c["holdout"] == a.holdout][:a.limit]
    levels = [int(x) for x in a.snr.split(",")]
    new = sum(len(" ".join(c["turns"])) for c in calls if not (AUDIO / f"{c['id']}.wav").exists())
    hours = sum(len(" ".join(c["turns"])) for c in calls) / 13 / 3600 * len(levels) * 2        # heard twice
    print(f"{len(calls)} calls x {len(levels)} noise levels, about {new * 18 / 10000 + hours * 20:.1f} credits")
    if not a.yes:
        return print("Add --yes to spend them.")
    if not gnani.key():
        return print("GNANI_API_KEY is not set in .env")
    rows, gate = [], asyncio.Semaphore(4)
    async with httpx.AsyncClient(timeout=30) as client:
        clips = [await caller_audio(client, c, i) for i, c in enumerate(calls)]

    async def one(c, pcm, snr):
        async with gate:
            noisy = with_traffic(pcm, snr, c["id"])
            text, words = await asyncio.gather(*(hear(noisy, c["lang"], f) for f in ("transcribe", "verbatim")))
        e = c["expect"]
        row = {"id": c["id"], "snr": snr, "heard": text, "words": words, "hurt_want": e["injury"],
               "hurt_got": injury_status(text) == "hurt"}
        for k, fn in (("vehicle", extract_plate), ("policy", extract_policy)):
            if k in e:
                row[k] = [e[k], fn(text)]
                row[k + "_words"] = [e[k], fn(words)]
        rows.append(row)

    await asyncio.gather(*(one(c, p, s) for s in levels for c, p in zip(calls, clips)))
    out = ROOT / "eval" / f"results_{'fresh' if a.fresh else 'holdout' if a.holdout else 'dev'}.json"
    if out.exists():                    # keep the other noise levels already paid for
        done = {(r["id"], r["snr"]) for r in rows}
        rows += [r for r in json.loads(out.read_text(encoding="utf-8")) if (r["id"], r["snr"]) not in done]
    out.write_text(json.dumps(sorted(rows, key=lambda r: (r["snr"], r["id"])), ensure_ascii=False, indent=1), encoding="utf-8")
    for s in levels:
        rs = [r for r in rows if r["snr"] == s]
        for k in ("vehicle", "vehicle_words", "policy", "policy_words"):
            v = [r[k] for r in rs if k in r]
            print(f"{s:>3} dB {k}: exact {sum(w == g for w, g in v)}/{len(v)}, "
                  f"misheard {sum(bool(g) and w != g for w, g in v)}, nothing heard {sum(not g for _, g in v)}")
        print(f"{s:>3} dB injury: missed {sum(r['hurt_want'] and not r['hurt_got'] for r in rs)}, "
              f"false alarm {sum(r['hurt_got'] and not r['hurt_want'] for r in rs)}")
    print("first-pass hearing only, before check digit, cross-match and read-back ->", out.name)


asyncio.run(main())
