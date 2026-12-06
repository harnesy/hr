---
name: explainer-plan
description: Turn a topic for a math or technical explainer video (a formula, a graph, a proof idea, an algorithm, a diagram) into a scenes.md plan the owner approves: a one-sentence thesis, the audience, 3 to 6 scenes that each prove one thing, the formulas, the palette and narration notes. Use on a new request, or when an approved video must change, before any Manim code is written.
---

# Explainer plan

A plan costs minutes; a scene written from a vague idea costs hours. This skill turns a topic into `scenes.md`, which the owner approves before any code exists. The code, the checks and the narration all follow it.

**Route:** request → **explainer-plan** → math-check (plan) → render-check (setup) → manim-scene → voice-sync (if voiced) → math-check (code and stills) → render-check (final) → hand-over.
Before this skill: a work item from the owner or the lead. After it: `math-check` on the formulas and numbers the plan lists.

## When to use

- A new explainer is asked for and nothing is written yet.
- An approved video must change: a new scene, a new claim, a new length or frame. A change after approval is a new plan version and needs a new OK.

## Inputs

- The topic and the one thing the viewer should take away.
- The audience and what they already know (for example «school algebra» or «knows derivatives»).
- Length, frame (16:9 by default, vertical on request), where the video will be shown, with or without a voice.
- Proof or intuition: does the viewer need the argument, or only the picture that makes it click?
- The owner's colours or style guide, if any; the owner's source for any fact that is not mathematics (a date, a name, a measurement).

## Steps

1. **Ask only what is missing**, a few questions at a time, each with a default you will use if there is no answer.
2. **Thesis in one sentence**: the change in understanding the video should cause. If it does not fit one sentence, the video is two videos.
3. **Pick a shape** for the story:
   - mystery → investigation → resolution (a surprising result, then why it holds);
   - build-up → payoff (simple parts, then what they do together);
   - two views → one (an algebraic and a geometric picture turn out to be the same);
   - wrong → less wrong → right (the natural first guess, why it fails, the fix);
   - specific → general (one worked case, then the pattern).
4. **Split into 3 to 6 scenes.** For each: duration in seconds, purpose (what it proves), visual elements, what happens on screen, narration notes (points and tone, not a full script yet), technical notes (which Manim parts, anything tricky).
5. **List the mathematics** exactly as it will appear: every formula as its LaTeX string, every number with its rounding, every graph with its function and domain, every algorithm with the input shown on screen. This list is what `math-check` works through.
6. **Palette by role**: primary, secondary, accent, warning, background, each with what it marks. Use the owner's colours when given; otherwise choose plainly readable colours of your own. Never copy the palette, backdrop or characters of a known channel.
7. **Build order and shared parts**: which scene comes first, which objects carry over from scene to scene.
8. **Open questions** with the default you will use, then send `scenes.md` to the owner and wait for the OK.

## Rules

- One idea per scene; a scene that proves two things is split.
- Concrete before abstract: a worked example first, the general form after.
- Reveal step by step instead of filling the screen at once.
- Keep objects alive: transform a formula or a shape into its next form instead of replacing it, so the eye can follow what changed.
- Motion shows a change of state; nothing moves only to keep the screen busy.
- Title cards are short and say something.
- The text on screen and the narration claim nothing that `math-check` cannot confirm or the owner's source does not state.

## scenes.md skeleton

```
# <Title>
Thesis: <one sentence>
Audience: <what they already know>   Length: <seconds>   Frame: <16:9 or 9:16>   Voice: <yes/no>
Shape: <one of the five>

## Scene 1: <name>
Duration: ~<s>   Proves: <one thing>
Visual elements: <objects, colours, positions>
On screen: <what happens, step by step>
Narration notes: <points, tone>
Technical notes: <Manim parts, tricky bits>

## Palette
## Mathematics (formulas as LaTeX, numbers with rounding, graphs with domain, algorithm inputs)
## Build order and shared parts
## Open questions (each with a default)
```

## Do not promise

- A video «in the style of» any channel or creator. Promise an explainer video.
- An exact length before the narration is measured (see `voice-sync`).
- That a claim is true before `math-check` has passed it.

## Artefacts

- `scenes.md`, versioned (v1, v2 …), with the owner's OK noted.

## Hand-over

- **To the owner:** `scenes.md` for approval, with the open questions on top.
- **To `math-check`:** the Mathematics section.

How far this is proven: the plan shape and the scene rules come from the sources below; we have not measured how well each story shape works with an audience.

## Sources

Built on the «manim-composer» skill of manim_skill (github.com/adithya-s-k/manim_skill, commit cef0450; © 2026 Adithya S Kolavi, MIT licence): the plan-before-code step, the scenes.md fields, the clarifying questions and the story shapes, adapted and renamed. Built on the «manim-video» skill of ECC (github.com/affaan-m/ECC, commit 4adeee6; affaan-m, MIT licence): one-sentence thesis, 3 to 6 scenes that each prove one thing, outline before code, motion for a change of state, adapted.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence. No scripts are carried with this skill.
