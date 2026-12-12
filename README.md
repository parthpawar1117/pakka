# Pakka

**The roadside claim agent that makes every number prove itself before it is filed.**

After an accident you hold one button and talk. Pakka fills in the motor claim, and a policy or vehicle number is filed only after it passes three independent checks. HackOdisha 6.0, Gnani PS2.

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
hold to talk → 16 kHz PCM → server → Prisma v3.0 (realtime)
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

**Results so far.** Text level, 30 development calls, perfect transcripts: plates 22/22, policies 11/11, injury 30/30. This tests the logic, not the hearing. The audio test (`eval/run_audio.py`: Timbre voices, traffic noise at 10, 5 and 0 dB, Prisma) has **not been run yet**. The 40 calls were frozen in git before tuning, and 10 are held out.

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

## Limits

- Replies are in Hinglish only, whichever language the caller uses. Hindi is understood in Roman or Devanagari script; plate letters in other scripts are not read yet.
- Filed claims (`/api/claims`) need `SURVEYOR_TOKEN`, sent as `X-Surveyor-Token`. With no token set, nobody can read them.
- Injury words outside Hindi and English have not been checked by native speakers.
- Our check digit works because we designed the synthetic policy format. A real insurer's format may have none; the cross-match and read-back still apply.
- Odia is not supported by Prisma or Timbre.

## Rules we follow

Synthetic policies, vehicles and people only: plates are random, not looked up. The agent says nothing about approval, amount or fault. Reused code (the plate grammar from a team member's earlier project) is listed in [PRIOR_WORK.md](PRIOR_WORK.md). Built with AI assistance.
