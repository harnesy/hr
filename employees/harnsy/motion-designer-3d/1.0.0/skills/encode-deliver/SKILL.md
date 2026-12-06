---
name: encode-deliver
description: Check a folder of rendered 3D frames (no gaps, one size, no blank frames) and encode them into web video files (MP4 H.264 and WebM VP9) within size targets written before encoding, with a poster frame, a contact sheet and an ffprobe report of every file. Use after three-scene or blender-render has produced frames and before anything is handed over.
---

# Encode and deliver

Turns frames into the files the page or the feed needs, and proves what they are.

**Route:** three-scene or blender-render → **encode-deliver** → hand-over.

## Inputs

- A frames folder: `frame-00001.png …` at the shot's fps.
- The targets, written before encoding: formats, width, size budget per file, poster time. Ask the owner or the frontend developer for the page's budget; a hero loop usually stays under 2–4 MB.

## Steps

1. **Write the targets down** in the hand-over note before encoding (e.g. «MP4 ≤ 4 MB, WebM ≤ 3 MB, 1280×720, poster at 5.0 s»).
2. **Encode:** `python3 scripts/deliver.py --frames frames --fps 30 --out out --name <id> --formats mp4,webm --max-mb mp4=4,webm=3 --poster-t 5.0`.
   - The frame check runs first and stops on missing frames, mixed sizes, odd width or height, or many one-colour frames.
   - A file over its target is encoded again in two passes at the bitrate the target allows.
   - `--scale 960` makes a smaller cut from the same frames (e.g. for a feed); `--crf` trades size for quality.
3. **Look** at the contact sheet and the poster yourself, and play the MP4 through once frame by frame where the motion is fastest (`ffmpeg -ss <t> -i out/<id>.mp4 -frames:v 1 check.png`): banding in dark gradients, blocking on the metal, a cut-off first or last frame.
4. **Report** from `deliver.json`: each file's codec, size in pixels, fps, frame count, duration and bytes, against the targets.

## Rules of thumb

- MP4 (H.264, yuv420p, fast start) plays everywhere; WebM (VP9) is smaller for the same quality. Offer both; the page lists WebM first.
- A dark background bands easily: keep CRF at 20 or lower for MP4, and check the sheet.
- No sound unless the shot says so; a silent video autoplays in browsers only when muted, which the page sets.
- Never upscale: the frames' size is the largest file size you deliver.

## Checks

- `deliver.py` printed `ok:`: frame check passed, every file within its target, frame count and duration equal to the frames.
- Poster and sheet looked at.

## Artefacts

- `out/<id>.mp4`, `out/<id>.webm`, `out/<id>-poster.jpg`, `out/<id>-sheet.jpg`, `out/deliver.json`.
- The hand-over note: targets, results, the shot version, the renderer and its versions (from `capture.json` or `render.json`), the asset licences, what the video does not promise.

## Hand-over

- **To the frontend developer** (React, Vue or Angular frontend developer) or the owner: the files, the poster, and a ready `<video>` snippet: `muted`, `playsinline`, `loop` if the shot loops, `poster`, WebM then MP4 sources.
- **To the html video designer:** a 2D promo built in HTML and GSAP belongs to the html video designer.
- **To the video editor:** a cut with other footage, captions, a sound mix or platform-specific versions goes to the video editor: give them the PNG frames or a high-quality master, and the hand-over note.
- **To the owner:** the hand-over note. The owner checks the video on a test page and publishes it; you never upload or publish.

## Tools

`scripts/deliver.py`: Python 3 standard library, `ffmpeg` and `ffprobe` on PATH.

```text
python3 scripts/deliver.py --help
```

Exit codes: 0 = ok, 1 = a check failed or a target was not met.

## Sources

- Encoder option and filter names (libx264, libvpx-vp9, faststart, signalstats, tile): FFmpeg documentation (LGPL-2.1+), facts only.
- Our own delivery checklist (text CC BY 4.0, script MIT).

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
