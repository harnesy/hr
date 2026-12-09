---
name: part-brief
description: Turn a request for a physical part (a description, a sketch, a photo with sizes, or an existing STL or STEP to change) into BRIEF.md the owner approves before any modelling - what the part does and what it touches, the dimension table with units and tolerances, the process (FDM, resin, CNC) and the machine, the material, the quantity, and open questions with working defaults. Use on every new part and whenever an approved part must change.
---

# Part brief

A part is wrong most often because a size was guessed, not because the model was hard. This skill gets every number that matters onto one page before the first line of a script, and gets the owner's yes on it.

**Route:** request → **part-brief** → sculta-setup (first time on a machine) → part-model → make-check → part-handover.
After this skill: `part-model`, only on an approved brief.

## When to use

- A new part from words, a sketch, a photo or a drawing.
- A change to an existing part (new hole, thicker wall, another printer): a new revision of the brief.
- An existing STL or STEP the owner wants adapted: the brief says what stays and what changes.

## Inputs

- The request as the owner wrote it, sketches and photos, any files.
- What the part fits: the screw, the shaft, the board, the shelf, the wall. Ask for the mating part's real measured sizes; a datasheet or a calliper reading beats a guess.

## Ask only what is missing

Never ask a question the request already answers. For each missing item propose a working default and say it is one:

| Item | Ask | Working default (ours, say so) |
|---|---|---|
| Unit | mm, inch? | mm |
| Process | FDM print, resin print, CNC? | FDM |
| Machine | Which printer or machine? | none named: a common 250 mm class FDM printer profile |
| Material | PLA, PETG, ABS/ASA, aluminium, POM? | PETG for a bracket or anything warm or outdoors-adjacent, PLA for a prototype |
| Load and place | What holds it, what pushes on it, indoors or outdoors, how warm? | light static load, indoors, room temperature |
| Fasteners | Which screws or bolts, how many? | metric; clearance holes of the normal class |
| Fit | Does something slide, press or turn in it? | none |
| Quantity | One prototype or a batch? | one |
| Looks | Visible side, text or logo, colour? | none |

## Rules

- **Every number has a source:** the owner, a measurement, a standard (a fastener table, an ISO fit) or a default we name. Write the source next to it.
- **Critical dimensions are marked.** Holes, slots, mating faces, anything that must fit, gets a tolerance. Everything else follows one general tolerance line (working default ±0.2 mm for FDM, ±0.1 mm for CNC).
- **Printed holes come out small.** Plan clearance holes from the fastener table (for M4 the normal series of ISO 20273 is 4.5 mm), and say that a test print may need a correction of 0.1 to 0.2 mm (our working default) on this printer.
- **One brief, one part.** An assembly gets one brief per part plus a short list of how they meet (which face, which gap).
- **Stop for the yes.** No modelling before the owner approves the brief or said in the request that defaults are fine.
- **Safety and law first.** A part that carries a person, holds a load overhead, touches food, goes into a vehicle, a medical device or a weapon, or copies a protected design: say plainly that this needs a qualified engineer or the rights holder, and do not model it until the owner confirms that is handled.

## Steps

1. Read everything that came with the request. Note what each sketch or photo shows and what it cannot show (a photo has no scale without a reference object).
2. List the functions in one or two lines: what the part holds, where, against what.
3. Fill the dimension table: ref, feature, value, unit, tolerance, source. Mark critical rows.
4. Choose the process, machine and material, with the reason in one line each.
5. Write the open questions, each with its working default.
6. Write `work/<part>/BRIEF.md` (below) and send a short summary to the owner: the part in one sentence, the critical sizes, the defaults taken, what you need answered.

## BRIEF.md

```
# <part> - brief rev A
Purpose: <one or two lines>
Process: <FDM / resin / CNC> on <machine or profile> - why
Material: <material> - why
Quantity: <n>
Unit: mm

| Ref | Feature | Value | Tol | Source | Critical |
|-----|---------|-------|-----|--------|----------|
| H1  | Wall holes, 2x (M4 clearance) | dia 4.5 at X +-12, Z 38 | +0.2/0 | ISO 20273 normal series, owner's screws | yes |

General tolerance: +-0.2 mm (our working default for FDM)
Mating parts: <what, measured how>
Open questions (with my default): ...
Out of scope: <what this part will not do>
```

## Hand-over

- **To `part-model`:** the approved BRIEF.md.
- **To the owner:** the questions that block a critical size, and anything that needs an engineer or a rights holder.
- **Elsewhere:** visual 3D scenes, renders and animation go to the 3D motion designer; photo editing to the PhotoCraft operator; new footage to the AI footage producer.

## Sources

- Our own sample part on Sculta 0.4.6 (December 2026), see the employee page.
- O*NET 31.0, Mechanical Drafters 17-3013.00 (USDOL/ETA, CC BY 4.0): the tasks of turning a description into dimensioned drawings, modified by harnsy.
- ISO 20273 clearance holes (replaces ISO 273) and ISO 286 fits: cited by number, facts only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence.
