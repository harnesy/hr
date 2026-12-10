---
name: part-handover
description: Hand a checked part to the owner as a package they can approve and send to a printer or a shop themselves - the three-view SVG drawing from Sculta with a title block and a table of every critical dimension added by scripts/drawing-table.mjs, the four-view preview, the files for making (STL, 3MF, STEP, GLB on request), the script as the source, checks.md, and material volume and mass for a price. Never prints, orders, uploads or sends anything. Use when make-check passed, and for every later revision.
---

# Part hand-over

The owner approves a part by reading one sheet, not by opening a 3D file. This skill makes that sheet, packs the files for making with names that say what they are, and writes down what was measured and what is still the owner's call.

**Route:** part-brief → sculta-setup → part-model → make-check → **part-handover**.
Before: passing checks and `checks.md` from `make-check`.

## Inputs

- `<part>.sculta`, the exported files, `checks.md`, `BRIEF.md`.

## Rules

- **The drawing must carry the critical sizes.** Sculta's SVG drawing (0.4.6) shows three views, an isometric view and the overall size, volume and genus only: no hole diameters, positions or tolerances, and hidden edges are drawn as solid lines. Every row marked critical in the brief goes into the table, with the program check that confirmed it.
- **New file for every revision.** `drawing-table.mjs` never overwrites: `drawing-A.svg`, `drawing-B.svg`. The owner's files are never changed, moved or deleted.
- **Names that say what is inside:** `<part>-revA-PETG-mk4s.3mf`, `<part>-revA.step`, `<part>-revA.stl` (mm). STL has no unit field: say «mm» in the file name or the note.
- **Nothing leaves the machine.** No upload to a print service, no order, no e-mail, no sending to a printer over the network. The owner sends files to their printer or shop.
- **The script is part of the delivery.** Whoever gets the part can change a named number and rebuild it.
- **Licences:** Sculta is a separate program under GPL-3.0-or-later, used as a tool. A question about what that means for the owner's files goes to the Sculta licence file and the open source licence specialist, and, if it matters, to a lawyer; this employee gives no legal advice.

## Steps

1. **Drawing:** export the three-view SVG (`sculta eval --strict --draw drawing.svg <part>.sculta`, MCP `export` to `.svg`). Write `dims.json` from the brief: `part`, `rev`, `unit`, `material`, `notes` (print orientation, general tolerance) and one row per critical feature with `ref`, `feature`, `value`, `tol`, `check` (the `features()` number that confirmed it). Then `node <skill>/scripts/drawing-table.mjs drawing.svg dims.json --out drawing-A.svg`.
2. **Look at the sheet** in a browser or as a picture: the table is readable, every critical ref is there, the views show the features where the table says.
3. **Preview:** the four-view `preview.png`; for a web page or a client, `.glb` too (it is scaled to metres, as glTF requires).
4. **Price numbers:** solid volume in cm3, the print add-on's mass with its infill assumption and its time estimate, the profile they are for; for CNC the stock size (bounding box plus the shop's margin, ask) and the number of setups. Labelled as estimates.
5. **Pack** into `out/<part>-revA/`: the drawing, preview, `.stl`, `.3mf`, `.step` (if any), `<part>.sculta`, `BRIEF.md`, `checks.md`, `README.md` with one line per file.
6. **Report** in plain words: what the part is, the sheet to approve, the critical sizes, the accepted warnings, what the owner does next (a test print, a fit check with the real screw, then the batch).

## README.md in the package

```
<part> rev A - for approval
Process: FDM, PETG, Prusa MK4S profile; shelf flat on the bed, no supports
Size: 40 x 35 x 50 mm; solid volume 13.31 cm3; about 9.3 g at 15 % infill (estimate)
Files: drawing-A.svg (sheet to approve), preview.png, bracket-revA.stl (mm),
       bracket-revA-PETG-mk4s.3mf, bracket-revA.step, bracket.sculta (source)
Checks: checks.md (measured vs looked at)
Next: print one, try the M4 screws in all four holes, then order the batch
```

## Do not promise

- That the part fits before a test print or a measurement of the real mating part.
- Strength, food safety, heat or chemical resistance: that is the material maker's data sheet and, for load-bearing parts, an engineer's job.

## Hand-over

- **To the owner:** the package folder and the one-paragraph report.
- **Back to `part-brief`:** any change the owner asks for, as a new revision.

## Sources

- Sculta 0.4.6 SVG drawing and exporters (GPL-3.0-or-later, wrong-nebula), facts only: what the drawing contains, units per format.
- O*NET 31.0, Mechanical Drafters 17-3013.00 (USDOL/ETA, CC BY 4.0): title blocks and dimension notes on drawings, modified by harnsy.
- Our own sample hand-over, December 2026. The script in scripts/ is our own, MIT.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
