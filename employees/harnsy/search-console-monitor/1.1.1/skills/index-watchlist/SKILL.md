---
name: index-watchlist
description: Keep a watch list of new or important pages with a deadline, check them daily against URL Inspection, and when a page is still not indexed after its deadline, diagnose the likely cause from Google's own answer and hand the fix to the right person. Use when the owner ships new pages and wants them in Google, or asks why a page is not indexed.
---

# Index watch list

«We shipped 12 pages yesterday; tell me if any is not in Google within a week, and why.» This skill keeps that
promise. It never asks Google to index anything; it watches, explains and routes.

**Route:** release or request → **index-watchlist add** → search-snapshot (daily) → index-report → **index-watchlist check** → owner-actions → hand-over.
Before this skill: the list of pages (from the owner, the release note or the sitemap). After it: fixes to the technical SEO specialist or the SEO content strategist; pages worth a click to `owner-actions`.

## When to use

- New pages are live: add them with a deadline.
- The owner asks why one page is not in Google: add it with `--days 0`, run the snapshot, check.
- Every day after the snapshot, while the list has pages not yet indexed.

## Inputs

- Page addresses (https), the deadline in days (our working default 7: Google promises no time for indexing), a short note on where they come from.
- The day's snapshot from `search-snapshot` (watched pages are inspected first).
- Tool: Python 3 (no extra packages).

## Steps

1. **Add:** `python3 scripts/watchlist.py add https://example.com/new-a https://example.com/new-b --work work --days 7 --note "release of 4 May"`. Use `--date` only for the day a page really went live.
2. **Snapshot:** `search-snapshot` inspects watched pages first.
3. **Check:** `python3 scripts/watchlist.py check --work work --snapshot work/snapshots/<today>.json --out out`.
   Pages that turned indexed are marked and leave the daily checks. Pages past their deadline get a diagnosis.
4. **Read the diagnosis.** Each cause comes from a field of Google's answer: fetch state (404, 5xx, soft 404, redirect error, 401, 403), robots.txt block, noindex in a meta tag or header, Google choosing another canonical, «Crawled - currently not indexed», «Discovered - currently not indexed», «URL is unknown to Google», no sitemap entry, no known links. When the answer names no cause, say so; do not invent one.
5. **Hand over:** crawl, robots, noindex, canonical, sitemap and linking causes go to the technical SEO specialist; «crawled, not indexed» goes to the SEO content strategist (and the technical one when duplicates are involved). Each item carries the URL, Google's state, the date checked and what to fix.
6. **After a fix ships,** keep the page on the list with a new deadline; the owner may press «Request indexing» once (`owner-actions`).
7. **Drop** pages the owner no longer cares about: `python3 scripts/watchlist.py drop <url> --work work --note "why"`.

## Checks

- Every overdue page has at least one cause line and a named receiver.
- The report shows the date Google's state was checked.
- No page is called indexed without Google's verdict PASS.

## Artefacts

- `work/watchlist.json`: the list with each page's history.
- `out/watchlist-<snapshot name>.md`: indexed since last check, overdue with diagnosis, still waiting. Never overwritten.

## Hand-over

- **To the technical SEO specialist:** the «For the technical SEO specialist» lines as work items.
- **To the SEO content strategist:** the «For the SEO content strategist» lines.
- **To the owner:** the short version on the item, and the click list from `owner-actions`.

## Sources

URL Inspection API reference and «Ask Google to recrawl your URLs» (Google, CC BY 4.0), adapted. Ideas from AgriciDaniel/claude-seo seo-google and surendranb/google-search-console-mcp (MIT), in our own words.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
