---
name: rive-wire
description: Wire a Rive file (.riv) the owner supplies into a web or React app - list its artboards, state machines, inputs and view model properties from the file itself, drive them step by step in headless Chromium with a picture after each step, and prepare the values the app must set. Use when the owner or a designer hands over a .riv made in the Rive editor; this skill does not create or edit .riv files.
---

# Rive wire

A Rive file holds the drawing, the motion and the interaction logic; the app only loads it, sets
its values and reacts to it. This skill finds out from the file itself what the app can set, proves
each value does something visible, and hands the names to `handoff`.

**Who makes the file:** the owner's designer, in the Rive editor (an online service with free and paid plans, on the owner's account), or the owner with Rive's own command-line tool, which needs the owner's Rive account (free
exports show a Rive splash screen; paid plans export without it). This employee does not author or
edit `.riv` files: changes to motion go back to the designer.

**Route:** request → motion-brief (`format: rive`) → **rive-wire** → handoff.
Before this skill: the spec with the `.riv` file. After it: `handoff` with `contents.json`.

## When to use

- A designer delivered a `.riv` and the app must show it and drive its states (hover, pressed, progress, success).
- A new version of the `.riv` arrived: check that the names the app uses still exist before it ships.
- Someone asks for a Rive animation and has no file: say that the file comes from the Rive editor or the owner's Rive account, offer a Lottie animation instead (`motion-brief`), and do not switch without the owner's say.

## Inputs

- The `.riv` file (binary, starts with `RIVE`; a Git LFS pointer is a small text file and is refused).
- From the spec: which artboard and state machine, the states the app must reach, the reduced-motion plan.
- The version of the Rive runtime package the app already uses, if any: write code against that version.

## Never

- Never send the `.riv` or its pictures to an outside service. The script loads the Rive runtime and its WASM from local files and blocks every other request (a `.riv` may carry scripts or assets that fetch from the network); blocked requests are listed.
- Never change the owner's `.riv`; never claim a state works without a picture that shows it.

## Steps

1. **Inspect:** `node scripts/rive-inspect.mjs --riv design/button.riv --out out/rive/v1`. It prints the artboards with their timelines and state machines, the inputs of the state machine it runs, and the view models with their properties and instances, and writes `contents.json`.
2. **Prefer view model properties.** The web runtime marks state machine inputs as deprecated in favour of data binding (view models). A file with both: wire the properties. A file with inputs only: wire the inputs and tell the designer.
3. **Drive it:** repeat `--step` for each state the spec names, for example `--step vm:Pressed=fire --step wait:600` or `--step input:hover=true`. After each step the script takes a picture and compares it with how much the picture moves on its own in the same time. `WARN … no clear effect` means the value exists but nothing visible followed: look at the pictures, then ask the designer.
4. **Reduced motion.** The script looks for an input or property named for reduced motion. With none, the app does not autoplay the file under `prefers-reduced-motion: reduce` (the `handoff` component does this); if the spec needs a still state, ask the designer for a property that switches to it.
5. **Hand over** `contents.json` to `handoff`: `python3 ../handoff/scripts/handoff.py --rive-contents out/rive/v1/contents.json --rive-name button --out out/handoff-rive`.

## Checks before hand-over

- `rive-inspect.mjs` exited 0: the file loaded, every step found its input or property, no browser error.
- Every state the spec names has a picture that shows it.
- No request left the machine, or every blocked one is reported to the owner with its address.
- The names in the hand-over match `contents.json` of this exact file version.

## Artefacts

- `out/rive/vN/contents.json`: artboards, state machines, inputs, view models (for `handoff`).
- `out/rive/vN/NN-<step>.png`: a picture after loading and after each step.
- `out/rive/vN/report.json`: the steps with how much each picture changed.

## Hand-over

- **To handoff:** `contents.json`.
- **To the designer** (through the owner): missing or unclear states, a missing reduced-motion state, names that changed between file versions.
- **To the frontend developer:** the component and notes from `handoff`.

## Tools

`scripts/rive-inspect.mjs` (Node.js 20 or newer) imports `playwright-core` and `@rive-app/canvas`
from the tools folder that `lottie-preview` sets up (default `~/anim-tools`; see
`../lottie-preview/SKILL.md` «Tools»).

```sh
node scripts/rive-inspect.mjs --riv design/button.riv --out out/rive/v1 \
  --step input:hover=true --step input:hover=false
```

Step forms: `input:<name>=<number|true|false|fire>`, `vm:<path>=<number|true|false|fire|text>`
(a path may reach into a nested view model, `Button/Pressed`), `wait:<ms>`.
Exit codes: 0 done, 3 a step failed or the file did not load, 2 bad arguments.

We tested the script on two `.riv` files from Rive's own MIT-licensed test assets (a button with a
boolean input; a rewards screen with five view models, including a trigger in a nested one).

## Sources

- Rive agent skill «rive» by Rive, Inc. (MIT, https://github.com/rive-app/skills): guidance adapted in our own words (keep motion and logic in the file and app code to loading, setting values and reacting; check the runtime version first; the designer keeps editing the same file; do not switch technology without asking). Licence in LICENSE.
- Rive web runtime `@rive-app/canvas` and Rive React by Rive, Inc. (MIT, https://github.com/rive-app/rive-wasm, https://github.com/rive-app/rive-react): API facts (`contents`, `stateMachineInputs`, view models, `RuntimeLoader.setWasmUrl`, the hooks).
- Rive React README (MIT): the facts about the Rive command-line tool and its account and export terms.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
