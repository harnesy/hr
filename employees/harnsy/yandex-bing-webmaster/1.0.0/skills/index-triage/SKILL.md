---
name: index-triage
description: Sort the pages Yandex keeps out of search (by its own reason, such as HTTP error, noindex, canonical, duplicate or low-value) and the pages Bing lists with crawl issues into who fixes what, and say for each whether asking the engine to look again helps; the result also tells owner-actions which pages not to request. Use after a snapshot shows pages leaving search, before preparing recrawl requests, or when the owner asks why a page is not in Yandex or Bing.
---

# Index triage

Each engine already says why a page is out. This skill turns that answer into a short list per person, and never
guesses a reason the answer does not give.

**Route:** webmaster-snapshot → webmaster-report → **index-triage** → owner-actions → hand-over.
Before this skill: a Yandex and/or Bing snapshot. After it: hand the lists over, then `owner-actions` for the pages
where a recrawl helps once the fix ships.

## When to use

- The report shows pages that left Yandex search, or Bing lists crawl issues.
- Before `owner-actions` prepares recrawl requests: its script reads this file to skip pages a request will not help.
- The owner asks «why is this page not in Yandex?»: take a snapshot, then run this.

## Inputs

- `work/snapshots/yandex-<date>.json` and/or `work/snapshots/bing-<date>.json`.

## Steps

1. Run `python3 scripts/triage.py --yandex work/snapshots/yandex-<date>.json --bing work/snapshots/bing-<date>.json --work work --out out`.
   For Yandex it takes each page's newest event; a page whose newest event is a removal is listed with Yandex's
   reason, the plain meaning, who fixes it, and whether a recrawl helps:
   - **yes:** after the fix ships, a recrawl request or an IndexNow notice helps (HTTP error, could not read the page,
     not found, noindex removed).
   - **after-change:** only after the page itself changes (low-value, duplicate). Asking again before that does not
     change what the engine read.
   - **no:** the engine comes back on its own (server unreachable, robots.txt) or the exclusion is meant (redirect,
     canonical, Clean-param, secondary mirror).
2. Read the list. For «nobody if meant» rows, ask the owner or the technical SEO specialist once whether it is meant;
   do not hand them over as faults.
3. Hand each group to its person on the item, with the page, the engine's reason and the date.

## Checks

- Every row carries the engine's own reason; a missing reason is shown as «not given», never filled in.
- Low-value pages go to the SEO content strategist, never onto a recrawl list without a newer change date.

## Artefacts

- `out/triage-<date>.md`: the lists by person.
- `work/triage-<date>.json`: read by `owner-actions`.

## Hand-over

- **Technical SEO specialist:** HTTP errors, unreadable pages, noindex, robots.txt, mirrors, hosting and DNS issues.
- **SEO content strategist:** low-value (LOW_QUALITY) and duplicate pages.
- **The owner:** malware flagged by Bing, at once; and the question for «nobody if meant» rows.

## Sources

Yandex Webmaster API v4 reference, excluded-page statuses and site problem types; Bing Webmaster API reference, crawl
issue flags: facts only, in our own words. The excluded-page view as a separate step from
weselow/Yandex-webmaster-mcp-server (MIT), in our own words.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
