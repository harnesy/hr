---
name: captions-burn
description: Check caption files (SRT or WebVTT) for line length, reading speed and timing against the cuts, convert between SRT and WebVTT, and burn captions into a video in a readable style inside the platform's safe area, with sidecar SRT and VTT files beside it. Use when an edit needs open captions for sound-off feeds, or caption files for players and uploads.
---

# Captions: check, convert, burn in

Most short videos are watched without sound, so the captions carry the message. Burned-in (open) captions are part of the picture and look the same everywhere; sidecar files (SRT, WebVTT) let players and platforms show, translate and index them. This skill makes both from one approved file.

**Route:** request → edit-plan → cut-and-join → **captions-burn** → loudness → deliver → hand-over.
Before this skill: `cut-and-join` (the edit master and its marks file). After it: `loudness`, then `deliver`, which burns the captions into every platform version through this skill's `ass` command.

## When to use

- An edit needs captions burned in (vertical shorts, feeds that start muted).
- Caption files must be checked, converted (SRT ↔ WebVTT) or re-timed after a cut moved.
- One file already at its final size needs captions burned in on its own (`burn`).

## Inputs

- The approved caption file, timed to the edit. The copywriter or editor owns the words; you time and lay them out.
- The marks file from `cut-and-join`.
- The platform's safe area (from `../deliver/scripts/presets.json`, after checking the platform's current page).
- A font whose licence allows use in video: DejaVu Sans and Noto Sans are open; a brand font only with its licence on record.
- Tools: Python 3; ffmpeg built with libass (`ffmpeg -filters | grep " ass "`); fc-match (fontconfig).

## Steps

1. **Lint:** `python3 scripts/captions.py lint captions.en.srt --video work/<name>.edit.mov --marks work/<name>.edit.mov.marks.json`.
   Our working defaults for short vertical video: at most 2 lines of 32 characters, at most 17 characters a second, 1 to 7 seconds per cue, no overlaps, no cue that crosses a cut by a sliver. Fix by shortening the text (ask the copywriter) or splitting the cue; never by squeezing the time.
2. **Compare with the picture.** A caption says only what the video shows or says. A product name, a number or a label on screen is written exactly as it appears.
3. **Sidecars:** `python3 scripts/captions.py convert captions.en.srt out/<name>.vtt` (and back). `deliver` writes them for every output on its own.
4. **Lay out for a frame:** `python3 scripts/captions.py ass captions.en.srt work/<name>.ass --preset vertical-9x16` prints where the caption block sits and warns when a line is wider than the safe area, the block is taller than a third of it, or the font is not installed (fontconfig would substitute another font).
5. **Burn one file:** `python3 scripts/captions.py burn <video> captions.en.srt out/<name>.mp4 --preset vertical-9x16`: the style file, the burned video (sound copied) and the sidecars. For platform versions use `deliver render`, which burns while it reframes, so the picture is encoded once.
6. **Look at a frame from every cue** at the size people will see it (a phone screen for vertical). White text on a half-transparent dark box reads on any picture; change it only for a reason.

## Readability rules

The numbers below are our working defaults for short vertical video, not limits from a cited source.

- At most 2 lines, about 32 characters per line on vertical video (up to about 42 on landscape).
- At most about 17 characters a second; at least 1 second on screen.
- Inside the safe area: platform buttons and descriptions cover the bottom and the right edge of vertical feeds.
- High contrast: a solid or half-transparent box behind the text.
- No flashing text; no word-by-word animation that cannot be read.
- Exact names, numbers and interface labels as they appear.

## Checks

- `lint` prints `ok`; `ass` prints no `WARNING`.
- Every cue is readable on a frame at the final size, inside the safe area.
- The sidecar files have the same cues and times as the burned captions.
- The font's licence allows video use.

## Artefacts

- `out/<name>.mp4` with burned captions, `out/<name>.srt`, `out/<name>.vtt`, `out/<name>.ass` (the style used).

## Hand-over

- **To deliver:** the approved caption file (named in the job file).
- **To the copywriter or editor:** any wording that had to change to fit, with the reason.
- **To the owner:** frames with captions for a look. Nothing is published or uploaded by this skill; the owner adds the sidecar file to the upload.

## Tools

`scripts/captions.py` with the commands `lint`, `convert`, `ass` and `burn`.

### Requirements

```sh
ffmpeg -hide_banner -filters | grep -E " (ass|subtitles) "
fc-match "DejaVu Sans"
python3 --version          # Python 3.9 or newer, standard library only
```

### Example

```sh
python3 scripts/captions.py lint captions.en.srt --video work/spring-teaser.edit.mov \
  --marks work/spring-teaser.edit.mov.marks.json
python3 scripts/captions.py ass captions.en.srt work/check.ass --preset vertical-9x16
python3 scripts/captions.py burn work/spring-teaser.loud.mov captions.en.srt out/teaser-16x9.mp4 --preset landscape-16x9
```

Exit codes: 0 ok, 1 problems or error.

## Sources

- JosiahSiegel/claude-plugin-marketplace, plugins `ffmpeg-core` (skill `ffmpeg-captions-subtitles`: burning SRT and ASS, styling, alignment) and `ffmpeg-social-video` (skill `viral-video-animated-captions`: mobile caption readability, safe zones), MIT, © 2025 Josiah Siegel: adapted in our own words.
- W3C WebVTT and the ASS (Advanced SubStation Alpha) format: format facts only.
- FFmpeg documentation (LGPL-2.1+), libass: filter and option names as facts only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
