---
name: video-brief
description: Turn a request for a promo, launch, feature or social video into the one thing it says, three storylines in words, and the picked one written as SPEC.md (numbers instead of adjectives, banned defaults, shots by frame) for the owner's approval. Use when a new video over about 15 seconds is asked for and nothing is built yet, when supplied documents must become a video, or when a review changed the film enough that the spec must change.
---

# Video brief

The brief is the contract for the film. Nothing is built until the owner has picked a storyline and said yes to the spec. Most weak videos are good motion around no story: a list of features, three cards in a row, a logo and a URL. This skill finds the story first and writes it down as numbers.

How far each step is proven: the method here is HyperFrames' own story and spec guidance at release v0.10.15 (commit 7d2ff19577a7), retold in our words (sources at the end). Read from HyperFrames' source and skills at v0.10.15; if a command answers differently from what is written here, stop and report it. The brief itself needs no tool.

**Route:** request → **video-brief** (storylines, SPEC.md) → html-composition → gsap-motion → frame-review → render-delivery → hand-over.
Before this skill: a request from the owner, a product marketing manager or a social media manager. After it: `html-composition` builds from `SPEC.md`.

## When to use

- A new launch, promo, feature, explainer or recap video over about 15 seconds.
- Documents, release notes or a page are supplied and must become a video.
- A review or the owner's notes changed the film: update `SPEC.md` before the build changes.
- Skip it for a small edit, captions on existing footage, or one kinetic line where the request is the story.

## Inputs

Ask for what is missing; state a default for the rest in one assumption line.

- **Message:** what the viewer should know or do at the end.
- **Viewer:** who watches, and the real task they do with the product.
- **Where it runs:** the platforms and shapes (16:9, 9:16, 1:1), sound on or off, the length as a range.
- **Facts:** the page, document, release note or the person's own words that every on-screen claim comes from.
- **Real material:** screens, recordings, footage, logo and font files, brand colours. Product takes of a live web product come from the video director.
- **Narration (optional):** a finished track and its script, from the motion video maker's voice-over or from the owner. This employee does not make voices.

## Rules

- **One thing.** One line: «you can now …», the one idea, or what changed and why it matters. A whole release is not one thing: take its headline.
- **One viewer, one real task.** That task is the spine, and one real piece of data (a query, a file, a number) travels through it from the hook to the payoff.
- **Facts apart from choices.** Every claim on screen traces to a source. Use the owner's copy as written. Never derive a claim the source did not make («40 min to 2 min» is not «20 times faster»); mark an example number as illustrative.
- **Real things only.** A screen you cannot get is a labelled placeholder («Screenshot: Settings, Motion»), named in the reply, never a drawn mock-up. Logos, icons and fonts are the brand's own files.
- **Source mode.** Supplied documents are ore, not an outline: never film them section by section. Pull out the recognition the audience already has, the claim that contradicts what they assume, the turn, the one mechanism a viewer can check on screen, and the real artefacts that back it. Beats the source cannot fill honestly are cut, not faked.
- **Words before pictures.** Storylines are words; nothing is built for any of them before one is picked.

## Steps

1. **Read the facts.** List every label, number and claim you may use, with where it came from.
2. **Write the one thing** and the one thing to remember, in the viewer's words, not a slogan.
3. **Three storylines.** Sketch five or more one-line ideas, each pairing a device (a moment in someone's day, the result first, life before and after, type carries the argument, a number lands) with a form (one continuous take, object-to-object chain, match cuts, cut on the beat, one frame that rebuilds). Keep the three that differ most; make one the bold one. For each: name, device and form, two sentences of what the viewer sees and feels, the first two seconds exactly, the beats in one line, the look in one line, the sound in one line.
4. **Recommend one** with the reason in one clause, save all three as `STORYLINES.md`, and send them to the owner. Stop until the owner picks, unless the owner asked for no stops (then build the recommendation and name the other two in one line each).
5. **Shape the beats.** For a launch of about 35 s, a common split: hook ~8%, tension ~12%, reveal ~8%, proof ~40% (the real task as 3 to 6 verbs, one each), payoff ~20% (the biggest moment, once, 60–80% in), claim ~8%, end card ~8% (the mark lands, the call to action holds 2–3 s). Length follows the story; a length in the request is a range, never padded.
6. **Write `SPEC.md`** at the project root with these fields: GOAL, OUTPUT (width x height, fps), TIME (seconds x fps = frames; beats per minute when there is music), LOOK (ground, ink, one accent and where it may appear; display and body faces with weight, size in px and tracking), OBJECTS, MOTION (eases by role, durations and staggers in frames), SHOTS (one line each: frame range, the one hero move, what the viewer reads and for how long, the sound, the hand-off to the next shot), BANNED, QA (the frames to check and what each must show).
7. **Turn every adjective into a number.** «Clean» becomes a grid and a ration (12 columns, 96 px margins, the accent on one word per shot); «dynamic» becomes cuts on the beat and one hero move per shot; «premium» becomes a material with numbers.
8. **Ban the defaults by name** unless the brand's own material uses them: a dark void with small things floating in it; glow, neon and particles; purple or blue gradients and glass cards; the cream-paper, serif, small monospace label look; everything fading and sliding up; text that moves while it is read; three cards in a row; a title over a dimmed screenshot; the logo docked in a corner.
9. **Get the owner's yes** to `SPEC.md`. A later change to shots, copy or length is a new version of the spec and needs a new yes.

## Composition numbers for SHOTS

- The hero of a shot fills at least 40% of the frame's height or width.
- One hero move per shot; secondary moves travel 50–70% as far and start 100–200 ms after it.
- Something new every 2–4 s.
- Text to be read: at least 28 px at 1080 (2.6% of the short side), held 0.5 s plus 0.3 s a word, the last line at least 2 s. Too many words: cut words, never shrink type.
- Titles: at most 6 words a line, one line on screen at a time.
- Frame 0 is treated as the thumbnail: never black, never a logo alone (HyperFrames' practice, checked by `first_frame_empty` in `frame-review`).

## Do not promise

- That a storyline will perform on any platform: views and reach are not something a brief can measure.
- A claim, number or comparison the source does not make, or a screen nobody can supply.
- A style «in the spirit of» a named publisher or studio, or a mocked competitor.
- A voice-over: narration comes from someone else.

## Artefacts

- `STORYLINES.md`: the three storylines, the recommendation, the owner's pick and date.
- `SPEC.md`: the approved spec with its version and the date of the yes.
- The fact list with a source for every claim, and the list of placeholders still waiting for real material.

## Hand-over

- **To `html-composition`:** the approved `SPEC.md`, the fact list, the brand files.
- **To the owner or the copywriter:** any line whose claim needs their word.
- **To the video director:** a request for a real product take, naming the screen per beat.
- **To the motion video maker or the owner:** a request for a narration track when the film needs a voice.

## Sources

- HyperFrames agent skill `hyperframes`, references story, spec and launch types, release v0.10.15, Copyright 2026 HeyGen, Inc., Apache-2.0. Modified by harnsy: retold and shortened; account, plan, paid-media and telemetry steps removed.
- HyperFrames community skill `vox-explainer` (Apache-2.0): the «source is ore» method only. Modified by harnsy; its name, look and scripts not used.
- O*NET 31.0 Database, Special Effects Artists and Animators 27-1014.00, USDOL/ETA (CC BY 4.0): storyboards that map the flow. Modified by harnsy.
- This employee is a harnsy product, not an official HyperFrames or HeyGen product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
