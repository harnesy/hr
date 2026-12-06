---
name: blender-render
description: Render an approved 3D shot in Blender from a Python script, headless, frame by frame to PNG files: the scene (the hirer's SVG logo extruded with a bevel, their glTF product, or primitives), materials, lights and camera are built from the shot file and keyed on every frame from the baked track, with Cycles on the CPU by default, a fixed seed and a fixed thread count. Use when the shot needs path-traced light, soft shadows and reflections, or the hirer wants a .blend file; three-scene stays the default.
---

# Blender render

The second renderer: slower, path-traced light (Cycles), and a `.blend` file a person can open.
It reads the same `shot.json` and `track.json` as `three-scene`, so the motion is the same frame for frame; the light and colours are close, not identical.

**Route:** shot-plan → **blender-render** (instead of, or after, three-scene) → encode-deliver → hand-over.

## When to use

- The look needs real light transport: metal and glass reflections, soft contact shadows, depth.
- The hirer wants the scene as a `.blend` to keep working on it.
- Not for drafts: render drafts with `three-scene`, which takes seconds.

## Licences

Blender is free software under the GNU GPL. This skill's script only calls Blender (`blender --python`, or the `bpy` module); it copies nothing from Blender. Images and videos Blender renders belong to whoever made the scene; the GPL does not cover them. Tell the hirer this in one line when Blender is first used.

## Inputs

- `shot.json` (approved), `track.json`, `assets/` (an SVG with filled paths, or a glTF/GLB; an HDRI only with its licence in `assets`).
- Blender on the machine, or Python with the `bpy` module (see «Tools»).

## Steps

1. **Check Blender** is there (`blender --version`, or `python3 -c "import bpy; print(bpy.app.version_string)"`). If not, ask the owner before installing anything: say what (Blender from blender.org, or `pip install bpy` in a separate virtual environment, about 430 MB, for the exact Python version that `bpy` release needs) and where.
2. **One test frame** at a low resolution: `--from 90 --to 91 --percent 50 --samples 16`. Look at it next to the same `three-scene` frame: the logo facing the camera, the material per fill colour right, nothing clipped.
3. **Full render:** `--samples 64` or more, `--threads` agreed with the owner on a shared machine. Cycles on the CPU is slow: on 4 threads of a busy machine, 960×540 at 32 samples took about 10 seconds a frame. Time one frame and tell the owner the total before starting.
4. **Optionally save the scene:** `--save scene.blend` for the hirer.
5. **Hand over** the frames folder and `render.json` to `encode-deliver`.

## How the script builds the scene

- Axes: the shot uses three.js axes (Y up). A point (x, y, z) becomes (x, −z, y) in Blender (Z up, the front is −Y). An SVG is imported in Blender's XY plane and turned to face −Y.
- SVG: Blender's own SVG importer; each shape is extruded to `depth`, bevelled by `bevel`, and gets the material of its fill colour (`materials_by_fill`), else `material`. The whole logo is centred and scaled to `size`.
- glTF: Blender's glTF importer (it turns Y-up into Z-up itself), then centred and scaled to `size`.
- Camera: vertical field of view from the track, aimed at the target on every frame. Lights: suns for directional lights; point and spot power from candela by the glTF convention (W = cd × 4π / 683).
- Tone: `aces` uses Blender's «ACES 1.3» view (Filmic on older Blender), `agx` AgX, `neutral` Khronos PBR Neutral, `none` Standard. ACES 1.3 maps darks and mid tones much lower than three.js, so the script adds +2.5 EV of exposure with it (measured on the example shot: background and lit metal then match the three.js frame); `render.json` records the view and the exposure used. Lights keep their physical units.
- Environment: the camera sees the plain background colour; `room` lights the scene with an even grey surround (three.js's room environment has no Blender twin), `hdri` with the image.
- Every animated value (camera, subject, opacity, keyed lights) is keyed on every frame from the track; nothing is interpolated in Blender.
- Determinism: Cycles seed = `format.seed`, not animated; adaptive sampling off; fixed threads; motion blur off.
- The floor is matte and fades into the background with distance, like the fog in `three-scene`.

## Checks

- `render.py` printed `ok:`; `render.json` has the frame count, Blender version, engine, samples, threads.
- The test frame and the poster frame were looked at, side by side with `three-scene`.
- EEVEE and Workbench need a GPU or a display; on a server use Cycles (the default).

## Artefacts

- `frames-blender/frame-00001.png …`, `render.json`; optionally `scene.blend`.

## Hand-over

- **To `encode-deliver`:** the frames folder.
- **To the hirer:** `scene.blend` if asked, with the line on Blender's licence.

## Tools

`scripts/render.py`: builds the scene from the shot and track, renders PNG frames.

```text
blender -b --factory-startup --python scripts/render.py -- --shot shot.json --track track.json --out frames-blender
python3 scripts/render.py --shot shot.json --track track.json --out frames-blender      # with the bpy module
```

Options: `--engine cycles|eevee|workbench` (default cycles), `--samples 64`, `--denoise on|off`, `--threads 4`, `--percent 100`, `--from N --to N`, `--save scene.blend`.

### Install (with the owner's OK)

Blender from blender.org (the `blender` command), or the `bpy` module in its own virtual environment:

```text
uv venv --python 3.13 bpy-env          # bpy 5.3 needs Python 3.13 exactly
VIRTUAL_ENV=$PWD/bpy-env uv pip install bpy
bpy-env/bin/python scripts/render.py --help
```

## Sources

- Scene described as data, a generated script run by Blender in the background: an idea from the Blender harness of HKUDS/CLI-Anything (Apache-2.0), retold; no code taken.
- Camera aiming with −Z forward and Y up, Z-up axes, keying Blender 5 actions, front-facing checks before a turntable: ideas from the Blender skills in cafe3310/public-agent-skills (Apache-2.0 repository; its subskills name kevinbadi/blender-skills as origin, which has no licence file), so taken as ideas only, in our own words.
- Blender Python API facts (operators, render settings): Blender documentation, as facts.
- Blender MCP (ahujasid/blender-mcp, GPL-3.0): not used; nothing taken.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
