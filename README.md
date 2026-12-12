# Pakka

A roadside voice agent that takes a motor insurance claim with no typing, and never files a wrong policy or vehicle number.

Built at HackOdisha 6.0 (12–13 Dec 2026) for Gnani PS2: Voice claim intake after a road accident.

## Rules we follow

- **Gnani API Platform only** for the voice path: Prisma v3.0 (STT), Evon v3.5 (LLM), Timbre v3.0 (TTS). No Agent Builder.
- **Synthetic data only.** Every policy, vehicle number and name in this repo is invented. No real registrations or personal details.
- **Injury comes first.** If anyone is hurt, the agent tells the caller to call 112 and pauses the claim.
- **No promises.** The agent never comments on approval, amount or fault.
- **Prior work is disclosed** below, per the Devfolio Code of Conduct.

## Prior work (disclosed)

See [PRIOR_WORK.md](PRIOR_WORK.md).
