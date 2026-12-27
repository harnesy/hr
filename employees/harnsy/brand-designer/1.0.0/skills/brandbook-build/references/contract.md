# The form of the book: the contract `brandbook-v1`

**The one place for it in this employee.** Contract in force: `docs/brandbook-v1.md` of the harnsy you work in. Read it before a hand-in:

```
harnsy api GET docs/brandbook-v1.md
```

It answers: it wins over everything below, and over `scripts/check-book.mjs`. No such page or no harnsy: the form below holds.
State of this text: draft of 27 December 2026, before the section's first release.

## The page

One HTML file, UTF-8, at most 5 MB. It loads nothing: pictures, fonts and styles are inside as `data:`. It opens in a closed frame: no storage, no network, perhaps no clipboard; it must be whole without its script.

| Mark | Where | Rule |
|---|---|---|
| `data-section="key"` | outermost tag of a section | sections do not lie in each other |
| `data-part="key"` | outermost tag of an element | elements do not lie in each other |
| `<script type="application/json" id="brandbook">` | once | the entries of all marks, at most 512 KB |

A key: `a-z`, `0-9`, `-`, 1 to 64, not beginning with `-`, used once in the whole page: a section and an element never share one. At most 200 elements.

```json
{
  "v": 1,
  "sections": [{"id": "components", "title": "Components"}],
  "parts": [{
    "id": "buttons", "title": "Buttons",
    "use": "The main action of a screen: one.", "avoid": "Two main buttons side by side.",
    "copy": "", "files": ["icons/arrow.svg"],
    "way": [{"words": "make the lines thinner", "item": 12}]
  }],
  "way": [{"words": "…", "item": 12}],
  "variants": [{"id": "buttons-round", "part": "buttons", "title": "Round buttons", "why": "Hard to read on a phone", "picture": "variants/buttons-round.png", "item": 12}]
}
```

`title` up to 80 characters; `use`, `avoid`, `why` up to 1000; `copy` up to 200; `words` up to 2000. A line of `way` has at least one of `words`, `item`, `ask`, `attachment` (the last three are numbers in harnsy). `files` and `picture` are paths inside the archive. `build.mjs` writes this block from `book.json`; the `file` of a section and the `labels` are for the builder only and stay out.

## The variables

| What | Names |
|---|---|
| Ground | `--brand-bg`, `--brand-bg-soft`, `--brand-surface` |
| Text | `--brand-text`, `--brand-text-2`, `--brand-text-3`, `--brand-link` |
| Lines | `--brand-line`, `--brand-line-strong`, `--brand-focus` |
| Main colour | `--brand-accent`, `--brand-on-accent` |
| States | `--brand-ok`, `--brand-warn`, `--brand-error`, `--brand-info` |
| Charts | `--brand-chart-1` to `--brand-chart-6` |
| Fonts | `--brand-font`, `--brand-font-head`, `--brand-font-mono` |
| Sizes | `--brand-radius`, `--brand-radius-card`, `--brand-gap` |

Light in `:root`, dark in a rule whose selector names `dark`.

## The archive

One zip, at most 50 MB: every file the entries name, by the same path, and the sources, so that the next designer goes on without you.

## Hand-in to the section «Brand book»

- A hand-in is the whole book and a draft. A release gives the newest draft its number; agents take released versions only.
- Page and archive go in by the work item and its attachments, with `made_from`: the hand-in yours was made from, `0` for the first; and one line on what changed.

```
harnsy api GET brandbooks company='<organization>'
harnsy api POST brandbooks/<id>/handins page:='{"item": 12, "attachment": 34}' archive:='{"item": 12, "attachment": 35}' made_from:=0 item:=12 note='First version'
harnsy api POST brandbooks/<id>/releases handin:=<number>        # only after the person's yes
```

- `brandbook_marks`: the faults of the page, all in one answer; mend them and hand in again.
- `brandbook_newer`: somebody handed in after the version yours was made from. Take theirs, put your change in again.
- `module_off`: this harnsy has no right to write books. Hand in the page and the archive on the item, and say so.
