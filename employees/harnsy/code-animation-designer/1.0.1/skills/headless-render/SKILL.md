---
name: headless-render
description: Install a Revideo project pinned to 0.11.0 with usage reporting off and an installed Chrome, render drafts of a time range, render the final MP4 per shape or per series item with renderVideo() and an explicitly chosen exporter, make it start fast on the web, and check every file against the plan with ffprobe (scripts/check-render.mjs). Use when the scenes typecheck and a draft or a final file is needed; nothing is published or uploaded.
---

# Headless render

Revideo renders the Motion Canvas scene model without its editor: `renderVideo()` starts a local Vite server and a headless Chrome on this machine, draws every frame, and encodes it. This skill installs it safely, renders, and proves each file is what the plan says.

How far each step is proven: the commands, options and defaults were read from the Revideo documentation and source at release 0.11.0 and then run in our sample render on Linux x64 (Node 25, Chrome 156): the install without a browser download, the missing `@revideo/ui`, the `./` in `projectFile`, the exporter comparison, the frame counts, the missing fast start, the silent audio track, and byte-identical repeat renders (sources at the end). Revideo is a 0.x engine: if a command answers differently from what is written here, stop and report it.

**Route:** request → explainer-plan → scene-code → narration-sync (only with a voice) → **headless-render** → frame-review → hand-over.
Before this skill: a typechecked project from `scene-code`. After it: `frame-review` on the files in `out/`.

## When to use

- The first render on a machine (install first).
- A draft of a few seconds to check a change; the final render; a render per shape; a batch from a series.

## Inputs

- The project, `PLAN.md` (size, fps, seconds, shapes, series rows).
- Tools: Node.js 22.22 or newer (the highest `engines.node` in the tree npm resolved in December 2026: posthog-node 5 and puppeteer 25) and npm. Chrome or Chromium already installed is preferred. FFmpeg and ffprobe come with Revideo; a system copy is optional.

## Rules

- **Tell the owner first, in plain words, before the first install:** Revideo sends usage data to an analytics service by default (when a render, its server or a Revideo command starts, and on errors with the error text; the install itself sends nothing but writes the id file); this employee turns it off with `DISABLE_TELEMETRY=true` on every install, render and Node command it runs, and never unsets it. The install still writes a local id file, `~/.revideo/id.txt` (a random id, nothing is sent while telemetry is off); the id file can be deleted when the project is done. In the same message list what will be fetched and from where, and wait for the owner's yes:
  - from the npm registry: `@revideo/2d`, `core`, `ffmpeg`, `renderer`, `ui`, `vite-plugin` 0.11.0, TypeScript, and about 130 dependencies including Vite, Puppeteer and Revideo's own static FFmpeg and ffprobe builds (390 MB in `node_modules` in our sample);
  - a browser only if no Chrome is installed: Puppeteer 25.19.0 then downloads Chrome for Testing 158.0.8127.88 and its headless shell, 208 MB and 132 MB for Linux x64 (measured December 2026; other systems differ), into `~/.cache/puppeteer`;
  - nothing at render time when every font and media file is local.
- **Every later install or download waits for a yes too.** Never `--ignore-scripts`: Revideo's FFmpeg and ffprobe need their install scripts (Revideo's ffprobe for Linux x64, `@ffprobe-installer/linux-x64` 5.2.0, ships without its execute bit and gets it only from its install script; checked in the npm package).
- **Pinned and complete:** all six `@revideo/*` packages exactly 0.11.0. Check with `npm ls --depth=0` after every install.
- **Local only.** No render server, no hosted or cloud rendering, no `npm init @revideo`, no Revideo command-line tool (it is not installed). Renders run in the foreground on this machine.
- **Write only to `out/`.** Never write a render or a fast-start copy over an existing file or over the owner's sources; `check-render.mjs` refuses an output that exists or equals its input. When the project has `.meta` files (a ported Motion Canvas project), render with `DONT_WRITE_TO_META_FILES=true` so the Vite plugin never rewrites them (read in its source).
- **The exporter is stated, never defaulted.** `renderVideo()` drops its default settings as soon as any setting is passed, so `render.ts` and `project.ts` both name the exporter.

## Steps

1. **Install** (after the yes), in the project folder: `DISABLE_TELEMETRY=true PUPPETEER_SKIP_DOWNLOAD=true npm install` when Chrome is installed (find it with `which google-chrome chromium chromium-browser` and pass that path as `CHROME_PATH=<path>` on every render); without `PUPPETEER_SKIP_DOWNLOAD` only after the owner agreed to the browser download. Then `DISABLE_TELEMETRY=true npm ls --depth=0` and write the versions down.
2. **`src/render.ts`** (compiled by `tsconfig.render.json`):
   - refuse to start unless `process.env.DISABLE_TELEMETRY === 'true'`;
   - `renderVideo({projectFile: './src/project.ts', variables, settings: {outDir: './out', outFile: '<name>-render.mp4', workers: 1, logProgress: true, puppeteer: process.env.CHROME_PATH ? {executablePath: process.env.CHROME_PATH} : {}, projectSettings: {exporter: {name: '@revideo/core/ffmpeg', options: {format: 'mp4'}}, range}}})`.
   - no `executablePath` when Puppeteer downloaded its own browser after the owner's yes;
   - refuse to start when `out/<outFile>` already exists: `renderVideo()` overwrites it; each render gets a new name (`draft-3-7-v2.mp4`);
   - read `--range A,B` and `--out <file>.mp4` from the command line (a file name only, always inside `out/`);
   - `projectFile` keeps the leading `./`: without it Vite cannot resolve the project (proven).
   - `@revideo/ui` must be installed even for headless renders (proven: the render stops without it).
3. **Exporter:** our working default is the FFmpeg exporter for the final file: H.264 High, `yuv420p`, 354 KB for our 17.9 s sample. Revideo's default WebAssembly exporter rendered the same sample in 4.6 s instead of 10.5 s but wrote full-range `yuvj420p` H.264 Main at 3.7 times the size; use it for drafts only. Record the choice in the delivery note.
4. **Draft:** `DISABLE_TELEMETRY=true npm run render -- --range 3,7 --out draft-3-7.mp4` (pass `range` through to `projectSettings.range`). A range A..B has (B-A) x fps + 1 frames: the end frame is included (proven).
5. **Final render:** `DISABLE_TELEMETRY=true npm run render`. A 20 s 1080p explainer took about 10 s here; run it in the foreground. On a shared machine check free memory first; each render runs one headless Chrome.
6. **Check and fast start:** `DISABLE_TELEMETRY=true node <skill>/scripts/check-render.mjs out/<name>-render.mp4 --width W --height H --fps F --seconds S --faststart out/<name>.mp4` (add `--drop-audio` for a silent video whose owner wants no audio track). The final file from `renderVideo()` lacks fast start with both exporters (measured), so the remux (stream copy, no re-encode) is the normal path. A full render has S x fps frames or one more, because Revideo keeps scene time a frame ahead (measured: 17.9 s gave 537, 3.0 s gave 91); the script accepts both and says which.
7. **Determinism, when it matters** (a template, a series, a port): render twice and add `--same-frames out/<first>.mp4`; our sample's two renders were byte-identical and all 537 decoded frames matched.
8. **Series:** one `renderVideo()` call per row of `variables`, each with its own `outFile`, one after another; check each file.
9. **Clean up:** keep only the files the owner gets in `out/`; delete draft files and any leftover `revideo-*` folders a failed render left in the system temp folder. `node_modules` stays until the owner says the project is done.

## Every file carries an audio track

`renderVideo()` merges a silent AAC track into a project without audio (measured). Keep it for most players; drop it with `--drop-audio` when the owner wants a file without one.

## Do not promise

- That Revideo 0.11.0 stays maintained or that a later release behaves the same: it is a 0.x engine from one company, with long pauses between releases; the pin stays until the owner agrees to test an upgrade.
- Render times or file sizes before a render; they are reported after it.
- That the headless render equals the Motion Canvas editor's own export frame for frame.

## Artefacts

- `out/<name>.mp4` per shape or per series item, with the check output.
- The version list (`npm ls --depth=0`), the exporter chosen and why.

## Hand-over

- **To `frame-review`:** the files and their check output.
- **To the owner:** any download or install waiting for a yes, and any check that failed with what was tried.

## Sources

- Revideo documentation: installation and setup, project structure, rendering videos, `renderVideo()` and `renderPartialVideo()`, parameterized video, FFmpeg common issues, slow rendering. Copyright (c) 2022 motion-canvas (Revideo, a fork by Midrender), MIT. Modified by harnsy: template scaffolding, editor, render server, platform and cloud parts removed.
- VCR toolkit guide `revideo`, Copyright 2026 Conor Luddy, Apache-2.0. NOTICE: «VCR / Copyright 2026 Conor Luddy / https://github.com/conorluddy/vcr / VCR original software and documentation are licensed under the Apache License, Version 2.0. Third-party material retains its original ownership and licence.» Modified by harnsy: pitfalls retold and each re-checked by our sample render (the inclusive range end, the `./` in `projectFile`, `@revideo/ui` and the vite plugin at the same version, Chrome through `executablePath`, telemetry off, checking by ffprobe and decoded frames); the frame-count rule corrected for full renders.
- Facts only: the Revideo source code at 0.11.0 (telemetry, the install id file, default exporter, settings handling, meta-file writes); npm registry metadata (engines); FFmpeg documentation (ffprobe, faststart); our own sample render.
- MIT notice for the Motion Canvas and Revideo documentation (Copyright (c) 2022 motion-canvas) and the motion-canvas agent skill (Copyright (c) 2025, apoorvlathey): «Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.» Licence file: https://github.com/motion-canvas/motion-canvas/blob/7b91435c301d/LICENSE.
- This employee is a harnsy product, not an official Revideo or Motion Canvas product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
