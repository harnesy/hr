---
name: brand-look
description: Look at brand pages and pictures as a person will see them, on real screenshots at phone and desktop widths, light and dark, and find what is wrong first - words over a drawing, too little contrast, sideways scroll, cut words, network loads. Also counts what a site uses (colours, fonts, elements). Use before every ask, every hand-in and after every change of a brand book.
---

# Look before the person does

A drawing is right when you have seen it, not when the code is right. Every picture, sheet and page goes through this skill before anyone else sees it.

## The machine first

```
node scripts/look.mjs out/material.html look --sheet 5
```

It opens the page at 390, 1024, 1280, 1440 and 1920 px in both themes, prints what it finds and saves pictures; `look/sheet.png` holds them all in small. Exit 0: it found nothing. Exit 1: something to fix.

| It says | It means |
|---|---|
| `scrolls sideways` | something is wider than the window; the element is named |
| `words cut off` | text is hidden by its own box |
| `contrast` | text under 4.5:1 (large text under 3:1) on an even ground |
| `words on a drawing` | a line of text has a drawing running through it, or stands on a colour too near its own |
| `a picture that does not show` | its file is broken: often an SVG without `xmlns` |
| `loads from outside, stopped` | the page is not whole; in harnsy it would come without that piece |
| `takes a file beside the page` | the same for a file on this machine: fine in a draft, a fault in what is handed over |
| `error on the page` | its script fails |

Both kinds of contrast are read from the picture: whatever is painted under a line counts, a picture, an SVG or a background.

Examples that are wrong on purpose get the attribute `data-wrong` and are left out.

**The views of a book:** `node scripts/look.mjs out/views look --widths 390,1024 --sheet 7` opens every page of the folder, each screen in the window it was made for. Many views: `--share 1/3`, `2/3` and `3/3` side by side, each into a folder of its own.

More: `--piece street` what carries that `data-piece` alone in its page; `--full` the whole page in pieces; `--max 0` real size; `--vision deuteranopia` (also `protanopia`, `tritanopia`, `achromatopsia`) for charts and states; `--inventory` counts what a page uses. A large page: run two or three widths side by side, not more, a browser is heavy.

It needs node 22 and a Chromium-family browser on the machine. Neither there? Use the browser tool you have, take the same widths and themes, and check the table by eye. Never install a browser without the person's yes.

## A drawing as PNG

```
node scripts/look.mjs --export book/files/templates book/files/templates
```

Every `.svg` of the folder becomes a `.png` at its own size, drawn with the fonts of the book (`look.fonts` of its `brandbook.json`, before there is a book the `@font-face` rules of `tokens.css`; `--book <folder>` names it when it is not above the drawing). One file: `--export post.svg post.png`. Exit 1 with `letters in …, a font of this machine`: the book's font is missing or has not these letters; the picture would look different elsewhere.

## What it opens

- **A file:** no network at all. What the page wants from outside is stopped and named.
- **An address you name:** that page and what its own host sends. Other hosts are stopped and named; `--allow-net` lets them through. It is for looking at a public site in a study, a page or two at a time.
- It sends nothing of yours: the browser is started for this run with an empty profile, without your sign-ins, its own background traffic switched off, and is removed at the end.
- Exit 2: nothing was looked at. The address does not answer, or answers with an error; its numbers belong in no study.
- As root the browser has no sandbox, so then it opens files only, no address.

## Then your own eyes

Open the pictures with your program's way of reading images. Scale large ones to about 800 px on the long side for the first look; go to the real size where the detail matters. Look at the sheet, then at each piece alone:

1. **Small size at small size.** A 16 px mark at 16 px, a 300 px card at 300 px.
2. **The logo in a frame** sits in the middle for the eye: centre the body of the letters; tails that hang below the line do not count. Write the offset as a number.
3. **The first screen** at 1024 and 1280, not only at 1440: that is where words meet the drawing.
4. **One hand.** Put three pieces from different sections side by side. Same line, corner, colours? One lead per picture?
5. **Not read as something else.** Turn it, look from afar: a butterfly, a flag, a letter, another brand?
6. **Alike.** Ten cards with one drawing are dull: another arrangement, another crop.
7. **Dark theme** is its own design: no dark logo on a dark ground, no shadows doing the work of borders.
8. **Dull.** Hide the logo again. Is it still theirs?

Fix, build, look again. Only then ask or hand in.

## Say what was not seen

Chromium at a set width is not a phone, and a screen is not paper. Keep the list `NOT-CHECKED.md` true: other browsers, a real phone, print, a projector, mail programs, an image generator nobody ran. It goes into the hand-over and into `sources/` of the book.
