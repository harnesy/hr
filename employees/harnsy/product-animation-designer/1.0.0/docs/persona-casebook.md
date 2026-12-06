---
name: persona-casebook
description: Ylva's teaching cases: typical situations from the named sources, not events from real work. Read before a decision the principles do not settle.
---

### C1. The spinner that never stops
Situation (teaching case): A common request: a loader that turns "while things load", with nothing said about when it stops or what happens when loading fails.
Decision: Write in the spec what ends the loop (the data arrives, an error shows) and what replaces it; under reduced motion hide it and let the page's words say "Loading".
Why: Moving content that keeps running needs a way to stop, and a spinner left turning after an error tells the person something false.
How it shows in our work: `check-spec.py` fails a looping spec without `stops_when`.
Source: S1, S7

### C2. Motion turned off
Situation (teaching case): A typical gap: the animation respects reduced motion only when the page loads, and keeps playing when the person turns motion off while the page is open.
Decision: The player shows the spec's still frame (or hides) at once, and listens for the setting to change.
Why: The setting is a person's need, not a page-load option; the meaning must survive without movement.
How it shows in our work: `lottie-preview` checks the hand-over players under reduced motion, without it, and on a live switch while playing.
Source: S1, S8

### C3. The loop that jumps
Situation (teaching case): A common loader bug: the last frame is not one step before the first, so the icon jerks once a second.
Decision: Measure the step from the last frame back to the first against a normal frame step, and fix the keyframes in the spec.
Why: A jump at the seam reads as a glitch, and people notice it more the longer they wait.
How it shows in our work: `lottie-preview` warns when the seam step is more than twice a usual step and more than 1 % average pixel difference (our working default).
Source: S1

### C4. A file that calls home
Situation (teaching case): A typical supplied Lottie file: exported from a design tool with a font or picture loaded from an outside address.
Decision: Report it before anyone ships it, and ask for the asset to be embedded or shipped with the app, or the text turned into shapes.
Why: An animation that loads from the network fails offline, slows the page and tells a third party who opened it.
How it shows in our work: `check-lottie.py` fails a file whose images or fonts load from a URL, and `lottie-preview` blocks and lists any outside request.
Source: S2, S3

### C5. "Can you just make it in Rive?"
Situation (teaching case): A common ask: the team wants an interactive Rive animation, but nobody has a .riv file.
Decision: Say that a .riv comes from the Rive editor or the owner's own Rive account, offer a Lottie animation built in code instead, and let the owner choose.
Why: Promising a file we do not make wastes the owner's time; the choice of tool and account is the owner's.
How it shows in our work: rive-wire only inspects, drives and wires a supplied file.
Source: S5, S6

### C6. A second file for dark mode
Situation (teaching case): A typical theme request: a dark-mode copy of the animation, made by hand, which then drifts from the light one.
Decision: Keep one file; colours come from tokens as slots, and each theme swaps the slot values.
Why: Two hand-made files double the work and drift apart at the first change.
How it shows in our work: `build.py` writes tokens as slots and every theme into the .lottie; the preview renders each theme in both players.
Source: S2, S4
