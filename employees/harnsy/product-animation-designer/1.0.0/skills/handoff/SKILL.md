---
name: handoff
description: Write what a frontend developer needs to ship an approved animation - a lottie-web player module and React component, a dotLottie player module, or a React component for a supplied Rive file - each respecting prefers-reduced-motion, with accessibility and speed notes and the checks that passed. Use when an animation passed lottie-preview (or rive-wire) and goes to the people who ship the product.
---

# Hand-over

The animation is only done when it runs in the product the way the spec says, including for people
who turn motion off. This skill writes small integration files and a one-page note; the frontend
developer puts them into the app.

**Route:** request → motion-brief → lottie-build → lottie-preview → **handoff** (Lottie), or
request → motion-brief → rive-wire → **handoff** (Rive).
Before this skill: a passing `lottie-preview` run, or `contents.json` from `rive-wire`. After it:
`lottie-preview` once more with the players (Lottie), then the frontend developer.

## When to use

- A built and previewed Lottie animation goes to the product.
- A supplied `.riv` was inspected and its values must be wired into React.
- The app already has a player and only needs the reduced-motion rules or the theme switch.

## Inputs

- Lottie: the approved `spec.json`, the build folder, and the last passing preview `report.json`.
- Rive: `contents.json` from `rive-wire`, the file's name and its size on the page.
- From the frontend developer: the framework (plain JavaScript or React), where static files are served (`--asset-url`).

## Steps

1. **Write the files:**
   `python3 scripts/handoff.py --spec spec.json --build-dir out/build --preview-report out/preview/v1/report.json --out out/handoff`
   For Rive: `python3 scripts/handoff.py --rive-contents out/rive/v1/contents.json --rive-name button --rive-size 240x96 --out out/handoff-rive`.
2. **Prove the Lottie players** with `lottie-preview` (step 5 there): reduced motion still on the spec's frame or hidden, playback without it, and a stop when the setting changes while it plays. Fix and regenerate into a new folder until all pass.
3. **Read `HANDOFF.md`** as the developer will: what to copy where, what to install, the sizes, the checks, the accessibility and speed notes. Add anything the spec decided that the note does not say.
4. **Hand over** the folder and the built files to the frontend developer. Nothing is published by you: the developer ships it, and the owner checks it on a test page.

## What the files do

| File | Does |
|---|---|
| `lottie-player.js` | `mountAnimation(element, {lottie, animationData or path, theme})`: plays with lottie-web; under reduced motion shows the spec's still frame or hides; follows a change of the setting while open; pauses off screen; themes through slots; `aria-hidden` for decorative and status animations, `role="img"` and a name for content; `replay()` and `destroy()` |
| `<Name>.jsx` | a React component around `lottie-player.js`, importing lottie-web's light build (SVG renderer only, no expressions: about 47 KB gzipped against about 77 KB for the full build, version 5.13.0) |
| `dotlottie-player.js` | `mountDotLottie(canvas, {src, wasmUrl, theme})`: the same rules for the `.lottie` file with the dotLottie web player; the WASM is served from your site, because without `setWasmUrl` the player fetches it from a public CDN |
| `<Name>Rive.jsx` | a React component for the `.riv` with `@rive-app/react-canvas`: one prop per view model property (or state machine input) the file really has, no autoplay under reduced motion, also when the setting changes while the page is open; a file that does not run shows no new state, so for a toggle or progress whose state matters, ask the designer for a reduced-motion property and keep the state machine running with it set; a `label` prop gives `role="img"` and `aria-label` like the Lottie player; the runtime's WASM from your site |
| `HANDOFF.md` | the note for the developer |

Colours, pictures, lists and nested view model properties of a Rive file are listed in
`contents.json` but not wired by the script: wire them by hand when the spec needs them.

## Checks before hand-over

- The `lottie-preview` run with `--player-js` and `--dotlottie-js` exited 0.
- `HANDOFF.md` names every file, the install command, the sizes and the reduced-motion behaviour.
- A status animation's words are in the page (a live region), not only in the animation.
- Nothing is published or uploaded; the owner has the last word on shipping.

## Artefacts

- `out/handoff/`: `lottie-player.js`, `<Name>.jsx`, `dotlottie-player.js`, `HANDOFF.md` (Lottie); `<Name>Rive.jsx`, `HANDOFF.md` (Rive).
- With them: `out/build/<name>.json` and `<name>.lottie`.

## Hand-over

- **To the frontend developer** (React, Vue or Angular): the hand-over folder and the built files. For Vue or Angular, `lottie-player.js` and `dotlottie-player.js` are framework-free; the developer calls `mountAnimation` in the component's mount hook and `destroy()` when it unmounts.
- **To the accessibility engineer**, when the animation carries content or runs for long: the spec and the reduced-motion results.
- **To the owner:** what was handed over, to whom, and what is still open.

## Tools

`scripts/handoff.py` (Python 3, standard library). It writes only into a new or empty folder and
never over a file. The generated modules need, in the app: `lottie-web`, or
`@lottiefiles/dotlottie-web`, or `@rive-app/react-canvas` (React).

```sh
python3 scripts/handoff.py --spec ../motion-brief/scripts/spec.example.json --build-dir out/build \
  --preview-report out/preview/v1/report.json --out out/handoff
```

Exit codes: 0 written, 3 refused (the folder is not empty), 2 bad input.

We rendered the generated React components (Lottie and Rive) in headless Chromium with React 19
in our own test; the plain modules are checked by `lottie-preview` on every run.

## Sources

- lottie-web by Airbnb (MIT): `loadAnimation`, `goToAndStop`, events, the light build, slots, as facts.
- dotLottie web player by LottieFiles (MIT): `setWasmUrl`, `setTheme`, `setFrame`, events, as facts.
- Rive React and the Rive web runtime by Rive, Inc. (MIT): `useRive`, `useStateMachineInput`, the view model hooks, `RuntimeLoader.setWasmUrl`, as facts.
- W3C: `prefers-reduced-motion` (Media Queries Level 5) and WCAG 2.2 criteria 2.2.2 and 2.3.3, cited by number, ideas only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
