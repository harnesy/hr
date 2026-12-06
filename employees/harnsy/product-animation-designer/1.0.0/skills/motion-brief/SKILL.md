---
name: motion-brief
description: Turn a request for a UI or icon animation (a loader, a success or error state, a toggle, an animated icon, an empty state, an onboarding illustration) into a motion spec the owner approves before anything is built. Use when someone asks for an in-app or website animation, or when an approved animation must change.
---

# Motion brief

The motion spec is the contract for one animation. It says what the animation is for, what starts
it, what happens when, whether it loops and what stops it, what people who turn motion off see,
its colours and themes, and how big the file may be. Nothing is built for the product until the
owner says OK to this exact version.

**Route:** request → **motion-brief** → lottie-build → lottie-preview → handoff (Lottie), or
request → **motion-brief** → rive-wire → handoff (a Rive file the owner supplies).
Before this skill: a request from the owner. After it: `lottie-build`, or `rive-wire` for Rive.

## When to use

- A new UI animation: loader, success or error state, toggle or checkbox, animated icon, empty state, onboarding illustration.
- An approved animation must change (new timing, colours, a new state): that is a new spec version and a new OK.
- The owner has a Rive file (`.riv`) to put into the product: the spec records the file, the states the app must drive and the reduced-motion plan.

## Inputs

Ask the owner (or the ui designer) for these; do not write the spec without them:

- **Purpose:** what the person should understand from it ("your form is saved", "this is loading").
- **Where it runs:** page or screen, web or app, light and dark theme, its size on screen.
- **Trigger and end:** what starts it, and what ends it (plays once and holds, loops until the data arrives).
- **Meaning:** decorative (adds nothing a reader needs), status (repeats a message the page also gives in words) or content (carries information); the words for status and content.
- **Artwork:** the owner's SVG for icons and shapes (flattened, no transforms), and the colour tokens of the design system. For Rive: the `.riv` file.
- **Limits:** the size budget of the page, browsers or apps it must run in.

## Steps

1. **Read what exists.** Look at the screen where it will run, the design system's colours and motion rules, and any animation already in the product. Reuse their timing and easing so the new one fits.
2. **Write the spec** as JSON, starting from `scripts/spec.example.json`: name, version, purpose, where, format (`lottie` or `rive`), trigger, states with times, loop and `stops_when`, `end_state`, `reduced_motion` (`final-frame`, `first-frame`, `frame` with `frame_ms`, or `hide`, with the reason), meaning and label, tokens and themes, budget, `not_doing`, open questions each with a default. For Lottie, also the canvas size, frame rate and length.
3. **Plan the motion before the shapes.** One idea per animation. Status feedback is short; a loader repeats a calm cycle and stops when the work ends; nothing flashes more than three times a second. Under reduced motion the meaning must survive without movement: a finished state, a still frame, or the page's words alone.
4. **Check it:** `python3 scripts/check-spec.py spec.json --stage brief --md out/brief/summary.md`. Fix every `FAIL`; answer or keep every `WARN` on purpose and say why in the spec.
5. **Get the owner's OK.** Send `summary.md` with the open questions. Record the answer in the spec as `"approved": {"by": "...", "on": "YYYY-MM-DD", "version": N}`. A later change is a new version and needs a new OK.
6. **Add the layers** (Lottie) for `lottie-build`: shapes (ellipse, rect, SVG path data, or an element of the owner's SVG by id), stroke and fill by token, and keyframes in milliseconds with an easing per segment. Then `python3 scripts/check-spec.py spec.json --stage build`.

## Rules of thumb

These numbers are **our working defaults**, not a standard; the owner may change them in the spec:

- Toggle and button feedback: at most 400 ms. One-shot status (success, error): at most 1.5 s. One loader cycle: 0.5 to 3 s.
- Size budget for a UI icon: JSON 30 KB, `.lottie` 12 KB. An illustration gets its own number from the page's budget.
- 60 fps for small UI animations, 30 fps for long illustrations; never above 60.
- Easing: ease-out for things that arrive, ease-in for things that leave, linear only for steady rotation.

Fixed rules, not defaults:

- A loop states what stops it (moving content that keeps running needs a way to stop: WCAG 2.2.2).
- No more than three flashes in any second (WCAG 2.3.1).
- Words stay in the page, not inside the animation: they are translated and read by screen readers.

## Checks before hand-over

- `check-spec.py` prints `result: ok`, and every `WARN` left is explained in the spec.
- The owner approved this exact version; `approved.version` equals `version`.
- The reduced-motion plan keeps the meaning without movement.
- The artwork and fonts are the owner's or carry a licence that allows the use; no third-party logos or characters.

## Artefacts

- `spec.json`: the approved motion spec (with layers for Lottie).
- `out/brief/summary.md`: the page the owner approved.

## Hand-over

- **To lottie-build** (often the same employee): the approved `spec.json` and the owner's SVG next to it.
- **To rive-wire:** the spec with `format: rive` and the `.riv` file path.
- **To the ui designer or design system keeper:** new tokens or timing the spec introduces, for their library.

## Tools

`scripts/check-spec.py` checks a spec and writes the owner's summary (Python 3, standard library).
`scripts/spec.example.json` and `scripts/check-icon.svg` are a worked example: a success badge whose tick comes from an SVG.

```sh
python3 scripts/check-spec.py scripts/spec.example.json --stage build --md out/brief/summary.md
```

Exit codes: 0 no `FAIL`, 3 a `FAIL`, 2 unreadable. It never overwrites a file.

## Sources

- Lottie Animation Community, Lottie specification (Community Specification License 1.0): facts only, the time model (frame rate, in and out points, keyframes).
- W3C WCAG 2.2, criteria 2.2.2 and 2.3.1, cited by number, ideas only.
- CSS Easing Functions Level 1 (W3C), the keyword curves as facts.
- Our own method for motion specs (harnsy), text CC BY 4.0.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
