---
name: take-review
description: Review every generated take before it is used - length, size, audio, black and frozen stretches, frames every second and a contact sheet - then check by eye for real people, logos, garbled text, artefacts and anything the shot must not show, and pick one take per shot. Use after generate downloads takes, and before rough-cut.
---

# Take review

**Route:** request → shot-prompts → cost-gate → generate → **take-review** → rough-cut → hand-over.
Before this skill: takes in `work/takes/` (from `generate`, or stand-ins from `rough-cut standin`). After it: `rough-cut`.

## When to use

- New takes arrived: review each one before asking for another take of the same shot.
- Before the rough cut: every shot needs a picked take that passed, or a reason it is dropped.

## Inputs

- `work/takes/` with each take's `.mp4` and its `.json` record; `shots.json`.
- Tools: Python 3, ffmpeg and ffprobe.

## Steps

1. **Scan:** `python3 scripts/review.py scan --takes work/takes --shots shots.json --out work/review`. Per take: length, frame size and rate, codec, audio; black stretches and frozen stretches; one frame every second plus the last at 640 px wide in `work/review/<take>/`; a contact sheet `work/review/<take>-sheet.jpg`; automatic flags against the shot list (length more than 0.5 s off, a different aspect, audio on a shot planned silent). These limits are our working defaults.
2. **Look at every contact sheet, then every frame** at full size, as images. Check, frame by frame:
   - `real_person`: no real or identifiable person, face, celebrity likeness or voice. A generated face that looks like someone real fails.
   - `logo_or_brand`: no logo, brand name, real product or packaging, no copyrighted character.
   - `text`: no garbled or unplanned text; planned text spelled right.
   - `artefacts`: no morphing, melting, extra fingers or limbs, flicker, warping, impossible physics that shows; no more than three flashes in any one second (WCAG 2.3.1) — a take that flashes more fails.
   - `prompt_match`: shows what the prompt asked for, with the planned camera and mood.
   - `does_not_show`: nothing from the shot's and the list's exclusions.
   - `continuity`: fits the shots next to it in light, colour and direction of movement.
3. **Listen** only through numbers: you cannot hear. If a take has audio, say so, and either plan to cut it silent or ask the owner to listen.
4. **Mark each take:** `python3 scripts/review.py mark work/review/review.json s1-t1 --pass all` or `--fail artefacts --note "the boat melts at 2 s"`. A failure in `real_person` or `logo_or_brand` means the take is never used, whatever the owner prefers; tell the owner and delete nothing (the take stays in `work/takes/`).
5. **Another take?** Only for a real failure, only within the takes the owner approved, after `cost-gate` shows room under the cap. Change the prompt to fix the cause; do not resend the same prompt hoping for luck.
6. **Pick:** `python3 scripts/review.py select work/review/review.json --pick s1=s1-t2 --pick s2=s2-t1 --drop s3="no clean take within the budget" --out work/selects.json`. It refuses a take with any check not passed or a hard flag.

## Checks

- Every take has a contact sheet you looked at and a manual verdict on all seven checks.
- Every shot in the list is picked or dropped with a reason.
- No picked take shows a real person, a logo or a brand.

## Artefacts

- `work/review/review.json`, `work/review/review.md` (the checklist with sheets), frames and sheets per take, `work/selects.json`.

## Hand-over

- **To rough-cut:** `work/selects.json`.
- **To the owner:** `work/review/review.md` with the sheets, when a shot has no clean take or a second take is needed.

## Tools

`scripts/review.py` scans takes with ffprobe and ffmpeg, records verdicts and writes the selection. It reads the takes and writes only into the review folder; it never edits, moves or deletes a take.

### Requirements

```sh
ffmpeg -version | head -1      # with the blackdetect, freezedetect and xstack filters
ffprobe -version | head -1
python3 --version              # 3.9 or newer
```

### Example

```sh
python3 scripts/review.py scan --takes work/takes --shots shots.json --out work/review
python3 scripts/review.py mark work/review/review.json s1-t1 --pass all
python3 scripts/review.py select work/review/review.json --pick s1=s1-t1 --out work/selects.json
```

Exit codes: 0 ok, 1 usage or tool error, 3 refused (a take not passed, a hard flag, a shot neither picked nor dropped).

## Sources

- Our own review procedure (harnsy).
- heygen-com/skills (MIT), ideas only: a frame check before anything is handed over.
- FFmpeg documentation (LGPL-2.1+), facts only: blackdetect, freezedetect, xstack.
- W3C WCAG 2.2, success criterion 2.3.1 Three Flashes or Below Threshold, cited by number.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
