---
name: frame-review
description: Review a rendered Revideo explainer before anyone sees it - pull stills at the plan's QA times and a contact sheet from the MP4 (scripts/stills.mjs), screen it for full-frame flashes, look at every still for legibility, text hold, margins, the right state at each beat and continuity across cuts, write P0/P1/P2 notes, fix, pick the poster, and leave checks.md with what was measured and what was only looked at. Use on every draft that is shown and on every final file before hand-over.
---

# Frame review

A render that passes its numbers can still be wrong: a label off by one box, a line that disappears before it can be read, a fallback font on the first frame. This skill looks at the file the owner will get, not at the code, and says plainly what was measured and what was only looked at.

How far each step is proven: the stills, contact sheet and flash screen come from `scripts/stills.mjs`, run on our sample render and on two synthetic clips (a 5-per-second black and white alternation was reported as 5 flashes in a second; a still grey clip as 0). The flash limit is WCAG 2.2 success criterion 2.3.1, cited by number; the screen is a whole-frame approximation, not the criterion's area test. Checking by decoded frames rather than file hashes follows the VCR guide (sources at the end).

**Route:** request → explainer-plan → scene-code → narration-sync (only with a voice) → headless-render → **frame-review** → hand-over.
Before this skill: files in `out/` that passed `check-render.mjs`. After it: the owner, or back to `scene-code` with the notes.

## When to use

- Every draft before it is shown, every final file before hand-over, every series item (all of them, or a sample of at least three plus the longest value, our working default).

## Inputs

- The MP4, its `check-render.mjs` output, `PLAN.md` with the QA times and what each must show.
- For a port: the owner's reference stills or description.

## Rules

- **Look at the file, not the code.** Stills come from the decoded MP4.
- **Images stay small.** Stills at most 800 px on the long side (the script's default); they stay on this machine.
- **Notes are ranked, not scored:** P0 wrong or unreadable (a wrong number, a claim the material does not make, a fallback font, text cut off, a flash breach), P1 weak (a line held too short, an empty poster, a cramped margin), P2 polish.
- **Say what was measured and what was only looked at.** Size, frames, codec, fast start, flashes and audio levels are measured; legibility, layout and colour were looked at; motion between stills was not seen. You cannot watch a video as a person does: ask the owner to watch it once.
- **New files only.** The script refuses to overwrite a still; a second pass gets a new `--out-dir`.

## Steps

1. **Pull the stills:** `DISABLE_TELEMETRY=true node <skill>/scripts/stills.mjs out/<name>.mp4 --at <QA times>,last --sheet` (default `--out-dir out/review`). Add a still one frame after each narration cue: Revideo shows a change timed for t seconds on frame t x fps - 1 (measured).
2. **Read the flash line.** `FLASH` is a P0: lower the contrast of the change or slow it, then render again.
3. **Look at each still once per question:**
   - the state matches the plan's row (the right box, number, line of code, label);
   - every word is readable at the delivered size, nothing touches the frame edge (our working default: keep text 5% in from each edge);
   - frame 0 shows the real font and a picture worth a thumbnail;
   - colours keep their roles (one accent, and it marks the same thing every time);
   - at a scene cut, the object that continues sits where it was.
4. **Text hold:** for each line, the seconds between its arrival and its departure in the scene constants are at least 0.5 s plus 0.3 s a word (our working default), the last line at least 2 s.
5. **Write notes** as P0/P1/P2 with the time and the fix; fix every P0 and the P1s the owner would notice, then render again (`headless-render`) and pull a new set of stills into a new folder.
6. **Poster:** pick the still that tells the story (often the payoff); export it with `DISABLE_TELEMETRY=true node <skill>/scripts/stills.mjs --at <t> --max <size> --out-dir out/poster --no-flash` at the size the owner needs.
7. **Write `out/checks.md`:** versions, the exporter and why, the `check-render.mjs` output, the flash line, the table of QA times with expected and seen, the notes and what was fixed, the poster, what was measured and what was only looked at, the licence list for fonts and media, and «nothing was published or uploaded».

## Do not promise

- That the video is free of every seizure risk: the screen checks whole-frame flashes only; small flashing areas and saturated red need a person's eye.
- That the motion between stills is smooth: stills do not show it; the owner watches once.
- How a platform will compress, crop or rank the file.

## Artefacts

- `out/review/` (stills and the contact sheet), the poster, `out/checks.md`.

## Hand-over

- **To the owner:** the MP4 files, the poster, the project source (without `node_modules`, with `package-lock.json`), `PLAN.md`, `out/checks.md` and the licence list. The owner watches once and publishes; nothing is uploaded by this employee.
- **To `scene-code`:** the ranked notes.
- **To the video editor:** cuts with other footage, captions burned in, loudness and platform versions.

## Sources

- VCR toolkit guide `revideo`, Copyright 2026 Conor Luddy, Apache-2.0 (NOTICE: «VCR / Copyright 2026 Conor Luddy / https://github.com/conorluddy/vcr / VCR original software and documentation are licensed under the Apache License, Version 2.0.»). Modified by harnsy: «check by ffprobe facts and decoded frames, not by file hash» retold.
- Facts only: W3C WAI, Understanding WCAG 2.2 success criterion 2.3.1 Three Flashes or Below Threshold (ideas only, cited by number); FFmpeg documentation (select, scale, tile filters); our own sample render.
- This employee is a harnsy product, not an official Revideo or Motion Canvas product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
