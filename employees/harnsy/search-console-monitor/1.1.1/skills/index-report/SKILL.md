---
name: index-report
description: Compare today's Search Console snapshot with the previous one and write the short daily report only when something changed (pages indexed or dropped, new crawl or index problems, sitemap errors, a click or impression drop past the threshold, a page that got slow, watched pages past their deadline); stay quiet otherwise. Use right after search-snapshot, or when the owner asks what changed in Google since a given day.
---

# Daily index report

The owner reads this in a minute. It says what changed since the last snapshot, what needs a look, and who
does what about it. On a quiet day there is no report: the item gets one line, «quiet, nothing changed».

**Route:** daily run → search-snapshot → **index-report** → index-watchlist → owner-actions → hand-over.
Before this skill: two snapshots from `search-snapshot` (the first one gives a baseline). After it: `index-watchlist` when pages are watched, `owner-actions` when a click or a sitemap submit could help.

## When to use

- Every day after the snapshot.
- The owner asks «what changed since Monday?»: run it with `--prev` set to Monday's snapshot.

## Inputs

- `work/snapshots/<today>.json` and, by default, the snapshot it names as previous.
- `work/watchlist.json`, when present.
- Thresholds (all our working defaults, not Google's): a drop of 30% or more week over week, from at least 50 impressions or 10 clicks; a PageSpeed lab score down 10 points or more, or field data moving to a worse band.
- Tool: Python 3 (no extra packages).

## Steps

1. **Run:** `python3 scripts/report.py --cur work/snapshots/<today>.json --out out`.
   It prints `quiet: …` and writes nothing when nothing changed; then post that one line on the item and stop.
2. **Read the report before sending it.** Check every «Needs a look» line against the snapshot: a URL dropped from the index, a new fetch or robots problem, a noindex, Google choosing another canonical, sitemap errors, a sitemap Google has not read for more than 14 days (our working default), pages newly crawled but not indexed, a drop past the threshold, a slower page.
3. **Explain, do not guess.** Search numbers move with seasons, holidays and Google's own changes; a drop on a few dozen impressions is noise. Say how big the base is. Say what is known (Google's answer) and what is a guess.
4. **Route the causes:** each line under «For the technical SEO specialist» goes to the technical SEO specialist as a work item with the URL and Google's exact state. Content reasons (crawled, not indexed) go to the SEO content strategist. Traffic questions beyond search (why visitors from search did not sign up) go to the web analytics analyst.
5. **Post the report on the item** for the owner. Attach the file; put the summary line and the «Needs a look» lines in the message.

## What the report says

- One summary line: how many things need a look, how many are good news.
- Needs a look; Good news (newly indexed pages).
- Index: how many sitemap URLs have a known state, indexed and not, by Google's state name, with how many were checked today.
- Sitemaps: when Google last read each one, errors, warnings.
- Search: clicks and impressions for both weeks and the change.
- Speed signal, watch list, hand-overs, data problems, and what the data cannot show.

## Checks

- Every number in the report comes from the two snapshots; nothing is estimated.
- The report says which snapshot it compares with and which access was used.
- Thresholds are named as our working defaults.
- No key, token or private data of visitors; Search Console gives no personal data, and none is added.

## Artefacts

- `out/report-<snapshot name>.md`, never overwritten.

## Hand-over

- **To the owner:** the report on the item.
- **To the technical SEO specialist:** one item per cause with the URLs and Google's states.
- **To the SEO content strategist:** pages Google crawled and chose not to index.
- **To the Yandex and Bing webmaster specialist:** any question about Yandex or Bing; this employee reads Google only.
- **To the tracking and tag manager specialist:** search clicks that analytics does not count (a missing or broken tag), with the dates.

## Sources

Search Console API reference (Google, CC BY 4.0), adapted. The baseline-then-compare idea from AgriciDaniel/claude-seo seo-drift and the period-over-period drop check from saurabhsharma2u/search-console-mcp (MIT), in our own words.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
