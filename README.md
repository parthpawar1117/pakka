# Pakka

**The roadside claim agent that makes every number prove itself before it is filed.**

After an accident you hold one button and talk. Pakka fills in the motor claim, and a policy or vehicle number is filed only after it passes three independent checks. HackOdisha 6.0, Gnani PS2.

**Try it:** https://pakka-6yki.onrender.com (caller) and https://pakka-6yki.onrender.com/company/ (insurer's desk, needs the access code). It sleeps when idle, so the first visit can take a minute.

## Innovation: speech recognition can be wrong, the claim cannot

Most voice forms go speech → LLM → form, so one misheard letter becomes a wrong claim. In Pakka the language model is never allowed to write an ID:

| Check | What it catches |
|---|---|
| **1. Grammar and check digit** | A plate that is not a legal registration; any single wrong digit in a policy number |
| **2. Cross-match** | A legal plate that is not the vehicle on that policy (MX heard for MK) |
| **3. Read-back** | The caller hears "K jaise Kolkata" and says "nahi, MX nahi, MK". Only those letters change |

**Injury comes first.** It is the first question, and rules check every turn with Evon as a second opinion. Either one pauses the claim and says to call 112. "Chot lagi hai, wo uth nahi pa raha" is an injury even though it contains "nahi".

**What if the number is not in the register?** It is re-asked once, then kept and marked *unverified* for the surveyor. Pakka never blocks a caller and never hides doubt.

## Technical execution

```
hold to talk → 16 kHz PCM → server → Prisma (realtime) twice: digits + words
  → injury gate → ID parser → check digit → cross-match → Timbre v3.0 read-back
                → Evon v3.5: place, damage, other vehicle only
```

| Part | File |
|---|---|
| Prisma, Evon and Timbre calls (API Platform, no Agent Builder) | `pakka/gnani.py` |
| Spoken IDs: letter names, Hindi and English digits, "double five", city spelling | `pakka/spoken.py` |
| Check digit and cross-match | `pakka/policy.py` |
| Injury gate and no-promise filter | `pakka/safety.py` |
| Conversation and corrections | `pakka/claim.py` |

**Results, live Gnani API, 30 development calls with synthetic traffic noise** (`eval/run_audio.py`, re-score free with `eval/show.py`):

| Noise (SNR) | Plates wrong, digit transcript alone | Plates wrong and not questioned at once, Pakka | Policy numbers right | Injuries missed |
|---|---|---|---|---|
| 10 dB | 5 of 22 | **0 of 22** | 11/11 | 0 |
| 5 dB | 4 of 22 | **0 of 22** | 10/11, 1 not heard | 0 |
| 0 dB, noise as loud as the voice | 6 of 22 | **1 of 22** | 10/11, 1 not heard | 0 |

**How:** every turn is heard twice, once as digits and once word for word. Prisma wrote "double teen ek shunya" (3310) as 2210 in digits, a legal but wrong plate; the words had it right. If the two differ and the policy does not settle it, Pakka reads the plate back at once. Every claim is also read back before filing.

The price is more questions: both hearings agreed on 12, 9 and 5 of the 22 plates as noise rose. The caller voices are Timbre's, so real callers will be harder. We tuned on these 30 calls.

**Calls we had never tuned on**, including the result that went badly:

| Unseen set, run once | Wrong plate taken without a read-back | Plate right on the first try, both hearings combined |
|---|---|---|
| First: 8 plates, 3 noise levels, original parser | **0 of 24** | **6 of 24** |
| Second: 16 plates, 2 noise levels, after the fix | **0 of 32** | **20 of 32** (original parser: 17) |

The first run was safe but would have made callers repeat themselves. Every plate in it was spelled by a word ("Q jaise Queen"), and none of our development calls were. We froze the second set before fixing that, with all four speaking styles in equal parts, so the second set is easier and the fair comparison is 17 to 20, not 6 to 20. One more spelling of "jaise" was added after the second run. When a plate is not caught or the hearings differ, Pakka asks again. In the first set it also caught the injury in all 3 hearings of its one injured caller.

## Where the claim goes

A filed claim is sent over HTTP to the insurer's own system, and the caller gets a reference number. We built a made-up insurer, **Suraksha Motor (Demo)**, to show it: open `/company/` beside the phone and the claim appears by itself, about a second after filing in our local test.

Staff see what happened, an injury flag, **why each number can be trusted** (check digit, policy match, whether both hearings agreed), and the conversation. They assign one of five made-up surveyors, then close the claim.

**The caller's language decides who is suggested.** Someone who reported in Marathi gets the least busy surveyor who speaks Marathi. Staff make the choice, and the caller's phone then shows the name, employee number and phone, and says so aloud.

**Heard next to seen.** After filing, the caller can add photos of the number plate, the damage and the vehicle. Staff see the plate photo beside the number Pakka heard, and a person compares them: no AI reads the photos. For the demo, use the built-in sample pictures. They are drawn from the number in the claim, so they always match it and prove nothing about accuracy.

 There is no approve button: that is a person's decision, outside this tool.

| | |
|---|---|
| **Nothing is lost** | Each claim waits in an outbox (`pakka/deliver.py`) until the insurer confirms it. A resend cannot create a second case |
| **Replaceable** | `company/` is a separate app with its own SQLite database. A real insurer changes `COMPANY_URL` and implements one endpoint |
| **Closed** | Intake needs a key, the desk needs an access code |

## Feasibility

- **Insurers already hold the data.** A motor policy names the vehicle it covers, so the cross-match needs one lookup, not a new database.
- **Cheap to run.** At Gnani's list prices (₹20 per audio hour, ₹18 per 10,000 characters), we estimate about ₹3 for a two-minute call. Repeated prompts are cached, and Evon is called only when a turn has free text.
- **Any phone.** One web page, no app and no framework. If the signal drops, the claim so far stays on the phone and resumes on reconnect. Speech itself needs a connection.

## Run it

```
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt
copy .env.example .env      # add your Gnani key
.venv/Scripts/python -m uvicorn server.app:app --port 8000
.venv/Scripts/python -m pytest
```

Without a key the typed box still runs the full conversation.

## Host it

`render.yaml` sets it up on Render: New > Blueprint, pick this repo, and enter `GNANI_API_KEY` and `COMPANY_CODE` when asked. Render's HTTPS address is what lets a phone use its microphone.

The free plan sleeps when idle, so the first visit is slow. Its disk is not kept: a restart clears filed claims and the day's credit count, and only the marked sample claims come back. A paid disk or a hosted database fixes that.

## Limits

- Pakka replies in ten languages. Its fixed lines were drafted with Evon and corrected by hand, **not yet checked by native speakers**. In a live voice check with synthetic voices, it read the injury answer right in 18 of 18 tries across nine languages, and the plate in 8 of 9. Plate letters are not read from the word-for-word hearing in Tamil script, where P and B share a letter.
- Filed claims (`/api/claims`) need `SURVEYOR_TOKEN`, sent as `X-Surveyor-Token`. With no token set, nobody can read them.
- Injury words outside Hindi and English have not been checked by native speakers.
- Our check digit works because we designed the synthetic policy format. A real insurer's format may have none; the cross-match and read-back still apply.
- Odia is not supported by Prisma or Timbre.

## Rules we follow

Synthetic policies, vehicles and people only: plates are random, not looked up. The agent says nothing about approval, amount or fault. Reused code (the plate grammar from a team member's earlier project) is listed in [PRIOR_WORK.md](PRIOR_WORK.md). Built with AI assistance.
