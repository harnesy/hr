# The material: backgrounds, patterns, ornaments, elements

Before you begin: a direction is picked, `STUDY.md` has the examples of others, the own pieces and the table of places.

## The families

| Family | What it does | Where it comes from |
|---|---|---|
| **Backgrounds** | quiet, large, fill a place and leave the words alone | a big crop of one part of the logo, soft layers, faint lines |
| **Patterns** | loud, repeat, are known from afar | the logo's part in rows or growing; its outlines; lines that run and turn |
| **Ornaments** | edges, dividers, frames, the foot of a page | one row of the part; the part cut out of a band |
| **Elements** | plates for signs, numbers of steps, points of a list, states | the outline of the part as a frame; the thickness of its line |

These four are the start. A brand with much to say in patterns may split them (lines, from the sign, relief, rhythm) and give ornaments and elements one family together. Never more than four: an ask holds four questions, and a person holds no more either.

Each family has its own reason to be there and drawings that differ **in idea**, not in thickness or colour. Two that need a second look to be told apart are one: keep the better.

## How many

- **Show 12 to 16.** In our own work five kinds in all were called too few, and sixteen in four families were answered in one ask, with nine kept.
- **Draw about a third more** and throw the weak ones out before anybody sees them. The page names them with a line why: this saves the person the question and you the same idea next month.
- **Expect half to stay.** Every one that is kept gets a line in the table «what where». One without a place of its own goes out, liked or not: say so.

Out go drawings that: everybody in this field has; read as something else (a chart, a heartbeat, a target, loading); flicker or tire (dense lines in full contrast; show them pale, few, one bright); lose the brand when the logo is covered; stand on one size only.

## One family of one hand

Fix these before the first drawing and write them on the page under «the same in all»: one step of the grid, one or two line widths, one corner, one palette, one bright place in a picture. Put four drawings of four families side by side: is it one hand?

When two directions were joined, each keeps its own drawings. **A drawing that carries both at once is a collage: leave it out.** What stands where is settled by the table, not by mixing.

## The places

Take them from the brand's own list, the «yes» lines of the table in `STUDY.md`: for a product on a screen the first screen of the site, the inside of the product, the phone, «nothing here yet», sign-in, a slide, a post, small sizes; for a workshop its door, a box, a tag, an invoice. With the brand's real words and its real layouts. A family stands where it has work: an edge on an invoice, a sign on a tag. **Within a family the places are the same for all drawings:** so the eye compares the drawing, not the layout. Two to four places are enough for each drawing, a light and a dark one among them.

- Words never lie on a drawing: a drawing has its own room beside them.
- Under tables, forms and long text there is nothing. Inside the product the brand lives in signs, edges, headers and empty places. A brand that is «not to be seen in the product» was forgotten here.
- Where the product shows a customer's own colour and logo, one of the places shows them too.

## The drawings

By hand, as SVG, out of the brand's own idea: those are the ones people remember. A drawing is made for the size of each place, never stretched. In a page its colours are `var(--brand-…)`; as a file it has them written in, one file per theme, with `xmlns`, width, height and `viewBox`, else it stays empty as a picture. Many of one part may be set by a few lines of your own script; keep it with the drawing.

| Kind | Looks like | Take care |
|---|---|---|
| rows, loose, a field, an even tile | many of the part: in rows, loose, turned, growing, even | under about 160 px wide it is only texture |
| echo, rings | outlines round one thing | needs height; one per picture |
| waves, zigzag, steps, strings | lines, many or a bundle with air round it | everybody has waves: only when a line means something here |
| maze | one tile, turned at random | needs the logo near |
| bars | columns | looks like a chart beside real charts |
| hills | soft layers from the bottom | says «land»; not for everybody |
| band | one row for an edge, every second one turned or not | under 16 px high it closes up |

## The page and its pictures

One page, `work/brand/out/material.html`, that loads nothing from outside: the families one after another, a card per drawing with its number, name, its places, what it is good for and its weak place; the recommended one marked. A card carries `data-piece="<name>"`: by it the look script takes its picture. At the end the table «what goes where» and the ones thrown out.

```
node <brand-look>/scripts/look.mjs work/brand/out/material.html look --widths 390,1440 --themes light --full
node <brand-look>/scripts/look.mjs work/brand/out/material.html cards --widths 760 --themes light --max 0 --piece street --piece doorplate   # the picture of each option
```

Then look yourself, at every drawing in every place, in both themes and in the customer's colour.

**Before the ask:** 12 to 16 drawings in at most four families; one recommended in each; every drawing with its weak place; within a family the same places for all, taken from the brand's own list of places; light and dark for each, or a line why not; the table «what goes where» filled for the recommended ones; the ones thrown out, with the reason.

## The ask

In harnsy: attach the page and the pictures to the work item and send **one ask**, a question per family, `multiple` on each, the picture of each drawing as the `image` of its option, the page as `attachment`. When the lead asks for you, the hand-over says so: «one ask, several may be picked, a picture on each option». Elsewhere: the page, and one message with the four questions.

So that it does not tire:

- one ask, one question per family, the numbers of the page in the options; **several may be picked, none is an answer too**;
- one recommended per family with one line why, and the line «If you have no time: 1, 5, 9 and 13. They fit together»;
- plain words: «lines, doors, edges», never «motif» or «texture scale»;
- nothing is asked that follows from the pick: sizes, colours, density you decide;
- no second round for its own sake. Asked again is only a family in which nothing was liked, with three new drawings and the person's words on top.

The recommended one is not always taken. Go with the pick; if something does not hold in a place, show it in that place and give the other use.

## After the pick

1. Write the table «what where» anew, with the picked ones only: every place of the study has a line, also the ones with «nothing».
2. `build.mjs new … --look` of brandbook-build makes the book folder with the variables and fonts of `tokens.css`; then put the picked ones into its `files/patterns/` as SVG files, light and dark.
3. The ones not picked go into the book as `variants`: a PNG of each in `files/variants/`, why, and the item.
4. Now draw pages.
