"""Draft Pakka's fixed lines in eight languages with Evon, once. Review before use.

    python eval/make_lines.py            # writes pakka/lines.json, skips finished languages

English is written by hand below and is what Evon translates from.
"""
import json
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
from pakka import gnani  # noqa: E402

OUT = ROOT / "pakka" / "lines.json"
ENGLISH = dict(line.split(" = ") for line in """
Namaste, main aapka claim likhunga. = Hello, I will take down your claim.
Sabse pehle: kya kisi ko chot lagi hai? = First: is anyone hurt?
Apna policy number boliye. = Please say your policy number.
Apni gaadi ka number boliye. = Please say your vehicle number.
Accident kitne baje hua? = What time did the accident happen?
Accident kahan hua? = Where did the accident happen?
Jagah ya signal ka naam boliye. = Say the name of the place or signal.
Gaadi ka kaunsa hissa toota ya kharab hua? = Which part of your vehicle is broken or damaged?
Kya koi doosri gaadi shaamil thi? = Was another vehicle involved?
Kaunsi? = Which one?
Pehle 112 par call kijiye. = Please call 112 first.
Claim yahin ruka hai. = The claim is paused here.
112 se baat ho jaye to 'aage badho' boliye. = After you have spoken to 112, say 'continue'.
Baad mein 'aage badho' boliye. = Then say 'continue'.
Theek hai. = Okay.
Policy aur gaadi number match karte hain. = The policy and vehicle numbers match.
Gaadi number maine suna: {}. = I heard the vehicle number as: {}.
Policy number maine suna: {}. = I heard the policy number as: {}.
Ye is policy se match nahi karta. = It does not match this policy.
Kya ye sahi hai? = Is this right?
Kya number sahi hai? = Is the number right?
Kya sab sahi hai? = Is everything right?
Kya galat hai? = What is wrong?
Sirf wahi hissa dobara boliye. = Say only that part again.
Kripya 'haan' boliye, ya jo galat hai sirf wahi boliye. = Please say 'yes', or say only the part that is wrong.
Baaki sab wahi hai. = Everything else is the same.
Kya ab sab sahi hai? = Is everything right now?
Policy number check mein sahi nahi baitha. = The policy number did not pass the check.
Ye policy number check mein sahi nahi baitha. = This policy number did not pass the check.
Kripya policy number ek-ek digit karke dobara boliye. = Please say the policy number again, one digit at a time.
Ek-ek digit karke dobara boliye. = Say it again, one digit at a time.
Policy number poora dobara boliye. = Say the whole policy number again.
Ye verify nahi hua, surveyor isse check karenge. = It could not be verified, so the surveyor will check it.
Theek hai, surveyor dono number check karenge. = Okay, the surveyor will check both numbers.
Main claim padhkar sunata hoon. = I will read the claim back to you.
Policy: {}. = Policy: {}.
Gaadi: {}. = Vehicle: {}.
Samay: {}. = Time: {}.
Jagah: {}. = Place: {}.
Nuksaan: {}. = Damage: {}.
Doosri gaadi: {}. = Other vehicle: {}.
Chot: {}. = Injury: {}.
Policy ab: {}. = Policy is now: {}.
Gaadi number ab: {}. = Vehicle number is now: {}.
Samay ab: {}. = Time is now: {}.
Jagah ab: {}. = Place is now: {}.
Nuksaan ab: {}. = Damage is now: {}.
Doosri gaadi ab: {}. = Other vehicle is now: {}.
Ye gaadi number se match karta hai. = It matches the vehicle number.
Ye gaadi number se match nahi karta. = It does not match the vehicle number.
Ye policy se match karta hai. = It matches the policy.
Ye abhi bhi policy se match nahi karta. = It still does not match the policy.
Claim record ho gaya. = Your claim is recorded.
Aapka claim record ho chuka hai. = Your claim is already recorded.
Surveyor aapse jaldi sampark karenge. = A surveyor will contact you soon.
Dhanyavaad. = Thank you.
Aapka claim yahin se aage badhate hain. = Let us continue your claim from here.
Main sirf claim ki jaankari record kar sakta hoon. = I can only record the claim details.
Aage ka faisla surveyor karenge. = The surveyor will decide what happens next.
aaj = today
kal = yesterday
haan = yes
nahi = no
koi nahi = none
""".strip().splitlines())
LANGS = {"kn-IN": "Kannada", "ta-IN": "Tamil", "te-IN": "Telugu", "mr-IN": "Marathi",
         "bn-IN": "Bengali", "gu-IN": "Gujarati", "ml-IN": "Malayalam", "pa-IN": "Punjabi"}


def draft(language: str, lines: list[str]) -> list[str]:
    ask = (f"Translate each numbered line into simple spoken {language}, in {language} script, as a polite "
           "motor insurance helper would say it to a caller after an accident. Keep {}, 112 and the words claim, "
           "policy and surveyor (written in the script). 'yes' and 'continue' in quotes: write the "
           f"{language} word for yes, and the English word continue in {language} script, keeping the quotes. "
           "Same number of lines, same numbering, nothing else.\n\n"
           + "\n".join(f"{i}. {x}" for i, x in enumerate(lines, 1)))
    for _ in range(3):
        r = gnani._evon().with_options(timeout=60).chat.completions.create(
            model="evon-v3.5", messages=[{"role": "user", "content": ask}], temperature=0,
            max_tokens=2500, extra_body={"reasoning_effort": "none"})
        time.sleep(1.2)
        got = dict(re.findall(r"^\s*(\d+)[.)]\s*(.+?)\s*$", r.choices[0].message.content or "", re.M))
        out = [got.get(str(i), "") for i in range(1, len(lines) + 1)]
        bad = [x for x, y in zip(lines, out) if not y or x.count("{}") != y.count("{}") or ("112" in x) != ("112" in y)]
        if not bad:
            return out
    raise SystemExit(f"{language}: Evon kept getting these wrong: {bad}")


if __name__ == "__main__":
    table = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    table["en-IN"] = ENGLISH
    keys, english = list(ENGLISH), list(ENGLISH.values())
    for code, name in LANGS.items():
        if code in table:
            continue
        table[code] = dict(zip(keys, sum((draft(name, english[i:i + 22]) for i in range(0, len(english), 22)), [])))
        OUT.write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
        print(name, "done", flush=True)
