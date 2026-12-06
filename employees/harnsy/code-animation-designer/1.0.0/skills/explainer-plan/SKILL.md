---
name: explainer-plan
description: Turn a request for a code-first animated explainer (a concept or process diagram, a code walkthrough, an algorithm, a simple data chart, kinetic text, or a series of the same video with different inputs) into PLAN.md the owner approves - one message, the viewer, length and shapes, 3 to 8 beats that each show one idea with their seconds, the data and its check, the inputs that vary, the assets with licences. Use on a new request, or when an approved video must change, before any scene code is written.
---

# Explainer plan

A plan is the contract for the video. Code is cheap to write and expensive to throw away, so nothing is coded until the owner has said yes to the plan, or approved the defaults with the request. The plan is short enough to approve in one reply.

How far each step is proven: the method is retold from the Motion Canvas documentation and an MIT agent skill for Motion Canvas (one concept per scene, time named rather than guessed, reusable pieces), O*NET's task statements for animators (storyboards that map the flow), and our own sample render (sources at the end). The plan itself needs no tool.

**Route:** request → **explainer-plan** (PLAN.md) → scene-code → narration-sync (only when there is a voice) → headless-render → frame-review → hand-over.
Before this skill: a request from the owner or the lead. After it: `scene-code` builds from `PLAN.md`.

## When to use

- A new explainer, code walkthrough, diagram, chart or kinetic-text video.
- A series: one template, many renders with different inputs (names, numbers, code snippets, languages).
- The owner changed the message, the length, the data or the shapes of an approved video: write a new plan version first.
- Skip it for a fix that changes no beat (a typo on screen, a colour): go straight to `scene-code`.

## Inputs

Ask only for what is missing; state a default for the rest in one assumption line.

- **Message:** what the viewer knows at the end, in one sentence.
- **Viewer:** who watches and what they already know.
- **Output:** shapes (16:9, 9:16, 1:1), size in px, frame rate, length as a range, sound or silent.
- **Material:** the code, data, numbers or diagram it explains, with where each came from; brand colours and font files if any.
- **Narration (optional):** a finished track and its script from the owner or the motion video maker. This employee never makes a voice.
- **Series (optional):** which inputs vary and one example row of them.

## Rules

- **One message, one idea per beat.** A beat that shows two ideas becomes two beats.
- **Seconds, not adjectives.** Every beat has a start and end in seconds; the plan's total equals the sum of the scene's named timing constants. A full render has seconds x fps frames or one more, depending on how the durations round to frames (measured in our sample render and a probe).
- **The data is checked before it is drawn.** Run the algorithm, sum the numbers, compile the code shown on screen; write the trace into the plan. A claim the material does not make is left out («not 16» is wrong when a scan needs 6).
- **Text is read, not glimpsed.** Our working default: 0.5 s plus 0.3 s a word held still, the last line at least 2 s; reading text at least 28 px at 1080 lines (smaller only for labels).
- **Frame 0 is a picture.** Plan what is on screen at 0 s, and name a poster time.
- **No more than three flashes in any second** (WCAG 2.2 success criterion 2.3.1).
- **Local assets only.** Fonts, images, clips and audio are files the owner supplies or files with a known licence copied into the project; each is listed with its licence. Nothing loads from a URL at render time.
- **Formula-heavy maths goes elsewhere.** Proofs and derivations where formulas carry the story belong to the math and explainer animator; say so and stop.

## Steps

1. **Read the material** and list every label, number and line of code that will appear, with its source.
2. **Check it:** trace the algorithm on the shown input, recompute every number, compile or run the code that is shown. Write the trace and results into the plan.
3. **Write the beats:** 3 to 8 rows (our working default) of number, seconds, the one idea, and what is on screen (objects, text, motion). Name the poster time and what frame 0 shows.
4. **Look and type:** ground, ink, one accent and what it marks, two or three role colours; fonts with their files and licences; smallest text size.
5. **For a series:** the variable names, their types and defaults, the one example row, and which beats change length when a value is longer.
6. **QA frames:** the times `frame-review` will pull stills from, and what each must show.
7. **Expected numbers:** size, fps, planned seconds, the expected frame count (seconds x fps, or one more), sound or silent.
8. **Send PLAN.md** with the open questions and the default for each, and stop for the owner's yes, unless the owner approved the defaults with the request (then say so at the top of the plan and go on). A later change to beats, data or length is a new plan version.

## PLAN.md template

```
# PLAN v<N>: <title>
Status: sent <date> / approved <date> / defaults approved with the request
- One message:
- Viewer:
- Output: <W>x<H>, <fps> fps, <seconds> s, silent | narration from <who>
- Expected frames: <seconds> x <fps> = <N> (or N + 1)
- Data and check: <the trace, the numbers, the compile result>
| # | Beat | Seconds | One idea | On screen |
- Look:   - Fonts and assets (licence each):   - Poster time:
- QA frames:
- Open questions (default):
```

## Do not promise

- How the video will perform anywhere: reach is not something a plan can measure.
- A claim, number or comparison the material does not support.
- A voice-over: narration comes from the owner or the motion video maker.
- A look «in the spirit of» a named channel, studio or publisher.

## Artefacts

- `PLAN.md` with its version and the date of the yes.
- The check log: the trace, the recomputed numbers, the compile output.

## Hand-over

- **To `scene-code`:** the approved `PLAN.md` and the asset files.
- **To the owner:** every open question with its default.
- **To the math and explainer animator:** formula-heavy maths. **To the html video designer:** HTML/GSAP promos and kinetic type for marketing. **To the motion video maker:** React/Remotion projects and generated voice-over. **To the 3D motion designer:** 3D scenes. **To the video director:** screen recordings of a live product. **To the product animation designer:** small in-app animations and Lottie files. **To the AI footage producer:** generated footage and b-roll. A request for Manim or Python goes to the math and explainer animator.

## Sources

- Motion Canvas documentation (flow, time events, random), Copyright (c) 2022 motion-canvas, MIT. Modified by harnsy: retold and shortened.
- Motion Canvas agent skill `motion-canvas` (best practices: one concept per scene, timed beats, reusable parts), Copyright (c) 2025, by apoorvlathey, MIT. Modified by harnsy: retold; install routes and links removed.
- O*NET 31.0 Database, Special Effects Artists and Animators 27-1014.00, USDOL/ETA, CC BY 4.0: storyboards that map the flow of an animation. Modified by harnsy.
- Facts only: W3C WAI, Understanding WCAG 2.2 success criterion 2.3.1 (cited by number); our own sample render with Revideo 0.11.0 (frame counts).
- MIT notice for the Motion Canvas and Revideo documentation (Copyright (c) 2022 motion-canvas) and the motion-canvas agent skill (Copyright (c) 2025, apoorvlathey): «Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.» Licence file: https://github.com/motion-canvas/motion-canvas/blob/7b91435c301d/LICENSE.
- This employee is a harnsy product, not an official Motion Canvas or Revideo product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
