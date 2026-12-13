<div align="center">

<img src="docs/logo.png" width="112" alt="Pakka logo: a number plate with a tick">

# Pakka

**The roadside voice agent that makes every number prove itself before it is filed**

[![Live demo](https://img.shields.io/badge/Live_demo-open-0f5f43?style=for-the-badge)](https://pakka-6yki.onrender.com)
[![Watch the video](https://img.shields.io/badge/Demo_video-3_min-c8141f?style=for-the-badge&logo=youtube&logoColor=white)](https://youtu.be/aA0iYPxSH-0)
[![Devfolio](https://img.shields.io/badge/Devfolio-project-3770ff?style=for-the-badge)](https://devfolio.co/projects/pakka-2080)

HackOdisha 6.0 · Gnani Problem Statement 2 · Ten languages · No app to install

<a href="https://youtu.be/aA0iYPxSH-0"><img src="docs/video.png" width="720" alt="Watch the demo: One misheard letter. Someone else's car."></a>

**[▶ Watch the demo](https://youtu.be/aA0iYPxSH-0)**

</div>

> You have just been hit. Trucks are going past, your hands are shaking, and the claim form wants an eleven-character policy number. You hold one button and say it out loud. One misheard letter, and the claim is on someone else's car.

| 0 of 56 | 20 of 32 | 10 | 0 |
|:---:|:---:|:---:|:---:|
| wrong plates accepted without a read-back, on unseen calls | plates right on the first try in the latest unseen run. Otherwise, it asks | languages, mixed with English | AI models allowed to write a policy or vehicle number |

Tested with synthetic voices and added traffic noise. [How we measured it](#results), and [what doesn't work yet](#what-doesnt-work-yet).

## See it

| | |
|:---:|:---:|
| ![Policy and vehicle number heard and matched](docs/numbers-checked.jpg) | ![The claim pauses and shows Call 112](docs/injury-first.jpg) |
| **Every number is checked.** Heard twice, then matched to the policy | **Injury comes first.** The claim pauses and shows Call 112 |
| ![Claims desk with the checks behind each number](docs/claims-desk.jpg) | ![Plate photo beside the number Pakka heard](docs/photos.jpg) |
| **Staff see why.** The checks behind each number, on the insurer's desk | **Heard next to seen.** A person compares the plate with the photo |

**Try it yourself:** open the [caller page](https://pakka-6yki.onrender.com) and read out one of the demo policies listed there. The claim appears on the [insurer's desk](https://pakka-6yki.onrender.com/company/), which needs the access code in our submission. The site sleeps when idle, so the first visit can take a minute.

## Who it's for

**The driver at the roadside,** who may mix Hindi or another Indian language with English and has no desk, no quiet and no patience for a form. India recorded [4,80,583 road accidents and 4,62,825 injuries in 2023](https://www.theweek.in/wire-updates/business/2025/08/28/del82-biz-road-accidents-report.html) (road ministry report, via PTI).

**The claims desk,** which today has to find out for itself whether the number it was given is right.

## Why now

Gnani's Prisma v3.0 speech model was [announced on 29 October 2026](https://analyticsindiamag.com/ai-news/gnani-ai-launches-prisma-v30-speech-recognition-model-for-10-languages) with ten languages. Its realtime API can return the same speech as digits or word for word. **We run both at once and treat a disagreement as a warning.** That is the idea Pakka is built on.

## Evidence, stated plainly

We have no real users and no insurer. The callers in our tests are synthetic voices with synthetic traffic noise, so real callers will be harder. What we do have:

- 56 test calls played through the live Gnani API: 30 to develop on, 10 held out from the start, and 16 more frozen before we fixed the parser
- Every transcript from those runs saved in `eval/`, including the run that went badly
- 237 automated tests, and a live site you can try to break

## Results

### Calls we had never tuned on

| Unseen set, run once | Wrong plate accepted without a read-back | Plate right on the first try |
|---|---|---|
| First: 8 plates, 3 noise levels, original parser | **0 of 24** | **6 of 24** |
| Second: 16 plates, 2 noise levels, after the fix | **0 of 32** | **20 of 32** (original parser: 17) |

**Together: 0 wrong plates accepted without a read-back in 56 hearings** (95% interval 0% to 6%). The second set was right first time in 63% (45% to 77%). These are 24 different plates heard at several noise levels, so the hearings are not fully independent and the true ranges are wider.

**The first run was safe but annoying.** It would have made most callers repeat themselves. Every plate in it was spelled by a word ("Q jaise Queen"), and none of our development calls were. We [published that result](https://github.com/parthpawar1117/pakka/commit/e60c0f9), [froze a second set](https://github.com/parthpawar1117/pakka/commit/bebc494), [fixed the parser](https://github.com/parthpawar1117/pakka/commit/93aa9f1), then [ran once](https://github.com/parthpawar1117/pakka/commit/1b956d5). The second set mixes four speaking styles and is easier, so the fair comparison is 17 to 20, not 6 to 20.

### Development calls, as noise rises

| Noise (SNR) | Plates wrong, digit transcript alone | Plates wrong and not questioned at once, Pakka | Policy numbers right | Injuries missed |
|---|---|---|---|---|
| 10 dB | 5 of 22 | **0 of 22** | 11 of 11 | 0 |
| 5 dB | 4 of 22 | **0 of 22** | 10 of 11, 1 not heard | 0 |
| 0 dB, noise as loud as the voice | 6 of 22 | **1 of 22** | 10 of 11, 1 not heard | 0 |

We tuned on these. The one miss at 0 dB would still be read back before filing. The price of safety is more questions: both hearings agreed on only 12, 9 and 5 of the 22 plates.

### Two times it was wrong, and what caught it

- **A legal but wrong plate.** The caller said "double teen ek shunya" (3310). The digit transcript said 2210, a valid registration that no format check can catch. The word-for-word hearing had it right.
- **A wrong policy number.** In held-out call `c28` at 0 dB, `PK763679487` was heard as `PK773679497`. The check digit failed and Pakka asked for it again.

**Check it free, without a key:** `python eval/show.py results_holdout.json` (or `results_fresh.json`). It re-scores the saved transcripts with today's parser, so first-try counts come out higher than the table, which shows what happened on the day.

## What it does

**For the caller.** The first question is whether anyone is hurt. If yes, the claim pauses and the page offers Call 112. Then Pakka asks for the policy, vehicle, time, place, damage and other vehicle, and reads it all back. Say "nahi, MX nahi, MK" and only those letters change.

**A number has to pass:**

| Check | What it catches |
|---|---|
| **Two hearings** | The digit and word-for-word transcripts disagree, and the policy cannot settle it |
| **Grammar and check digit** | A plate that is not a legal registration; any single wrong digit in a policy number |
| **Cross-match** | A legal plate that is not the vehicle on that policy |
| **Read-back** | Whatever is left, caught by the caller |

**No AI model is allowed to write a policy or vehicle number.** One that still cannot be verified is kept and marked *unverified* for staff. Pakka never blocks a caller and never hides doubt.

**For the insurer.** The claim opens by itself on the claims desk, with an injury flag, the conversation, and **why each number can be trusted**. The desk suggests the least busy surveyor who speaks the caller's language. Staff choose, and the caller's phone shows the surveyor and says one has been assigned. The caller can add a plate photo, which a person compares with the number Pakka heard.

There is no approve button. That is a person's decision, outside this tool.

## How it differs

Voice claim intake already exists. [Sarvam's claims agent](https://www.sarvam.ai/voice-agents/claims-intake-fnol) "looks up the policy from the policy number, vehicle registration or registered mobile number" and reads a summary back (its page, updated 30 October 2026). It is a commercial product; ours is a hackathon build.

**What we add is doubt.** Pakka compares two hearings of the same speech, asks at once when they differ, and passes the evidence for each number on to the person handling the claim. We did not find either described on that page. We have not tested the two side by side.

## How it uses Gnani

API Platform only, no Agent Builder. All calls are in [`pakka/gnani.py`](pakka/gnani.py).

| Product | Use |
|---|---|
| **Prisma v3.0, realtime, twice per turn** | `TwoHearings` streams the same audio to a `transcribe` and a `verbatim` session. Both stay open between turns, and a dropped one replays the turn. Car parts and spelling words go in as key terms |
| **Evon v3.5** | `evon_extract` reads place, damage and other vehicle from free speech into a strict JSON schema. It is a second opinion on injury and can only raise the alarm. It is told never to output policy or vehicle numbers, and has no field for them |
| **Timbre v3.0** | `speak` voices questions and read-backs in ten languages. Each sentence is bought once, then cached |

**For the Gnani team, from building on it:**
- Return both formats from one realtime session. We pay for and keep open two connections to get them.
- Accept more than one language in a realtime session. Roadside speech mixes them, and the live socket refused our list.

## Architecture

```mermaid
flowchart LR
  A[Hold to talk] --> B[Prisma: digits]
  A --> C[Prisma: word for word]
  B --> D{Anyone hurt?}
  C --> D
  D -- yes --> E[Pause, Call 112]
  D -- no --> F[Read the numbers]
  F --> G[Check digit]
  G --> H[Match with policy]
  H --> I[Timbre reads it back]
  I --> J[Filed]
  J --> K[Insurer's desk]
  A -.-> L[Evon: place, damage, other vehicle]
  L -.-> I
```

| Part | File |
|---|---|
| Spoken IDs: letter names, Hindi and English digits, "double five", city spelling | [`pakka/spoken.py`](pakka/spoken.py) |
| Check digit and cross-match | [`pakka/policy.py`](pakka/policy.py) |
| Injury gate and no-promise filter | [`pakka/safety.py`](pakka/safety.py) |
| Conversation and corrections | [`pakka/claim.py`](pakka/claim.py) |
| Delivery: a claim waits until the insurer confirms it, and a resend cannot create a second case | [`pakka/deliver.py`](pakka/deliver.py) |
| Demo insurer, **Suraksha Motor (Demo)** | [`company/`](company/) |

Python, FastAPI, WebSockets, SQLite and one plain HTML page per side. No front-end framework.

## Could an insurer use it?

- **They already hold the data.** A motor policy names the vehicle it covers, so the cross-match is one lookup.
- **The insurer is replaceable.** A real one changes `COMPANY_URL` and accepts the same claim at its own address.
- **It is cheap to run.** At Gnani's list prices (₹20 per audio hour, ₹18 per 10,000 characters), we estimate about ₹3 for a two-minute call.
- **No app to install.** It is one web page. If the signal drops, the claim so far stays on the phone and resumes on reconnect. Speech itself needs a connection.

## What doesn't work yet

- **Not tested on real callers.** Synthetic voices and synthetic noise only.
- **It asks too often.** In our last unseen run, 12 of 32 plates were not right on the first try.
- **Wording is not checked by native speakers.** The fixed lines were drafted with AI and corrected by hand. Injury words outside Hindi and English are unchecked too.
- **Our check digit is our own.** We designed the synthetic policy format. A real insurer's may have none; the other three checks still apply.
- **No AI reads the photos.** The sample pictures are drawn from the number in the claim, so they always match and prove nothing about accuracy.
- **Tamil plate letters** are not taken from the word-for-word hearing, because P and B share a letter in that script.
- **No Odia.** Prisma v3.0's ten languages do not include it.
- **The free host forgets.** A restart clears filed claims. A paid disk or hosted database fixes that.

## Run it

```
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt
copy .env.example .env      # add your Gnani key
.venv/Scripts/python -m uvicorn server.app:app --port 8000
.venv/Scripts/python -m pytest
```

Without a key, the typed box still runs the full conversation. Filed claims at `/api/claims` need `SURVEYOR_TOKEN`; with none set, nobody can read them.

**Host it:** on Render, choose New > Blueprint, pick this repo, and enter `GNANI_API_KEY` and `COMPANY_CODE`. A phone needs the HTTPS address to use its microphone.

## Built during HackOdisha 6.0

The git history starts on 12 December 2026. Two files (about 530 lines, the number-plate grammar) come from a team member's September 2026 project, used with permission and listed in [PRIOR_WORK.md](PRIOR_WORK.md). Everything else was built here, with AI assistance.

All policies, people and surveyors are made up, and plates are random, not looked up. The agent says nothing about approval, amount or fault.
