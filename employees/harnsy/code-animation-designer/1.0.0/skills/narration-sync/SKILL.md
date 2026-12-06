---
name: narration-sync
description: Fit the motion of a Revideo explainer to a narration track someone else made - measure the track, turn its line boundaries into a table of cue times in seconds, hold each beat until its cue with holds computed from named constants, place the track with an Audio node from public/, and check the timing on the render. Never generates a voice. Use when a finished narration track (and its script or subtitle file) comes with the request, or when a narration line changed.
---

# Narration sync

The voice sets the pace. Motion Canvas solved this with time events dragged in its editor; Revideo 0.11.0 has no `waitUntil` or `useDuration`, so this skill keeps the same idea in code: the cue times live in one table, and every hold is computed from it.

How far each step is proven: the idea of time events is retold from the Motion Canvas documentation and the audio patterns of an MIT agent skill for Motion Canvas; the missing helpers were proven with the compiler on the installed 0.11.0 packages; the `Audio` placement and the computed holds were proven by our probe render with a 3 s stand-in track (sources at the end). Splitting a track into lines from its pauses is measurement, not listening: the owner confirms it.

**Route:** request → explainer-plan → scene-code → **narration-sync** → headless-render → frame-review → hand-over.
Before this skill: the scenes from `scene-code` and a narration track. After it: `headless-render`.

## When to use

- The request comes with a narration track (WAV, MP3 or M4A) and its script, from the owner or from the motion video maker.
- A narration line was re-recorded or the script changed: re-measure, update the cue table, re-render.
- Skip it for silent videos.

## Inputs

- The narration file and the script, one line per beat. Best: a subtitle file (SRT or WebVTT) or a cue list with start times from whoever made the track.
- The plan's beats and the scene's timing constants.

## Rules

- **Never make a voice.** No text-to-speech, no voice cloning, no cloud speech service. A missing or wrong line goes back to the owner or the motion video maker.
- **The file stays the owner's.** Copy the track into `public/audio/` of the project; never edit, re-encode or move the original. It stays on this machine.
- **One cue table.** `const CUE = {intro: 0.0, step1: 3.4, ...}` in seconds, measured from the track, at the top of the scene, with a comment saying where each number came from.
- **Holds are computed, not guessed:** `yield* waitFor(CUE.step2 - CUE.step1 - STEP1_ANIM)` where `STEP1_ANIM` is the sum of that beat's animation constants. A negative hold means the animation is longer than its line: shorten the motion, never speed up the voice.
- **Motion lands on the word, text stays readable:** the beat's key move finishes by its cue; text on screen still follows the reading rule from the plan.
- **You cannot hear.** Pauses found by measurement are proposals; the owner listens to the render once and confirms.

## Steps

1. **Measure the track:** `ffprobe -v error -show_entries format=duration -of csv=p=0 public/audio/<file>`. The plan's length becomes at least the track's length plus the end hold.
2. **Cue times:**
   - From a subtitle file or cue list: take each line's start time.
   - Without one: list the pauses with `ffmpeg -i public/audio/<file> -af silencedetect=noise=-35dB:d=0.35 -f null -` (our working default; adjust to the track's noise floor) (Revideo installs its own ffmpeg under `node_modules/@ffmpeg-installer/`; use that one if there is none on the machine), map pauses to script lines in order, and mark the table «measured from pauses, to be confirmed by ear».
3. **Write the cue table** and change each beat's final hold to a computed hold. Keep every animation duration a named constant.
4. **Place the track:** `yield view.add(<Audio src={'/audio/<file>'} play />)` at the start of the scene that starts with the narration (or `time={offset}` to start inside it). Never a URL.
5. **Typecheck** (`DISABLE_TELEMETRY=true npx tsc -p tsconfig.json`) and hand over to `headless-render`.
6. **Check on the render** (with `frame-review`): the audio stream is present and as long as the track; a still pulled at each cue time shows that beat's key state; the silent parts measured with `ffmpeg -ss <a> -to <b> -i out/<file>.mp4 -map 0:a -af volumedetect -f null -` are where the script has pauses. A change timed for t seconds shows on frame t x fps - 1 (Revideo keeps scene time a frame ahead; measured): pull the still one frame after the cue.
7. **Ask the owner to listen once** before anything goes out, naming the cue table as measured.

## Do not promise

- That the motion meets every word: cues are line-level unless the owner gives word times.
- A narration, a better take or a translation: those come from the owner or the motion video maker.
- That the levels are mixed or loudness-normalised: that is the video editor's work.

## Artefacts

- `public/audio/<file>` (a copy) and its licence or source line.
- The cue table in the scene, with its source (subtitle file, cue list, or measured pauses).
- The audio checks from the render.

## Hand-over

- **To `headless-render`:** the scenes with the cue table.
- **To the owner:** the cue table to confirm by ear.
- **To the video editor:** loudness, mixing, music beds and platform versions, with the MP4, the project and the narration as supplied.
- **To the motion video maker:** a voice-over that does not exist yet.

## Sources

- Motion Canvas documentation: time events (the problem of timing animation to a voice and the idea of named events), media (audio tracks and offsets). Copyright (c) 2022 motion-canvas, MIT. Modified by harnsy: the editor timeline replaced by a cue table in code, since Revideo 0.11.0 has no time-event helpers.
- Revideo documentation: the Audio component with local files. Copyright (c) 2022 motion-canvas (Revideo, a fork by Midrender), MIT. Modified by harnsy: remote example media removed.
- Motion Canvas agent skill `motion-canvas` (audio sync by events and durations), Copyright (c) 2025, by apoorvlathey, MIT. Modified by harnsy: rewritten for computed holds.
- Facts only: FFmpeg documentation (ffprobe, silencedetect, volumedetect); our own probe render with Revideo 0.11.0.
- MIT notice for the Motion Canvas and Revideo documentation (Copyright (c) 2022 motion-canvas) and the motion-canvas agent skill (Copyright (c) 2025, apoorvlathey): «Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.» Licence file: https://github.com/motion-canvas/motion-canvas/blob/7b91435c301d/LICENSE.
- This employee is a harnsy product, not an official Motion Canvas or Revideo product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
