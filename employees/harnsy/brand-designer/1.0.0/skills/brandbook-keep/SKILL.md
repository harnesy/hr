---
name: brandbook-keep
description: Keep an existing brand book alive - take a wish as a proposal with before and after, change only what was picked, look over the whole again, hand in that change alone with old versions kept, make an older book anew as elements, and plan step by step how the present site grows into the brand. Use for every change after a book was accepted.
---

# Keep the book

What a person has accepted stays until their word. A book is not redrawn because you would do it better now.

## Before you touch it

1. Take the newest hand-in, not the one you remember, released or not; else the newest `book.zip` on the work items. Keep it as it is, `old.zip`, and make a folder out of a copy, new or empty:
   ```
   harnsy api GET 'brandbooks/<book>/download?handin=<newest>' --out old.zip
   node <brandbook-build>/scripts/build.mjs open old.zip work/brand/book
   ```
   Build it once before you change anything and compare: nothing has changed.
2. Read its way: the words and decisions behind it. A wish may have been refused before, with a reason.
3. Keep `old.zip` with its number and date. harnsy keeps every hand-in itself; elsewhere you do. Nothing is written over.

## A change

1. **A small fix** (a wrong value, a crooked logo in a plate): mend it, and everywhere the same thing stands.
2. **A change of look:** show it first. Before and after side by side, on a real layout, one picture per proposal, five to ten at most, the strongest first. One ask, several may be picked, one line why for each. What stays, and why, is part of the answer.
3. **New patterns or elements** go the way of the first ones, `references/material.md` of the skill brand-directions: a look at what others do, then families on the brand's real places, one ask with a question per family. The accepted ones stand on top of the page and are not asked about again. «Too aggressive» and «dull» are both answers to a pattern drawn without a study.
4. **Picked changes are solved together first.** Each picture showed its own change alone; where two meet, decide one rule before drawing.
5. **Then everything that follows:** templates, documents, examples, screens, counts in the texts, PNGs made from a changed SVG.
6. **After a change of pattern, colour or type look over the whole book** and list what now falls out of tone: that is the next proposal, not a silent change.
7. Look (brand-look), then read all texts once: nothing may speak of what is gone.

## A new version

```
node <brandbook-build>/scripts/build.mjs work/brand/book
node <brandbook-build>/scripts/compare.mjs old.zip work/brand/out/book.zip --only change.zip
```

It names each element that changed and by what, what moved, what is gone, and what uses a changed element: look at those too, their number stays and their look does not. More changed than you meant? Find out before the hand-in. `change.zip` holds the change alone: the elements that differ, whole, and the files that differ.

Before that, in `brandbook.json`: add to `way` of the element the person's words as written and the item; an old form that people liked goes into `variants` with its picture. `note` of the hand-in, the line «what changed», is written from the comparison.

Then the hand-in as in `references/contract.md` of brandbook-build, with `made_from`: the number of `old.zip`. A draft first, a release after the person's yes. In the answer `changed` holds your elements and no others. `brandbook_newer`: take theirs, make your change in it again. **Ids keep their names:** a new title is fine, a new id loses the history.

**Going back:** harnsy brings a whole release back (`releases restore:=<N>`), or one element as a draft (`elements/<id>/restore version:=<N>`): look at that one with today's colours before the release.

harnsy tells the leads whose work took a changed element. Without the section you tell them, in one message. Whether they follow is theirs to decide.

## When the kit is built

What builders decide on the way is worth more than what was drawn: a grey that had to be darker, a height, a colour for an unread row. Ask for the list when the kit is live, or read it out of their stylesheet, and bring it into the book as its next version: values, components, `kit.md`'s answers. Two answers to one question is the beginning of two brands. Only then come the rest of the pages: they take their parts from a book that is true.

## An older book that is a page

A book made as a page or a PDF becomes elements by being **made anew from its sources,** not by cutting pieces out of the finished page: they lose what their parents gave them. It is a change of form, not of look.

1. List everything in it, chapter by chapter; give each thing a section, a group and a block. The cover, the contents, plans and notes have no place.
2. Its variables go into `look` under the common names, a second meaning of one name gets a name of its own (`--brand-radius-button`).
3. Read its items: the person's words for `way`, the pictures not picked for `variants`. Nothing found: leave it out.
4. Compare with the old one, element by element, both themes: they look the same.

## Into the present site

The book is not rebuilt for this; a second document is made.

1. An inventory of the site as it is (brand-study): part → where → its colours → keep, touch lightly, replace.
2. The present pages with their real blocks, words and order, in **three depths**: hardly seen, clearly seen, strong. As pictures; one is picked.
3. The steps in an order in which each can go live alone, each shown on a stand first.

Building it is work for a frontend developer, with a UI designer for new screens. You answer their questions and look at the result.
