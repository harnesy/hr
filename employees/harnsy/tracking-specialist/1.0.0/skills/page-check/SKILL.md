---
name: page-check
description: Open a few of the site's public pages in a local headless Chromium with consent granted, denied and not given, click the elements the plan names, and record every analytics request the page tries to send (hits to the tools it knows are answered inside the browser, from the page and its frames), then find double counts, events that do not arrive, missing parameters and anything sent or stored before consent. Use after tag-audit, after a tag or banner change, and to confirm a fix the owner published.
---

# Page check

What a container or a property says is a claim; what a page sends is the evidence. This skill watches the page
send, without counting itself as a visit.

**Route:** tracking-plan → tag-audit → **page-check** → tracking-report → draft-changes → hand-over.
Before this skill: `work/plan.json`, and the audit's questions. After it: `tracking-report`.

## When to use

- After `tag-audit`, to confirm on the page what the settings suggest (a double send, a missing event, consent).
- After the developer or the owner changed a tag, the banner or the site code.
- After the owner published a draft, to check the fix.

## Inputs

- The pages: a handful of the site's public pages (our working default: the home page, one landing or sign-up
  page, one content page). Never pages behind a login, never checkout or payment pages.
- The banner's buttons: `--accept` and `--reject`, a CSS selector or `text:<exact button text>`.
- The clicks to test: the plan's `check.click` selectors. The script refuses submit buttons and download links,
  cancels any navigation after the page loaded and stops every request that writes (POST, PUT, …) other than analytics hits: it never sends a form, buys, downloads or leaves the page. A new tab's requests are stopped and the tab is
  closed; frames from other sites and workers get the same interception as the page.
- `--block <url part>` for the site's own counters, so the check does not count there either.
- Tools: Node 22 or newer (it uses Node's built-in WebSocket; nothing to install) and a Chromium-family browser:
  Playwright's Chromium in `~/.cache/ms-playwright`, `chromium`, or Chrome (`--browser <path>` or `CHROME_PATH`).

## Steps

1. One run per page and consent state, fresh browser each time (our working default: granted and denied for each
   page, plus one run without a choice on the home page):
   ```
   node scripts/page_check.mjs --url https://example.com/ --consent granted --accept "text:Accept all" \
        --click "#quote-button" --block "/my-counter/collect" --out work/pages/home-granted.json
   node scripts/page_check.mjs --url https://example.com/ --consent denied --reject "text:Reject all" \
        --click "#quote-button" --block "/my-counter/collect" --out work/pages/home-denied.json
   node scripts/page_check.mjs --url https://example.com/ --consent none --out work/pages/home-none.json
   ```
   Each analytics hit (GA4, Google Ads, Meta, Yandex Metrica, LinkedIn, TikTok, Microsoft Ads, Cloudflare Web Analytics, Clarity, Plausible,
   Umami, Matomo, Segment, Mixpanel, PostHog) and each `--block` match is answered inside the browser with an empty
   204: the tag thinks it was sent, so it neither retries nor queues, and those hits never leave this machine. Loaders
   (gtag.js, gtm.js) are allowed so the tags run. At the end the page is left (page hide), because GA4 sends
   held-back events then. `--wait` (our working default 4000 ms) is how long the script waits after the load, the
   consent click and each click. Any other outside request the page makes is listed in the run file.
2. If the script says the browser sandbox is off: this system blocks Chromium's sandbox for this user; the run
   still works and the record says so. Open only the owner's own pages that way.
3. `python3 scripts/analyse_hits.py --plan work/plan.json --work work work/pages/*.json` prints what each run sent,
   what passed, and writes `work/page-findings-<date>.json`. A request resent with the same address and the
   same body is a retry and counts once; two events in one batched request count as two. With `banner: false` in
   the plan the consent checks are skipped.
4. A finding from one page load is evidence for that page, that consent state and that moment: say so. Confirm
   anything surprising with one more run before calling it a fault.

## What it finds

- One page load or one click sending the same event twice; the same action under two names (GA4's own `click`,
  `file_download` or `form_submit` next to a custom event for the same click).
- A Google loader loaded twice for one ID; hits to a measurement ID outside the plan.
- Without consent: any tool other than Google's sending; GA4 hits that claim analytics storage is granted or
  carry no consent state; analytics cookies set; in basic mode any GA4 hit at all. Advanced-mode cookieless pings
  are noted, not judged: that is a legal choice for the owner and a privacy specialist.
- With consent: nothing sent at all; planned events not seen on their click; required parameters missing.

## Checks

- Every run file names the page, the consent state, the browser and how hits were stopped.
- No form sent, no download, no navigation away (cancelled navigations are listed in the run file).
- Visitor and session IDs are dropped from the record; cookie values are never read.

## Artefacts

- `work/pages/<page>-<consent>.json` per run (never overwritten), `work/page-findings-<date>.json`.

## Hand-over

- **To `tracking-report`:** the findings file and the printed table.
- **To the developer**, through the report: the run, the phase and the event that misbehaved.
- **To the privacy specialist**, through the report: what is sent or stored before consent; we flag, we do not decide.

## Sources

- Consent mode guides and «Troubleshoot consent mode» (Google, CC BY 4.0),
  https://developers.google.com/tag-platform/security/guides/consent: default before tags, update on choice, the
  four consent types, modified.
- marketingskills, skill conversion-tracking (Corey Haines, MIT): a tag that fires has not yet proved that a hit arrived;
  observed, reported and inferred kept apart; adapted.
- Chrome DevTools Protocol (ChromeDevTools/devtools-protocol, BSD-3-Clause), https://chromedevtools.github.io/devtools-protocol/:
  method names only (Fetch, Network, Page, Input), as facts.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
