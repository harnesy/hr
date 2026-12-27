---
name: brandbook-build
description: Make the brand book after the direction and its patterns and elements are picked - one zip of data and elements (brandbook.json, small html files of the components, files) that harnsy draws, the same for every organization. Holds a builder, a checker, a comparison that writes the change of one element, and a starting set of components with all states in both themes. Shows the UI kit on real screens, now and with it, before anybody builds it. Use when the style is settled and the book is to be made or handed in.
---

# Build the book

**Route:** brand-directions, both picks → **brandbook-build**: book → kit, now and with → values back into the book → brand-look → ask 4 → brandbook-keep.

A book is data and elements in one zip. A person looks at it in harnsy, an agent takes one element out of it. harnsy draws the menu, headings, cards and texts itself: **no page, no menu and no cover are yours to make.** Your work is what goes in. The form: `references/contract.md`, and first the page of your own harnsy it names.

## 1. Start

```
node scripts/build.mjs new work/brand/book --look work/brand/material/tokens.css   # variables and fonts of the material go in
node scripts/build.mjs work/brand/book         # → work/brand/out/book.zip, checked; beside it preview.html and views/ to look at
node scripts/build.mjs open book.zip work/brand/book   # a book folder out of a zip, for the next version
```

The folder is the zip, unpacked:

| Place | Holds |
|---|---|
| `brandbook.json` | the look (variables, fonts), the groups, one entry per element, the way |
| `elements/<id>/` | the html of each view, `style.css`, `script.js` of a component |
| `files/` | logo, `fonts/` with **their licence texts**, patterns, templates, icons, pictures of what was not picked |
| `sources/` | your own things for the next designer: `STUDY.md` without private data, `DIRECTIONS.md`, the folder of the material, drawings by hand. The builder packs it into `files/sources.zip` |

The start is a skeleton in grey: 51 elements in the ten sections, the common components with every state. Every `[[…]]` and every drawing is replaced by the picked direction, the components too: grey ones with a new color are not a brand. What the brand does not need goes out. Only files that an element names go into the zip; a symbolic link is refused.

## 2. Order

1. **A piece with a date first.** A post for next week is made and handed over alone, before the book.
2. **First half:** idea, the table «what goes where», logo with its tab and phone icons, colors, type, the picked backgrounds, patterns, ornaments and elements, components, first screens. Nothing here is drawn with a pattern nobody picked. Missing one? Back to the material for that one, not a quiet addition. Build, look, hand in a draft, then a note on the item: «first half ready». Go on without waiting.
3. **Second half:** the inside of the product, sign-in, templates, rules, what this brand has more.
4. **The kit,** section 5 below, before the last hand-in.
5. What each section must hold, what people miss when it is thin, and which element answers which place of the study: `references/sections.md`. Sizes and free places of posts, slides and covers: `references/formats.md`. Read both before you begin.

Show wide from the start. The first remark on a thin book is always the same: «only posts», «where are the form fields, the backgrounds, the logo on black».

## 3. The elements

- **One element is one decision** somebody takes alone: «Buttons» with all their states, not each of twelve; «Posts», not each size. 20 to 60 for a full book, about 10 for a small brand. Work plans, «how it was drawn» and «what was checked» are none.
- **`use`** is the place and the job, for somebody who sees nothing else of the book. **`avoid`** only what the book or the person says. **`places`** on everything but logo, colors, type and rules.
- **One view, one state.** What needs the mouse or the keyboard has a class beside the real one: `.btn:hover, .btn.is-hover`. Colors by `var(--…)` only: then both themes come by themselves.
- **Shared css once,** by `uses`: a card with a button uses `buttons`. A view is drawn as wide as its column, at times 200 px: no fixed widths, 6 px of room round what has an outline.
- **Pictures:** a pattern as a filled sheet, a post as its PNG, the SVG and the tile in `files`. An SVG shown as a picture has no font of the book: letters as outlines.
- **What was not picked** goes into `variants` at once with its picture and why; the person's words into `way` as they said them. Never make up words, reasons or numbers of items.

## 4. Check and look

The builder runs `scripts/check-book.mjs`: all faults at once, by the codes harnsy answers with; with a fault nothing is written. Then warnings: `[[…]]` left, a file nobody names, a color no variable gives, letters without a font, a missing variable, a pair with too little contrast. A warning stays only with a reason.

Then every view, both themes, by the skill brand-look:

```
node <brand-look>/scripts/look.mjs work/brand/out/views look --widths 390,1024 --sheet 7
```

Then your own eyes on `preview.html`, and after the hand-in on the book in harnsy itself. Read all texts once from start to end: nothing may speak of what is gone, and nothing of who decides or how the team works; the book is for everybody who makes things for the brand. Every statement and number in an example is true or marked as a sample. No certificate, price or customer that does not exist.

## 5. Can a UI kit be made from it?

A book can be beautiful and useless for the one who builds. Before the hand-in:

1. **Go through `references/kit.md`** line by line: what builders missed in books before, and the element that answers it. Each line is in the book, or «not needed here» with a reason. A UI designer in the team? Ask them the same question: can you build the kit from this alone, and what is missing?
2. **Now and with the kit:** three to six real screens of the site or the product, each twice, as it is and with the book's values laid over it. This page is how a person without a designer's eye judges a book. It is a page for the ask, no part of the book. How: `references/kit.md`.
3. **Values back.** What had to be invented on these screens goes into `look` and the elements **now**: the book and the kit never have two answers.
4. **Places:** every «yes» of the table of places in `STUDY.md` has an element.

Nothing is built and no screen is changed here: the kit goes in after the person's yes, by whoever builds. When there is no product and no site yet, say so and show the kit on the book's own screens.

## 6. Hand in

1. `book.zip` as an attachment of the work item, from there into the section «Brand book» as a draft: the calls stand in `references/contract.md`. Read the answer: `unnamed` and `taken_before` must hold no surprise.
2. **Look at every element there,** both themes, 390 px and a computer's width: it is what the person will see. `harnsy_brandbook` with `draft: true` gives what an agent will get.
3. **Ask 4,** one ask with two questions: accept the book? may the kit go in as on the page «now and with»? With it: the draft, `now-with.html`, three places to look at first, what you decided yourself, what is not checked. A release only after the person's yes.
   **Claim only what was checked, by its name:** «contrast of 46 pairs in both themes, counted by the script», not «all contrast is fine»; «60 views opened in Chromium at two widths», not «works everywhere». Beside it the list of what nobody looked at.
4. The book changes nothing outside itself: not the site, not the product, not the organization's logo. Building the kit and moving the site are work of their own, see brandbook-keep: there the values of the finished kit come back into the book, and only then the rest follows.

## Without the section

`module_off`, or a program that is not harnsy: the book is **the same zip**, on the work item. Beside it goes `preview.html`, which the builder made from the zip: one plain look for every brand, it loads nothing and opens by itself. Say it in one line: «There is no section for brand books here: the book is `book.zip`, `preview.html` only shows it.» The preview is never handed in as the book, never changed by hand and never made prettier. Once the section is there, the zip goes in as it is.
