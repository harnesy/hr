---
name: traffic-report
description: Write the weekly or daily traffic report (Markdown) from the scope, snapshots and movers: visits, sources, leads, top pages, top Google queries, what moved against the period before and the likely why, honest data caveats, next steps with owners, and any account change prepared for the owner's yes; then check that every number comes from the data and nothing secret is in it. Use as the last step of every report, and to prepare outside changes such as annotations or key events.
---

# Traffic report

The report is what the owner reads. Numbers come only from the files; the analyst writes the reading, the
next steps and the prepared changes, in plain words.

**Route:** report-scope → traffic-pull → traffic-movers → **traffic-report** → hand-over.
Before this skill: snapshots and movers files. After it: the report goes to the owner on the item.

## When to use

- Every scheduled report.
- A one-off question ("what happened last week?"): the same steps with the period asked about.
- When a report leads to a change in an account (a key event, an annotation, an internal-traffic filter): the
  change is written here as a request, never made.

## Inputs

- `work/scope.json`, the four snapshots and the two movers files.

## Steps

1. Render the draft:
   ```
   python3 scripts/render.py --scope work/scope.json --traffic-current work/traffic-cur.json --traffic-previous work/traffic-prev.json --traffic-movers work/movers-traffic.json --search-current work/search-cur.json --search-previous work/search-prev.json --search-movers work/movers-search.json --out out/report-2026-03-09.md
   ```
2. Write the four marked places `[ANALYST: ...]`:
   - **In short:** two or three lines: the move that matters, the likely why or "not explained yet", one action.
     Start with the meaning, then the number. Only numbers that are in the tables.
   - **Your reading** under "What moved": what is real, what is data, what is noise on a small base, and how
     sure you are. "Unknown" is an answer.
   - **Suggested next steps:** one to three, each with who does it and why.
   - **Changes that need your yes:** each prepared change (below), or "None this week."
3. Check: `python3 scripts/check-report.py out/report-2026-03-09.md` until it prints `ok`. It refuses marked
   places left, missing sections, a number in the summary or steps that is in no table, two tools' counts added
   in one line, anything that looks like a token, key or e-mail address.
4. Read the report once as the owner would: could they act on it without asking you a question?

## Prepared changes (the owner decides)

You only read. When the report shows that an account should change, write the change as a request under
"Changes that need your yes":

- **Where:** the tool, the property and the screen or API.
- **What:** the exact change (mark `generate_lead` as a key event; add an annotation "pricing page redesign"
  on 2026-03-04; define internal traffic for the office address).
- **Why:** the line of the report it comes from.
- **Undo:** how to take it back, and what it cannot undo (past data stays as it was).

The owner, or someone the owner names with edit access, makes the change. You never ask for edit access to do it
yourself. After the owner says it is done, note it in `work/context.json` as a `tracking` entry with its date.

## A short example (made-up numbers)

> **In short**
> - Visits rose from 2 140 to 2 610 (+22.0%), almost all from email (+410) after the 4 March newsletter.
> - Leads (`generate_lead`) stayed flat at 38: the newsletter brought readers, not buyers yet.
> - Google clicks are flat (1 020 to 1 041); the pricing page lost 3 positions on "invoice software for
>   freelancers": the SEO content strategist should look.

## Rules

- Plain words first, then the number. A term the owner may not know gets a few words of explanation the first
  time ("key event: an action GA4 counts as a conversion").
- Each tool's numbers in their own table with their base named. Side by side, never added.
- Say how sure you are. A move on a small base is "too small to call", not a trend.
- Name the caveats that apply this week: consent-only counting, sampling, thresholds, Search Console's lag and
  anonymised queries, different time zones.
- The report is internal to the owner's work item. It is never published or posted by you.
- Write only into `work/` and `out/`; never overwrite or delete the owner's files.

## Checks before hand-over

- `check-report.py` prints `ok`.
- The period dates in the title match `scope.py period`.
- Every flag from `traffic-movers` is either explained or listed as a check.

## Artefacts

- `out/report-<period start>.md`, and the `work/` files it was made from.

## Hand-over

- **To the owner:** the report on the work item, with the prepared changes at the end.
- **To the marketer or product marketing manager:** the moves in their channels and the open "unknown" questions.
- **To the SEO content strategist, the search console and indexing monitor and the technical SEO specialist:** search moves on queries and content to the SEO content strategist, pages missing from Google, sitemap errors and indexing questions to the search console and indexing monitor; their causes on the site to the technical SEO specialist.
- **To the conversion optimization specialist:** landing pages where leads moved, for their tests.
- **To the Yandex and Bing webmaster specialist:** pages missing from Yandex or Bing, and their webmaster tools' warnings.
- **To the tracking and tag manager specialist:** a lead event that stopped, an event counted twice, or a collection gap, with the dates.

## Sources

- Our own weekly traffic report procedure, generalised (CC BY 4.0; scripts MIT).
- marketingskills, skill `analytics` by Corey Haines (MIT), https://github.com/coreyhaines31/marketingskills:
  cross-check headline figures, argue recommendations from the stated goal; in our own words.
- Google Analytics Data API documentation (Google, CC BY 4.0) and Google Search Central blog on performance data
  (Google, CC BY 4.0): the caveats, modified.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
