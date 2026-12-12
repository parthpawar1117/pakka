"""List every failure in a results file, so none is hidden: python eval/show.py [file]"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
f = sys.argv[1] if len(sys.argv) > 1 else "results_dev.json"
for r in json.loads((Path(__file__).parent / f).read_text(encoding="utf-8")):
    bad = {k: v for k, v in r.items() if isinstance(v, list) and v[0] != v[1]}
    if bad or r["hurt_want"] != r["hurt_got"]:
        print(r["id"], r["snr"], "dB", bad, "hurt", r["hurt_want"], r["hurt_got"])
        print("   digits:", r["heard"][:240])
        print("   words: ", r["words"][:280])
