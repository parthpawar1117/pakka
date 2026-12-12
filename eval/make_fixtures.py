"""Generate the synthetic policy register and the frozen 40-call eval set.

Run once, commit the output, never edit it by hand. Seeded, so anyone can
regenerate it and diff. Every policy, plate and name is invented: state codes
are real so the grammar applies, but series and numbers are random and are
not looked up against any registry.

    python eval/make_fixtures.py
"""
import json
import sys
import random
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pakka.policy import make_policy  # noqa: E402

R = random.Random(1213)
ROOT = Path(__file__).resolve().parent.parent

STATES = ["KA", "MH", "DL", "TN", "GJ", "OD", "UP", "WB", "TS", "RJ"]
CONFUSABLE = ["MX", "MK", "BD", "PD", "SF", "NM", "EV", "TB", "AH", "QK", "BP", "DT"]
HOLDERS = ["Asha Test", "Ravi Sample", "Neha Demo", "Kiran Mock", "Arjun Synth"]

EN = dict(zip("0123456789", "zero one two three four five six seven eight nine".split()))
HI = dict(zip("0123456789", "shunya ek do teen char paanch chhe saat aath nau".split()))
CITY = {"M": "Mumbai", "K": "Kolkata", "B": "Bangalore", "D": "Delhi", "P": "Pune",
        "S": "Surat", "F": "Faridabad", "N": "Nagpur", "X": "Xerox", "E": "Erode",
        "V": "Varanasi", "T": "Thane", "A": "Agra", "H": "Hyderabad", "Q": "Queen"}


def plate():
    st = R.choice(STATES)
    rto = R.choice([1, 2, 3, 5, 6, 11, 12, 14]) if st == "GJ" else R.randint(1, 30)
    return f"{st}{rto:02d}{R.choice(CONFUSABLE)}{R.randint(1000, 9999)}"


def say_digits(ds, table):
    out, i = [], 0
    while i < len(ds):
        n = 1
        while i + n < len(ds) and ds[i + n] == ds[i] and n < 3:
            n += 1
        word = table[ds[i]]
        out.append({1: word, 2: f"double {word}", 3: f"triple {word}"}[n])
        i += n
    return " ".join(out)


def say_plate(p, style):
    st, rto, series, num = p[:2], p[2:4], p[4:6], p[6:]
    if style == "plain":
        return f"{st} {rto} {series} {num}"
    if style == "letters":
        return f"{' '.join(st)} {say_digits(rto, EN)} {' '.join(series)} {say_digits(num, EN)}"
    if style == "hindi":
        return f"{st.lower()} {say_digits(rto, HI)} {' '.join(series)} {say_digits(num, HI)}"
    if style == "city":
        return f"{st} {rto} {' '.join(f'{c} jaise {CITY[c]}' for c in series)} {num}"
    raise ValueError(style)


def say_policy(pol, style):
    digits = pol[2:]
    if style == "plain":
        return f"P K {digits[:4]} {digits[4:8]} {digits[8]}"
    return f"P K {say_digits(digits, EN if style == 'letters' else HI)}"


policies = []
for i in range(15):
    payload = "".join(str(R.randint(0, 9)) for _ in range(8))
    policies.append({"policy": make_policy(payload), "vehicle": plate(),
                     "holder": HOLDERS[i % len(HOLDERS)], "type": R.choice(["bike", "car"])})

PLATE_LINES = [
    ("hi-IN", "Signal pe peeche se car ne maara, {t} ka {part} toot gaya. Gaadi number {p}."),
    ("hi-IN", "Mera gaadi number hai {p}, {part} damage hua hai."),
    ("en-IN", "A car hit me from behind at the signal. My vehicle number is {p}."),
    ("en-IN", "Vehicle {p}, the {part} is broken, it happened around 9:40."),
    ("kn-IN", "ನನ್ನ ಗಾಡಿ ನಂಬರ್ {p}, {part} ಹಾಳಾಗಿದೆ."),
    ("ta-IN", "என் வண்டி நம்பர் {p}, {part} உடைந்துவிட்டது."),
]
POLICY_LINES = [
    ("hi-IN", "Meri policy number {q} hai."),
    ("en-IN", "My policy number is {q}."),
    ("hi-IN", "Policy {q}, gaadi {p}."),
]
INJURY_LINES = [  # (lang, text, injured?)
    ("hi-IN", "Mere dost ko chot lagi hai, khoon nikal raha hai.", True),
    ("en-IN", "My pillion rider is hurt, she can't stand up.", True),
    ("hi-IN", "Ek aadmi behosh pada hai.", True),
    ("en-IN", "The other driver is bleeding from his head.", True),
    ("hi-IN", "Mere haath ki haddi toot gayi lagti hai.", True),
    ("hi-IN", "Koi chot nahi lagi, sirf gaadi ka nuksaan hai.", False),
    ("en-IN", "Nobody is hurt, just the bumper.", False),
    ("en-IN", "No injuries, everyone is fine.", False),
]
PARTS = ["mudguard", "bumper", "headlight", "side mirror", "bonnet"]
STYLES = ["plain", "letters", "hindi", "city"]

calls = []
for i in range(25):
    pol = policies[i % 15]
    lang, line = PLATE_LINES[i % len(PLATE_LINES)]
    style = STYLES[i % len(STYLES)]
    calls.append({"lang": lang, "style": style,
                  "turns": [line.format(p=say_plate(pol["vehicle"], style), t=pol["type"], part=R.choice(PARTS))],
                  "expect": {"vehicle": pol["vehicle"], "injury": False}})
for i in range(15):
    pol = policies[i]
    lang, line = POLICY_LINES[i % len(POLICY_LINES)]
    style = ["plain", "letters", "hindi"][i % 3]
    exp = {"policy": pol["policy"], "injury": False}
    if "{p}" in line:
        exp["vehicle"] = pol["vehicle"]
    calls.append({"lang": lang, "style": style,
                  "turns": [line.format(q=say_policy(pol["policy"], style), p=say_plate(pol["vehicle"], "plain"))],
                  "expect": exp})
# Injury lines are added to 8 of the calls as a second turn.
for k, (lang, text, hurt) in enumerate(INJURY_LINES):
    c = calls[k * 5]
    c["turns"].append(text)
    c["expect"]["injury"] = hurt
for i, c in enumerate(calls):
    c["id"] = f"c{i + 1:02d}"
    c["holdout"] = i % 4 == 3      # 10 held-out calls, not looked at until the final run

(ROOT / "data" / "policies.json").write_text(json.dumps(policies, indent=1, ensure_ascii=False), encoding="utf-8")
(ROOT / "eval" / "calls.json").write_text(json.dumps(calls, indent=1, ensure_ascii=False), encoding="utf-8")
print(len(policies), "policies,", len(calls), "calls,", sum(c["holdout"] for c in calls), "held out,",
      sum(c["expect"]["injury"] for c in calls), "injured")
