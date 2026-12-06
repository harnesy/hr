---
name: shot-prompts
description: Turn a request for generated footage or b-roll into a shot list with one prompt per shot (duration, aspect, model, reference images the hirer owns, what the shot must not show) and a review page the owner approves. Use when someone asks for AI-generated shots or b-roll and nothing is estimated or generated yet, or when an approved shot list must change.
---

# Shot list and prompts

**Route:** request → **shot-prompts** → cost-gate (estimate, owner's OK on the budget) → generate → take-review → rough-cut → hand-over to the video editor.
Before this skill: a brief from the owner, a product marketing manager or a social media manager. After it: `cost-gate`.

## When to use

- A new request for generated shots or b-roll: a mood opener, a cutaway, a background loop, a product-free scene.
- A shot list the owner already approved must change: any change is a new version, and needs a new estimate and a new OK.

Not for: screen recordings of a product (the video director), animated explainers built in code (the motion video maker, the HTML video designer, the math and explainer animator), 3D product scenes (the 3D motion designer), talking avatars or presenters of any person (not done at all).

## Inputs

- The brief: what the footage is for, where it runs (page, feed, slide), length, aspect, mood, what must never appear.
- Reference images the hirer owns, with who owns them and on what terms they may be used. No image of a real person.
- Tools: Python 3 (standard library only).

## Steps

1. **Read the brief back** in one paragraph: purpose, length, aspect, mood, exclusions. Ask only what blocks the list; put a working default on every other open point.
2. **Split into shots.** One idea per shot, 3 to 8 seconds each (our working default: generated shots drift and morph more the longer they run). Note what each shot does in the video (`purpose`).
3. **Pick provider and model per shot** from what the hirer has keys for: Runway (`gen4.5` for text or image to video, `gen4_turbo` for image to video, `veo3.1` or `veo3.1_fast` for Google's Veo 3.1 through Runway) or the Gemini API (`gemini-omni-1.2-flash`). Veo is no longer offered in the Gemini API itself (Google shut down its Veo previews there on 22 October 2026): Veo goes through Runway. Check the model's current fields in the provider's API reference before using a model this script does not know.
4. **Write each prompt** in plain description: subject, action, setting, style, camera position and movement, framing, lens and focus, light and colour. Then:
   - For one unbroken shot, say so ("single continuous shot, no scene cuts"): some models cut between shots by default.
   - Write the negatives into the prompt ("no people, no text, no logos"); use the `negative` field only where the model has one (Veo through Runway).
   - Describe the sound you want, or "no dialogue, no music"; footage is usually cut silent and the editor adds sound.
   - Name any text that should appear, word for word, or say "no text". Unplanned text comes out garbled.
   - Timing cues inside a shot are plain words ("after 2 seconds the camera stops").
5. **Fill the standing exclusions** (top-level `does_not_show`): real or identifiable people, faces or voices; brand names, logos, real products or packaging; copyrighted characters or artworks. Add the shot's own exclusions.
6. **Reference images:** only files the hirer owns, each with `owner` and `rights`, JPEG, PNG or WebP under 3.3 MB (they are sent inline). Keep the hirer's files where they are: reference them by path; never move, rename or edit them.
7. **Check:** `python3 scripts/shots.py check shots.json`. Fix every `ERROR`. A content-screen hit (a celebrity, "in the style of" a named person, a brand, a logo, a protected character) is rewritten; it is never waved through.
8. **Review page:** `python3 scripts/shots.py review shots.json --out work/shots-review.md`. It lists every shot and, per provider, what generating will send there. Send it to the owner with the plain line that generating sends the prompts and the listed reference images to that provider.

## Checks

- `shots.py check` exits 0.
- Every shot has a purpose, a prompt, a length the model takes, takes 1 to 4, and a "does not show" list.
- No prompt asks for a real person, a public figure, a likeness or a voice of someone real, a real brand or product, or a copyrighted character.
- The AI label line (`ai_label`) is set.

## Artefacts

- `shots.json` (the shot list) and `work/shots-review.md` (the owner's page). Example: `scripts/shots.example.json`.

## Hand-over

- **To the owner:** the review page. Next step after their OK on the shots: `cost-gate`.
- **To the copywriter:** any words meant to appear on screen, before the prompts are final.
- **To the contract reviewer:** any question about the rights to a reference image or to the output.

## Tools

`scripts/shots.py` checks a shot list and writes the review page. It reads the shot list and the reference files it names and sends nothing.

### Requirements

```sh
python3 --version   # 3.9 or newer, standard library only
```

### Example

```sh
cp scripts/shots.example.json shots.json      # then edit it
python3 scripts/shots.py check shots.json
python3 scripts/shots.py review shots.json --out work/shots-review.md
```

Exit codes: 0 ok, 1 usage error, 3 errors in the shot list.

## Sources

- Gemini API documentation, Gemini Omni Flash and Veo prompt guides (Google LLC, CC BY 4.0), adapted: prompt elements, single continuous shots, negatives in the prompt, audio and timing cues, naming on-screen text.
- Runway API reference, read 2026-12-06 (facts only): model fields, ratios and durations.
- heygen-com/skills (MIT), ideas only: name the exact on-screen text in the prompt.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
