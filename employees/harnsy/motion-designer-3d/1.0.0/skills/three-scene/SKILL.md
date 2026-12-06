---
name: three-scene
description: Render an approved 3D shot with Three.js (or React Three Fiber) in a headless browser, deterministically, frame by frame to PNG files: the scene is built from the shot file, every frame comes from the baked track and never from the clock, the page reads only local files, and a shuffled re-render proves the frames do not depend on time or order. Use after shot-plan has an approved shot and track, for drafts and for final renders.
---

# Three.js scene to frames

The default renderer: fast, runs on any machine with Node.js, no GPU needed.
It draws the shot in a headless Chromium with three.js and saves each frame as a PNG.

**Route:** shot-plan → **three-scene** → encode-deliver → hand-over.
Before this skill: an approved `shot.json` and its `track.json`. After it: `encode-deliver`.

## The render contract

Every scene this skill renders keeps these rules; a scene you extend must keep them too:

- **Fixed fps, time from the frame number.** Frame *i* shows `track[i]`; no `requestAnimationFrame` loop, no `Date`, no `performance.now`, no `THREE.Timer` or R3F clock driving motion.
- **Fixed seed.** `Math.random` is replaced by a generator seeded from `format.seed`; use `window.__rand` for anything random.
- **No network at render time.** The project folder is served on the loopback address; any other request is blocked and fails the capture. Fonts, HDRIs, textures and models are local files listed in the shot's `assets`.
- **One frame, one render.** `window.__scene.seek(i)` applies the frame, renders once and resolves when it is drawn; the capture reads the canvas (`preserveDrawingBuffer`, pixel ratio 1).
- **Load first.** Everything loads and every material compiles before frame 0 is captured.

## Inputs

- `shot.json` (approved), `track.json` (baked by `plan.py`), `assets/` (the hirer's SVG or glTF, any CC0 HDRI).
- A project folder with `three` and `playwright-core` installed locally (see «Tools»).

## Steps

1. **Set up the project folder** once (ask the owner before installing packages; list what will be fetched: `three` and `playwright-core` from npm, and a Chromium build if none is installed):
   copy `scripts/scene.html` and `scripts/scene.mjs` into it, put `shot.json`, `track.json` and `assets/` next to them.
2. **Draft:** `node scripts/capture.mjs --project <dir> --out <dir>/draft --from 0 --to 180 --verify 2` on a few seconds, or the whole shot. Look at frames yourself: the first, the poster frame, the last, and one in every move.
3. **Fix the look in the shot file**, not in the frames: colours, light positions, camera keys. Bake again (`plan.py --bake`) after every change to keys.
4. **Final:** `node scripts/capture.mjs --project <dir> --out <dir>/frames`. It must print `ok:` with `shuffled check N/N equal` and no blocked requests.
5. **Hand over** the frames folder and `capture.json` to `encode-deliver`.

### React Three Fiber projects

When the hirer's site already uses React Three Fiber, render with the same contract through `scripts/r3f-scene.jsx`:
the Canvas runs with `frameloop="never"`, and `seek(i)` sets the frame and calls R3F's `advance()`, which runs every `useFrame` once and renders once.
Components read the frame number, never `state.clock` or the delta. Bundle it once, offline: `npx esbuild r3f-scene.jsx --bundle --format=esm --jsx=automatic --define:process.env.NODE_ENV='"production"' --outfile=r3f-scene.js` (needs `react`, `react-dom`, `@react-three/fiber`, `three`, `esbuild` in the project), copy `scripts/r3f.html`, then `capture.mjs --page r3f.html`. This template draws primitives and glTF; for an SVG logo use `scene.mjs`.
Before using an R3F or drei API you are not sure of, read its current page on docs.pmnd.rs or a working example in the pmndrs gallery instead of recalling it.

## Pitfalls (three.js r180 and later)

- Colour textures need `colorSpace = SRGBColorSpace`; normal, roughness and other data maps keep the default. glTF files set this themselves.
- `RGBELoader` is now `HDRLoader` (`three/addons/loaders/HDRLoader.js`); set `mapping = EquirectangularReflectionMapping` on an HDR before using it as `scene.environment`.
- `scene.environmentIntensity` dims the environment; a material's `envMapIntensity` affects only its own `envMap`.
- `PCFSoftShadowMap` is deprecated; use `PCFShadowMap`. Shadows need the renderer switch, `castShadow` on the light and the meshes, `receiveShadow` on the floor.
- Point and spot light intensity is in candela with inverse-square falloff: useful values are tens to hundreds, not 1.
- A glossy floor turns grey at grazing angles and shows the horizon; the template uses a matte floor that fades into the background with fog.
- In R3F, tone mapping is on (ACES) by default; a positive `useFrame` priority stops the automatic render.
- The software renderer (SwiftShader, the default) gives the same pixels on every run on one machine; `--gpu` is faster, but pixels may differ between machines.

## Checks

- `capture.mjs` printed `ok:`; `capture.json` lists no blocked requests and no mismatches in the shuffled check.
- Frame count = duration × fps; size = the shot's width × height.
- You looked at the first, poster and last frames and one frame per move: nothing clipped by the frame edge, the logo readable, no flicker of transparent faces during a fade.

## Artefacts

- `frames/frame-00001.png …` and `frames/capture.json` (hashes, browser and three.js versions, timing, checks).
- The project folder with the exact `scene.mjs` used, so the render can be repeated.

## Hand-over

- **To `encode-deliver`:** the frames folder.
- **To the owner:** draft frames for the look; any change in the look after the OK goes back through `shot-plan` as a new version.
- **To the frontend developer**, if the scene should also run live on the page: the project folder and `scene.mjs`; they own the page code.

## Tools

`scripts/scene.html` + `scripts/scene.mjs`: the scene template (SVG logo extruded with bevels, glTF model, or primitives; room or HDRI environment; lights with keyed moves; floor with shadow).
`scripts/r3f.html` + `scripts/r3f-scene.jsx`: the same contract for React Three Fiber.
`scripts/capture.mjs`: serves the project folder on the loopback address, blocks every other request, renders each frame, saves PNGs, runs the shuffled check.

### Requirements

```text
node --version                 # 20 or newer
npm ls three playwright-core   # in the project folder
```

### Install (in the project folder, with the owner's OK)

```text
npm init -y
npm install three@">=0.180" playwright-core
npx playwright-core install chromium-headless-shell
```

three.js r180 or newer is needed: the template imports `HDRLoader`, which older releases call `RGBELoader`.

If a Chromium build is already on the machine, install the `playwright-core` version that matches it, or pass `--browser /path/to/chrome-headless-shell`.

### Example

```text
cd project
cp <skill>/scripts/scene.html <skill>/scripts/scene.mjs .
python3 <shot-plan>/scripts/plan.py shot.json --require-approval --bake track.json
node <skill>/scripts/capture.mjs --project . --out frames
```

Exit codes: 0 = ok, 1 = the scene failed, a request was blocked or the shuffled check failed, 2 = bad arguments or missing files.

## Sources

- Three.js pitfalls above: adapted from CloudAI-X/threejs-skills (MIT, © 2026 CloudAI-X), retold and shortened.
- R3F: «read the docs and a working example first», from pmndrs/claude-code-plugin (MIT, © 2026 Poimandres), retold.
- Seek-by-frame capture, loading before frame 0, the shuffled-frame check: ideas from conorluddy/vcr (Apache-2.0), retold in our own words; no code taken.
- three.js and React Three Fiber are MIT-licensed libraries; the scripts import them and copy nothing from them.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
