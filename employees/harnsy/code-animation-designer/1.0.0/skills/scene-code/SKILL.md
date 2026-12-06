---
name: scene-code
description: Write the Revideo project for an approved PLAN.md by hand in TypeScript - package.json pinned to Revideo 0.11.0, project file, one scene per file, refs, signals, tweens, flow, layouts, Code blocks with animated edits, Latex, transitions, seeded randomness, local fonts and media, variables for a series - and typecheck it. Also ports a Motion Canvas project the owner brings into a new Revideo copy. Use after the plan is approved, when a scene must change after a review, or when a Motion Canvas project must render headless.
---

# Scene code

The video is a TypeScript program: each scene is a generator that yields frames, and every property on screen is a signal that tweens over time. The project is written by hand from the documented API; it is never scaffolded from a template.

How far each step is proven: the scene API is retold from the Motion Canvas documentation, which Revideo's own documentation copies for its animation pages, and checked against the TypeScript types of the installed `@revideo/*` 0.11.0 packages. The project layout, the font loading, the scene import without a suffix and the missing time-event and random helpers were proven by our sample render on Linux (sources at the end). If a type or an import answers differently from what is written here, stop and report it.

**Route:** request → explainer-plan → **scene-code** → narration-sync (only with a voice) → headless-render → frame-review → hand-over.
Before this skill: an approved `PLAN.md`. After it: `narration-sync` when there is a narration track, else `headless-render`.

## When to use

- The plan is approved and the project must be written or extended.
- A review note asks for a change in a scene.
- The owner brings a Motion Canvas project (`@motion-canvas/*` imports) and wants it rendered without the editor.

## Inputs

- The approved `PLAN.md` (beats with seconds, data, look, assets, variables).
- Font, image, clip and audio files with their licences.
- For a port: the owner's Motion Canvas project folder, read only.

## Rules

- **Own skeleton, pinned.** Never run `npm init @revideo` or `npm create @revideo`: its templates carry no licence and the command reports usage. Write the files below. Every `@revideo/*` dependency is exactly `0.11.0`, including `@revideo/vite-plugin` and `@revideo/ui`: a headless render stops with `Cannot find module '@revideo/ui'` without it (proven in our sample).
- **Write only your own files.** New projects go in a new folder; a port is a new copy next to the original. Never overwrite, move or delete the owner's files; renders and stills go to `out/`.
- **Motion is a function of scene time.** No `Date.now()`, `Math.random()`, timers or fetches in a scene. Randomness: `new Random(seed)` from `@revideo/core` with the seed written in the code. Revideo 0.11.0 does not export `useRandom`, `waitUntil` or `useDuration` (proven with the compiler), although the copied documentation pages still show them.
- **Time is named.** Every duration is a constant at the top of the scene, in seconds, and the constants add up to the plan's length.
- **Local only.** Fonts, images, video and audio live in `public/` and are referenced by path (`/fonts/…`, `/media/…`); no `src` is a URL. Never use the `Icon` component: it fetches icons from a web service at render time. Use local SVG files with a known licence.
- **Fonts are loaded before frame 0.** Canvas text does not wait for web fonts: `await document.fonts.load(...)` for every face at the top of `project.ts` (our sample's frame 0 used the real font this way).
- **Typecheck before every render**, and keep the code readable for the next person: one scene per file, helper generators for repeated moves, colours and copy as constants or variables.

## Steps

1. **Skeleton** (in a new folder):
   - `package.json`: dependencies `@revideo/2d`, `@revideo/core`, `@revideo/ffmpeg`, `@revideo/renderer`, `@revideo/ui`, `@revideo/vite-plugin`, all `0.11.0`; dev `typescript` and `@types/node` at exact versions; scripts `typecheck` = `tsc -p tsconfig.json`, `render` = `tsc -p tsconfig.render.json && node dist/render.js`.
   - `tsconfig.json` for the scenes: extends `@revideo/2d/tsconfig.project.json`, `noEmit`, `module` ESNext, `moduleResolution` Bundler, `target` ES2022 (allows the font `await`), includes `src`, excludes `src/render.ts`.
   - `tsconfig.render.json` for `src/render.ts` only: `module` and `moduleResolution` NodeNext, `outDir` `dist`.
   - `src/revideo.d.ts`: `/// <reference types="@revideo/core/project" />`.
   - `src/global.css`: one `@font-face` per face with `url('/fonts/<file>')`, no `local()` (a system font could stand in unnoticed), no web font URLs.
   - `src/project.ts`: `import scene from './scenes/<name>'` (no `?scene` suffix in Revideo 0.11.0), `import './global.css'`, the font `await`, then `export default makeProject({name, scenes: [...], settings: {shared: {background, range: [0, Infinity], size: {x, y}}, rendering: {fps, resolutionScale: 1, colorSpace: 'srgb', exporter: {...}}}})`.
   - `src/render.ts`: written in `headless-render`.
   - Keep `package-lock.json`; later installs use `DISABLE_TELEMETRY=true npm ci`.
   - `public/fonts/` with the font files and their licence text.
   The dependencies are installed in `headless-render`, after the owner's yes.
2. **One scene per file** in `src/scenes/`: first line `/** @jsxImportSource @revideo/2d/lib */`, then `export default makeScene2D('<name>', function* (view) { ... })`; the name is required.
3. **Build the tree once, then animate.** `view.add(<>...</>)` with every node of the scene, refs from `createRef<T>()` or `createRefArray<T>()`, starting values set for frame 0 (opacity, scale, position). When the tree holds `Audio`, `Video` or `Img`, write `yield view.add(...)` so the media is ready before it is read (without the `yield` Revideo warns that a node was read too early; seen in our probe). Then animate: `node().prop(value, seconds, ease)` is a tween; `yield*` waits for it; `.to(value, seconds)` chains on the same property.
4. **Flow:** `all(...)` together, `chain(...)` one after another, `sequence(gap, ...)` staggered, `delay(seconds, task)`, `loop(n, i => ...)` with a count, `waitFor(seconds)` to hold. Every hold uses a named constant.
5. **Signals for things that follow:** `createSignal(value)` and computed signals (`() => a() * 2`) so a label tracks a bar or a pointer tracks an index without separate tweens.
6. **Layout:** `x`, `y` relative to the parent; `<Layout layout direction gap alignItems>` for flex rows and columns; `Line` with `points`, `endArrow` and `arrowSize` for arrows.
7. **Code walkthroughs:** a `Code` node with `code`, `fontFamily` and `fontSize`; animate edits with `code().code.append(...)`, `insert(...)`, `replace(range, ...)`, `remove(range)` and `edit(seconds)` templates; point at lines with `code().selection(lines(a, b), seconds)` or `word(line, from, length)`. Syntax colours come from a `LezerHighlighter` with a `@lezer/<language>` parser package: a new dependency, so it waits for the owner's yes.
8. **Formulas:** `Latex` renders through MathJax inside the project (no network). A video where the formulas carry the story goes to the math and explainer animator.
9. **Scene transitions:** `fadeTransition`, `slideTransition` or `zoomInTransition` at the start of the next scene; most explainers fit in one scene with helper generators instead.
10. **Series:** `const title = useScene().variables.get('title', 'Default')` and read it as `title()`; the render passes `variables` per item. Lengths that depend on a value (a longer name) are computed in code, not guessed.
11. **Typecheck:** `DISABLE_TELEMETRY=true npx tsc -p tsconfig.json`. A type error is fixed before any render.

## Porting a Motion Canvas project

1. Copy the project into a new folder (`<name>-revideo/`); the original stays as it is.
2. Replace `@motion-canvas/core` and `@motion-canvas/2d` imports with `@revideo/core` and `@revideo/2d`, pinned as above; drop the `@motion-canvas/ui` editor and its Vite plugin.
3. Give every `makeScene2D` a name, and import scenes without `?scene`.
4. Replace `waitUntil('event')` and `useDuration('event')` with named constants: read the event times from the scene's `.meta` file (`timeEvents`), write them as seconds in the code.
5. Replace `useRandom()` with `new Random(seed)`, taking the seed from the scene's `.meta` file so the motion stays the same.
6. Replace `Icon` nodes with local SVG files, and remote media with copies in `public/` (each with its licence).
7. Typecheck, then render a draft and compare stills with the owner's reference frames or description.

## Do not promise

- That a port matches the editor's output frame for frame: Revideo is a fork, and the comparison is made on stills.
- That Revideo 0.11.0 behaves like a later release: it is a 0.x engine; this skill is checked against 0.11.0 only.
- A look «in the spirit of» a named channel or studio.

## Artefacts

- The project source: `package.json`, `package-lock.json`, the two `tsconfig` files, `src/`, `public/` with licences.
- The asset list: file, source, licence, credit line.

## Hand-over

- **To `narration-sync`:** the scenes and the beat constants, when there is a narration track.
- **To `headless-render`:** the typechecked project.
- **To the owner:** any asset without a licence (it is replaced or left out), any new dependency (waits for a yes).

## Sources

- Motion Canvas documentation: flow, tweening, signals, references, hierarchy, positioning, layouts, transitions, media, custom fonts, random, project variables, the Code and Latex components. Copyright (c) 2022 motion-canvas, MIT. Modified by harnsy: retold, checked against Revideo 0.11.0's types.
- Revideo documentation: project structure, parameterized video, logical separation of scenes. Copyright (c) 2022 motion-canvas (Revideo, a fork by Midrender), MIT. Modified by harnsy: template scaffolding, platform and remote media removed.
- Motion Canvas agent skill `motion-canvas` (patterns: staggered entrances, progressive code reveal, highlight-and-explain, reusable components), Copyright (c) 2025, by apoorvlathey, MIT. Modified by harnsy: retold; every API line checked against the 0.11.0 types.
- VCR toolkit guide `revideo`, Copyright 2026 Conor Luddy, Apache-2.0 (NOTICE: «VCR / Copyright 2026 Conor Luddy / https://github.com/conorluddy/vcr / VCR original software and documentation are licensed under the Apache License, Version 2.0.»). Modified by harnsy: the scene-name and pinned-package points, each re-checked by our sample render.
- Facts only: the Motion Canvas and Revideo source code (the Icon component's web fetch, the exports of 0.11.0); our own sample render.
- MIT notice for the Motion Canvas and Revideo documentation (Copyright (c) 2022 motion-canvas) and the motion-canvas agent skill (Copyright (c) 2025, apoorvlathey): «Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions: The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.» Licence file: https://github.com/motion-canvas/motion-canvas/blob/7b91435c301d/LICENSE.
- This employee is a harnsy product, not an official Motion Canvas or Revideo product.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
