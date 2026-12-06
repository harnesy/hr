---
name: lottie-preview
description: Render a Lottie animation frame by frame in headless Chromium through lottie-web, open the .lottie in the dotLottie player with every theme, and check it - frame rate, length, size, empty frames, the loop seam or the end state, reduced motion in the hand-over player - then make a contact sheet and an MP4 preview for review. Use after every build and before anything is handed over.
---

# Lottie preview

Numbers do not show a bad curve; pictures do. This skill renders every frame the way the product
will (lottie-web, and the dotLottie player for `.lottie`), checks what can be measured, and makes
a contact sheet and a short MP4 for the owner to look at. The MP4 is for review only: the product
ships the JSON or `.lottie`, never a video.

**Route:** request → motion-brief → lottie-build → **lottie-preview** → handoff.
Before this skill: the build folder from `lottie-build`. After it: `handoff`, then this skill once
more with the hand-over players (step 5).

## When to use

- After every build, before showing anything to the owner.
- A Lottie file the owner supplies must be looked at and checked before it ships.
- The hand-over player modules are written and must be proven: reduced motion, a live switch, playback.

## Inputs

- `out/build/<name>.json`, and `<name>.lottie` and `<name>.themes.json` when they exist.
- The approved `spec.json` (frame rate, length, loop, reduced motion, budget).
- Tools: see «Tools» below.

## Never

- Never send frames, files or recordings to an outside service: everything runs in a local browser. The script serves the files from a made-up local address and blocks every request to any other host; blocked requests are listed in the report.
- Never present the MP4 as the deliverable, and never publish or upload it.

## Steps

1. **Render and check:**
   `node scripts/preview.mjs --json out/build/<name>.json --lottie out/build/<name>.lottie --themes out/build/<name>.themes.json --spec spec.json --out out/preview/v1 --mp4`
2. **Read every line.** `FAIL` must be fixed in the spec and rebuilt. `WARN` is a question for you: an empty frame in the middle, a visible jump where a loop restarts, a request that tried to leave the machine.
3. **Look at the sheet** `out/preview/v1/sheet.jpg` and at frames around each state change in `frames/`. Ask: does it read at its real size on the page? Does the motion start and stop softly? Does the dark theme keep the contrast? Is the last frame the finished state? The scripts count opacity and overall-brightness flashes only; look at the frames for colour or size flashes and count them against three per second.
4. **Show the owner** the sheet and `preview.mp4` with the check lines. Changes go into the spec (a new version when the owner had approved the old one), then build and preview again into a new folder (`v2`): nothing is overwritten.
5. **After handoff**, prove the players: add `--player-js out/handoff/lottie-player.js --dotlottie-js out/handoff/dotlottie-player.js` to the command, with a new `--out`. Each player must stay still under reduced motion on the frame the spec says (or hide), play without it, and stop when the setting changes while it plays.

## What it checks

| Check | Result |
|---|---|
| lottie-web loads the file | `FAIL` when it does not, or on any browser error |
| frame rate, length | `FAIL` when they differ from the spec |
| size | `FAIL` over the spec's budget (JSON and `.lottie`) |
| flashes | `FAIL` above three in any one second, counting mean-luminance changes of 10 % or more that reverse direction (our working default) |
| empty frames | `FAIL` when every frame is empty; `WARN` for empty frames after the first visible one |
| loop seam (`loop: true`) | `WARN` when the step from the last frame back to the first is more than twice a usual frame step and more than 1 % average pixel difference (our working default) |
| end state (`loop: false`) | `FAIL` when the last frame is empty (unless the spec's end state hides it); the frame where it settles |
| dotLottie player | loads the `.lottie`, applies every theme (`FAIL` when not) |
| hand-over players | reduced motion, playback, live switch (`FAIL` when not as the spec says) |
| network | `WARN` with the address of every blocked request |

## Checks before hand-over

- `preview.mjs` exited 0 and every `WARN` is explained.
- You looked at the sheet and the frames around every state change.
- The owner saw the sheet or the MP4 of this exact build.
- The players passed the reduced-motion, playback and live-switch checks.

## Artefacts

- `out/preview/vN/sheet.jpg`: contact sheet, 800 px wide, JPEG quality 70: evenly spaced frames, the last frame of each theme, the dotLottie player's frames.
- `out/preview/vN/preview.mp4`: H.264, plays the animation several times, alternating themes (review only).
- `out/preview/vN/frames/<theme>/f0000.png…`: every frame.
- `out/preview/vN/report.json`: all numbers and check lines.

## Hand-over

- **To the owner:** sheet, MP4 and the check lines, with the open questions.
- **To handoff:** the report of the last passing run, quoted in `HANDOFF.md`.

## Tools

`scripts/preview.mjs` (Node.js 20 or newer). It imports `playwright-core`, `lottie-web` and
`@lottiefiles/dotlottie-web` from a tools folder (default `~/anim-tools`, or `$ANIM_TOOLS`, or
`--tools`). Nothing from them is copied here. The MP4 needs `ffmpeg` on the PATH; without it the
script says so and the sheet and frames are the review.

### Install (once per machine, with the owner's OK)

Ask the owner first and name what is fetched: four npm packages from the npm registry and a Chromium build from Playwright's download server (Microsoft).

```sh
mkdir -p ~/anim-tools && cd ~/anim-tools
npm init -y
npm i playwright-core@1.65.2 lottie-web@5.13.0 @lottiefiles/dotlottie-web@0.83.2 @rive-app/canvas@2.57.1
node node_modules/playwright-core/cli.js install chromium
```

`@rive-app/canvas` is for `rive-wire`. To use an installed Chrome or Chromium instead of the
downloaded one: `--chromium /path/to/chrome`.

### Example

```sh
python3 ../lottie-build/scripts/build.py ../motion-brief/scripts/spec.example.json --out out/build
node scripts/preview.mjs --json out/build/success-check.json --lottie out/build/success-check.lottie \
  --themes out/build/success-check.themes.json --spec ../motion-brief/scripts/spec.example.json \
  --out out/preview/v1 --mp4
```

Exit codes: 0 no `FAIL`, 3 a `FAIL`, 2 bad arguments or the file did not load. `--help` lists every option
(scale, background colours, number of frames on the sheet, plays and pause in the MP4).

## Sources

- lottie-web by Airbnb (MIT, https://github.com/airbnb/lottie-web): `loadAnimation`, `goToAndStop(frame, true)`, the `DOMLoaded` event, as facts.
- dotLottie web player by LottieFiles (MIT, https://github.com/LottieFiles/dotlottie-web): `setWasmUrl`, `setFrame`, `setTheme`, the `load` event, as facts.
- Playwright by Microsoft (Apache-2.0): media emulation for reduced motion and request routing, as facts.
- The idea of seeking an absolute frame with autoplay off and comparing renders, from `conorluddy/vcr` skills `lottie-web` and `dotlottie` (Apache-2.0), ideas only, each fact checked against the lottie-web and dotLottie documentation.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
