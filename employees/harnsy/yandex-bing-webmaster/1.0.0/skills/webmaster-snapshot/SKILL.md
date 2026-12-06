---
name: webmaster-snapshot
description: Take a dated, read-only snapshot of what Yandex Webmaster (pages in search, excluded pages with Yandex's reason including low-value pages, site problems, search queries and positions, Sitemap files, external links, recrawl quota) or Bing Webmaster Tools (traffic, pages in the index, crawl issues, query and page stats, Sitemap files, links, URL submission quota) knows about one site, with search periods that leave out the engine's late days. Use before every weekly Yandex or monthly Bing report, and to check access after a key changes.
---

# Webmaster snapshot

A snapshot is the memory of this job: reports compare one snapshot with the one before it.
Everything here only reads. Nothing is submitted, requested or changed at Yandex or Bing.

**Route:** schedule or request → **webmaster-snapshot** → webmaster-report → index-triage → owner-actions → hand-over.
Before this skill: the owner's access (below). After it: `webmaster-report`, and `index-triage` when pages left search.

## When to use

- The weekly Yandex run and the monthly Bing run (our working defaults; the owner sets the days).
- After a release that added, moved or removed pages, before preparing a recrawl or an IndexNow notice.
- Once after any access change: `--check`.

## Inputs

- The site's address, e.g. `https://example.com`. Yandex names it `https:example.com:443`; pass `--host-id` when the
  main mirror differs (for example `https:www.example.com:443`).
- Access, read-only. First that is set wins:
  1. **harnsy keys** the owner adds in harnsy, Settings › Services for agents › Keys. The script calls them through
     harnsy's key proxy; the key never reaches you.
     - **`yandex-webmaster`.** The owner signs in to Yandex OAuth with the Yandex account that has the site verified in
       Yandex Webmaster, creates an app with one permission, Yandex Webmaster «site information»
       (`webmaster:hostinfo`), not «add and verify sites», and gets a token for it. In harnsy: host
       `api.webmaster.yandex.net`, header `Authorization`, format `OAuth {key}`, read-only on, access for this role.
       Yandex's permissions do not clearly split reading from recrawl requests; the read-only switch is what keeps
       this key to reading. Yandex tokens expire; when a call is refused as unauthorised, ask the owner for a new one.
     - **`bing-webmaster`.** The owner opens Bing Webmaster Tools, Settings, API access, API key, and generates one.
       Bing gives one key per user; it covers every site that user verified and can also change settings. In harnsy:
       host `ssl.bing.com`, the key in the query parameter `apikey`, path prefix `/webmaster/api.svc/json/`,
       read-only on (every call here is a GET), access for this role.
  2. **A token file**, only when the owner chooses it: a file holding nothing but the token (Yandex) or the API key
     (Bing), named by `YANDEX_WEBMASTER_TOKEN_FILE` or `BING_WEBMASTER_KEY_FILE` when you run the script. The owner
     puts the file on this machine (never in chat or on the item), outside the project and outside work/ and out/,
     readable only by this user (`chmod 600`), and tells you its path; you never open, show or move it. The script
     refuses a file other users can read.
  Never ask for a key in chat. Never print, copy or attach one.
- Tool: Python 3 (standard library only).

## Steps

1. **Check access once:**
   `python3 scripts/yandex_snapshot.py --site https://example.com --work work --check`
   `python3 scripts/bing_snapshot.py --site https://example.com --work work --check`
   Each prints the route, the account's user id and site id (Yandex), and that the site is verified; it writes
   nothing. A refusal stops the run: tell the owner on the item what Yandex, Bing or harnsy answered.
2. **Yandex, weekly:** `python3 scripts/yandex_snapshot.py --site https://example.com --work work`.
   Search numbers come late. The search period ends at the earlier of the last day with shows in Yandex's answer
   and today minus `--lag-days` (our working default 4), and compares 7 days with the 7 before. Days Yandex has not
   counted are missing, not small: a `--to` after that earlier day is refused. Dates and the recrawl quota
   follow Yandex's day, Moscow time.
3. **Bing, monthly:** `python3 scripts/bing_snapshot.py --site https://example.com --work work`.
   The month is the last calendar month that ends on or before the earlier of the last day in Bing's daily answer
   and today minus `--lag-days` (our working default 2); `--month 2026-11` picks one and is refused while it is not
   complete. Query and page rows are weekly (Bing updates them once a week). Bing writes its dates with a US Pacific
   offset, so its day is a Pacific day.
4. Read the printed problems. A section that was refused or not answered is listed in the snapshot and in the
   report; partial data is fine when the report says what is missing. Reads are safe to try again later.

## Checks

- The snapshot names its access route and every section it could not read.
- Yandex: `search_period.current` ends on or before `last_data_date`. Bing: `period.current` ends on or before
  `last_data_date`.
- Bing's site verification codes are not in the snapshot; no key, token or seat token is in any file under `work/`.

## Artefacts

- `work/snapshots/yandex-<Moscow date>[-<tag>].json`, `work/snapshots/bing-<Pacific date>[-<tag>].json`: never
  overwritten; a second run on one day needs `--tag`.

## Hand-over

- To `webmaster-report` (always) and `index-triage` (when pages left search or Bing lists crawl issues).
- Access problems: to the owner on the item, with the exact answer.

## Never

- Never sends a recrawl request, an IndexNow notice, a Sitemap file or any setting: those are `owner-actions`,
  with the owner's yes, or the owner's own clicks.

## Sources

Built from the Yandex Webmaster API v4 reference and the Bing Webmaster API reference, facts only, in our own words
(neither has an open licence we could confirm). Read-only by default with one opt-in write, from
BoxLab-Ltd/yandex-webmaster-mcp (MIT); the endpoint map from weselow/Yandex-webmaster-mcp-server (MIT) and
isiahw1/mcp-server-bing-webmaster (MIT); Bing's `d` envelope and `apikey` parameter handling as in
AgriciDaniel/claude-seo `seo-bing` (MIT), adapted.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
