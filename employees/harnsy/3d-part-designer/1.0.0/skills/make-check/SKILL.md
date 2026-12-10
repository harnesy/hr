---
name: make-check
description: Prove a modelled part can be made before anyone spends material - the print check (overhangs, bridges, thin walls, islands, bed contact, build volume) against a named printer and material profile, orientation, a slicer-ready 3MF; the CNC check (closed solid, hole depth, inside radii, thin walls, standard drills, setups) for a machine and material; an independent second look at the STL (scripts/part-facts.mjs) and, for a STEP going to a shop, at the STEP (scripts/step-check.py); material volume and mass for a price. Use on every exported revision, and fix and recheck until it passes or the owner accepts a named warning.
---

# Make check

A model that looks right can still fail on the printer bed or the mill. This skill runs Sculta's own checks for the chosen process, then checks the exported files with tools that do not share Sculta's code, and writes what passed, what warned and what was fixed.

**Route:** part-brief → sculta-setup → part-model → **make-check** → part-handover.
Before: exported `.stl` / `.3mf` / `.step` from `part-model`. After: `part-handover`; a failure goes back to `part-model`.

## Inputs

- The exported files, the brief's process, machine and material.
- Printer profiles in 0.4.6: `forma-print profiles` lists 18 printers (14 FDM from Bambu Lab, Prusa, Voron and Creality, plus resin and powder machines) and 9 materials with density, overhang limit and minimum wall; `--tech fdm` narrows the list. A printer that is not listed: use the closest by build size and nozzle, and say so.

## Rules

- **Always name the profile.** Without `--printer` and `--material` the add-on falls back to its own default printer and PLA (seen in our run); a result is only meaningful for the machine in the brief.
- **Always pass the unit.** STL has no unit field: `--unit mm` on every STL check.
- **A fail is fixed in the model, not argued away.** Change the script (`part-model`), export again, check again. A warning may stay only when the owner accepts it by name; write it into `checks.md`.
- **Two opinions on the files.** Sculta's checks and the independent scripts must agree on closed solid, size and volume. If they disagree, trust neither: report both outputs.
- **Do not judge a STEP by re-importing it into the CNC add-on.** In our run `forma-cad` 0.1.0 re-tessellated a valid STEP into a mesh with 6 non-manifold edges, while OpenCascade read the same file as one valid solid. Run the CNC check on the STL and on the script (copied as `.forma`), and the STEP check with `step-check.py`.
- **The CNC check reads a script and a mesh differently: run both, keep the worse.** On the script it sees true cylinders; on the STL it sees edges. In our run the script passed, while the STL run warned about 8 sharp inside edges (the inside corner between the two flanges and the teardrop tips), which a rotating cutter really cannot make.
- **Mass and time are estimates.** The print add-on counts shells plus 15 percent infill; `part-facts.mjs` gives the solid volume. Give both, labelled, and the slicer's numbers win when the owner has them.

## Steps

1. **Independent STL check:** `node <skill>/scripts/part-facts.mjs <part>.stl --unit mm --density <g/cm3> --expect-size X,Y,Z --tol 0.05` (our working default). It must say OK: no open edges, no repeated edges, positive volume, size as planned (or `pass_rotated` when the export is turned for printing).
2. **Print (FDM or resin):** `forma-print check <part>.stl --printer <id> --material <id> --unit mm` (MCP `print_check`). Read every line: `overhangs`, `bridges`, `wall_thickness`, `floating_islands`, `bed_adhesion`, `build_volume`, `clearance`, `watertight`. Add `--heatmap overhangs.png` to see where an overhang is.
3. **Fix and repeat** until PASS. Typical fixes: a teardrop roof on a horizontal hole, a chamfer instead of a flat overhang, a thicker wall, a flat face on the bed, a split into two parts.
4. **Orientation:** `forma-print orient` suggests a rotation by score; it is advice, not a verdict. In our run it proposed a rotation that left the part not printable, while the part as modelled passed. Keep the brief's orientation unless the check says it fails and the suggestion passes.
5. **Slicer file:** `forma-print export <part>.stl --out <part>.3mf --printer <id> --material <id> --unit mm` (add `--orient` only when step 4 chose it). The 3MF carries the unit and opens in common slicers.
6. **CNC:** `forma-cad cnc-check <part>.stl --machine 3axis|5axis|lathe --material alu6061|steel304|brass360|delrin` (MCP `cad_cnc_check`), then the same on a copy of the script named `<part>.forma`. Read `bore_depth_ratio`, `internal_corner_radius`, `thin_wall_chatter`, `standard_drill_size`, `setup_accessibility`, `watertight_solid`. A process change from print to CNC means a new model revision: teardrops become round holes, inside corners get radii.
7. **STEP for a shop** (only after the owner agreed to the OpenCascade environment): `<venv>/bin/python -I -B <skill>/scripts/step-check.py <part>.step --expect-volume <mesh volume>`. Expect valid, one solid, volume within 0.5 percent of the mesh (our working default) (the STEP's true circles remove slightly more than the mesh's polygons: 13308.8 against 13310.3 mm^3 in our run).
8. **Write `checks.md`:** versions, the profile used, each check's result line, what was fixed between runs, the accepted warnings, and two plain columns: measured by a program, and only looked at.

## Our sample, as a reference

Shelf bracket in PETG on the Prusa MK4S profile: first run FAIL (overhangs up to 73.1 degrees and an unsupported roof at z = 40.23 mm, both at the horizontal wall holes); after teardrop holes PASS with one warning (overhangs exactly at 45 degrees, 36 mm^2), 13.31 cm3, 9.3 g with 15 percent infill, about 17 minutes by the add-on's estimate. `part-facts.mjs`: 540 triangles, closed, 13.310 cm3, 16.9 g solid. CNC check for aluminium on a 3-axis mill: on the script PASS (two setups, four standard drill sizes); on the STL WARN, 8 sharp inside edges - so a milled version needs round holes and an inside radius between the flanges, a new revision. STEP by OpenCascade: valid, one solid, 21 faces.

## Do not promise

- Print time, mass or cost before a slicer has sliced it with the owner's settings.
- That a part passes on a printer the add-on has no profile for.
- Strength. These checks are about making the part, not about the load it carries; a load-bearing part needs an engineer's calculation or a test.

## Artefacts

- `<part>.3mf`, the check outputs, `checks.md`, optional `overhangs.png`.

## Hand-over

- **To `part-handover`:** the passing files and `checks.md`.
- **Back to `part-model`:** each fail with its line from the check.
- **To the owner:** a warning that needs their acceptance, a missing printer profile, a disagreement between the two opinions.

## Sources

- Sculta 0.4.6 print and CNC add-ons (`forma-print` 0.4.2, `forma-cad` 0.1.0, GPL-3.0-or-later, wrong-nebula), run as separate programs: facts only - check names, options, profiles, outputs. No text copied.
- OpenCascade Technology through the `cadquery-ocp` bindings (LGPL-2.1 / Apache-2.0): facts only - shape validity, volume, bounding box.
- Our own sample checks, December 2026. Scripts in scripts/ are our own, MIT.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
