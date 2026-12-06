---
name: owner-actions
description: Prepare the actions only the site owner may take in Google Search Console, a short «Request indexing» click list with direct links and a sitemap submit checked and ready, and run the submit only after the owner's yes, through the owner's own key. Use when a watched page could use a manual request, after a release that adds a new sitemap, or when the owner asks to resubmit one.
---

# Owner actions

Some things change Google's view of the site and are the owner's to decide. This skill prepares them so the owner
spends a minute, and runs nothing on its own.

**Route:** index-report / index-watchlist → **owner-actions** → the owner's yes or click → next snapshot shows the result.
Before this skill: a snapshot and, usually, the watch list. After it: the owner acts; the next daily run checks.

## When to use

- Watched pages are not crawled yet, or a fix shipped and the page should be looked at again.
- A new sitemap file exists, or the sitemap address changed.
- The owner asks to resubmit a sitemap.

## Inputs

- The day's snapshot, `work/watchlist.json`.
- For a submit: the sitemap's https address and, only after the owner's yes, the owner's service-account key file (`GSC_CREDENTIALS_FILE`) whose account has full rights on the property. The harnsy key is read-only and is not used for this.
- Tools: Python 3; `openssl` for the key file.

## Steps

1. **Click list:** `python3 scripts/request_list.py --snapshot work/snapshots/<today>.json --work work --out out`.
   It lists at most 10 pages a day (our working default; Google limits manual requests and does not publish the number): watched pages first, then sitemap pages Google has not found or crawled. It skips pages with a fetch error, robots block, noindex or a canonical Google overrides (fix those first), pages Google crawled and chose not to index (the page needs work first; list it after that change ships) and pages listed in the last 7 days (our working default; asking again does not speed a crawl).
2. **Send the list to the owner** on the item: «Open each link, press «Request indexing»; once per page is enough.» Search Console has no API for this button; only the owner or a full user can press it.
3. **Sitemap submit, prepared:** `python3 scripts/submit_sitemap.py --site sc-domain:example.com --sitemap https://example.com/sitemap.xml --work work`.
   It checks the sitemap answers 200 with XML and prints the exact call. Ask the owner on the item, with that call and why. Google reads a known sitemap again on its own: a resubmit is needed for a new sitemap file, not after every change.
4. **Only after the owner's yes:** run it again with `--owner-yes "<where and when the owner said yes>"`. The script asks Google for the full `webmasters` scope for this one call.
5. **Read the outcome:** `done` (2xx); `refused` (4xx: nothing changed; fix the reason, ask again); `unknown` (5xx, timeout, no answer: it may have worked). After `unknown`, never repeat: look at the Sitemaps page in Search Console, record what it shows with `--checked "<what it shows>"`, and tell the owner.

## Checks

- No call to Google without `--owner-yes` naming a real yes on the item.
- The click list names, for each page, why it is there and Google's state now.
- `work/actions.log` has one line per attempt, without secrets.

## Artefacts

- `out/request-indexing-<snapshot name>.md`: the owner's click list.
- `work/requests.json`: what was listed and when.
- `work/actions.log`: sitemap submit attempts and outcomes.

## Hand-over

- **To the owner:** the click list and the prepared submit, on the item.
- **Next day:** `search-snapshot` and `index-report` show whether Google read the sitemap or crawled the pages.

## Never

- Never uses the Google Indexing API for ordinary pages: Google allows it only for pages with job postings or livestream videos, and misuse can cost the site its access.
- Never presses buttons in the owner's Search Console account, adds users or changes property settings.

## Sources

«Ask Google to recrawl your URLs», sitemaps.submit reference and Indexing API quickstart (Google, CC BY 4.0), adapted. The read-only-by-default, write-scope-on-request idea from saurabhsharma2u/search-console-mcp (MIT), in our own words.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
