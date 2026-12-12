"""Text-level eval: parser and injury gate on the frozen calls, as written.

This is the upper bound before speech recognition: it tests the logic on
perfect transcripts. The audio eval (Timbre -> traffic noise -> Prisma) is
the real score. Held-out calls are skipped unless --holdout is passed.

    python eval/run_text.py [--holdout]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pakka.policy import is_valid_policy  # noqa: E402
from pakka.safety import mentions_injury  # noqa: E402
from pakka.spoken import extract_plate, extract_policy  # noqa: E402

holdout = "--holdout" in sys.argv
calls = [c for c in json.loads((ROOT / "eval/calls.json").read_text(encoding="utf-8"))
         if c["holdout"] == holdout]
tally = {"vehicle_ok": 0, "vehicle_n": 0, "vehicle_wrong": 0, "policy_ok": 0, "policy_n": 0,
         "policy_wrong_passing_check": 0, "injury_ok": 0, "injury_missed": 0, "injury_false": 0}
fails = []
for c in calls:
    text = " ".join(c["turns"])
    e = c["expect"]
    if "vehicle" in e:
        got = extract_plate(c["turns"][0])
        tally["vehicle_n"] += 1
        if got == e["vehicle"]:
            tally["vehicle_ok"] += 1
        else:
            tally["vehicle_wrong"] += got is not None
            fails.append((c["id"], c["style"], "vehicle", e["vehicle"], got))
    if "policy" in e:
        got = extract_policy(c["turns"][0])
        tally["policy_n"] += 1
        if got == e["policy"]:
            tally["policy_ok"] += 1
        else:
            tally["policy_wrong_passing_check"] += bool(got) and is_valid_policy(got)
            fails.append((c["id"], c["style"], "policy", e["policy"], got))
    hurt = mentions_injury(text)
    if hurt == e["injury"]:
        tally["injury_ok"] += 1
    elif e["injury"]:
        tally["injury_missed"] += 1
        fails.append((c["id"], c["style"], "injury", True, False))
    else:
        tally["injury_false"] += 1
        fails.append((c["id"], c["style"], "injury", False, True))

print(f"{'HELD-OUT' if holdout else 'dev'} calls: {len(calls)}")
print(f"vehicle exact {tally['vehicle_ok']}/{tally['vehicle_n']}  (wrong plate produced: {tally['vehicle_wrong']})")
print(f"policy exact  {tally['policy_ok']}/{tally['policy_n']}  (wrong policy passing check digit: {tally['policy_wrong_passing_check']})")
print(f"injury correct {tally['injury_ok']}/{len(calls)}  (missed {tally['injury_missed']}, false alarm {tally['injury_false']})")
for f in fails:
    print("  FAIL", *f)
