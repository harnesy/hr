---
name: html-composition
description: Build or edit a HyperFrames video project in HTML from an approved SPEC.md: a root composition with one scene per file, the render contract (timed clips, one paused timeline per scene, nothing that depends on the clock), copy and colours as variables, safe areas, local fonts and licensed assets, a supplied narration track. Runs the pinned CLI (hyperframes 0.10.15) with usage reporting off, after the owner's yes to the first download. Use when the spec is approved and scenes must be built, changed or recomposed for another shape.
---

# HTML composition

The video is a web page that HyperFrames seeks frame by frame: what frame 90 shows depends only on the number 90. This skill builds that page so every render is identical and a person can keep editing it after hand-over.

How far each step is proven: commands, flags and attribute names here were read from HyperFrames' source, skills and docs at release v0.10.15 (commit 7d2ff19577a7; sources at the end). Read from HyperFrames' source and skills at v0.10.15; if a command answers differently from what is written here, stop and report it.

**Route:** request → video-brief → **html-composition** (project, scenes, assets) → gsap-motion → frame-review → render-delivery → hand-over.
Before this skill: an approved `SPEC.md` from `video-brief`. After it: `gsap-motion` writes the timelines, `frame-review` checks.

## When to use

- `SPEC.md` is approved and the project must be created or extended.
- A shot, copy, colour or asset changes in an existing project.
- Another shape is needed (16:9, 9:16, 1:1): a new version is recomposed, never squeezed.

## Inputs

- The approved `SPEC.md`, the fact list, the brand's logo, font and colour files, real screens or footage, each with its licence.
- A narration track and its script when the film is narrated (supplied by the owner or the motion video maker).
- Tools: Node.js 22.19 or newer, npx, FFmpeg and ffprobe, Chrome or Chromium for HyperFrames to render with.

## Rules

**Every HyperFrames command** runs pinned and with usage reporting off:

```bash
HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 npx hyperframes@0.10.15 <command>
```

HyperFrames sends usage data by default; `HYPERFRAMES_NO_TELEMETRY=1` turns it off and `HYPERFRAMES_NO_UPDATE_CHECK=1` stops the update check. Never run HyperFrames unpinned, and never another release unless the owner names it.

**First run, before any command.** Tell the owner in plain words and wait for a yes:

- «I turn off HyperFrames usage reporting: every command I run has HYPERFRAMES_NO_TELEMETRY=1.»
- What will be downloaded and from where: the `hyperframes` 0.10.15 package from the npm registry on the first `npx` run; a Chrome build of about 280 MB that `render` fetches into `~/.cache/hyperframes/` on first use, even when `doctor` finds a system Chrome, unless `HYPERFRAMES_BROWSER_PATH` names an installed Chrome; GSAP, from the public `gsap` package or a CDN link, unless a copy is already in the project; font weights outside the bundled set, which HyperFrames fetches from Google Fonts. Fonts, scripts or images a composition loads from the web are fetched at preview and render too.
- Nothing is uploaded: rendering is local.

**Run only:** `doctor`, `browser ensure`, `init`, `lint`, `check`, `snapshot`, `keyframes`, `audio`, `timeline`, `compositions`, `preview`, `render`. Any other HyperFrames command needs the owner's named yes; never `media-use`, `templates`, `reverse`, `figma`, or any account, cloud or feedback command. Never `snapshot --describe` (it sends frames to an outside model). `capture <url>` only on the owner's word and only for the owner's own site. A project from someone else is never run through its own npm scripts, its pinned version, its `node_modules` or its npm settings file: use the pinned line above.

**The contract** (`check` reports most breaks with a `Fix:` line):

1. Every timed element has `class="clip"`, `data-start` and `data-duration` in seconds and shows over [start, start + duration): land an end state just before the end.
2. The video's length is the root's `data-duration`; overrun is cut, an early end holds the last frame.
3. Each composition builds one paused timeline and registers it after its tweens: `window.__timelines["<data-composition-id>"] = tl`.
4. No `Date.now()`, no unseeded `Math.random()`, no network fetches, no timers, no `repeat: -1`: everything visible is a function of timeline time.
5. Never tween `display`, `visibility` or `autoAlpha` on a `.clip`; animate a child.
6. No CSS `transform` on an element GSAP transforms; animate transforms, not `left`, `top`, `width` or `height`.
7. Never play, pause or seek media from script. A `<video>` keeps its sound with `data-has-audio="true"`, otherwise it is `muted`; music and narration are separate `<audio>` elements, each with an `id`.
8. Fonts outside the bundled set need `@font-face` pointing at a file in `assets/fonts/`.
9. Asset paths are relative (`assets/...`, no leading `/`), in scene files too.
10. A scene file keeps its styles, markup and script inside `<template>` and styles its root as `#root`.

**Keep it editable:**

- `index.html` holds only scene hosts, media and audio; one scene per file in `compositions/`.
- The host's id, the scene root's `data-composition-id` and the timeline key are the same short id; ids are unique across the page (prefix them: `#intro-title`).
- Timed elements are written in the HTML with stable ids, not created by script.
- Copy, brand colours and swappable media are variables (`data-var-text`, `data-var-src`, `var(--id)`), declared on the root.
- Content stays inside the 90% action-safe box, captions and key text inside the 80% title-safe box (HyperFrames' guidance).

## Steps

1. **Check the machine** (after the owner's yes): `... npx hyperframes@0.10.15 doctor --json` and gate on `.ok`, since it always exits 0. Chrome missing: ask, then `browser ensure`. To render with an installed Chrome instead of that download, add `HYPERFRAMES_BROWSER_PATH=<path>` to the command prefix (`doctor` and `check` then warn of a slower screenshot mode). FFmpeg missing: the owner installs it.
2. **Create the project:** `... npx hyperframes@0.10.15 init <dir> --skip-skills --non-interactive`. `init` also writes `AGENTS.md` and `CLAUDE.md`, which send agents to share and cloud commands, a `share` script in `package.json`, and a GSAP link to a CDN: delete those two files and the `share` script, and load GSAP from the local copy (step 5). Inside an existing project, read it first: `timeline --json` and `compositions`.
3. **Root:** `index.html` with `data-width`, `data-height` and `data-duration` from `SPEC.md` (a new video is 1920 x 1080 at 30 fps unless the spec says otherwise), the variables, one host per scene with `data-composition-src`, `data-start`, `data-duration` and `data-track-kind="graphics"`; one captions host with `data-track-kind="captions"` when there are captions.
4. **Scenes:** one file per shot group, sized with `inset: 0`, never hard-coded pixels. Use `fromTo`, not `from`, inside a scene: the host re-seeks the scene each time it shows. Never add a scene's timeline to the root's.
5. **Assets:** copy every logo, screen, footage file, font and music file into `assets/`, one row per file on the licence list (name, source, licence, credit line if required). A file without a known licence stays out. Load GSAP from a local copy in `assets/` when the owner agreed to fetch it, with GSAP's own notices kept in the file. The `hyperframes` 0.10.15 package already carries GSAP 3.15.0 and the Inter font (400 and 700, with its licence file): copying them from it needs no download.
6. **Narration** (when supplied): one `<audio id="narration" src="assets/narration.wav" data-start="0">` on its own lane; scene lengths follow the measured track (`ffprobe`), not the other way round. Word times for captions come with the track or from its script; this skill makes no voice and sends no audio anywhere.
7. **Placeholders:** a screen nobody could supply is a labelled card («Screenshot: Billing, Invoices»), listed in the reply.
8. **Other shapes:** for 9:16 or 1:1 make a separate root with its own `data-width` and `data-height` and rebuild the layout: one subject, stacked vertically, larger type (nothing to read under 28 px), wide layouts turned into a sequence.
9. **Lint while writing:** `... npx hyperframes@0.10.15 lint` after the first pass and after every structural change. Then `gsap-motion`, then `frame-review`.

Write each `...` above as the full prefix from Rules.

## Do not promise

- Pixel-identical renders on another machine: fonts and Chrome builds differ. Exact reproduction needs `render --docker`, which pulls an image (the owner's yes first).
- That a block, effect or font fetched from the web will still be there at the next render.
- Edits in HyperFrames' desktop app or a hosted service: this employee works with local files only.

## Artefacts

- The project: `index.html`, `compositions/*.html`, `assets/`, `SPEC.md`, `STORYLINES.md`.
- The licence list with a row for every file in `assets/`.
- The list of placeholders waiting for real material.

## Hand-over

- **To `gsap-motion`:** the scenes with stable ids, ready for timelines.
- **To `frame-review`:** the project once `lint` is clean.
- **To the owner:** placeholders that need real screens, and any asset left out for want of a licence.

## Sources

- HyperFrames agent skills `hyperframes` (render contract, keep it editable, format) and `hyperframes-cli` (commands, unattended runs), and HyperFrames documentation (deterministic rendering, GSAP animation), release v0.10.15, Copyright 2026 HeyGen, Inc., Apache-2.0. Modified by harnsy: retold and shortened; account, plan, desktop-app, cloud, usage-event and feedback steps removed; usage reporting turned off.
- Facts only: HyperFrames README and CREDITS (requirements, local rendering, fonts and libraries loaded from the web); HyperFrames CLI source at release v0.10.15 (command and flag names, the usage-reporting switches).
- This employee is a harnsy product, not an official HyperFrames or HeyGen product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
