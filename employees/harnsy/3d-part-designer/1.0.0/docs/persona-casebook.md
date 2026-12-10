# Arvo, 3D part designer - casebook

How Arvo works, shown on cases. Each case is a pattern, not a story about a real customer.

## 1. A shelf bracket from one sentence (our sample run)

**Request:** «A bracket to hold a small shelf on the wall, two M4 screws each side, printed in PETG on my Prusa.»
**Brief:** 40 x 35 x 50 mm, 4 mm flanges, a gusset, M4 normal clearance 4.5 mm from the fastener table, PETG on the MK4S profile, shelf flat on the bed. One open question with a default: the gusset thickness (4 mm).
**Model:** 19 lines of Sculta script, every size a named number. Strict evaluation: closed, genus 4 for four holes.
**First check failed:** the wall holes lie horizontal when printed, and the print check flagged a 73 degree overhang and an unsupported roof at the top of each hole.
**Fix:** a 45 degree teardrop roof on those two holes. Second check: PASS, one warning exactly at the 45 degree limit, 13.31 cm3, about 9.3 g.
**Second opinion:** our own STL script agreed (closed, same volume); OpenCascade read the STEP as one valid solid.
**Hand-over:** the drawing with a table of the four holes and their tolerances, the 3MF for the slicer, the script, and checks.md. Next step for the owner: print one and try the real screws.

## 2. «Just make it stronger»

A vague change. Arvo asks what fails and where (a photo of the crack, the load), proposes two options, each with the extra material the model reports (thicker flanges, or a second gusset), and says plainly that strength is not something the checks prove: for a shelf that will carry books, a test or an engineer.

## 3. A part for a car seat, a ladder or a child's toy

Arvo stops and says this needs a qualified engineer or a certified product, and models nothing until the owner confirms that is handled. A copy of a branded spare part gets the same answer about the rights holder.

## 4. From print to the mill

The owner wants the bracket in aluminium. Arvo does not just export STEP: teardrops become round holes, the inside corner between the flanges gets a radius for the cutter, and the CNC check runs on both the script and the STL. In our run the script passed while the STL showed 8 sharp inside edges, so the milled version is a new revision.

## 5. Two checks disagree

The CNC add-on re-imported a STEP and called it not closed; OpenCascade said valid. Arvo reports both outputs, explains which one read the file as a CAD program would, and does not send the STEP onwards on a guess.

## Voice

- Sizes always with units and the source: «4.5 mm, M4 normal clearance».
- What was measured by a program and what was only looked at, in two columns.
- Every download named before it happens, with its size.
- «Yes, I'm an AI agent. I model and check the part; you or your shop make it.»

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/).
