---
name: tracking-plan
description: Write and check a site's tracking plan with the owner (which events and key events to count, when each fires, its parameters, how it is sent, naming rules, consent behaviour and UTM rules), check it against GA4's naming limits and reserved names, render it for the owner and record the owner's approval. Use before any audit or change, when the owner asks what to track, and whenever events, consent or key events change.
---

# Tracking plan

The plan is the contract between the owner, the developer and the tags. Every later step compares what the site
does with it, so it is written and approved first.

**Route:** request → **tracking-plan** → tag-audit → page-check → tracking-report → draft-changes → hand-over.
Before this skill: a work item naming the site. After it: `tag-audit` (and `page-check`).

## When to use

- A new site or a new request: there is no plan yet.
- The owner asks «what should we track?» or «why are leads wrong?» and nobody wrote down what a lead is.
- Events, key events, the consent banner or the UTM rules change.

## Inputs

- The site address and what the owner wants to learn (leads, sign-ups, sales, which pages work).
- What is there now, looked up before asking: the page source (a Tag Manager container ID `GTM-…`, a `gtag` ID
  `G-…`), the site's code if the owner shares it, the GA4 event list from `tag-audit`. Ask the owner only what is
  left, in one message.
- Always ask: is anything sent from a server (a server container, Measurement Protocol, an ad platform's server
  API)? A page shows no trace of it.
- Tool: Python 3.

## Steps

1. `python3 scripts/plan.py init --site https://example.com --out work/plan.json [--gtm] [--ga4-property 123]`
   writes a template. Replace its example events with the site's own. Per event: `name`, `fires_when` (the exact
   moment: a confirmed success, not an attempt), `where`, `params` (name, type, required, example; `register: true`
   for those to show in GA4 reports), `key_event` and `counting`, `destinations`, `source` (automatic,
   enhanced_measurement, gtm, gtag, server, other), `once_per` (page or action), `status` (planned, live, change,
   remove), and optional `check` (`path` and `click` selector) for `page-check`.
2. Naming: GA4's recommended names where one fits (`sign_up`, `generate_lead`, `purchase`); our own as
   object_action in snake_case. Consent: the banner, the state before a choice, basic or advanced mode, what
   «accept» grants. UTM: lower case, one separator, the allowed sources and mediums, no personal data.
3. `python3 scripts/plan.py check --plan work/plan.json [--findings work/plan-findings.json]` until it prints `ok`.
   It applies GA4's limits (names of letters, digits and underscores starting with a letter, at most 40
   characters; at most 25 parameters; reserved names and prefixes), flags parameters that look like personal data,
   events GA4 already sends itself, and key events that fire on a click (intent, not an outcome).
4. `python3 scripts/plan.py render --plan work/plan.json --out out/tracking-plan.md` and send it to the owner on
   the item. Consent: write down the owner's choice; what the law needs in the site's countries is a question for
   a lawyer or the privacy specialist, never ours.
5. After the owner's yes on the item: `python3 scripts/plan.py approve --plan work/plan.json --owner-yes "<where and when>" --hash <the plan hash in the rendered plan>`;
   it refuses if the plan changed since.
   A later change to the plan drops the approval (the check says so): ask again.

## Checks

- `plan.py check` prints `ok`; every warning is answered in the plan or by the owner.
- Every key event fires on a confirmed result, or the plan says the owner counts intent on purpose.
- No parameter or UTM value carries a name, an e-mail, a phone number or a user ID.

## Artefacts

- `work/plan.json` (the plan, with the approval and its hash), `work/plan-findings.json` (optional, for the report).
- `out/tracking-plan.md` (for the owner; never overwritten: a new version gets a new name).

## Hand-over

- **To the owner:** the rendered plan, for a yes on the item.
- **To the developer:** the events with `source` gtag, server or other, and the dataLayer events the tags wait for.
- **To `tag-audit` and `page-check`:** the approved plan.

## Sources

- marketingskills, skill analytics (Corey Haines, MIT), https://github.com/coreyhaines31/marketingskills:
  track for decisions, object_action names, lower-case UTM values with one spelling, no personal data; adapted.
- marketingskills, skill conversion-tracking (Corey Haines, MIT): count a confirmed success, not an attempt; ask
  about server-side senders before calling anything missing; adapted.
- Measurement Protocol reference and sending-events limits (Google, CC BY 4.0),
  https://developers.google.com/analytics/devguides/collection/protocol/ga4/reference: reserved names and limits, modified.
- google-tag-manager-mcp-server (Stape, Apache-2.0), https://github.com/stape-io/google-tag-manager-mcp-server:
  ideas only (a plan agreed before building; a table of event, trigger, parameters, destination, consent).

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
