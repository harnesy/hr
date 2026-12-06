---
name: deliver
description: Render platform-ready files from one edit master in a batch from the job file - vertical 9x16, square, portrait 4x5 and landscape 16x9, reframed by crop, pad or blurred fill, captions burned inside each format's safe area - then check every file with ffprobe and a loudness measurement and write a delivery report with a contact sheet. Use when the edit is approved and normalised and the files must go to the owner for upload.
---

# Deliver

One master, many files: each platform gets its frame shape, its safe area, sound at the agreed level and a file its uploader takes without trouble. Every file is checked by measurement before anyone sees it, and nothing is uploaded by you.

**Route:** request → edit-plan → cut-and-join → captions-burn → loudness → **deliver** → hand-over.
Before this skill: `loudness` (the normalised master) and the approved caption file. After it: hand-over to the owner, the social media manager or the react frontend developer, vue frontend developer or Angular frontend developer.

## When to use

- The edit is approved and normalised, and platform files are needed.
- A platform's spec changed, or a new format is asked for: render that entry again with `--only`.

## Inputs

- The job file's `deliver` list: one entry per file (`preset`, `fit`, optional `name`, `focus_x`, `focus_y`, `crf`, `safe`, `loudness`, `captions` style values).
- The normalised master from `loudness`; the caption file named in the job.
- **The platform's current spec page, read today.** `scripts/presets.json` holds working defaults (frame size, fps, safe area, loudness, encoder settings); they are not the platform's promise and platforms change them. Override in the job entry whatever the current page says differently, and note the page and date in the hand-over.
- Tools: ffmpeg with libx264 and libass, ffprobe; Python 3.

## Steps

1. **Pick the fit per format.** `crop` fills the frame and cuts the sides (set `focus_x` / `focus_y` from 0 to 1 to keep the subject in); `pad` keeps the whole picture with bars; `blur` keeps the whole picture over a blurred, filled copy of itself (good for landscape footage in a vertical frame). Screen recordings with small text: `pad` or `blur`, never a crop that cuts the interface.
2. **Render the batch:** `python3 scripts/deliver.py render job.json --in work/<name>.loud.mov --out out`.
   One ffmpeg pass per file: reframe, burn the captions laid out for that frame (through `../captions-burn/scripts/captions.py ass`), encode H.264 high profile, 4:2:0, the preset's fps, AAC 48 kHz stereo, fast start. Sidecar `.srt` and `.vtt` beside each file. `--parallel` renders three at once; on a shared machine keep the default (one at a time).
3. **Safe-area guide:** `python3 scripts/deliver.py guides out/<file>.mp4 --preset vertical-9x16 --at <s> --out work/guide.jpg` draws the safe area over a frame of the rendered file, to see what platform buttons and text would cover.
4. **Read the check lines** printed for each file and `out/report.md`. Every line `ok`; an `OFF` line is fixed and the file rendered again, or explained to the owner.
5. **Contact sheet:** `python3 scripts/deliver.py sheet out/<file>.mp4 --out out/<file>-sheet.jpg` (8 frames, 800 px wide). Look at it: subject inside the frame after the crop, captions readable and inside the safe area, nothing covered.
6. **Check one file alone** when needed: `python3 scripts/deliver.py check out/<file>.mp4 --preset vertical-9x16 --subs out/<file>.vtt --report out/`.

## Checks

- Every check line `ok`: H.264, yuv420p, frame size, square pixels, frame rate, AAC 48 kHz stereo, fast start, loudness within 1 LU of the target, true peak under the ceiling, sidecar captions within the length.
- The length fits each platform's current limit (from its page, not from the preset).
- The contact sheet shows the subject and the captions inside the frame.
- Every source, font and music track in the files has a licence on record.

## Artefacts

- `out/<name>.mp4` per format, with `out/<name>.srt` and `out/<name>.vtt`.
- `out/report.md` and `out/report.json` (every fact per file), contact sheets, the safe-area guide.

## Hand-over

- **To the owner or the social media manager:** the files, the sidecar captions, the report, the contact sheets, the platform pages read and their dates, and anything left open. They upload and publish; you never do.
- **To the react frontend developer, vue frontend developer or Angular frontend developer** (a page embed): the web file, its poster frame (`ffmpeg -ss <s> -i <file> -frames:v 1 poster.jpg`), the WebVTT file.
- **Back to the video director, or to whoever rendered the footage (the motion video maker, the 3D motion designer, the math and explainer animator or the HTML video designer):** a format that needs a different framing (for example a vertical take) is a new shot request.

## Tools

`scripts/deliver.py` with the commands `render`, `check`, `guides` and `sheet`; `scripts/presets.json` with the working defaults.

### Requirements

```sh
ffmpeg -hide_banner -encoders | grep libx264
ffmpeg -hide_banner -filters | grep -E " (ass|boxblur|loudnorm) "
python3 --version          # Python 3.9 or newer, standard library only
```

libx264 needs a GPL build of FFmpeg. Encoding with it is fine; the GPL's terms apply only if someone redistributes that ffmpeg binary, which this employee never does. Licensing for distributing H.264 video is a question for the owner's lawyer.

### Example

Continues from `../loudness/SKILL.md` («Tools»):

```sh
python3 scripts/deliver.py render job.json --in work/spring-teaser.loud.mov --out out
python3 scripts/deliver.py sheet out/spring-teaser-vertical.mp4 --out out/spring-teaser-vertical-sheet.jpg
python3 scripts/deliver.py guides out/spring-teaser-vertical.mp4 --preset vertical-9x16 --at 3 --out work/guide.jpg
```

Exit codes: `render` and `check` 0 ok, 3 a file has an `OFF` line; 1 error.

### Preset defaults

| Preset | Frame | Safe area (top, bottom, sides) | Loudness | H.264 |
|---|---|---|---|---|
| vertical-9x16 | 1080×1920, 30 fps | 14 %, 35 %, 6 % | -14 LUFS, -1.5 dBTP | CRF 21, high 4.1 |
| square-1x1 | 1080×1080 | 6 %, 10 %, 6 % (our own default, not from a platform) | -14 LUFS, -1.5 dBTP | CRF 21, high 4.1 |
| feed-4x5 | 1080×1350 | 6 %, 12 %, 6 % (our own default, not from a platform) | -14 LUFS, -1.5 dBTP | CRF 21, high 4.1 |
| landscape-16x9 | 1920×1080 | 5 %, 8 %, 5 % (our own default, not from a platform) | -14 LUFS, -1 dBTP | CRF 18, high 4.2 |
| web-16x9-720 | 1280×720 | 5 %, 8 %, 5 % (our own default, not from a platform) | -16 LUFS (common podcast and web practice), -1 dBTP | CRF 24, high 4.0 |

Working defaults only. Read the platform's current spec page before delivery.

## Sources

- JosiahSiegel/claude-plugin-marketplace, plugin `ffmpeg-social-video` (skill `viral-video-platform-specs`: 9:16 baseline export, safe zones, platform loudness notes, verification with ffprobe), MIT, © 2025 Josiah Siegel: adapted in our own words.
- digitalsamba/agent-video-toolkit, skill `ffmpeg` (platform-specific output from one master, resize by pad or crop, faststart, even dimensions), MIT, © 2024 Digital Samba: adapted.
- FFmpeg documentation (LGPL-2.1+) and the ISO base media file format (moov and mdat boxes): facts only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
