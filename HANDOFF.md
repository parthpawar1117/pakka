# Handoff

State as of Sat 12 Dec 2026, evening IST. Read [README.md](README.md) first for what Pakka is and how to run it.

**Deadline: Sun 13 Dec 2026, 12:00 PM IST.** HackOdisha 6.0, Gnani PS2 (voice claim intake). Aim to submit by 11:30.

## Where it stands

| Part | State |
|---|---|
| Claim conversation, ID checks, corrections, injury gate | Works in typed mode. 94 tests pass |
| Phone page | Checked in headless Edge at 360 px: correction, reload and resume, 1,024-byte audio frames |
| Prisma, Evon, Timbre (`pakka/gnani.py`) | Written from the docs. **Never run against the live API** |
| Noise test (`eval/run_audio.py`) | Written, **not run** |
| Hosting, Prune digest, video, Devfolio form | Not started |

The only eval result is text level (30 dev calls, perfect transcripts, all correct). It says nothing about hearing. Do not quote it as voice accuracy.

## Do next, in order

1. **Key.** Copy `.env.example` to `.env` and add a Gnani key. Never commit it.
2. **Smoke test** (under 1 credit): `python eval/run_audio.py --limit 3 --yes`. Read `heard` in `eval/results_dev.json`.
3. **Fix what breaks.** Likely suspects:
   - Prisma may return plate letters in Kannada, Tamil or another script. `spoken.py` reads only Latin and Devanagari.
   - `hi-en` as the Timbre language, the JSON `keyterms` header and the voice names come from the docs, unconfirmed.
   - `SttSession` hides the text of Prisma error messages. Log it first if transcripts come back empty.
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
- Filed claims go to `data/claims.jsonl`. `/api/claims` shows them **without a login**: protect it before hosting publicly.

## Open questions

- Anton: is it OK to publish the plate code? `Antxnrx/gujrathack` has no licence.
- Organisers: do judges read our sample policy numbers or invent their own? Can one project win several tracks?
- The repo is private. Judges will need access at submission.
