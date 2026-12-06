---
name: render-delivery
description: Render an approved HyperFrames project to MP4 on this machine with the pinned CLI (hyperframes 0.10.15, usage reporting off), one file per shape (16:9, 9:16, 1:1), verify each with ffprobe and decoded frames, make it start fast on the web, pick a poster frame, and hand over the files with the licence list (fonts, music, footage, GSAP) and a delivery note. Use after the owner has approved the preview, or asked for the file or for no stops; nothing is published or uploaded.
---

# Render and delivery

Rendering is the last step, not a way to look at the film: passing checks alone is never a reason to render. This skill renders locally, proves each file is what the project says, and hands everything to the owner, who publishes.

How far each step is proven: render commands and flags were read from HyperFrames' source and skills at release v0.10.15 (commit 7d2ff19577a7); FFmpeg and ffprobe options from the FFmpeg documentation; upload settings from YouTube's help page as a default target (sources at the end). Read from HyperFrames' source and skills at v0.10.15; if a command answers differently from what is written here, stop and report it.

**Route:** request → video-brief → html-composition → gsap-motion → frame-review → **render-delivery** (render, verify, hand-over).
Before this skill: `frame-review` with `REVIEW.md`, and the owner's yes to the preview. After it: the owner.

## When to use

- The owner approved the preview, or asked for the file, or asked for no stops.
- A changed project must be rendered again.
- A new shape or platform needs its own file.

## Inputs

- The approved project, `REVIEW.md`, the licence list.
- The platform list and shapes from `SPEC.md`; the owner's own upload requirements when given (they override the defaults below).
- Tools: the pinned CLI with usage reporting off (`html-composition`), FFmpeg and ffprobe.

Every HyperFrames command below starts with `HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 npx hyperframes@0.10.15`, shown as `...`.

## Rules

- **Render only after approval** of the preview, unless the owner asked for the file or no stops.
- **Local only.** No `cloud`, `lambda`, `cloudrun`, `share` or `publish`; never pass `--skill` to `render` (it only tags usage data).
- **Every file is verified** before it is named in a reply: size, length, codec and decoded frames.
- **Nothing leaves the machine.** The owner uploads and publishes.
- **Every font, track, clip, image and GSAP itself** is on the licence list with its terms; anything without one is replaced or left out before rendering.

## Steps

1. **Drafts while iterating:** `... render --quality draft -o out/<name>-draft.mp4`.
2. **Delivery render** per shape: `... render --quality delivery -o out/<name>-16x9.mp4` (`looks` is the default and fine for review copies). A 30 s film renders in a minute or two: run it in the foreground. A render longer than your tool's time limit: `HYPERFRAMES_RENDER_DETACHED=1` with the output sent to a log, then wait for `Render complete` or `Render failed` in that log. Exact reproduction across machines: `render --docker`, after the owner's yes to pulling its image.
3. **Verify** each file: `ffprobe -v error -show_streams -show_format -of json out/<name>-16x9.mp4`. Width and height must equal the root's `data-width` and `data-height`, the duration the root's `data-duration`, the video stream H.264 in `yuv420p`, progressive, at the project's frame rate; sound (narration or music) present as AAC when the film has sound. An empty file or any mismatch is a failed render: fix and render again.
4. **Look at decoded frames** from the file, not the project: `ffmpeg -ss <t> -i out/<name>-16x9.mp4 -frames:v 1 out/check-<t>.png` at the QA times from `SPEC.md`, the first frame and the last; open each image.
5. **Fast start for the web:** HyperFrames already writes MP4s with a fast start. Remux with `-c copy -movflags +faststart` only if a file from elsewhere lacks it, then verify that file again with ffprobe.
6. **Poster:** export the chosen frame (usually frame 0 or the payoff) as PNG or JPEG with the same ffmpeg line; frame 0 is treated as the thumbnail (HyperFrames' practice), so it is never black or a logo alone.
7. **Licence list:** one row per file used (name, source, licence, credit line if required), plus HyperFrames (Apache-2.0) and GSAP (Webflow's Standard «No Charge» licence, not open source, terms may change), plus the narration's maker as supplied.
8. **Delivery note** (in the reply and in `REVIEW.md`): the files with shape, size in px, length, frame rate and size on disk as ffprobe reported them; the poster; what was measured and what was only looked at; that the sound was measured, not heard; open placeholders; nothing published.

## Do not promise

- How a platform will compress, crop or rank the file, or that its own upload rules match the defaults here; the owner's platform requirements win.
- File sizes or render times before the render: they are reported after it.
- That the sound is right: the owner listens once before anything goes out.

## Artefacts

- `out/<name>-<shape>.mp4` per shape, the poster, the checked frames.
- The ffprobe output per file.
- The licence list and the delivery note.

## Hand-over

- **To the owner:** the files, the poster, the project source (so a person can edit and re-render it), `SPEC.md`, `REVIEW.md`, the licence list and the delivery note. The owner uploads and publishes.
- **To the video editor or finisher:** when a narrated master with an edited voice track, mixing or other edits beyond this project is wanted: the MP4s, the project, the narration as supplied.
- **To the frontend developer:** files and poster for a page.
- **To the contract reviewer or the owner's lawyer:** any licence question (a font, a track, GSAP's terms).

## Sources

- HyperFrames agent skill `hyperframes-cli` (render, unattended runs, verifying the output), release v0.10.15, Copyright 2026 HeyGen, Inc., Apache-2.0. Modified by harnsy: retold and shortened; hosted rendering, sharing, publishing, feedback and the desktop app removed.
- Facts only: HyperFrames README and CREDITS (local rendering with headless Chrome and FFmpeg, GSAP under its own licence); HyperFrames CLI source at release v0.10.15 (render flags); FFmpeg documentation (faststart, pixel format, ffprobe); YouTube Help, recommended upload encoding settings; GSAP Standard «No Charge» License (Webflow).
- This employee is a harnsy product, not an official HyperFrames, HeyGen or GSAP product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
