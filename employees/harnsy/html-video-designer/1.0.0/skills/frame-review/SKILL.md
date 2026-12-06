---
name: frame-review
description: Check a HyperFrames project before anyone sees it - measure with check --json (errors and craft warnings such as unread lines, dead stretches, small text, an empty first frame, text outside the phone safe band), then look at snapshot sheets including a 360 px phone sheet, write ranked P0/P1/P2 notes, fix, and leave REVIEW.md. Use after any build or edit that changes timing or layout, before showing a preview to the owner or rendering.
---

# Frame review

`check` finds what is broken; this pass finds what is weak. The viewer sees the film once, at full speed, often on a phone: review it as a harsh motion director, not as its proud author.

How far each step is proven: commands, flags and check codes here were read from HyperFrames' source and skills at release v0.10.15 (commit 7d2ff19577a7; sources at the end). Read from HyperFrames' source and skills at v0.10.15; if a command answers differently from what is written here, stop and report it.

**Route:** request → video-brief → html-composition → gsap-motion → **frame-review** (check, sheets, notes, REVIEW.md) → render-delivery → hand-over.
Before this skill: a built project, lint clean. After it: the owner's look at the preview, then `render-delivery`.

## When to use

- After a new film is built, and after any edit that changes timing or layout.
- Before a preview goes to the owner and before any render.
- When the owner says a part feels wrong and the cause is not obvious.

## Inputs

- The project and its `SPEC.md` (the SHOTS lines and the QA frames).
- Tools: the pinned CLI with usage reporting off (`html-composition`), ffprobe.

Every command below starts with `HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_NO_UPDATE_CHECK=1 npx hyperframes@0.10.15`, shown as `...`.

## Rules

- **Measure, then look.** Where the numbers and your eye disagree, trust the numbers: a clipped label or a 0.6 s line looks fine on a contact sheet.
- **A warning is a question, not a rule:** fix it, or keep it on purpose and say why in `REVIEW.md` (a deliberate hold carries `data-hold`).
- **Notes are lines, not scores.** Never score a film out of 10; a score finds nothing to fix.
- **Say what was measured and what was only looked at.** Sound is measured, never heard: say so.
- **Frames stay on this machine.** Never `snapshot --describe` (it sends frames to an outside model).
- The phone safe band and «frame 0 is the thumbnail» are HyperFrames' practice and its checks, not platform specifications; report them as such.

## Steps

1. **Gate:** `... check --json`. Fix every error; while a lint error remains, layout and contrast are not audited («0 samples» means nothing was checked). Contrast failures carry a `suggestedColor`.
2. **Read the craft warnings** (codes as at v0.10.15):
   - `line_unread`: a line on screen too briefly to read;
   - `dead_stretch`: more than 3 s with nothing changing; `sweep_static`: a video of 3 s or more with no visible change at all;
   - `text_below_floor`: text under 2.6% of the frame's short side;
   - `first_frame_empty`: an empty first frame, which players may show as the thumbnail;
   - `film_silent`: a film over 15 s with no sound (fine when the owner asked for silence: say so);
   - `blank_span`: 0.5 s or more with nothing visible between two hard cuts;
   - `outside_safe_zone` (9:16): words or product outside the band HyperFrames checks on 1080 x 1920 (by default about 288 to 1248 px down and 120 to 888 px across, narrower lower down); `--safe-zone tiktok`, `reels` or `shorts` checks one platform's band;
   - `text_occluded`: text covered by another element.
3. **Sheets:** `... snapshot --review` writes, under `.hyperframes/artifacts/snapshots/` (or the folder given with `-o`), a beats sheet (each scene just after it starts and at its middle plus each beat), one strip per cut between scenes (`review-seam-NN.jpg`, 0.2 s either side) and a phone sheet of the beat frames at 360 px. Cuts inside one scene file need `snapshot --review --composition <scene>`. Open them all.
4. **Between the beats:** `... snapshot --range START,END --frames 8` around the hero move and the payoff.
5. **Describe each beat frame** in one sentence as a stranger would, naming every object. An object you would have to explain is a P0. Read the beat frames in order: does a stranger follow the story, each frame causing the next? Compare each with its line in `SPEC.md`.
6. **Go through the sheets once per question:** does each thing read as what it is (a real screen, not a mock-up); does the subject separate from the ground; is anything cropped, at the edge or under platform buttons; is every read long enough, does anything pop on without a move, jump at a cut, or move at once on one curve; which banned defaults are on screen; with the words covered, do the pictures still tell the story; can every line be read on the 360 px sheet?
7. **Sound:** `... audio <render.mp4> --json` on a draft render shows whether sound is there, where it hits and how loud. You cannot hear it; the owner listens.
8. **Write notes,** one line each: `t=4.2s · where · problem → exact change · what stays`. P0 breaks the read or the contract (unreadable, wrong, broken, a banned default in the hero shot); P1 weakens the film (a dead stretch, a soft payoff, a jumping seam); P2 is polish.
9. **Fix** every P0 and the P1s worth their time: text first, then timing, then detail. Copy or commit the project before fixing, so a fix that makes things worse can be undone. Snapshot only what changed, once; a second full pass only while a P0 is open. A film that feels busy: remove a third of the motion and keep the moves that lead the eye.
10. **A second pair of eyes** when your harness can start a helper: give it only `SPEC.md` and the sheets and ask for P0 and P1 lines in the same format.
11. **Write `REVIEW.md`** at the project root: the creative calls made and the storylines not built; what was measured and what was only looked at, and what nobody checked; the weakest shot and what you would change with more time; warnings kept on purpose and why. Put its short form in the reply.

## Do not promise

- That a film passing every check will look right: checks find what is broken, not what is weak.
- That the safe band matches every app, device or ad format: apps change their buttons; HyperFrames' band is a practical default.
- That the sound is good: it was measured, not heard.

## Artefacts

- The `check --json` output, the review sheets, the range strips.
- The P0/P1/P2 notes and what was done with each.
- `REVIEW.md`.

## Hand-over

- **To the owner:** a local preview (`... preview`, started only when the owner wants to scrub through it) or the sheets, with the short form of `REVIEW.md`. Wait for the owner's yes before rendering, unless the owner asked for the file or for no stops.
- **To `render-delivery`:** the approved project and `REVIEW.md`.
- **Back to `video-brief`:** a P0 that is a story problem, not a frame problem.

## Sources

- HyperFrames agent skill `hyperframes` (review, vertical and captions references) and `hyperframes-cli` (check, snapshot, audio), release v0.10.15, Copyright 2026 HeyGen, Inc., Apache-2.0. Modified by harnsy: retold and shortened; the desktop-app, hosted-share and feedback steps removed; the safe-band numbers presented as HyperFrames' check, not as platform facts.
- Facts only: HyperFrames CLI source at release v0.10.15 (check codes, the safe band, `snapshot --describe` sending frames to an outside model).
- This employee is a harnsy product, not an official HyperFrames or HeyGen product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
