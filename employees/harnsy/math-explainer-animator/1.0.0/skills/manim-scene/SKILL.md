---
name: manim-scene
description: Write Manim Community scenes in Python from an approved scenes.md: one scene class per plan scene, formulas split for colour and step-by-step transforms, axes and graphs, value trackers, camera moves; rebuild ManimGL code the owner brings in Manim Community. Use after the plan is approved and its math is checked, or when a scene must be fixed after a still or render check.
---

# Manim scene

The scene code is the video's source: anyone with the project can render it again. This skill writes it in Manim Community (the `manim` package on PyPI), one class per scene of the approved plan.

**Route:** request → explainer-plan → math-check (plan) → render-check (setup) → **manim-scene** → voice-sync (if voiced) → math-check (code and stills) → render-check (final) → hand-over.
Before this skill: an approved `scenes.md` whose formula list passed `math-check`, and a project set up by `render-check`. After it: `voice-sync` when the video has a voice, then `math-check` on the code and stills.

## When to use

- The plan is approved and checked, and its scenes must be written.
- A still or render showed a problem in a scene.
- The owner brings Manim code to fix, extend or convert.

## Inputs

- `scenes.md` and the checked formula list from `math-check`.
- The project from `render-check` (a `uv` project with `manim` added).
- Code the owner brings, if any, and where it came from.

## Steps

1. **Check where any brought code comes from** before reading it closely. Code from 3Blue1Brown's video repository (`3b1b/videos`) or from manim_skill's manimgl-best-practices folder or any examples/ folder of manim_skill (derived from 3b1b/videos even where labelled MIT) or from any source under a non-commercial or share-alike licence (CC BY-NC, CC BY-SA, CC BY-NC-SA) is not converted or adapted: tell the owner that a port would be a derivative under that licence, and offer to write the scene fresh from the plan. Code of unknown origin: ask the owner.
2. **Tell which Manim it is for.** `from manim import *` (or `import manim`) is Manim Community. `from manimlib import *` (or `import manimlib`) is ManimGL. `from manimlib.imports import *` is an old ManimCairo snippet.
3. **Write one scene class per plan scene**, named after it, in one file per video. Each class has a `construct` method; shared objects and colours live in one helper module, not copied between scenes.
4. **Formulas.** `MathTex` for mathematics (it wraps the string in a math environment); `Tex` for text with LaTeX, where math goes between `$` signs. Use raw strings (`r"..."`). To colour or move a part, split it first: either `substrings_to_isolate=[...]` or double braces in the string (`r"{{ a^2 }} + {{ b^2 }} = {{ c^2 }}"`). `set_color_by_tex` needs an exact match of a part, so isolate the part before colouring it; a sub- or superscript to isolate goes in curly braces. Use `index_labels(formula[0])` while writing to see the index of each glyph, then remove it.
5. **Derivations step by step.** Move from one line to the next with `TransformMatchingTex` so matching parts travel and the rest fades; use `ReplacementTransform` when an object is replaced for good. Never retype a whole line when one term changes.
6. **Graphs and diagrams.** `Axes` (or `NumberPlane`) with ranges from the checked list; `axes.plot(function, x_range=...)` for curves; `get_graph_label`, `get_vertical_line` with `input_to_graph_point`, `get_area` and `get_riemann_rectangles` for the usual calculus pictures. Number an axis wherever the narration points at a value (`numbers_to_include`; for whole numbers on a fractional tick step add `decimal_number_config={"num_decimal_places": 0}`). `Graph` and `DiGraph` for node-and-edge diagrams; `Code` for program listings.
7. **Changing values.** A `ValueTracker` holds a number; objects follow it through `add_updater` or `always_redraw`; a `DecimalNumber` shows it. Animate the tracker, not each object. Place labels for the whole range the tracker moves through, not only its start, and line a `DecimalNumber` up with the «=» of its label (`match_y`), not with the label's centre.
8. **Layout and camera.** Place with `next_to`, `to_edge`, `move_to` and `VGroup(...).arrange(...)`; keep a margin from the frame edges. For zoom and pan use `MovingCameraScene` and animate `self.camera.frame`. For a vertical video lay out for the narrower frame (see `render-check`).
9. **Timing.** `run_time` sets an animation's length; `rate_func` its easing; `LaggedStart` and `lag_ratio` stagger a group. Leave `self.wait()` after a key moment so the viewer can take it in. When the video has a voice, `voice-sync` sets these from the narration instead.
10. **Sections.** Mark scene parts with `self.next_section("name")` when the finisher needs separate clips; each section needs at least one animation or wait.
11. **Render a still of each scene** (`render-check`) and fix layout before moving on.

## Converting ManimGL code

Only for code the owner may let you adapt (step 1). Rebuild, do not translate line by line:

- Imports become `from manim import *`; the command `manimgl` becomes `manim`.
- An `InteractiveScene` becomes a `Scene` (or `MovingCameraScene` when the GL code moves `self.frame`).
- GL's `Tex(R"...")` for mathematics becomes `MathTex(r"...")`; GL's `ShowCreation` becomes `Create`.
- Every other class or method is looked up in the Manim Community documentation and replaced with what it offers there; when nothing matches, rebuild the effect from simpler parts and tell the owner what differs.
- Compare a still of the converted scene with the owner's GL render, if the owner has one.

## Rules

- Manim Community only for new code. ManimGL is read, never written.
- Every class, method and argument you use is in the Manim Community documentation for the installed version. Notes from community skills or tutorials are leads, not facts: check each one in the official docs first (some videos and tutorials on installing and using Manim are outdated).
- Draw only what `math-check` passed: the strings in `MathTex` are the checked strings.
- One idea per scene, revealed step by step; objects transform rather than vanish and reappear.
- No look borrowed from a known channel: not its palette and backdrop, not its characters, not its signature motifs.

## Do not promise

- A conversion that looks identical to the GL render; GL and Community differ in many classes.
- That code written for an older Manim version runs unchanged on the installed one.

## Artefacts

- `<video>.py` (one class per scene), a shared helper module if needed, and the list of scene class names in plan order.

## Hand-over

- **To `voice-sync`:** the scene classes, when the video has a voice.
- **To `math-check`:** the code for the second pass.
- **To `render-check`:** the file and the class names to render.

How far this is proven: the class and method names above were checked in the Manim Community documentation and code at commit 637c86f (release v0.22.1); we have not rendered every combination on every system.

## Sources

Built on the Manim Community documentation (docs.manim.community, source in github.com/ManimCommunity/manim at commit 637c86f; © 2020–2026 The Manim Community Dev Team, MIT licence): the installation FAQ on telling the versions apart, the text and formula guide, the camera guide, examples of axes and graphs, adapted. Built on the «manimce-best-practices» skill of manim_skill (github.com/adithya-s-k/manim_skill, commit cef0450, rules and templates only; © 2026 Adithya S Kolavi, MIT licence): the topic list, the Community and GL comparison and the pitfalls, adapted, each item checked against the documentation above. Manim Community library: © 2018 3Blue1Brown LLC; © 2024 the Manim Community Developers (MIT licence). Facts only: ManimGL README at tag v1.7.2 (github.com/3b1b/manim; MIT licence) for reading GL code.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence. No scripts are carried with this skill.
