---
name: brandbook-keep
description: Keep an existing brand book alive - take a wish as a proposal with before and after, change only what was picked, look over the whole again, hand in the next version with old ones kept, bring an older book into the marked form, and plan step by step how the present site grows into the brand. Use for every change after a book was accepted.
---

# Keep the book

What a person has accepted stays until their word. A book is not redrawn because you would do it better now.

## Before you touch it

1. Take the newest version, not the one you remember. In harnsy: `harnsy_brandbook` with `draft: true`, or the list and `download` of the book; else the newest archive on the work items. Make the book folder out of it; a plain unpacking is not one:
   `node <brandbook-build>/scripts/build.mjs open brandbook-archive.zip work/brand/book`
   The folder must be new or empty. Build it once before you change anything: the page is the same as the one you took. An archive this script did not make is unpacked by hand and marked first (see below).
2. Read its way: the words and decisions behind it. A wish may have been refused before, with a reason.
3. Keep the old page and archive beside the new ones, with their number and date. Nothing is written over.

## A change

1. **A small fix** (a wrong value, a crooked logo in a plate): mend it, and everywhere the same thing stands.
2. **A change of look:** show it first. Before and after side by side, on a real layout, one picture per proposal, five to ten at most, the strongest first. One ask, several may be picked, one line why for each. What stays, and why, is part of the answer.
3. **New patterns or elements** go the way of the first ones, `references/material.md` of the skill brand-directions: a look at what others do, then families on the brand's real places, one ask with a question per family. The accepted ones stand on top of the page and are not asked about again. «Too aggressive» and «dull» are both answers to a pattern drawn without a study.
4. **Picked changes are solved together first.** Each picture showed its own change alone; where two meet, decide one rule before drawing.
5. **Then everything that follows:** templates, documents, examples, the overview, counts in the texts, files in the archive.
6. **After a change of pattern, colour or type look over the whole book** and list what now falls out of tone: that is the next proposal, not a silent change.
7. Look (brand-look), then read all texts once: nothing may speak of what is gone.

## A new version

```
node <brandbook-build>/scripts/compare.mjs old/brandbook.html out/brandbook.html old/brandbook-archive.zip out/brandbook-archive.zip
```

It names each element that changed and why. More changed than you meant? Find out before the hand-in. The line «what changed» is written from this list. In `book.json` add to `way` of the element the person's words as written and the item; an old form that people liked goes into `variants` with its picture.

Then the hand-in as in brandbook-build: a draft first, a release after the person's yes. Marks keep their names. **Going back** makes a new version equal to the old one; an element that is taken back is looked at with today's colours.

Tell the leads whose work took a changed element what changed, in one message. Whether they follow is theirs to decide.

## When the kit is built

What builders decide on the way is worth more than what was drawn: a grey that had to be darker, a height, a colour for an unread row. Ask for the list when the kit is live, or read it out of their stylesheet, and bring it into the book as its next version: values, components, `kit.md`'s answers. Two answers to one question is the beginning of two brands. Only then come the rest of the pages: they take their parts from a book that is true.

## An older book without marks

It is accepted as it is and reads whole. Marking it is a change of form, not of look: put `data-part` round what people take, write the entries out of its own texts, add the common variable names beside its own. Compare pictures before and after: they are the same.

## Into the present site

The book is not rebuilt for this; a second document is made.

1. An inventory of the site as it is (brand-study): part → where → its colours → keep, touch lightly, replace.
2. The present pages with their real blocks, words and order, in **three depths**: hardly seen, clearly seen, strong. As pictures; one is picked.
3. The steps in an order in which each can go live alone, each shown on a stand first.

Building it is work for a frontend developer, with a UI designer for new screens. You answer their questions and look at the result.
