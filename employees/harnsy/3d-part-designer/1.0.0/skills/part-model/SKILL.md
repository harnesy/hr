---
name: part-model
description: Model an approved part in Sculta 0.4.6 as a short parametric script in millimetres - named constants from BRIEF.md, simple solids joined and cut, holes and patterns placed by coordinates, features designed for the chosen process (teardrop holes and 45 degree roofs for printing, round holes and inside radii for CNC) - evaluated strictly as one closed solid, checked against the brief with features(), section() and clearance(), and looked at in a four-view preview. Use after the brief is approved and whenever a check sends the part back.
---

# Part model

The script is the part. A person should be able to open `<part>.sculta`, change one named number and get the next revision. This skill writes that script, evaluates it until Sculta calls it a closed solid, and proves it matches the brief before anyone checks it for making.

**Route:** part-brief → sculta-setup → **part-model** → make-check → part-handover.
Before: an approved `BRIEF.md`. After: `make-check` on the exported files.

## The language in five lines (Sculta-Pipe, 0.4.6)

- `units("mm")` first; Z is up; numbers are in that unit.
- Named numbers at the top: `W = 40`. Names starting with `_` are helpers and are not exported.
- Solids: `box(x, y, z, at=(...))` (centred unless `z0=` or `at=`), `cyl(r, h, axis=y)`, `extrude2d([(x,y), ...], z0=, z1=)`, `revolve`, `pipe`, `thread`, `gear`, `text3d`.
- Chain with `|`: `add(b)`, `cut(b, at=[(x,y,z), ...])` (one cut, many places), `intersect`, `move`, `rot`, `mirror`, `bevel(vertical|top_rim|..., w)`, `shell(t)`.
- Queries print facts without changing the part: `features(part)` (planes, bores with diameter and axis, symmetry, wall thickness), `section(part, z)`, `clearance(a, b)`.

Get the full current grammar from the installed program, not from memory: `npx sculta spec` (and `spec --topic curves`, `deform`, `remesh`, `scene`).

## Rules

- **Every dimension is a named constant with the brief's ref in a comment** (`HOLE_R = 2.25  # H1 M4 normal clearance`). No bare numbers in geometry except 0, halves and simple sums of named ones.
- **Strict always:** evaluate with `--strict` (CLI) or `strict: true` (MCP `eval`). A result is good only with `WT=ok NM=0 B=0`. The genus `g` must equal the number of through-holes you meant; a surprise genus is a mistake.
- **Small steps, saved states.** In MCP, `tx({action: "checkpoint", tag})` before each risky operation and `rollback` on a bad result; a failed `eval` rolls back by itself.
- **Bevel the simple solid before joining it.** A wide bevel on a joined body with holes fails («folds faces through each other») in 0.4.6; bevel each block first, then `add` and `cut`.
- **Design for the process in the brief:**
  - FDM: horizontal holes get a teardrop roof (a triangle on top of the circle, 45 degree sides) or are moved to the vertical; overhangs at most the material profile's limit (45 degrees for PETG in the print add-on); no wall under 2 extrusion widths (our working default, about 0.8 mm at a 0.4 mm nozzle; working default 2 mm for anything that holds a screw); flat face down on the bed.
  - CNC: round holes at standard drill sizes; inside corners with a radius at least the cutter's (working default 3 mm for a 6 mm end mill); no teardrops; walls not thinner than the material's floor that `make-check` reports.
  - Resin: hollow big parts with `shell(t)` and add drain holes; supports are the slicer's job.
- **Holes from tables, not guesses:** `forma-cad hardware M4` (or MCP `cad_iso_fit`) gives tap, clearance, counterbore and nut sizes; ISO 286 fits come from `forma-cad fit <d> H7 g6`.
- **Never model a copy of a part protected by someone else's design rights or trademark**, and never a part from the brief's safety list without the owner's confirmation that an engineer is involved.

## Steps

1. Write the header: `units("mm")`, one comment line per purpose, the named constants grouped as in the brief.
2. Build the body from blocks; place the pieces exactly (`at=`, `z0=`); join with `add`.
3. Cut holes and pockets with one `cut` per feature family, all positions in one `at=[...]` list.
4. Evaluate strictly. On an error read the line number and message, fix that line only, evaluate again.
5. **Check against the brief:** add `features(<part>)` and compare every critical row: bore diameters and centres, wall minimum, overall size. Use `section(part, z)` for a pocket depth or a cross-section area, `clearance(a, b)` between parts of an assembly (it must be positive where things must not touch). Write each compared number into `checks.md` with the brief's ref.
6. **Look:** render the four-view preview (`--render preview.png`, or MCP `export` to `.png`). Look at every view: is each feature on the right face, is anything floating, are the holes where the table says. A preview shows shape, not size; sizes come from step 5.
7. **Export** into `work/<part>/` for the next skill: `.stl` (mesh, no unit field: always state mm), `.3mf` (carries the unit) and `.step` when a CAD user or a shop will get the file. For an assembly name each part and export with `--scene` (MCP `scene: true`); without it only the last part is exported.

## Our sample, as a reference

Shelf bracket 40 x 35 x 50 mm, 4 mm flanges, a 18 mm gusset, four M4 clearance holes of 4.5 mm: modelled in 19 lines. First version: the wall holes were plain circles. The print check failed them (73 degree overhang, an unsupported roof at the hole top). Version two: the same holes with a 45 degree teardrop roof; the check passed with one warning at exactly 45 degrees. `features()` confirmed four bores of 4.500 mm at the planned centres, wall minimum 4.000 mm, symmetric in X. A bevel of 2 mm on the joined body failed; a 3 mm bevel on the shelf block before joining worked.

## Artefacts

- `<part>.sculta` (the source), `preview.png`, exported `.stl` / `.3mf` / `.step`, the compared numbers in `checks.md`.

## Hand-over

- **To `make-check`:** the exported files, the process, machine and material from the brief.
- **To the owner:** a size that cannot be met as asked (with the reason and two options), and any question that changes a critical row.

## Sources

- Sculta 0.4.6 language specification as printed by `sculta spec` and its documentation (GPL-3.0-or-later, wrong-nebula): facts only - operation names, arguments, units, axis convention. No text or examples copied.
- O*NET 31.0, Mechanical Drafters 17-3013.00 (USDOL/ETA, CC BY 4.0), modified by harnsy.
- Design-for-printing and design-for-machining rules: common shop practice, our working defaults labelled as such; ISO 20273 and ISO 286 cited by number.
- Our own sample part, December 2026.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence.
