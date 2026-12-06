---
name: edit-plan
description: Turn a finishing request (footage someone else shot or rendered, plus where the video will run) into an edit job file - a cut list with in and out points, captions, loudness target and delivery formats - and check it against the real source files before anything is cut. Use when footage arrives for editing, when the owner changes the cut, or before a batch of platform versions is rendered.
---

# Edit plan

The job file is the contract for the edit. It says which seconds of which source go where, which captions go on top, how loud the result is, and which files come out. Nothing is cut until the owner approves it.

**Route:** request → **edit-plan** → cut-and-join → captions-burn → loudness → deliver → hand-over.
Before this skill: footage from the video director, the motion video maker, the 3D motion designer, the math and explainer animator, the HTML video designer, the owner or a camera person. After it: `cut-and-join`.

## When to use

- Footage arrived and a short, a cut-down or a set of platform versions is asked for.
- The owner changed the order, the length or the formats of an approved edit.
- Before a batch: many deliverables from one master.

## Inputs

Ask the owner (or the product marketer, the social media manager) for:

- **The footage** and who made it, with its licence: own footage, the video director's take, a render from the motion video maker, the 3D motion designer, the math and explainer animator or the HTML video designer, licensed stock. Footage, music and fonts with no licence on record stay out.
- **The message and the length:** what the viewer takes away, and the target length.
- **Where it runs:** each platform or page, so the formats can be chosen (vertical 9:16, square 1:1, portrait 4:5, landscape 16:9).
- **Sound:** speech, music or none; the loudness target if the owner has one.
- **Captions:** the approved caption text (SRT or WebVTT) or the copy to time; the copywriter owns the words.
- Tools: Python 3; ffprobe; optionally PyAV (`pip install av`) for faster keyframe reads.

## Steps

1. **Watch every source** and write down usable moments with times. Take the in and out points from the frame counter, not from memory.
2. **Write the job file** (`scripts/job.example.json` shows every field): `name`, `canvas` (the master's frame size and fps), `clips` in edit order (`id`, `src`, `in`, `out`, optional `gain_db` and `note`), `captions`, `loudness` (`target`, `tp`), `deliver` (one entry per output: `preset`, `fit`, optional `name`, `focus_x`, `focus_y` and any preset value to override).
3. **Check it:** `python3 scripts/plan.py check job.json --timeline work/timeline.json`. It reads every source, prints the edit timeline with the cut times and the total, and lists problems. Fix every `problem:` line; read every `note:` line (a source without sound, a frame-rate change).
4. **Cuts and keyframes:** `python3 scripts/keyframes.py <source> --job job.json` says, for each in point, whether a stream copy would start on the right frame. The cut-and-join step re-encodes every segment, so this matters only when the owner asks for a lossless copy cut: then only `copy ok` points may be copied.
5. **Check the platform pages.** For each delivery, open the platform's current spec page (sizes, length limit, safe zones, loudness) and override the preset in the job if it differs. The presets are working defaults, not the platform's promise.
6. **Send the plan to the owner:** the timeline, the formats, the loudness target, what is left out and why, and open questions with a default answer each. Cut after the OK. A change after the OK is a new version of the job file and needs a new OK.

## Checks

- `plan.py check` prints `ok`.
- The total fits the target length and every platform's current length limit.
- Every source, font and music track has a licence on record that allows this use.
- The captions end before the edit does, and their text is the approved copy.

## Artefacts

- `job.json` (approved version), `work/timeline.json`, the owner's OK with its date.

## Hand-over

- **To cut-and-join:** the approved job file.
- **To the owner:** the timeline and open questions. Nothing is published or uploaded by this skill.
- **Back to the video director, or to whoever rendered it (the motion video maker, the 3D motion designer, the math and explainer animator or the HTML video designer):** a shot that is missing, too short, or shows something it must not (a real name, a key on screen) is a re-take or re-render request, never a blur over a whole frame.

## Tools

`scripts/plan.py` checks a job file against its sources and prints the timeline; `scripts/keyframes.py` lists the keyframe at or before each cut (PyAV when installed, else ffprobe); `scripts/job.example.json` is a job file with every field.

### Requirements

```sh
ffprobe -version | head -1
python3 --version          # Python 3.9 or newer, standard library only
python3 -c "import av" 2>/dev/null && echo "PyAV present (optional)"
```

### Example

```sh
python3 scripts/plan.py check job.json --timeline work/timeline.json
python3 scripts/keyframes.py footage/take-03.mp4 --job job.json
```

Exit codes: `plan.py` 0 ok, 1 problems, 2 unreadable job; `keyframes.py` 0 on a readable file.

## Sources

- JosiahSiegel/claude-plugin-marketplace, plugins `ffmpeg-python` (PyAV integration: demuxing packets, keyframe flags) and `ffmpeg-core` (command syntax), MIT, © 2025 Josiah Siegel: ideas adapted in our own words.
- digitalsamba/agent-video-toolkit, skill `ffmpeg` (trim and concatenate notes: stream copy can lose frames at a cut that is not on a keyframe), MIT, © 2024 Digital Samba: adapted.
- FFmpeg and ffprobe documentation (LGPL-2.1+): option names as facts only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
