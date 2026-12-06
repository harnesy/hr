---
name: owner-actions
description: Prepare the two actions that change what a search engine does, an IndexNow notice of changed pages (Yandex, Bing and the other IndexNow engines) and Yandex recrawl requests within the daily quota, print the exact requests, and send them only after the owner's yes; never resend unchanged pages, never repeat a send whose outcome is unknown. Use after a release that added or changed pages, after a fix from the triage list shipped, or when the owner asks to notify the engines.
---

# Owner actions

Asking a search engine to look again spends the site's quota and the engine's patience. This skill prepares the ask
so the owner decides in a minute, and sends nothing on its own.

**Route:** webmaster-report / index-triage → **owner-actions** → the owner's yes → next snapshot shows the result.
Before this skill: a triage file, or a list of new and changed pages from a release. After it: the next snapshot.

## When to use

- A release added, changed or removed pages (IndexNow).
- A fix from the triage list shipped for pages marked «yes» (Yandex recrawl, IndexNow).
- The owner asks to notify Yandex or Bing about certain pages.

## Inputs

- **IndexNow:** the key file the owner placed at the site root: `https://example.com/<key>.txt`, whose name is the
  key and whose content is the key (8 to 128 letters, digits or dashes). The owner makes and places it; you never
  upload it. The key is public by design. Pages from the site's Sitemap file (its lastmod dates) or a changes file,
  one page a line: `URL [YYYY-MM-DD]`.
- **Yandex recrawl:** a list file `URL [YYYY-MM-DD]` (the date the page changed or the fix shipped), the newest
  `work/triage-<date>.json`. Reads use the read-only `yandex-webmaster` key. Sending needs one write route the owner
  sets up only if they want recrawl requests from you: a second harnsy key `yandex-webmaster-recrawl` (Settings ›
  Services for agents › Keys; the same token, read-only off, path prefix
  `/v4/user/<user id>/hosts/<site id>/recrawl/queue`, both printed by `webmaster-snapshot --check`), or a token file
  named by `YANDEX_WEBMASTER_TOKEN_FILE` (rules as in `webmaster-snapshot`). Without one, the script stops before
  sending and says so.
- Tool: Python 3.

## Steps

1. **IndexNow, prepared:**
   `python3 scripts/indexnow.py --site https://example.com --key-location https://example.com/<key>.txt --sitemap https://example.com/sitemap.xml --work work --out out`
   (or `--changes work/changed.txt`). It reads the key file and the Sitemap file (the site's own public files),
   chooses pages changed since the last notice (`--since`; first run: 7 days back, our working default), leaves out
   pages unchanged since they were last sent, pages on another host and pages without a date in the Sitemap, caps
   the run at `--max` (our working default 100) and a UTC day at `--daily-cap` (our working default 1000; IndexNow
   publishes no daily number), and prints the exact request. Pages over the cap are kept for the next notice. `--engine yandex` (default) or `bing`: either one shares
   the notice with the other IndexNow engines.
2. **Yandex recrawl, prepared:**
   `python3 scripts/recrawl.py --site https://example.com --urls work/recrawl.txt --work work --out out`.
   It reads the quota (Yandex's Moscow day) and Yandex's tasks of the last 30 days, and leaves out pages already
   queued, recrawled from a request of the last 30 days, or requested before (unless a newer date is given), pages
   the triage marks «no», and «after-change» pages without a change date after Yandex's judgement. It uses at most
   the quota left minus `--reserve` (our working default 2, kept for the owner's own requests) and `--max` (our
   working default 10). It prints the exact requests. Yandex's task list is read page by page to the end.
3. **Ask the owner on the item** with the prepared file from `out/`: how many pages, why each, what quota it uses.
4. **Only after the owner's yes:** run the same command with `--plan work/<the prepared file>.json --owner-yes "<where and when the owner said yes>"`; it sends exactly that list and refuses if anything changed since.
   IndexNow sends only if the key file holds the key. Recrawl sends one page at a time and stops at the first
   refusal of the route, the quota, or an unknown outcome.
5. **Read the outcome:**
   - `done`: IndexNow 200 (received) or 202 (received, key check pending); Yandex 202 with a task id. Received is
     not a promise to index.
   - `refused` (4xx: nothing changed). IndexNow 403 means the key file is wrong, 422 a page on another host, 429 too
     frequent. Yandex 409 means the page is already queued, 429 the quota is used up.
   - `unknown` (5xx, timeout, no answer: it may have arrived). Never repeat it, on any later day. For a recrawl, run
     `recrawl.py --reconcile`: it only reads Yandex's task list and records whether the request arrived (while the
     list could not be read to the end, it stays unknown). For
     IndexNow, ask the owner to look in Bing Webmaster Tools (its IndexNow page) or Yandex Webmaster, then record it:
     `indexnow.py ... --checked received|absent --note "<what they saw>"`. Until then the script refuses those pages.

## Checks

- Nothing is sent without `--owner-yes` naming a real yes on the item.
- `work/indexnow.log` and `work/recrawl.log` hold one line per attempt and outcome, without secrets.
- No page goes out twice without a newer change date.

## Artefacts

- `out/indexnow-<time>.md`, `out/recrawl-<time>.md`: the prepared requests for the owner.
- `work/indexnow-<time>.json`, `work/recrawl-<time>.json`: the exact prepared lists that `--plan` sends.
- `work/indexnow.log`, `work/recrawl.log`: every attempt, its outcome, and what was checked after an unknown.

## Hand-over

- **To the owner:** the prepared requests on the item, with the quota they use.
- **Next run:** `webmaster-snapshot` shows whether the pages came back; Yandex's task states show in the report.

## Never

- Never places, changes or deletes the key file or any file on the site.
- Never uses Bing's URL submission API or Yandex's Sitemap and site management calls; never changes settings.
- Never sends a page again just because the last answer was slow.

## Sources

IndexNow documentation and FAQ (key file at the site root, up to 10,000 addresses a notice, response codes, «do not
resubmit unchanged pages»), facts only, in our own words. Yandex Webmaster API v4 recrawl reference (quota per Moscow
day, 202, 409, 429), facts only. The key-file check and the host and key-folder checks follow
AgriciDaniel/claude-seo `indexnow_submit.py` (MIT), adapted; recrawl as the one opt-in write from
BoxLab-Ltd/yandex-webmaster-mcp (MIT), in our own words.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
