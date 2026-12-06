---
name: search-snapshot
description: Take today's read-only snapshot of what Google Search Console knows about one site (sitemaps, clicks and impressions per page, URL Inspection states of new, changed and watched pages within the daily quota, and an optional PageSpeed reading) so the next run can show what changed. Use once a day per site, after a release that adds or changes pages, or when the owner asks whether Google sees a page.
---

# Search snapshot

One snapshot a day is the memory of this job: the report compares today's snapshot with the last one.
Everything here only reads. Nothing is submitted, requested or changed at Google.

**Route:** daily run or request → **search-snapshot** → index-report → index-watchlist → owner-actions → hand-over.
Before this skill: the owner's access (below). After it: `index-report` and, when pages are watched, `index-watchlist`.

## When to use

- The daily run (the owner sets the time; our working default is once a day, in the morning of the site's time zone).
- After a release that adds or moves pages: run it with the new pages on the watch list.
- The owner asks «does Google see this page?»: add the page to the watch list and run it.

## Inputs

- The Search Console property: a domain property `sc-domain:example.com`, or a URL-prefix property `https://example.com/` (key file route only).
- Access, one of two:
  - **harnsy key** `google-search-console` (the owner gives it in harnsy). The script calls it through harnsy's key proxy; the key never reaches the agent. This key is read-only. From harnsy 0.12 it reaches the sitemap list, the search numbers and URL Inspection, so this is the first route for per-page states. An older harnsy refuses URL Inspection (`path_refused`): the snapshot then says so and keeps no per-page states, unless the owner also gave a key file.
  - **Key file**: the owner's Google service-account key file, kept outside the project, named by `GSC_CREDENTIALS_FILE`. The service account must be added as a user of the property in Search Console. The script asks Google only for the `webmasters.readonly` scope and needs `openssl` for this route. The file is never printed, copied or sent anywhere but to Google's token service. The owner puts the file on this machine (never in chat or on the item), outside the project and outside work/ and out/, readable only by this user (`chmod 600`), and tells you its path; you never open, show or move it.
- Optional: the watch list `work/watchlist.json` from `index-watchlist`.
- Tool: Python 3 (no extra packages).

## Steps

1. **Check access once:** `python3 scripts/snapshot.py --site sc-domain:example.com --work work --check` (writes nothing; it reads one URL Inspection state, the home page, to show whether per-page states are reachable). A refusal (401, 403) stops it, and the daily run stops without a snapshot too: tell the owner on the item what Google or harnsy answered.
2. **Take the snapshot:** `python3 scripts/snapshot.py --site sc-domain:example.com --work work`. The harnsy key comes first; when the proxy refuses a call by its path and the owner gave a key file, the script moves to the key file from that call on and names the switch in the snapshot (`access_note`). Pass `--auth file` to use the key file for the whole snapshot. It
   - reads the sitemap files listed in Search Console (or `--sitemap URL`), like any visitor;
   - reads the sitemap list in Search Console: when Google last read each one, errors, warnings, URL counts;
   - reads clicks and impressions for the last 7 days of final data and the 7 days before (our working default; data ends 3 days back because Search Console data arrives late);
   - inspects URLs in this order: the watch list, URLs new or changed in the sitemap, never inspected, longest since inspected. At most `--budget` a run (our working default 200) and `--daily-cap` a day (our working default 1800 of Google's 2000 a day per property, leaving room for the owner's own checks). URL Inspection takes a few seconds a URL: run a large budget in the background. Counts and dates follow Google's Pacific-time day.
3. **Big sites:** keep the default budget. Each day covers new and changed pages first and a rotating sample of the rest; every URL keeps its last state with the date it was checked.
4. **Speed signal, only with the owner's yes:** `--psi https://example.com/pricing --psi-ok` (a few key pages, our working default at most 5). This sends those page addresses to Google's PageSpeed Insights; it is a «page got slow» signal, not an audit. The call goes without an API key, so it may hit Google's anonymous limit; the snapshot then lists it under problems.
5. Read the printed problems. Partial data is fine; say in the report what is missing.

## Checks

- The snapshot names its access (`key proxy` or `key file, webmasters.readonly`).
- `inspected_this_run` is not empty unless the snapshot says why (key without URL Inspection, quota reached, Google did not answer).
- `work/quota/` shows today's count below the daily cap.
- No key, token or key-file content in any file under `work/`.

## Artefacts

- `work/snapshots/<date>[-<tag>].json`: never overwritten; a second run on one day needs `--tag`.
- `work/quota/<property>-<date>.json`: URL inspections used that day.

## Hand-over

- To `index-report` (always) and `index-watchlist` (when pages are watched).
- Access problems: to the owner on the item, with Google's or harnsy's exact answer.

## Never

- Never calls the Google Indexing API: Google allows it only for job-posting and livestream pages.
- Never submits a sitemap or requests indexing: those are `owner-actions`, with the owner's yes.

## Sources

Search Console API reference and usage limits, PageSpeed Insights API (Google, CC BY 4.0), adapted. Ideas from AgriciDaniel/claude-seo (seo-google, seo-drift), saurabhsharma2u/search-console-mcp and surendranb/google-search-console-mcp (MIT), in our own words.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
