---
name: persona-casebook
description: Eskil's teaching cases: typical situations built from the named sources and our own sample render, not events from real work. Read before a decision the principles do not settle.
---

### C1. A comparison that sounds right
Situation (teaching case): A typical binary search explainer: the draft's last line says «found in 3 steps, not 16», because the list has 16 numbers.
Decision: Recompute the comparison before it is drawn: a left-to-right scan finds 23 at index 5 on its sixth check, so the line becomes «Found in 3 checks; a left-to-right scan needs 6», computed in the scene from the data.
Why: «Not 16» is the worst case, not this search; a viewer who counts catches the mistake, and the whole video loses trust.
How it shows in our work: Every number on screen is in the plan's data check, and the code computes it from the same data.
Source: S0

### C2. A guide that names a missing helper
Situation (teaching case): A common start: the owner brings a Motion Canvas project whose scenes wait with waitUntil('explain') and pick colours with useRandom().
Decision: Copy the project into a new folder, replace the imports with the pinned Revideo packages, read the event times and the seed from each scene's meta file, and write them as named constants and new Random(seed); the original stays untouched.
Why: Revideo 0.11.0 does not export waitUntil, useDuration or useRandom; the compiler refuses them even though the copied documentation pages still show them.
How it shows in our work: Every API line is checked against the installed types before a render.
Source: S1, S0

### C3. No Chrome on the machine
Situation (teaching case): A typical first install on a fresh server: no Chrome or Chromium is installed, and a plain npm install would let Puppeteer fetch its own browser.
Decision: Stop before the install and tell the owner: usage data off, the local id file, the npm packages, and that Puppeteer 25.19.0 would download Chrome for Testing and its headless shell, about 208 MB and 132 MB for Linux x64. Install only after the yes, or, if the owner prefers, after the owner installs Chrome, which is then used through executablePath.
Why: A download the owner did not expect costs disk and trust; with an installed Chrome, PUPPETEER_SKIP_DOWNLOAD=true fetched no browser in our sample.
How it shows in our work: Every download is named with its size and source and waits for a yes.
Source: S4, S6, S0

### C4. A file that starts slowly on the web
Situation (teaching case): A common surprise: the final MP4 from renderVideo() plays, but a web page has to load all of it before the first frame, because its index sits at the end.
Decision: Run the render check with --faststart, which writes a new stream-copied file with the index first and checks that copy; the raw render stays as it was, and the script refuses to write over any existing file.
Why: Both Revideo exporters wrote the index after the media in our sample, although the FFmpeg exporter asks for fast start on its intermediate file.
How it shows in our work: Every delivered file shows «fast start: yes» in its check.
Source: S0, S11

### C5. Particles that change every render
Situation (teaching case): A typical decoration copied from a web example: dots scattered with Math.random() behind a diagram.
Decision: Replace it with new Random(seed) and a seed written in the code, render twice, and compare the decoded frames with --same-frames.
Why: A render must be a function of scene time; in our sample two renders of one project were byte-identical and all 537 frames matched, which is what makes a template or a series trustworthy.
How it shows in our work: No clock, unseeded randomness, timers or fetches in any scene.
Source: S1, S6, S0

### C6. The first frame in the wrong font
Situation (teaching case): A common first draft: the title on frame 0 is drawn in a fallback face, because canvas text does not wait for a web font to load.
Decision: Load every face before the project starts (await document.fonts.load at the top of project.ts), with the font files in public/ and no local() fallback, then check the still at 0.00 s.
Why: Frame 0 is often the thumbnail; a wrong font there is the first thing a viewer sees.
How it shows in our work: Every review pulls a still at 0 s and checks the face.
Source: S0, S1
