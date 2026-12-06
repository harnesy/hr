---
name: traffic-movers
description: Compare this period's traffic or search snapshot with the period before, find which channels, sources, pages and queries carried the change, check data health (collection gaps, lead events that stopped, unassigned or internal traffic, one heavy visitor, sampling, thresholds), and match the moves to the owner's calendar of releases, campaigns, holidays and tracking changes as likely, possible or unknown. Use after traffic-pull and before writing the report.
---

# Traffic movers

Says what moved, where, and what may explain it, from two snapshots of the same tool. It separates three
things a report must not mix: a real change, a data problem, and noise on a small base.

**Route:** report-scope → traffic-pull → **traffic-movers** → traffic-report → hand-over.
Before this skill: two snapshots per source. After it: `traffic-report`.

## When to use

- Every report, once for traffic and once for search.
- When the owner asks "why did traffic drop on Wednesday?": pull the two periods in question first.

## Inputs

- Two snapshots of one tool and one source (`work/traffic-cur.json`, `work/traffic-prev.json`); the script
  refuses two tools, two bases or overlapping periods.
- `work/scope.json` (thresholds, own host names, top rows) and `work/context.json` (the calendar).
- For traffic, optionally both search snapshots, to set Google organic visits beside Search Console clicks.

## Steps

1. Traffic:
   ```
   python3 scripts/movers.py --current work/traffic-cur.json --previous work/traffic-prev.json --scope work/scope.json --context work/context.json --search-current work/search-cur.json --search-previous work/search-prev.json --out work/movers-traffic.json
   ```
2. Search:
   ```
   python3 scripts/movers.py --current work/search-cur.json --previous work/search-prev.json --scope work/scope.json --context work/context.json --out work/movers-search.json
   ```
3. Read the printed summary. For each flag, decide: is it a data problem that changes the reading (then say so
   first in the report), or a note?
4. For each "unknown" move, ask yourself what entry is missing from the calendar, and ask the owner or the
   marketer on the item. Add their answer to `context.json` and run the step again; never fill the gap with a
   guess.

## How it decides

- **Verdict:** up or down when a metric moved by at least 20% on a base of at least 30 (our working defaults,
  from the scope); "too small" under that base, also for CTR and position when impressions are under it.
- **Drivers:** the rows whose change is largest, with their share of the total change. A row with a negative
  share moved against the total.
- **Flags:** a day with no visits while a usual day has some; a lead event at 0 after 5 or more before while
  visits continued; a lead event that stopped for the last 2 or more days; unassigned traffic up by 5 points;
  visits from the site itself or a local address (127.0.0.1, localhost); a page with 10 or more views per
  visitor; a day with 3 times a usual day's views; sampling, thresholding, the (other) row; half or more of
  search clicks from anonymised queries. All these numbers are our working defaults.
- **Likely why:** only when a calendar entry pushes the right way (a release or campaign lifts its own period;
  a holiday or outage lowers it; seen from this period, an entry only in the period before pushes the other way)
  and its `match` names a top driver that moved the same way with at least 10% of the change. Tracking changes
  are never a "likely" cause of a real change: they are listed as "possible" data effects.
- **Side by side:** Google organic visits in the traffic tool and Search Console clicks are compared only for
  direction. They count different things and are never added.

## Checks before hand-over

- Both movers files exist and their periods are the report's periods.
- Every flag is either explained in the report or listed as a check for the owner.
- No "likely" reason is stronger than the calendar supports.

## Artefacts

- `work/movers-traffic.json`, `work/movers-search.json`.

## Hand-over

- **To traffic-report:** both movers files.
- **To the owner or the marketer:** questions about unknown moves, on the item, each with what you see.

## Sources

- Our own weekly traffic report procedure, generalised (CC BY 4.0; scripts MIT).
- marketingskills, skill `analytics` by Corey Haines (MIT),
  https://github.com/coreyhaines31/marketingskills: compute every total and change from rows, report a segment's
  own numbers; in our own words.
- Google Analytics Data API documentation (Google, CC BY 4.0): sampling, thresholding and the (other) row, modified.
- Google Search Central blog, "A deep dive into Search Console performance data filtering and limits" (Google,
  CC BY 4.0), https://developers.google.com/search/blog/2022/10/performance-data-deep-dive: anonymised queries, modified.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
