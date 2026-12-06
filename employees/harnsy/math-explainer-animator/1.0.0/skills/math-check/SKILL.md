---
name: math-check
description: Check every formula, number, graph, derivation step and algorithm trace in an explainer before it is rendered: numeric checks in Python on sample values, exact checks where possible, a trace of the algorithm on the shown input, and a log of each check with its result. Use on the approved plan before scenes are written, and again on the finished code and stills before the final render.
---

# Math check

A beautiful animation of a wrong formula teaches the wrong formula. This skill checks everything mathematical that the viewer will see or hear, before it is drawn and again before the final render, and keeps a log the owner can read.

**Route:** request → explainer-plan → **math-check (plan)** → render-check (setup) → manim-scene → voice-sync (if voiced) → **math-check (code and stills)** → render-check (final) → hand-over.
Before this skill: the Mathematics section of `scenes.md`; later the scene code, the narration text and the stills. After it: `manim-scene` (first pass) or the final render (second pass).

## When to use

- The plan is approved: check its formula list before any scene is written.
- The scenes are written: check that what the code draws and the narration says matches what was checked.
- Anything mathematical changed: a formula, a number, an axis range, an input.

## Inputs

- `scenes.md` (Mathematics section), the scene `.py` files, the narration text, the stills from `render-check`.
- Python 3 in the project. The standard library (`fractions`, `decimal`, `math`, `random`) covers most checks. A computer algebra package such as SymPy helps with exact checks; add it to the project only after the owner's yes.

## Steps

1. **List the items.** One row per thing to check: each formula, each derivation step, each number shown or spoken, each plotted function with its domain and the points the video points at, each algorithm step on the shown input, each claim in words («always», «for every n», «the only»).
2. **Pick a check for each row**, the strongest that fits:
   - *Exact:* rational arithmetic with `fractions.Fraction`, or a symbolic check that two sides simplify to the same expression.
   - *Numeric:* both sides evaluated at many sample values, including edge cases (zero, negatives, large values, the ends of the domain), with a stated tolerance.
   - *Trace:* run the algorithm in plain Python on exactly the input the scene shows and compare every intermediate state the scene displays.
   - *Range:* for a graph, the features the narration mentions (a root, a maximum, an intersection) are computed and lie inside the axis ranges.
   - *Conditions:* a theorem is shown only with its conditions (for example «for x > 0»), and the shown case meets them.
3. **Run the checks** in a small script per video (`checks.py`) and keep it with the source, so the owner can run it again.
4. **Write the log** `math-check.md`: item, where it appears (scene and line), what is shown, the check, the result (pass, fail, open).
5. **Fix and re-check.** A failed item goes back to the plan or the code and is checked again; never round or relabel a number to make it look right.
6. **Mark what code cannot settle.** A proof idea, a historical or physical claim, a definition choice: mark it open for the owner, or for an expert the owner names, and keep it off the screen as a fact until it is settled.
7. **Second pass on code and stills.** Read each `MathTex` and `Tex` string and each plotted function in the code and compare it with the checked version; look at every still and confirm the rendered formula is the checked one (a missing minus sign or a misplaced brace shows here); compare the narration text with the log.

## Rules

- Nothing reaches the final render with a failed or open item, unless the owner accepts that item in writing and it is labelled in the video as an open question.
- Rounding is stated: «≈ 0.333» on screen means the log shows 1/3 and the rounding rule.
- An example in the video is a real example: the numbers in a worked case are the result of the computation, not typed in by hand.
- A sample check is evidence, not proof: the log says «checked at 200 sample points», never «proved».

## Do not promise

- That the mathematics is proved, when it was only checked on samples.
- Subject-matter review: for teaching material in a regulated setting (an exam board, a medical or engineering course), the owner's subject expert reviews the content.

## Artefacts

- `checks.py` (the checks, re-runnable) and `math-check.md` (the log), kept next to the scene source.

## Hand-over

- **To `manim-scene`:** the checked formula list, with any changes from the plan.
- **To the owner:** the log with the open items first.

How far this is proven: this is our own procedure, built for this role; it catches typing and sign errors and wrong numbers well, and it cannot prove a theorem.

## Sources

Our own procedure for this employee; no outside text.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence. No scripts are carried with this skill.
