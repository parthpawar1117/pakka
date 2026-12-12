"""A second unseen set, 16 calls, made after the first held-out run.

The first one exposed a bias: every held-out plate was spelled by city ("Q jaise
Queen") and no development call was. Here each speaking style gets four calls.
Seeded and frozen before the parser was changed. Never edit the output by hand.

    python eval/make_fresh.py
"""
import contextlib
import io
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
src = (HERE / "make_fixtures.py").read_text(encoding="utf-8").split("\npolicies = []\n")[0]
ns = {"__file__": str(HERE / "make_fixtures.py"), "__name__": "fixtures"}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src, ns)                       # only its phrase builders; nothing is written
R = random.Random(20261213)
ns["R"] = R

LINES = [("hi-IN", "Gaadi ka number {p} hai, {part} toot gaya."), ("en-IN", "It is {p}, and the {part} got damaged."),
         ("hi-IN", "Haan ji, number hai {p}."), ("en-IN", "My car number is {p}, hit by a truck.")]
PARTS = ["headlight", "bonnet", "bumper", "side mirror"]
calls = []
for i in range(16):
    style, (lang, line) = ["plain", "letters", "hindi", "city"][i // 4], LINES[i % 4]
    plate = ns["plate"]()
    calls.append({"id": f"f{i + 1:02d}", "lang": lang, "style": style, "holdout": True,
                  "turns": [line.format(p=ns["say_plate"](plate, style), part=PARTS[i % 4])],
                  "expect": {"vehicle": plate, "injury": False}})
(HERE / "calls_fresh.json").write_text(json.dumps(calls, indent=1, ensure_ascii=False), encoding="utf-8")
print(len(calls), "calls")
