---
name: tag-audit
description: Audit a site's Google Tag Manager container and GA4 property read-only against the tracking plan (tags that never fire, two tags or two names counting one action, tags without a consent check, unused triggers and variables, key events that differ from the plan or never happen, data retention, UTM hygiene from source and medium reports, and a named owner check for internal-traffic filters, which have no API) and write the findings with their evidence. Use after the plan is agreed, when numbers look doubled or missing, and before preparing any fix.
---

# Tag audit

Reads the container and the property the way they are, compares them with the plan, and writes findings. Changes
nothing anywhere.

**Route:** tracking-plan → **tag-audit** → page-check → tracking-report → draft-changes → hand-over.
Before this skill: `work/plan.json`. After it: `page-check` (to see on the page what the settings suggest).

## When to use

- After the plan is agreed, as the first look at the setup.
- «Leads are doubled», «sign-ups stopped», «GA4 and the ads platform disagree».
- Before preparing any fix: a fix starts from a finding.

## Inputs

- `work/plan.json` (from `tracking-plan`).
- GA4: the numeric property ID (Admin › Property details). Access, first that is set wins:
  1. **harnsy key `web-analytics`** (preferred). The owner, in harnsy: Settings › Services for agents › Keys, adds
     a key named `web-analytics` made from a Google service account, with the Analytics 4 service; then adds the
     service account's e-mail as **Viewer** on the GA4 property (Admin › Property access management). harnsy mints
     the hour-long tokens and adds them to each call; never paste an access token as a key. The key reads only.
  2. **A service-account key file** (`GOOGLE_APPLICATION_CREDENTIALS=<path>`, `--auth file`): same Viewer access;
     the script asks Google for `analytics.readonly` only and needs `openssl`.
- Tag Manager, one of:
  - **An export file**: the owner exports the container (Admin › Export container) and puts the file in the
    project. No key needed. Best for a first audit.
  - **The Tag Manager API**: harnsy's Google key does not reach Tag Manager today, so this needs the key file.
    The owner adds the service account's e-mail as a user of the container (Admin › User management) with
    **Read**; places the JSON key file on this machine (never in chat or on the item), outside the project and
    outside work/ and out/, readable only by this user (`chmod 600`), and tells you its path for
    `GOOGLE_APPLICATION_CREDENTIALS`. You never open, show or move it. The script asks for `tagmanager.readonly` only.
  - No container on the site (tags in the site code): say so and skip; `page-check` covers the page.
- Tools: Python 3; `openssl` only for the key-file route.

## Steps

1. GA4: `python3 scripts/ga4_audit.py --property 123456789 --plan work/plan.json --work work [--days 28]`
   (28 days is our working default). It reads the property, web streams, key events, retention, enhanced
   measurement, Google signals, custom dimensions, event counts and sessions by source / medium / campaign /
   channel, and writes `work/ga4-<date>.json` and `work/ga4-findings-<date>.json`.
2. Tag Manager: `python3 scripts/gtm_audit.py --plan work/plan.json --work work --export work/container.json`, or
   `--account 123 --container 456` for the live (published) version, plus `--workspace 7` to audit a draft.
3. Read the findings. Each has a severity, the evidence, how we know it (read from the API, from the owner's
   export), the fix and who makes it. Thresholds marked «our working default» are ours: say so when you quote them.
4. A finding the API cannot settle becomes a named check for the owner with the expected answer (internal-traffic
   rules and data filters have no API: «Admin › Data settings › Data filters: is the internal-traffic filter
   Active?»).
5. On a refusal (exit 4, a 4xx): stop and report on the item what was refused and which access is missing; never
   try other credentials. On «unknown» (exit 5): every call here reads, so try once more later, then report.

## What it finds

| Where | Finding |
|---|---|
| Tag Manager | a tag that never fires; paused tags; two Google tags for one ID; two GA4 event tags for one event on one trigger; a GA4 `page_view` tag next to a Google tag that already sends it; a planned required parameter missing on its tag; non-Google tags without a consent check; no tag on Consent Initialization while the plan has a banner; Custom HTML (and analytics sent from it); measurement IDs typed into tags; unused triggers and variables; planned events no tag sends; tag events outside the plan |
| GA4 | planned key events missing or counted differently; key events outside the plan; key events and live events with no hits; key events marked recently (GA4 counts them only from then on); one event under several spellings; GA4's own enhanced-measurement events that a tag also sends, or that a custom event repeats under another name; measurement IDs that differ from the plan; two-month retention; Google signals on against the plan's consent; planned parameters not registered |
| UTM | one source or medium under several spellings; sources without a medium; much (not set); spaces or `+`; values that look like personal data (hidden in every file); traffic from the site itself or local addresses; much Unassigned |

## Checks

- Every finding names its evidence and how we know it; nothing is called broken from a page that shows no tag
  (a server may send it).
- No key, token, e-mail or visitor ID in `work/` or in a finding.
- The access line of each findings file says which route was used (proxy, key file, export, or DEMO).

## Artefacts

- `work/ga4-<date>.json`, `work/ga4-findings-<date>.json`, `work/gtm-<date>.json`, `work/gtm-findings-<date>.json`
  (never overwritten; a second run on one day needs `--tag`).

## Hand-over

- **To `page-check`:** what to confirm on the page (a double send, a missing event, consent).
- **To `tracking-report`:** the findings files.
- **To the owner:** a refused access, with what to grant.

## Sources

- Tag Manager API v2 reference and authorization scopes (Google, CC BY 4.0),
  https://developers.google.com/tag-platform/tag-manager/api/v2: resources, read scope, modified.
- Google Analytics Admin API and Data API documentation (Google, CC BY 4.0),
  https://developers.google.com/analytics/devguides/config/admin/v1: key events, retention, enhanced measurement, modified.
- google-tag-manager-mcp-server (Stape, Apache-2.0), https://github.com/stape-io/google-tag-manager-mcp-server:
  ideas only (an audit checklist: unused items, paused tags, duplicates, consent settings, Custom HTML, repeated IDs).
- marketingskills, skills analytics and conversion-tracking (Corey Haines, MIT): UTM hygiene; say how you know;
  a page without a tag is not proof of no tracking; adapted.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
