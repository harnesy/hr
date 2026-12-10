---
name: report-scope
description: Agree with the owner what a regular traffic report covers (site, time zone, weekly or daily, which analytics tool and Search Console property, which events count as leads, how many top rows, the working thresholds) and write it down as a checked scope file with a calendar of releases, campaigns and holidays. Use before the first report, when the owner changes what counts, or when the analytics setup changes.
---

# Report scope

The scope is the contract for every report that follows. It is a small JSON file (`work/scope.json`) plus a
calendar of things that move traffic (`work/context.json`). Nothing is read from any account before the owner
has agreed the scope.

**Route:** request → **report-scope** → traffic-pull (check, then fetch) → traffic-movers → traffic-report → hand-over.
Before this skill: a request from the owner or the marketer. After it: `traffic-pull check`.

## When to use

- The first time someone asks for a weekly or daily traffic summary.
- The owner changes what counts as a lead, adds a site, or moves to another analytics tool.
- The analytics setup changed (a new consent banner, a new tag manager container, a new property).

## Inputs

Ask the owner (one message, each question with a default so one reply settles it):

- **Site** and its own host names (to spot self-referrals).
- **Cadence:** weekly (default, the last complete week against the week before) or daily (yesterday against the
  same weekday a week earlier).
- **Time zone:** the analytics property's own; `traffic-pull check` tells you which it is.
- **Traffic tool:** GA4 (default), Plausible, Umami, Yandex Metrica, or exports from another tool (CSV).
  Its id: GA4 property id (digits, not the `G-` measurement id), Plausible site id, Umami website id and API
  address, Metrica counter number, or the folder with the CSV exports.
- **Search:** the Search Console property (`sc-domain:example.com` is preferred), or none.
- **Leads:** the event or goal names that count as leads (`generate_lead`, `sign_up`, a goal id in Metrica).
  If none are agreed yet, the report shows traffic only and says so.
- **Access:** read-only. GA4: the Viewer role on the property, scope `analytics.readonly`. Search Console: a
  restricted user is enough, scope `webmasters.readonly`. The owner gives the key in harnsy (Settings › Services for agents › Keys);
  the scope names it in `key_name`. Never ask for a key in chat.
- **Consent banner:** does the tag wait for consent? If yes, write it in `consent_note`; it goes into every report's caveats.
- **Who gets the report** and where (the work item, a chat), and when (e.g. Monday 09:00).

## Steps

1. `python3 scripts/scope.py init --out work/scope.json` writes an example; fill it with the owner's answers.
2. `python3 scripts/scope.py check work/scope.json` until it prints `ok`.
3. Write `work/context.json`: the calendar. One entry per thing that can move traffic in the weeks you
   compare: `{"date": "2026-03-02", "kind": "release", "note": "pricing page redesign", "match": "/pricing"}`.
   Kinds: `holiday`, `release`, `campaign`, `tracking` (a tag or consent change), `outage`, `other`. `match` is
   text that appears in a source, page or query the entry should move. Ask the owner and the marketer for
   campaigns and releases; add public holidays of the top visitor countries from an official calendar. Missing
   entries are why "unknown" appears in reports: ask, do not guess.
4. `python3 scripts/scope.py period work/scope.json` prints the period and the comparison period. Use exactly
   these dates in every later step.

## Rules of thumb

- Compare like with like: whole weeks with whole weeks, a Monday with a Monday. A custom period is compared with
  the same number of days right before it, and the report says when the two have different weekdays.
- Search uses its own, earlier period: `period` prints `search_current` and `search_previous`, which end at least 3 days back (our working default), because days not final yet are missing, not small. Search Console days are Pacific time days.
- Thresholds are our working defaults, not rules from any tool: a move counts at 20% or more on a base of at
  least 30; unassigned traffic rising by 5 points is a flag. Change them with the owner when the site is much
  bigger or smaller.

## Checks before hand-over

- `scope.py check` prints `ok`.
- The owner agreed the lead events, the cadence and who receives the report.
- `context.json` has at least the releases and campaigns of both periods, or a note that there were none.

## Artefacts

- `work/scope.json`, `work/context.json`, and the period dates from `scope.py period`.

## Hand-over

- **To traffic-pull:** the scope file and the period dates.
- **To the owner:** the agreed scope in one message, so they see what the report will and will not cover.

## Sources

- Our own weekly traffic report procedure, generalised (CC BY 4.0; scripts MIT).
- marketingskills, skill `analytics` by Corey Haines (MIT), https://github.com/coreyhaines31/marketingskills:
  the rule to compare rates over matching, closed observation windows, in our own words.
- O*NET 31.0, Market Research Analysts and Marketing Specialists 13-1161.00 (USDOL/ETA, CC BY 4.0),
  https://www.onetonline.org/link/summary/13-1161.00: the tasks of the role, modified.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
