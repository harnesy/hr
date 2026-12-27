# The material: backgrounds, patterns, ornaments, elements

Before you begin: a direction is picked, `STUDY.md` has the examples of others, the own pieces and the table of places.

## The families

| Family | What it does | Hole in a place | Where it comes from |
|---|---|---|---|
| **Backgrounds** | quiet, large, fill a place and leave the words alone | `ground` | a big crop of one part of the logo, soft layers, faint lines |
| **Patterns** | loud, repeat, are known from afar | `ground` | the logo's part in rows or growing; its outlines; lines that run and turn |
| **Ornaments** | edges, dividers, frames, the foot of a page | `edge` | one row of the part; the part cut out of a band |
| **Elements** | plates for signs, numbers of steps, points of a list, states | `mark` | the outline of the part as a frame; the thickness of its line |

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

`material.mjs new` gives eight: first screen of the site, inside the product, phone, nothing here yet, sign-in, slide, post, small sizes. Replace the words by the brand's real ones, and the layout by its real screens; throw out a place the brand does not have and add one it lives by. For every drawing they are the same: so the eye compares the drawing, not the layout. Two to four of them have `card`: these stand on the picture of each drawing; take a light one, a dark one and the phone.

- Words never lie on a drawing: a hole for a drawing has its own room beside them.
- Under tables, forms and long text there is nothing. Inside the product the brand lives in signs, edges, headers and empty places. A brand that is «not to be seen in the product» was forgotten here.
- `client` in `material.json` is the colour and the logo of a customer whose product page is branded; `null` when there is no such thing.

## The drawings

`recipe` is a line for `pattern.mjs`, drawn anew for the size of each place, so nothing is stretched. By hand: `file`, `files` (one per sign or per place), `repeat` (a piece set along an edge); colours are `var(--m-ink)`, `var(--m-accent)`, `var(--m-ground)`. The heads of both scripts list everything.

| Kind | Looks like | Take care |
|---|---|---|
| `rows`, `scatter`, `field`, `grain`, `tile` | many of the part: in rows, loose, turned, growing, even | under about 160 px wide it is only texture |
| `echo`, `rings` | outlines round one thing | needs height; one per picture |
| `wave`, `zigzag`, `steps`, `strings`, `signal` | lines; `--lines 5` a bundle with air round it | everybody has waves: only when a line means something here |
| `maze` | one tile, turned at random | needs the logo near |
| `bars` | columns | looks like a chart beside real charts |
| `hills` | soft layers from the bottom | says «land»; not for everybody |
| `band` | one row for an edge, `--flip 1` turns every second | under 16 px high it closes up |

The generator gives a third of what you need. The drawings people remember are done by hand out of the brand's own idea.

## The page and its pictures

```
node scripts/material.mjs work/brand/material work/brand/out
node <brand-look>/scripts/look.mjs work/brand/out/material.html look --widths 390,1440 --themes light --full
node <brand-look>/scripts/look.mjs work/brand/out/material.html cards --widths 760 --themes light --max 0 --piece street --piece doorplate   # the picture of each option
```

The script stops at: more than sixteen or more than five in a family, no recommended one or two of them, a drawing without a weak place, a place where a family cannot be seen, an empty table «what where», words not filled in. Then look yourself, at every drawing in every place, in both themes and in the customer's colour: press through the page once.

## The ask

`ask.json` holds the questions and options. In harnsy: attach the page and the pictures to the work item, put the number of each picture's attachment in place of its name in `image`, the number of the page into `attachment`, and send it as **one ask**. Elsewhere: the page, and one message with the four questions.

So that it does not tire:

- one ask, one question per family, the numbers of the page in the options; **several may be picked, none is an answer too**;
- one recommended per family with one line why, and the line «If you have no time: 1, 5, 9 and 13. They fit together»;
- plain words: «lines, doors, edges», never «motif» or «texture scale»;
- nothing is asked that follows from the pick: sizes, colours, density you decide;
- no second round for its own sake. Asked again is only a family in which nothing was liked, with three new drawings and the person's words on top.

The recommended one is not always taken. Go with the pick; if something does not hold in a place, show it in that place and give the other use.

## After the pick

1. Write the table «what where» anew, with the picked ones only: every place of the study has a line, also the ones with «nothing».
2. `build.mjs new … --look` of brandbook-build makes the book folder with the variables and fonts of `tokens.css`; then `material.mjs take` writes the picked ones into its `files/patterns/` as SVG files, light and dark, with `recipes.txt`.
3. The ones not picked go into the book as `variants`: a PNG of each in `files/variants/`, why, and the item.
4. Now draw pages.
