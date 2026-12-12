"""Re-score saved transcripts with the current parser, at no cost, and list every failure.

    python eval/show.py [results file]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pakka.safety import injury_status  # noqa: E402
from pakka.spoken import extract_plate, extract_policy  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
f = sys.argv[1] if len(sys.argv) > 1 else "results_dev.json"
rows = json.loads((Path(__file__).parent / f).read_text(encoding="utf-8"))
for r in rows:
    r["hurt_got"] = injury_status(r["heard"]) == "hurt"
    for k, fn in (("vehicle", extract_plate), ("policy", extract_policy)):
        if k in r:
            want, a, b = r[k][0], fn(r["words"]), fn(r["heard"])
            r[k], r[k + "_words"], r[k + "_used"] = [want, b], [want, a], [want, a or b]
for snr in sorted({r["snr"] for r in rows}, reverse=True):
    at = [r for r in rows if r["snr"] == snr]
    print(f"{snr:>3} dB plates taken with no immediate read-back and wrong: "
          f"{sum(r['vehicle_words'][1] == r['vehicle'][1] not in (None, r['vehicle'][0]) for r in at if 'vehicle' in r)}"
          f" | both hearings agreed: {sum(r['vehicle_words'][1] == r['vehicle'][1] is not None for r in at if 'vehicle' in r)}")
    for k in ("vehicle", "vehicle_words", "vehicle_used", "policy_used"):
        v = [r[k] for r in at if k in r]
        print(f"{snr:>3} dB {k}: exact {sum(w == g for w, g in v)}/{len(v)}, "
              f"wrong {sum(bool(g) and w != g for w, g in v)}, nothing {sum(not g for _, g in v)}")
    print(f"{snr:>3} dB injury missed {sum(r['hurt_want'] and not r['hurt_got'] for r in at)}, "
          f"false alarm {sum(r['hurt_got'] and not r['hurt_want'] for r in at)}")
for r in rows:
    bad = {k: v for k, v in r.items() if isinstance(v, list) and v[0] != v[1]}
    if bad or r["hurt_want"] != r["hurt_got"]:
        print(r["id"], r["snr"], "dB", bad, "hurt", r["hurt_want"], r["hurt_got"])
        print("   digits:", r["heard"][:240])
        print("   words: ", r["words"][:280])
