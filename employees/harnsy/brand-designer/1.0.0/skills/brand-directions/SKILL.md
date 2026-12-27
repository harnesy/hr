---
name: brand-directions
description: Draw two or three directions of a brand as pictures in real use, show them on equal sheets with one recommended, and join the ones the person picks into one style. Holds a pattern generator that draws grounds from a part of the logo. Use after the study and before any brand book, or when a book is called dull, bare or too simple.
---

# Brand directions

**Route:** brand-study → **brand-directions** → brandbook-build. No book before a pick: a book made earlier is made twice.

## 1. Two or three ideas

A direction is one idea that fits in a sentence, grows from the logo or the product, and carries everything: ground, picture, type, colour, movement. Two that differ in colour only are one.

Test each before you draw it out:

1. **Hide the logo.** Is a post still theirs? If not, there is no sign in it, only a tidy layout. This is the test that fails most, and nothing added to a book later repairs it.
2. **One sign, one meaning.** What do its colour, its angle, its number say? A second meaning for the same thing is taken out.
3. **It works.** The sign does something in an interface: shows a direction, a step, a place, an opening. A sticker on a button does not count.
4. **Loud and calm.** It has a loud form for a cover and a calm one for a page with much text.
5. **Small.** At 32 px and at 300 px wide something is left of it.
6. **Not somebody else's.** Name the brands it comes near to. Leave the common looks alone: purple gradients, glowing blobs, glass cards, isometric people.

Let the three be far apart: one close to today, one bolder than the person would ask for, one from another side.

## 2. Draw

Vectors by hand (SVG, HTML, CSS). For grounds and patterns take **one part of the logo** as a small SVG and use the generator:

```
node scripts/pattern.mjs --shape part.svg --kind rows --angle -12 --cell 90 --room left --seed 4 --ink "#234" --ground "#fff" --accent "#c43" --out street.svg
```

Kinds: `rows`, `scatter`, `field`, `wave`, `echo`, `tile` (without a seam). `--room` keeps a place free for words; the head of the file lists all parameters. The seed makes every page's drawing its own. It is a start: draw by hand what the idea needs and the generator does not know.

Pictures from an image generator only as texture or mood, named as such: no words, logos, faces or marks of others in them. Fonts and pictures only with a licence that allows the use.

## 3. One sheet per direction

Copy `assets/sheet.html` once per direction. The same places in the same order, the brand's real words, true facts only:
first screen, phone in the dark theme, a loud and a calm post, a slide or cover, a strip of components in both themes, the logo on light and dark, small sizes. Beside them: what stays, what changes, **the weak place, honestly**.

Make the picture and look at it yourself before anyone else does:
`node <brand-look>/scripts/look.mjs sheet-1.html out --full --widths 1600 --themes light --max 1600`

## 4. Ask 1: which way

One question, the sheets as pictures on the options (one picture per option), **several may be picked**, one recommended with one line why, own words always possible. In harnsy this is an ask on the work item with an `image` per option; elsewhere, the pictures side by side in one message. Plain words in the person's language, no terms.

## 5. More than one picked

It happens more often than not. Then a second step before the book, with 2–3 **rules of living together**, each on the same real layouts:

- **roles:** each idea has its own work: one for the whole story, one for a single topic, one for calm places;
- **neighbours:** on one page some parts use one, some the other, and what makes them a family is shared: angle, thickness, corner, colours, type;
- **passage:** in a few places one turns into the other.

Never everything in one picture: joined signs fight, and the person sees it at once. Ask 2 looks like ask 1. The answer becomes the table «what to take, and when».

Nothing picked, or «dull»: do not polish. Take the words, go back to the study's list of other brands, bring new ideas, and say what is kept so that the brand is still known.

## 6. Keep the way

In `DIRECTIONS.md`: each direction, the picture, the person's words as written, the work item. The ones not picked are kept with why: the book takes them in as `variants`.
