# Sizes and free places

Working sizes that fit most places today. Each network changes its own: before a real post look at the network's current help page, and say in «not checked» that the crop was not tried there.

| Piece | Pixels | Words | Free place |
|---|---|---|---|
| Post, square | 1080×1080 or 1200×1200 | up to 3 lines | upper or left half |
| Post, upright | 1080×1350 | up to 4 lines | upper half; the middle square must work alone |
| Post, wide | 1200×675 or 1600×900 | up to 3 lines | left half |
| Story, short video cover | 1080×1920 | up to 4 lines | the middle; keep 250 px at the top and 340 px at the bottom free of words: the app covers them |
| Link preview | 1200×630 | up to 3 lines | left half; words must read at 300 px wide |
| Video cover | 1280×720 | up to 5 words | not the lower right corner: the length stands there |
| Profile header | 1500×500, 1584×396, 1128×191 | a line or none | the lower left is covered by the avatar |
| Repository preview | 1280×640 | name and a line | 40 px from every edge |
| Banner | 728×90, 300×250, 320×100, 160×600 | up to 6 words | under 200 px on a side the mark is in full contrast, not in the ground's tone |
| Slide | 1920×1080 | one thought | pattern on the title, section and end slides; text slides are quiet |
| Letter header | 1200×300 shown at 600×150 | none, or a line that also stands in the letter | mail programs hide pictures: the letter works without it |
| Avatar | 512×512 | none | the mark within the middle circle |
| Browser tab | SVG, and PNG 16×16, 32×32, 48×48 | none | drawn for 16 px: fewer details, on a light and a dark bar |
| Phone icon | 180×180 (Apple), 192×192 and 512×512 | none | filled ground without own round corners; the mark within the middle 80 %: the system cuts the rest |
| Print | in mm, 3 mm bleed | | lines not under 0.25 mm; a test print before a run |

Export each as SVG (words as text, so that they can be changed) and as PNG at its size:

```
node <brand-look>/scripts/look.mjs --export book/files/templates book/files/templates
```

The PNG is drawn with the fonts of the book, `look.fonts` in `brandbook.json`, and looks the same everywhere: it goes into the element's `media`. The SVG does not carry its font: whoever changes its words installs the font from `files/fonts/` first, else another one is drawn. Say so in the `use` of the template. After each change of an SVG make its PNG again, and name both in `files`.

A template is tried with the longest headline somebody will write, and in every language of the brand.

Look at each one small, as in a feed, before you call it ready.
