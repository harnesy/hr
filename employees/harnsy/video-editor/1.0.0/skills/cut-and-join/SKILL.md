---
name: cut-and-join
description: Cut the segments of an approved edit job out of their source files and join them into one frame-accurate edit master on a common frame size, frame rate and sound format, from the shell (FFmpeg) or from Python (MoviePy). Use after the edit plan is approved, and again whenever the cut list or a clip's gain changes.
---

# Cut and join

One run makes the edit master: every segment cut on its exact frame, brought to one frame size, one frame rate and one sound format, and joined in order. Every later version (vertical, square, landscape) is made from this master, so it is kept near-lossless.

**Route:** request → edit-plan → **cut-and-join** → captions-burn → loudness → deliver → hand-over.
Before this skill: `edit-plan` (an approved job file that passes `plan.py check`). After it: `captions-burn` (lint against the cuts), then `loudness`.

## When to use

- The job file is approved and the master must be made.
- The owner moved a cut, swapped a clip, or the loudness step asked for a clip's `gain_db`.

## Inputs

- The approved job file and the source files it names.
- Tools: ffmpeg and ffprobe with libx264; Python 3. For `--engine moviepy`: MoviePy 2 (`pip install moviepy`) in a virtual environment.

## Steps

1. **Join:** `python3 scripts/join.py job.json --out work/<name>.edit.mov`.
   Each segment is re-encoded, so the cut lands on the frame the plan names whatever the source's keyframes are. Segments are fitted inside the canvas with black bars where the shape differs; reframing for each platform happens later in `deliver`, from this master.
   Sound: 48 kHz stereo; a source without sound gets silence of the right length; a 10 ms fade at each end of every segment stops clicks at the cuts (`--afade 0` turns it off).
2. **Read the result line.** `ok` means the measured length is within one frame of the plan. `OFF` means a source is shorter than its out point or has broken timestamps: check the source with ffprobe, fix the job, join again.
3. **Look at the cuts.** Extract the frames on each side of every cut (the times are in `<out>.marks.json`) and check that the first and last frame of each segment are the ones the plan names.
4. **Python pipeline:** when the owner's tooling is Python, the same edit runs through MoviePy: `python3 scripts/join.py job.json --out work/<name>.edit.mov --engine moviepy`. Same canvas, gains, fades and output format; slower.
5. **Levels between clips:** after the join, run `loudness.py segments` (loudness skill). When segments differ by more than about 2 LU, put the suggested `gain_db` on those clips in the job file and join again, before the whole edit is normalised.

## Checks

- The result line says `ok`.
- First and last frame of each segment match the plan.
- No click or gap at a cut when played (ask the owner to listen once; you measure, a person listens).
- The master is H.264 near-lossless (CRF 16) with PCM sound in a `.mov`; keep it out of anything published.

## Artefacts

- `work/<name>.edit.mov` (the edit master), `work/<name>.edit.mov.marks.json` (cuts and each segment's place in the edit).

## Hand-over

- **To captions-burn:** the marks file, so captions can be checked against the cuts.
- **To loudness:** the edit master.
- **To the owner:** the cut times and anything that changed from the plan. Nothing is published or uploaded by this skill.

## Tools

`scripts/join.py` cuts and joins in one ffmpeg run (or through MoviePy), writes the marks file and checks the length.

### Requirements

```sh
ffmpeg -version | head -1
ffmpeg -hide_banner -encoders | grep libx264
python3 --version                       # Python 3.9 or newer
python3 -m venv .venv && .venv/bin/pip install moviepy   # only for --engine moviepy
```

libx264 needs a GPL build of FFmpeg. Encoding with it is fine; the GPL's terms apply only if someone redistributes that ffmpeg binary, which this employee never does. Licensing for distributing H.264 video is a question for the owner's lawyer.

### Example

Continues from `../edit-plan/SKILL.md` («Tools»):

```sh
python3 scripts/join.py job.json --out work/spring-teaser.edit.mov
.venv/bin/python scripts/join.py job.json --out work/spring-teaser.edit.mov --engine moviepy
```

Exit codes: 0 ok, 1 error, 3 length `OFF`.

### Why re-encode every segment

A stream copy (`-c copy`) starts a segment on the keyframe at or before the cut, which can be seconds early, and joins only sources with the same codec settings. A re-encode costs a little time and is exact. Copy only when the owner asks for a lossless cut and `keyframes.py` says `copy ok` for every in point.

## Sources

- digitalsamba/agent-video-toolkit, skills `ffmpeg` (trimming with re-encode, concatenation, even frame sizes, faststart) and `moviepy` (MoviePy 2 composition in a single Python file), MIT, © 2024 Digital Samba: adapted in our own words.
- JosiahSiegel/claude-plugin-marketplace, plugins `ffmpeg-core` (filter graphs, concat) and `ffmpeg-python` (calling FFmpeg from Python), MIT, © 2025 Josiah Siegel: ideas adapted.
- MoviePy (MIT) and FFmpeg documentation (LGPL-2.1+): function, option and filter names as facts only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
