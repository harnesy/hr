---
name: shot-plan
description: Turn a request for a 3D video (a logo reveal, a product turntable or hero shot, a short 3D scene) into a shot file the owner approves: camera path, timing, materials, lighting, the assets with their licences, and what the video does not promise; then check it and bake it into a per-frame track that both renderers read. Use when a 3D video is asked for and nothing is rendered yet, or when an approved shot must change.
---

# Shot plan

The shot file is the contract for a 3D video. Nothing final is rendered until the owner says yes to it.
It is one JSON file (`shot/v1`) that both renderers read: the browser path (`three-scene`) and the Blender path (`blender-render`).

**Route:** request → **shot-plan** → three-scene (or blender-render) → encode-deliver → hand-over.
Before this skill: a request from the owner or a product marketer. After it: a render.

## When to use

- Someone asks for a 3D logo reveal, a product turntable, a hero shot of a product, or a short 3D scene rendered to video.
- An approved shot must change (new timing, new colours, a new asset): that is a new version and a new OK.

## Inputs

Ask for these; do not start without the first three:

- **The asset:** the hirer's own logo as SVG (filled paths), or the product as glTF/GLB, supplied by them. If there is no model, offer a simple stand-in built from primitives and say it is a stand-in. Never take a logo or a model from the web.
- **Where it runs and its size:** page hero, social feed, a slide; width × height, length in seconds, loop or not, the file-size budget.
- **The look:** background colour, brand colours with their hex values, metal or matte, light or dark.
- **Rights:** who owns each supplied file, and for any HDRI, texture, model or font you add, its licence (CC0 from Poly Haven or ambientCG is the safe default; record the page you took it from).

## Steps

1. **Write the shot file** from `scripts/shot.example.json` (a logo reveal) or `scripts/turntable.example.json` (a product turntable built from primitives). Fill in:
   - `format`: width, height (both even), fps (24, 25, 30, 50 or 60), duration, `seed`;
   - `subject`: `svg` (with `depth`, `bevel`, `size`, `material`, `materials_by_fill` to map SVG fill colours to materials), `gltf` (with `size`), or `primitives` (`parts`: box, cylinder, cone, sphere, torus);
   - `materials`: colour, metalness, roughness; `environment`: `room` (built in, no file), `hdri` (a file listed in `assets`) or `none`; `lights`;
   - `camera.keys` and `motion.keys`: times in seconds, each key sets some of position, target, fov / position, rotation (degrees), scale, opacity; `ease` on a key shapes the move into it (linear, hold, in/out/inOut + Quad, Cubic, Sine);
   - `assets`: every file the render reads, with its licence and where it came from;
   - `does_not_promise`: what the video does not show (text, sound, exact print colours, a real product's features);
   - `poster`: the time of the still image and why it reads well.
2. **Check and preview the motion:** `python3 scripts/plan.py shot.json --table 0.5`. Fix every `error:` line. The table shows the camera and the subject every half second, for the storyboard note.
3. **Render a draft:** bake a draft track: `python3 scripts/plan.py shot.json --bake track.json`, then render with `three-scene` (a few frames or a low-resolution pass) so the owner sees the look, not only numbers.
4. **Get the owner's OK.** Send the draft frames, the table, the asset list with licences, and `does_not_promise`, with open questions and a default answer for each. Record the answer in `approved` (`by`, `date`). A later change is a new `version` and needs a new OK.
5. **Bake the track:** `python3 scripts/plan.py shot.json --require-approval --bake track.json`. Both renderers read `track.json`; never edit it by hand, bake it again.

## Rules of thumb

- Coordinates: metres, Y up, the camera looks down -Z (glTF and three.js axes). `blender-render` converts them; the shot never uses Blender axes.
- One move at a time: a reveal (0–3 s), a settle, a hold of at least 1.5 s on the final frame of the logo so it can be read.
- A turntable that loops: one linear 360° turn ending at `duration`; the last frame then stops one step short of the first, so the loop has no repeated frame.
- Keep the subject off the frame edges by about a tenth of the frame (safe area for crops in feeds).
- Anything random (particles, scatter) draws from `seed`, never from the clock.
- Rotation is in degrees, Euler order XYZ as in three.js.

## Checks before hand-over

- `plan.py --require-approval` prints `ok:`.
- Every file in the shot is local, listed in `assets` with a licence; no URL anywhere (the render never touches the network).
- The logo or product is the hirer's own, supplied by them; no real brand, person or product appears that the hirer has no right to show.

## Artefacts

- `shot.json` (approved, versioned) and `track.json` (baked from it).
- A short storyboard note: the motion table, draft frames, asset licences, what it does not promise, the owner's OK.

## Hand-over

- **To the render** (`three-scene` by default; `blender-render` for path-traced light or when the hirer wants a `.blend`): `shot.json`, `track.json`, `assets/`.
- **To the owner:** the storyboard note, for the OK.
- **To the designer who owns the brand** (presentation or UI designer): a missing or broken asset (an SVG with strokes only, a model without materials), as a request; you do not redraw a logo.

## Sources

- Shot file and baking: our own format (MIT script, text CC BY 4.0).
- Camera moves for product shots (turntable, slow push-in, reveal, perfect loop): ideas from the Blender skills in cafe3310/public-agent-skills (Apache-2.0 repository; its Blender subskills name kevinbadi/blender-skills as their origin, which carries no licence file), retold in our own words.
- The seek-by-time contract and the shuffled-frame check: ideas from conorluddy/vcr (Apache-2.0), retold in our own words.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
