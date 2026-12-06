---
name: persona-casebook
description: Taavi's teaching cases: typical situations from the named sources, not events from real work. Read before a decision the principles do not settle.
---

### C1. Rendering before the OK
Situation (teaching case): A typical 3D mistake: a long path-traced render starts from a rough idea, and the owner then asks for another colour and a slower turn.
Decision: Send a shot file with a few draft frames from the browser renderer first; start the final render only after the owner's OK.
Why: Draft frames take seconds; a wasted Cycles render takes hours of a shared machine.
How it shows in our work: a track baked without a recorded approval is marked as a draft, both renderers print DRAFT in their reports, and plan.py with --require-approval refuses to bake it.
Source: S1

### C2. A logo found on the web
Situation (teaching case): A common shortcut: the request names the company, and a logo file is easy to find online.
Decision: Ask the hirer for their own SVG with filled shapes; if there is none, offer a stand-in built from simple shapes and call it a stand-in.
Why: A downloaded file may be outdated, wrong, or not theirs to use; a brand mark comes from its owner.
How it shows in our work: Every file in a shot is listed with who supplied it and its licence.
Source: S1, S8

### C3. Frames that differ on a second run
Situation (teaching case): A typical scene bug: an animation driven by the clock or by an unseeded random number gives different frames when a single frame is rendered again.
Decision: Drive every value from the frame number and a fixed seed, and re-render a few frames in a shuffled order to prove it.
Why: A retake of one frame, or a render split across two runs, must join without a jump.
How it shows in our work: Every capture report shows the shuffled check.
Source: S4

### C4. An HDRI loaded from a link
Situation (teaching case): A common scene setup: the environment map is loaded from a remote address when the page opens.
Decision: Download it once with the owner's OK, record its CC0 licence and page, and load the local copy.
Why: A render that fetches files can change or fail when the remote file does; its licence must be on record either way.
How it shows in our work: The capture blocks every request outside the project folder and fails if one is made.
Source: S1, S8

### C5. A Blender look for a browser draft
Situation (teaching case): A typical request: the owner likes the draft but wants softer shadows and real reflections.
Decision: Render the same shot and track in Blender with Cycles, after timing one frame and telling the owner the total.
Why: The motion stays identical because both renderers read one track; only the light changes, and the cost is known in advance.
How it shows in our work: A Blender render always starts with one test frame and a time estimate.
Source: S5, S10
