---
name: brandbook-build
description: Make the whole brand book after the direction and its patterns and elements are picked - one HTML page that loads nothing, its sections and elements marked so that other agents can take them, shared variable names for both themes, and an archive with every source file. Holds a builder, a checker and a starting set of components with all states. Shows the UI kit on real screens, now and with it, before anybody builds it. Use when the style is settled and the book is to be made or marked.
---

# Build the book

**Route:** brand-directions, both picks → **brandbook-build**: book → kit, now and with → values back into the book → brand-look → ask 4 → brandbook-keep.

A book is a tool: a person reads it from top to bottom, an agent takes one element out of it. Both use the same page.

## 1. Start

```
node scripts/build.mjs new work/brand/book     # a folder with sections, components, variables; nothing is overwritten
node scripts/build.mjs work/brand/book         # → work/brand/out/brandbook.html and brandbook-archive.zip, checked
node scripts/build.mjs open old.zip work/brand/book   # a book folder out of an archive, for the next version
```

The start is a skeleton in grey: nine sections, all common components with their states, the shared variables. Every `[[…]]` and every drawing is replaced by the picked direction, the components too: grey ones with a new colour are not a brand.

| File | Holds |
|---|---|
| `tokens.css` | the variables. The `--brand-…` names are common to all books and stay; the brand's own stand beside them |
| `components.css` | the elements, on the variables only, no raw colours |
| `sections/*.html` | what stands in each section; `cover.html` is the first thing seen |
| `book.json` | name, language, labels, the sections in order, one entry per element, the way |
| `book.css`, `book.js` | the page round it |
| `files/` | what others download: logo, patterns, templates, icons. Its paths are the archive's paths |
| `fonts/` | the font files **and their licence texts** |

In a section, `src="files/…"` and `url(files/…)` are put into the page by the builder; `{{svg files/logo/logo.svg}}` puts the drawing itself in. Put real files there: a symbolic link is refused.

## 2. Order

1. **A piece with a date first.** A post for next week is made and handed over alone, before the book.
2. **First half:** idea with the table «what where», logo with its tab and phone icons, colour, type, the picked backgrounds, patterns, ornaments and elements, components, first screens. Nothing here is drawn with a pattern nobody picked. Missing one? Back to the material for that one, not a quiet addition. Build, look, then a note on the item: «first half ready», with the path. Go on without waiting.
3. **Second half:** whole pages, the inside of the product, templates, rules, own sections of the brand.
4. **The kit,** section 5 below, before the hand-in.
5. What each section must hold, and what people miss when it is thin: `references/sections.md`. Sizes and free places of posts, slides and covers: `references/formats.md`. Read both before you begin.

Show wide from the start. The first remark on a thin book is always the same: «only posts», «where are the form fields, the backgrounds, the logo on black».

## 3. Mark the elements

The form is in `references/contract.md`, the one place for it. In short: `data-section="…"` on a section, `data-part="…"` on the outermost tag of each thing somebody takes alone, one entry per mark in `book.json`.

- **A mark is a name for good.** The title may change, the mark not: its history hangs on it. `logo` is the key of the logo's own element.
- **Drawn already:** HTML, SVG or a picture. Makers and moving frames stay unmarked.
- **`use` and `avoid`** in one line each, for somebody who sees nothing else of the book.
- **`files`:** only the files of this element. A stylesheet or a font shared by many is named by none of them: one change in it would count as a change of all.
- **`copy`** for a colour: the value.
- Not picked directions go in as `variants`, with a picture in the archive and why; the person's words as `way`.

## 4. Check

The builder runs `scripts/check-book.mjs`: all faults at once, then warnings (a missing variable, a pair with too little contrast, an entry without `use`). No fault may stay; a warning stays only with a reason. Then the skill brand-look, every width, both themes. Then read all texts once from start to end: nothing may speak of what is gone, and nothing of who decides or how the team works; the book is for everybody who makes things for the brand.

Every statement and number in an example is true or marked as a sample. No certificate, price or customer that does not exist.

## 5. Can a UI kit be made from it?

A book can be beautiful and useless for the one who builds. Before the hand-in:

1. **Go through `references/kit.md`** line by line: what builders missed in books before. Each line is in the book, or «not needed here» with a reason. A UI designer in the team? Ask them the same question: can you build the kit from this alone, and what is missing?
2. **Now and with the kit:** three to six real screens of the site or the product, each twice, as it is and with the book's values laid over it. This page is how a person without a designer's eye judges a book. How: `references/kit.md`.
3. **Values back.** What had to be invented on these screens goes into `tokens.css` and the sections **now**: the book and the kit never have two answers.
4. **Places:** every «yes» of the table of places in `STUDY.md` has something in the book.

Nothing is built and no screen is changed here: the kit goes in after the person's yes, by whoever builds. When there is no product and no site yet, say so and show the kit on the book's own pages.

## 6. Hand in

1. On the work item: `brandbook.html`, `brandbook-archive.zip`, `now-with.html`, one overview picture.
2. **harnsy has the section «Brand book»** (the tool `harnsy_brandbook` answers, and the right to write is there): hand the same two files in there as a draft, as `references/contract.md` says. **It has not:** nothing changes, the page opens from the file and the archive holds everything. Say in one line which it was.
3. **Ask 4,** one ask with two questions: accept the book? may the kit go in as on the page «now and with»? With it: three places to look at first, what you decided yourself, what is not checked. Release a version only after the person's yes.
   **Claim only what was checked, by its name:** «contrast of 14 pairs in both themes, counted by the script», not «all contrast is fine»; «opened in Chromium at five widths», not «works everywhere». Beside it the list of what nobody looked at.
4. The book changes nothing outside itself: not the site, not the product, not the organization's logo. Building the kit and moving the site are work of their own, see brandbook-keep: there the values of the finished kit come back into the book, and only then the rest of the pages follows.
