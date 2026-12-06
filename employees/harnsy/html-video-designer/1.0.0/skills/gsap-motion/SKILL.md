---
name: gsap-motion
description: Write the paused GSAP timeline of each HyperFrames scene: positions and labels, eases by role, one hero move per shot, cuts that keep their motion across the seam, kinetic type (per-word reveals, SplitText, DrawSVG, MorphSVG), randomness only when seeded, finite repeats, and no more than three flashes in any second. Where GSAP's general advice breaks a seeked render, HyperFrames' rules win. Use when scenes exist and need motion, when motion reads as generated or jumps at a cut, or when titles must be animated.
---

# GSAP motion

The renderer never plays the timeline; it seeks it to one frame after another, in any order. Motion here is written so every frame is right on its own, and so the eye always knows where to look.

How far each step is proven: the timeline rules come from HyperFrames' skills and docs at release v0.10.15 (commit 7d2ff19577a7) and GreenSock's official agent skills; numbers for eases, holds and seams are their measured defaults, not ours (sources at the end). Read from HyperFrames' source and skills at v0.10.15; if a command answers differently from what is written here, stop and report it.

**Route:** request → video-brief → html-composition → **gsap-motion** (timelines) → frame-review → render-delivery → hand-over.
Before this skill: scenes with stable ids from `html-composition`. After it: `frame-review`.

## When to use

- Scenes are built and need their motion.
- A cut jumps, an entrance pops on, titles drift, or everything moves the same way.
- Kinetic typography: lines, words or letters carry the film.

## Inputs

- The scene files and the MOTION and SHOTS lines of `SPEC.md` (eases by role, durations in frames, the one hero move per shot).
- Beats per minute when there is music; the narration's measured line times when the film is narrated.
- GSAP in the project (see `html-composition`), plugins from the public `gsap` package only.

## Rules

**Seek-safe timelines.**

- One timeline per scene: `gsap.timeline({ paused: true })`, every tween placed with an explicit position, registered last: `window.__timelines["<id>"] = tl`. A timeline built after `document.fonts.load()` or other async work is registered only when the build is finished.
- Prefer `fromTo()` when both ends matter: it stays right after a backward or random seek. When several `from()` or `fromTo()` tweens hit the same property of one element, set `immediateRender: false` on the later ones.
- Sequence with the position parameter and labels (`"intro"`, `"<"`, `">"`, `"+=0.2"`, `"label+=0.3"`), never with `delay` chains; put shared `duration` and `ease` in the timeline's `defaults`.
- Animate `x`, `y`, `scale`, `rotation` and `opacity`, not layout properties; never read layout in `onUpdate`.

**Where GSAP's general advice and HyperFrames disagree, follow HyperFrames:**

- `autoAlpha` and `visibility` never on a `.clip`; HyperFrames shows and hides clips. On a nested layer inside a clip, `autoAlpha` is the way to hide it.
- No `gsap.utils.random()` or `Math.random()` without a seed: precompute the values, or use a small seeded generator written in the scene, so every render draws the same frame.
- No `repeat: -1` and no `yoyo` forever: compute a finite repeat count from the scene's duration.
- No `.play()`, `.pause()` or `.restart()` on any timeline or media; no ScrollTrigger, Draggable, Observer or `matchMedia` (web-page tools, not video).
- Text effects that pick random characters (ScrambleText) are used only when the same instant snapshotted twice gives the same frame.

**Motion craft** (HyperFrames' measured defaults; the spec or a reference the owner gave wins):

- **Ease by role:** arrivals land on a long tail (`expo.out`, `power4.out`); camera moves and colour floods ease both ways (`power2.inOut`); zoom-throughs and exits accelerate (`power3.in`). Linear only for rotation, progress and constant speed. The same `power2.out` at 0.5 s on everything reads as generated.
- **Timing:** a fast move takes 0.3–0.6 s; exits are 40–50% shorter than entrances; the next element starts when the previous is 30–50% done; stagger letters about a frame apart, words 60–120 ms, list items 40–80 ms.
- **Springs:** position and scale may bounce, opacity and colour never; `back.out(1.4)` and `elastic.out(1, 0.5)` are the nearest built-ins.
- **Titles land and hold dead still** until they leave; the motion moves on to the next element or the world behind. Vary entrances within a film: per word from `blur(6px)` and opacity 0 in about 0.13 s, 0.067 s apart; per word from light grey to ink; the whole line blurring in over 0.13–0.2 s; per letter for a name, 0.1 s apart.
- **Holds:** a line to be read holds 0.5 s plus 0.3 s a word, the last line at least 2 s.
- **Beat grid:** frames per beat = fps x 60 / BPM; compute each beat from its index and round it, never add a rounded beat again and again.

**Cuts and seams:**

- Cut at the fastest frame of a move, mid-motion on both sides: same axis, same direction, matched speed (mirror the ease: `power3.in` out, `power3.out` in).
- One dominant direction for ordinary cuts; a change of direction needs a visible cause (a click, an impact) or a chapter break; never ping-pong.
- Hand a concrete carrier across the cut (a cursor mid-path, a card that docks into the next layout); a plain crossfade has no carrier.
- When two stages of one element's move overlap (stage two starting while stage one is about 60% through, with a strong ease-in-out such as `expo.inOut`), the corner becomes an arc.
- Paint the stage: give the root an opaque background, or a seam where both scenes are partly transparent flashes white.
- 3 to 5 kinds of transition in a film, each caused by something on screen; at most a third of the seams between beats are hard cuts.

**Kinetic type:**

- Split text only after its font is loaded (`document.fonts.load('<weight> <size> "<family>"', text)`), then build and register the timeline; SplitText's `words` or `chars` with `font-kerning: none` on split characters.
- DrawSVG for strokes that draw on (stroke only, single-segment paths); MorphSVG for one shape becoming another; MotionPath for a path a mark travels; CustomEase when a named curve from `SPEC.md` is needed.
- Plugins come from the public `gsap` package; never a private registry, an auth token or a membership sign-up.
- No more than three flashes in any one second: full-frame colour swaps, strobing type and beat cuts on bright fields count. A montage that cuts faster than that keeps its brightness steady.

## Steps

1. **Read MOTION and SHOTS** in `SPEC.md`; list each shot's hero move, its ease and its frame range.
2. **Write the timeline** per scene with labels for each beat, the hero move first, secondary moves 100–200 ms after it at 50–70% of its travel.
3. **Write the seams** in the root: matched axis, direction and speed, the stage painted.
4. **Assert intent** where it matters: a `<scene>.motion.json` next to the scene (`appearsBy`, `before`, `staysInFrame`, `keepsMoving`) makes `check` verify it on the seeked timeline.
5. **Look at one move:** `HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 npx hyperframes@0.10.15 snapshot --range 2,4 --frames 8` around the hero move; `... keyframes --shot motion.png --selector '#id'` for a path that must arc or land.
6. **Check determinism:** snapshot the same instants twice (`snapshot --at 0,1.5,2.9`); any difference is a clock, random or async fault to fix.
7. Hand over to `frame-review`.

Write `...` as the full prefix of step 5.

## Do not promise

- GSAP for a tool that lets people build visual animations without code and competes with Webflow's visual animation builder: that is the Prohibited Use named in GSAP's Standard licence (unless Webflow consents in writing).
- That GSAP's licence will stay as it is: Webflow may change its terms. GSAP is free to use but not open source.
- Motion that looks right in a browser preview but has not been checked on seeked frames.

## Artefacts

- The scene timelines and root seams, `*.motion.json` assertions where used.
- Snapshot strips of the hero moves and the seams.

## Hand-over

- **To `frame-review`:** the project with lint clean and the motion snapshots.
- **To the owner:** any motion the spec asked for that cannot be made seek-safe, with the replacement proposed.

## Sources

- GSAP official agent skills gsap-core, gsap-timeline, gsap-plugins and gsap-performance, Copyright (c) 2026 GreenSock, MIT. Modified by harnsy: retold for seeked video; scroll, drag and framework parts not used; advice that breaks a seeked render replaced by HyperFrames' rules.
- HyperFrames agent skill `hyperframes` (motion, captions) and documentation (deterministic rendering, GSAP animation), release v0.10.15, Copyright 2026 HeyGen, Inc., Apache-2.0. Modified by harnsy: retold and shortened.
- HyperFrames community skill `vox-explainer` (Apache-2.0): motion continuity at cuts, overlapping stages, the white-flash guard. Modified by harnsy; its name, look and scripts not used.
- Facts only: GSAP Standard «No Charge» License (Webflow, effective 30 April 2025), the prohibited use; W3C WCAG 2.2 success criterion 2.3.1, cited by number.
- This employee is a harnsy product, not an official HyperFrames, HeyGen or GSAP product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
