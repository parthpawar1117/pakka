# Handoff

State as of Sat 12 Dec 2026, evening IST. Read [README.md](README.md) first for what Pakka is and how to run it.

**Deadline: Sun 13 Dec 2026, 12:00 PM IST.** HackOdisha 6.0, Gnani PS2 (voice claim intake). Aim to submit by 11:30.

## Where it stands

| Part | State |
|---|---|
| Claim conversation, ID checks, corrections, injury gate | Works in typed mode. 214 tests pass, Hindi in Devanagari included |
| Speed | Reply text about 0.5 s after release, stored speech 0.1 s later (was 6.4 s). Prisma sessions stay open; Evon runs after the reply |
| Company desk (`company/`, page `/company/`) | Works end to end. Access code is `COMPANY_CODE`, or the one in `data/company_code.txt` if unset |
| Hosting | Live on Render free plan: https://pakka-6yki.onrender.com. Deploys from `feat/pakka`. A push restarts it and clears filed claims |
| Phone page | Checked in headless Edge at 360 px: correction, reload and resume, 1,024-byte audio frames |
| Prisma, Evon, Timbre (`pakka/gnani.py`) | All three work live. Prisma takes one language per session, and its `model` header is accepted but not checked |
| Noise test | Run at 10, 5 and 0 dB on the 30 dev calls. Numbers in README |
| Hosting, Prune digest, video, Devfolio form | Not started |

The audio results use synthetic voices and the dev calls we tuned on. Say so when quoting them.

## Do next, in order

1. **Key.** Copy `.env.example` to `.env` and add a Gnani key. Never commit it.
2. **Smoke test** (under 1 credit): `python eval/run_audio.py --limit 3 --yes`. Read `heard` in `eval/results_dev.json`.
3. **Fix what breaks.** Likely suspects:
   - Prisma may return plate letters in Kannada, Tamil or another script. `spoken.py` reads only Latin and Devanagari.
   - `hi-en` as the Timbre language, the JSON `keyterms` header and the voice names come from the docs, unconfirmed.
   - If transcripts come back empty, the server log shows Prisma's error text.
4. **Noise test** (about 8 credits): `python eval/run_audio.py --snr 10,5,0 --yes`. Put the real numbers in the README, failures included.
5. **Replies in the caller's language.** They are Hinglish only, and judges may test any Prisma language. Prompts live in `pakka/claim.py`.
6. **Host it** somewhere that keeps WebSockets open (Render or Railway, not Vercel functions). The mic needs HTTPS.
7. **Prune track ($925):** an English surveyor digest of filed claims, off the voice path. Ask the Gnani mentors first, because the brief says "Gnani API Platform only".
8. **Held-out run, once:** add `--holdout`. Then the video and the Devfolio form.

## Rules that must not break

- The language model never writes a policy or vehicle number.
- Anyone hurt: say call 112 and pause the claim. When unsure, treat it as an injury.
- Nothing about approval, amount or fault. Synthetic data only. No Agent Builder.
- Do not edit `eval/calls.json` or look at held-out calls before the final run.
- Declare the reused plate code on the Devfolio form too, not only in [PRIOR_WORK.md](PRIOR_WORK.md).

## Limits to plan around

- Evon free tier: 1 request a second, 100,000 tokens a day. `needs_model()` already skips turns that don't need it.
- Timbre replies are cached in `data/tts/` (not in git), so a fresh host pays for each prompt once.
- Filed claims go to `data/claims.jsonl`. `/api/claims` needs `SURVEYOR_TOKEN`; set it as a secret on the host.

## Open questions

- Anton agreed on 12 Dec to the plate code being published. Keep the screenshot of the message.
- Organisers: do judges read our sample policy numbers or invent their own? Can one project win several tracks?
- The repo is private. Judges will need access at submission.
