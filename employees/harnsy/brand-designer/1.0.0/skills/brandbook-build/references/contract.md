# The form of the book: `brandbook-v2`, in short

**The one place for it in this employee.** The harnsy you work in has the whole of it, and **it wins** over everything below and over `scripts/check-book.mjs`. Read it before the first book and before a hand-in:

```
harnsy api GET llms/brandbook.txt        # how a book is made, one element changed, handed in
harnsy api GET docs/brandbook-v2.md      # every field, limit, call and refusal
```

No such page or no harnsy: the form below holds. State of this text: 28 December 2026.

## What a book is

Data and elements in one zip, at most 50 MB. harnsy draws the menu, headings, cards, texts, colors and search from it, the same for every organization. **You make no page, no menu, no cover.**

```
brandbook.json      at the root of the zip
elements/<id>/…     html, css, js of the components
files/…             logo, fonts, pictures, templates, sources
```

`brandbook.json`: `"v": 2`, `lang`, `look`, `groups`, `elements`, `way`, `sources`.

| Part | What stands in it |
|---|---|
| `look` | `vars` of the light theme, `vars_dark` only what differs, `fonts`: a row per file with `family`, `file`, `weight`, `style`, `range` |
| `groups` | subsections: `id`, `in` one of the ten sections, `title` |
| `elements` | `id`, `in` (a section or a group), `title` up to 80, `use` up to 1000: all required. `avoid`, `places`, `files`, `way`, `variants`, and one block or more |
| `way` | the person's `words` as they said them, `item`, `ask`, `attachment` |
| `variants` | what was not picked: `id`, `title`, `why`, `picture` (PNG, JPEG, WebP), `item` |
| `sources` | your own files for the next designer |

**Sections,** fixed: `idea`, `logo`, `colors`, `type`, `patterns`, `icons`, `components`, `screens`, `templates`, `rules`. **Places:** `site`, `app`, `blog`, `posts`, `ads`, `slides`, `documents`, `mail`, `video`, `profiles`, `print`, `code`; left out, the element is offered for everything.

**Blocks,** drawn in this order: `text` (Markdown), `media` (`file`, `caption`, `ground`, `wrong`), `colors` (`name`, `value`, `dark`, `use`), `type` (`title`, `font`, `size`, `line`, `weight`, `sample`, `use`), `component` (`css`, `js`, `uses`, `views` with `title`, `html`, `width`, `height`). Every value is text in quotes; numbers are only `width`, `height`, `item`, `ask`, `attachment`.

- **An id is a name for good:** 1 to 64 of `a-z`, `0-9`, `-`. It names the thing, not its look: `buttons`, not `orange-btn`. A new id is a new element without a history.
- The first element of `logo` is the head of the book: a square PNG of 512 px or more, first in its `files`.
- A view is the inside of `body`. Colors and fonts only by `var(--…)`; `uses` brings the css of other elements, never a copy. `width` for what looks at the window (1440 and 390 with one html file), `height` when the css uses `vh`.
- Paths are whole, `files/…`. Nothing loads from the network. A picture that is an SVG sees no font of the page: letters as outlines.

## The variables

`--brand-bg`, `-bg-soft`, `-surface` · `--brand-text`, `-text-2`, `-text-3`, `-link` · `--brand-line`, `-line-strong`, `-focus` · `--brand-accent`, `-on-accent` · `--brand-ok`, `-warn`, `-error`, `-info` · `--brand-chart-1` … `-6` · `--brand-font`, `-font-head`, `-font-mono` · `--brand-radius` (fields), `-radius-card`, `-radius-button`, `-gap`. The brand's own beside them: `--x-…`.

## Hand in

```
base64 -w0 out/book.zip | harnsy api POST tasks/<id>/attachments name=book.zip content_base64=@-
harnsy api GET brandbooks company='<organization>'                 # the book's number, the newest hand-in
harnsy api POST brandbooks company='<organization>' name='<book>'  # none yet
harnsy api POST brandbooks/<book>/handins book:='{"item":<id>,"attachment":<aid>}' made_from:=0 item:=<id> note='First hand-in'
harnsy api POST brandbooks/<book>/releases handin:=<hand-in>       # only after the person's yes
```

A hand-in is a draft; agents get released versions only. `made_from`: the newest hand-in, `0` for the first. **A change of some elements** has `"only": true` and holds them whole, the files that changed, and `remove` for those that go: `compare.mjs --only` writes it.

| Answer | What to do |
|---|---|
| `brandbook_faults` | all faults at once, each with its element: mend them all, hand in again |
| `brandbook_newer` | somebody handed in after yours was made. Take theirs, make your change in it, hand in with that `made_from`. Never repeat yours with the new number |
| `module_off` | this harnsy has no harnsy Max: the section takes no book. See «Without the section» in SKILL.md |
| `other_org` | the book is of another organization: tell your lead |

The codes of the faults are those `check-book.mjs` prints: `bad_json`, `bad_id`, `twice`, `bad_field`, `unknown`, `circle`, `used`, `bad_path`, `no_file`, `network`, `bad_var`, `bad_color`, `breaks_out`, `heavy`, `vh`, `empty`; `too_large` stands for a limit.
