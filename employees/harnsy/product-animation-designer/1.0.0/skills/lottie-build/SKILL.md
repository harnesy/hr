---
name: lottie-build
description: Build a Lottie animation (JSON) and a dotLottie file (.lottie) in code from an approved motion spec and the owner's SVG, with colour tokens as theme slots, then check the files without a browser. Also checks Lottie files the owner supplies. Use after the motion spec is approved, or when a Lottie file from elsewhere must be checked before it ships.
---

# Lottie build

The animation is written by a script from the spec, not drawn by hand in a design tool: every
shape, keyframe and colour comes from the approved spec and the owner's SVG, so a change is a
change to the spec and a rebuild.

**Route:** request → motion-brief → **lottie-build** → lottie-preview → handoff.
Before this skill: an approved `spec.json` from `motion-brief`. After it: `lottie-preview`.

## When to use

- The spec is approved and the animation must be built or rebuilt.
- The owner hands over a Lottie or `.lottie` file made elsewhere: run only the check (step 4) and report what it finds before anyone ships it.

## Inputs

- `spec.json` with `approved` set (or `--draft` for a review build the owner will look at first).
- The owner's SVG files named in the spec, next to it. Flattened: no `transform` on the elements used (the script refuses them and says so). Strokes and fills come from the spec's tokens, not from the SVG.

## Never

- Never write into the owner's source folders: outputs go to your own `out/` folder, and the script refuses to write over an input file or an earlier output (unless `--replace` for your own earlier build).
- Never embed pictures, fonts or anything that loads from the network into an animation built here.
- Never take artwork, characters or logos the owner has no rights to.

## Steps

1. **Build:** `python3 scripts/build.py spec.json --out out/build`. Every `WARN` is a real issue (a keyframe after the end, an unused token, a time off the frame grid): fix the spec and rebuild with `--replace`.
2. **Read the build report** `out/build/<name>.build.json`: frames, sizes (raw and gzipped), slots, themes, markers.
3. **Look at it**: continue with `lottie-preview`; numbers alone do not show a bad curve.
4. **Check the files:** `python3 scripts/check-lottie.py out/build/<name>.json --spec spec.json` and the same for `<name>.lottie`. Fix every `FAIL`.
5. **Iterate** on the spec, not on the JSON: a hand edit of the JSON is lost at the next build.

## What the script can build

Layers are listed back to front. Times are milliseconds from the start; the script rounds them to frames.

| Spec key | Meaning |
|---|---|
| `shapes` | list of `{"ellipse": {"center", "size"}}`, `{"rect": {"center", "size", "radius"}}`, `{"path": {"d", "viewbox", "fit"}}`, `{"svg": {"file", "id", "fit"}}` |
| `stroke` | `color` (token or `#RRGGBB`), `width`, `cap` (butt, round, square), `join` (miter, round, bevel) |
| `fill` | `color`, `opacity` |
| `origin` | the point the layer scales and turns around (default: the canvas centre) |
| `parent` | id of another layer whose movement this one follows; `"null": true` makes a layer that only moves its children |
| `animate` | `position`, `scale`, `rotation`, `opacity`, `trim_start`, `trim_end`, `trim_offset` (draw-on strokes), `stroke_width`, `fill_color`, `stroke_color` |

A keyframe is `[ms, value, easing]`; the easing shapes the move to the next keyframe: `linear`,
`ease`, `ease-in`, `ease-out`, `ease-in-out` (the CSS curves), `snappy-out` and `overshoot`
(our working defaults), `hold`, or `[x1, y1, x2, y2]`. SVG path data supports every command,
arcs included; `fit` places the SVG's viewBox into a box `[x, y, w, h]` of the canvas.

Colour tokens become Lottie slots (`sid`), so themes swap colours without a rebuild: lottie-web
reads slots from version 5.11; the `.lottie` file carries each theme of the spec as `t/<id>.json`
for the dotLottie player. An animated colour uses fixed values and themes do not change it (the
build warns).

## Checks before hand-over

- `build.py` printed no `WARN`, or each one is explained.
- `check-lottie.py` prints `result: ok` for the JSON and the `.lottie`. It fails on: missing required fields, keyframes out of order, a frame rate, length or canvas other than the spec's, a size over the budget, anything that loads from the network, opacity flashing more than three times a second. It warns on: expressions, masks, mattes, effects, 3D layers, images, text layers, colours that are not tokens. Every warning left is explained to the owner.
- The draft marker is gone: the files are named after the spec, not `<name>-draft`.

## Artefacts

- `out/build/<name>.json`: the Lottie animation (for lottie-web).
- `out/build/<name>.lottie`: the dotLottie archive with its themes (for the dotLottie player).
- `out/build/<name>.themes.json`: the colour of each token per theme (for `handoff`).
- `out/build/<name>.build.json`: the build report.

## Hand-over

- **To lottie-preview** (often the same employee): the build folder and the spec.
- **To the owner:** check findings on a supplied file, each with what it costs and how to fix it.

## Tools

Python 3, standard library only.

```sh
python3 scripts/build.py ../motion-brief/scripts/spec.example.json --out out/build
python3 scripts/check-lottie.py out/build/success-check.json --spec ../motion-brief/scripts/spec.example.json
python3 scripts/check-lottie.py out/build/success-check.lottie --spec ../motion-brief/scripts/spec.example.json
```

Exit codes: `build.py` 0 built, 2 bad spec, 3 refused (not approved, or it would overwrite);
`check-lottie.py` 0 no `FAIL`, 3 a `FAIL`, 2 unreadable. We ran `check-lottie.py` on the Lottie
specification's own test files: it refuses the three invalid ones and passes the nine valid ones.

## Sources

- Lottie Animation Community, Lottie specification and JSON schema (Community Specification License 1.0, https://github.com/lottie/lottie-spec): facts only, the format's fields, keyframe easing, slots.
- lottie-web by Airbnb (MIT, https://github.com/airbnb/lottie-web): facts from its code and history, slots from 5.11.0.
- dotlottie-rs by LottieFiles (MIT, https://github.com/LottieFiles/dotlottie-rs): facts from its code, the `.lottie` layout (`manifest.json`, `a/`, `t/`) and the theme rule format.
- CSS Easing Functions Level 1 (W3C): the keyword curves as facts.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
