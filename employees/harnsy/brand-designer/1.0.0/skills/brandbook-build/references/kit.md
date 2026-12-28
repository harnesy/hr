# From the book to the UI kit

A UI kit is the set of ready parts a product is built of: buttons, fields, tables, menus. The book gives their look; somebody else builds them. This page is the check that they can, and how to show it before it is built.

## What builders missed in books before

Answer each line: in the element named, or why not needed. Names of your own stand beside the common `--brand-…` ones, for example `--x-row-unread`.

| Missed | What is needed | Element |
|---|---|---|
| Greys for the dark theme | a scale of its own, 8 to 10 steps, not the light one turned over; which step is text, line, raised ground | `color-scales` |
| The ends of the brand colour | the palest step for grounds, the darkest for text on them, and the pressed state | `color-scales` |
| Messages | ground, frame and text of each: good, warning, error, information, both themes | `notices` |
| Charts | six colours in their order; a pair for «planned and done»; both themes | `color-charts`, `chart` |
| Rows | hover, chosen, unread, unread and chosen; **a link on a chosen row** still reads | `table` |
| Heights | button, field, row, menu line: normal and tight, in pixels | `kit-sizes`, `buttons`, `fields` |
| Fields | frame in rest, hover, focus, error, off; the frame has 3:1 against its ground | `fields`, `choices` |
| Focus | one ring for everything, seen on the brand colour too | `buttons`, `links`, `fields` |
| Layers | menu, dialog, tip: ground and frame in the dark theme, where shadows are not seen | `dialog`, `kit-sizes` |
| Signs of the menu sections | one per real section of the product, by its name | `menu-signs` |
| A file or a picture being viewed | the ground round it, light and dark | `kit-sizes` |
| Waiting, empty, error, «starting» | the drawing or none, the words, the button | `empty`, `loading`, `notices` |
| Old colours of the product | each one: becomes which new one, or goes | `kit-sizes` |
| A customer's colour | what takes it, what stays, what happens when it is too light for white text | `product-page`, `kit-sizes` |
| The smallest text | a size nobody goes under | `fonts` |

## The css of the book is a source of values

Builders copy the variables, not the file. Put into a product as it is, its class names meet others of the same name and break screens. The element `kit-sizes` says so.

## Now and with

1. Take three to six **real** screens: sign-in, the main page, a table, a form, the phone, an empty one. A public site by the study's screenshots; a product by pictures or a copy the person gave. No sign-in of the person is used, nothing in the product is changed, private data is replaced by samples.
2. Lay the book's values over a **saved copy** of the page: a stylesheet for the trial, thrown away afterwards. A product that is only pictures is redrawn with the book's components, with the same words and the same order.
3. One page, `now-with.html`, for the ask and no part of the book: each screen twice at the same size, now on the left, with the kit on the right, light and dark; under each what changes, in one plain line; at the end what does **not** change, and the order in which it can go in.
4. Is the brand to be seen there? A kit made by «nearly nothing on working screens» was sent back as «too little of the book». Signs of the sections, the header, sign-in and the empty screens carry it; tables and forms stay clean.
5. Write down each value you had to invent, and put it into the book.

The page is small:

```html
<figure><figcaption>Bookings: signs in doors, calmer rows</figcaption>
<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">
<div>Now<img src="data:image/png;base64,…" alt="The bookings page today" style="width:100%"></div>
<div>With the kit<img src="data:image/png;base64,…" alt="The same page with the kit" style="width:100%"></div>
</div></figure>
```

Then the look of brand-look at 390 and 1440 px, and it goes into the same ask as the book. What was drawn here and will be used again, a screen or a menu, goes into the book as an element.

## For the one who builds

With the yes: the list above with its answers, the variables, the old colours and what becomes of them, the pictures «with». What they decide while building comes back to you: see brandbook-keep.
