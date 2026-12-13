# Prior work

Disclosed per the Devfolio Code of Conduct ("disclose such previous use and its extent with the submission").

## What was reused

| File | Source | Written | Change made here |
|---|---|---|---|
| `pakka/prior/rto.py` | [Antxnrx/gujrathack](https://github.com/Antxnrx/gujrathack) `ml/rto.py` @ `5c44ab60ae` | Sep 2026, Gujarat Police Innovation Challenge, by Anton, who is not on the Pakka team | Header comment only |
| `pakka/prior/plate_validator.py` | same repo, `ml/plate_validator.py` @ `5c44ab60ae` | same | Header comment and import path |

These files check that a string is a legal Indian registration (state code, RTO number, series, number) and repair camera OCR misreads. About 530 lines. They were written for number-plate photos, not speech.

## What was built during HackOdisha 6.0

Everything else: the spoken-number parser and speech confusion handling, the synthetic policy format and its check digit, the policy-to-vehicle cross-match, the claim state machine with read-back and one-field voice corrections, the injury gate and no-promise filter, the Gnani Prisma/Evon/Timbre pipeline, the web client, and the evaluation. The commit history from 12 Dec 2026 is the build log.

## Permission

The source repository has no licence. Anton, its owner, agreed on 12 Dec 2026 that these two files may be used and published in Pakka.
