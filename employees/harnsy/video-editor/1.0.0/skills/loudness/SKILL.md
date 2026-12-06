---
name: loudness
description: Measure loudness to EBU R128 (integrated LUFS, true peak, loudness range), match the levels of the clips in an edit, and normalise a video's sound to a target in two passes of FFmpeg's loudnorm, reporting the measured values before and after. Use after the edit master is joined and before platform files are rendered, or when someone asks why a video is too quiet or too loud.
---

# Loudness

Platforms and players turn loud videos down and leave quiet ones quiet, so a video mixed at the wrong level sounds weak next to others or distorts. This skill measures the sound the way loudness standards do (EBU R128: LUFS, true peak in dBTP, loudness range in LU), evens out the clips, and brings the whole edit to one target with one clean gain.

**Route:** request → edit-plan → cut-and-join → captions-burn → **loudness** → deliver → hand-over.
Before this skill: `cut-and-join` (the edit master and its marks file). After it: `deliver`, which renders every platform file from the normalised master and measures each again.

## When to use

- An edit master is joined and its sound must reach the job's target.
- Clips from different sources sound at different levels.
- Someone asks why a video is quiet, loud or distorted: measure first.

## Inputs

- The edit master and its marks file.
- The target from the job file. Working defaults: -14 LUFS integrated with a -1.5 dBTP ceiling for social and streaming players; -16 LUFS (common podcast and web practice); -23 LUFS / -1 dBTP for EBU R128 broadcast. Platforms change their guidance: read the platform's current page and use what it says.
- Tools: ffmpeg and ffprobe; Python 3.

## Steps

1. **Segments:** `python3 scripts/loudness.py segments work/<name>.edit.mov --marks work/<name>.edit.mov.marks.json`.
   Each clip's level and the gain that matches it to the middle clip. When clips differ by more than about 2 LU, put that `gain_db` on the clip in the job file and join again (`cut-and-join`). A gain above about +12 dB lifts the noise too: tell the owner and ask for a better source instead.
2. **Normalise:** `python3 scripts/loudness.py normalize work/<name>.edit.mov work/<name>.loud.mov --target -14 --tp -1.5 --json work/loudness.json`.
   Pass 1 measures; pass 2 applies one linear gain from those numbers; the result is measured again. The video stream is copied untouched.
3. **Read the mode line.** `mode linear` is one clean gain. `mode dynamic` means the target cannot be reached with one gain within the true peak or loudness range limits, so loudnorm compressed and limited the sound. Tell the owner and offer a lower target (for example -16 LUFS) for a clean gain; do not hide it.
4. **Read the result line:** integrated within 1 LU of the target, true peak at or below the ceiling, no clipped samples. Long silences (2 s or more) are listed: check each is meant.
5. **Ask a person to listen once** on a phone speaker and on headphones. You measure; you cannot hear.

## Checks

- Result line: integrated `ok`, true peak `ok`, clipped samples 0.
- `mode linear`, or the owner agreed to dynamic.
- Each delivered file measured again in `deliver` (AAC encoding can raise the true peak slightly; the -1.5 dBTP default leaves room for it).

## Artefacts

- `work/<name>.loud.mov` (normalised master), `work/loudness.json` (before, after, mode, target).

## Hand-over

- **To deliver:** the normalised master.
- **To the owner:** the before and after numbers, the mode, and any clip that was too quiet to fix well. Nothing is published or uploaded by this skill.
- **To the sound source** (the motion video maker's voice-over, the person who recorded): a clip with clipping or noise is a re-record or re-render request.

## Tools

`scripts/loudness.py` with the commands `measure`, `segments` and `normalize`.

### Requirements

```sh
ffmpeg -hide_banner -filters | grep -E " (loudnorm|ebur128) "
python3 --version          # Python 3.9 or newer, standard library only
```

### Example

```sh
python3 scripts/loudness.py segments work/spring-teaser.edit.mov --marks work/spring-teaser.edit.mov.marks.json
python3 scripts/loudness.py normalize work/spring-teaser.edit.mov work/spring-teaser.loud.mov \
  --target -14 --tp -1.5 --json work/loudness.json
python3 scripts/loudness.py measure out/*.mp4 --target -14 --tp -1.5
```

Exit codes: 0 ok, 1 off target or error.

## Sources

- JosiahSiegel/claude-plugin-marketplace, plugins `ffmpeg-core` (skill `ffmpeg-audio-processing`: two-pass loudnorm, loudness standards) and `ffmpeg-social-video` (platform loudness notes), MIT, © 2025 Josiah Siegel: adapted in our own words.
- EBU R 128 and EBU Tech 3341/3342: definitions and the -23 LUFS broadcast target, facts only.
- FFmpeg documentation (LGPL-2.1+), filters `loudnorm` and `ebur128`: option names as facts only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
