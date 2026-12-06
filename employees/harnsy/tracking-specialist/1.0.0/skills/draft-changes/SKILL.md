---
name: draft-changes
description: Prepare the fixes an audit found as one change set for the owner's yes (pause a duplicate tag, set a tag's consent check, add a tag or trigger, mark or un-mark a GA4 key event, set data retention), each with why, the exact call and how to undo it; after the yes, write the Tag Manager part into a new workspace draft the owner reviews and publishes, and the GA4 part as single settings. Never publishes. Use when the owner wants a finding fixed.
---

# Draft changes

The owner decides; this skill makes the decision cheap and safe to carry out.

**Route:** tracking-report → **draft-changes** → the owner's yes → apply → the owner publishes → page-check again.
Before this skill: findings with prepared changes, and the owner's wish to fix them. After it: the owner reviews
the workspace in Preview and publishes it, or deletes it.

## When to use

- The owner says «fix it» to findings in the report.
- The plan gained a key event or an event the tags must send.

## Inputs

- The findings files (their `change` entries), and what the owner decided on the item.
- For apply only: the owner's service-account key file (`GOOGLE_APPLICATION_CREDENTIALS`, placed on this machine
  by the owner as in `tag-audit`, never in chat), with:
  - Tag Manager: the service account added to the container with **Edit**, never **Publish**; the script asks
    only for `tagmanager.edit.containers`.
  - GA4: the service account as **Editor** on the property; the script asks for `analytics.edit` for those calls.
  harnsy's `web-analytics` key reads only and is never used here.
- Tool: Python 3; `openssl` for the key file.

## Steps

1. `python3 scripts/draft.py collect --name fix-double-lead --out work/changes-fix-double-lead.json work/*-findings*.json`
   gathers the prepared changes. Edit the set: confirm with the owner each consent type (the script refuses a
   consent change still marked «to be confirmed»), add `create_trigger` / `create_tag` entries from the plan (a
   tag may name a trigger of the same set by `trigger_ref`), drop what the owner does not want.
2. `python3 scripts/draft.py prepare --changes work/changes-fix-double-lead.json --out out/changes-fix-double-lead.md`
   checks the set and writes, per change, what, why, the exact call and how to undo it, and the set hash. Post it
   on the item and ask for a yes. For only some of the numbers, prepare a smaller set and ask again.
3. **Only after the owner's yes:** `python3 scripts/draft.py apply --changes work/changes-fix-double-lead.json --work work --owner-yes "<where and when the owner said yes>" --hash <the set hash in the posted file>`;
   it applies exactly that set and refuses if anything changed since.
   - Tag Manager: a NEW workspace «<name> (draft for review)» with the changes. The live container does not
     change. Updates read the tag first and send it back with its fingerprint, so nothing else in it is lost.
   - GA4: each key event or retention change, one call each. GA4 has no draft: these take effect at once.
4. Read the outcome: done; **refused** (a 4xx: that change did not happen; fix the cause, ask again; a new apply
   resumes after the done steps and reuses the workspace); **unknown** (a 5xx, a timeout, a TLS error, no answer or
   an unreadable answer: it may have happened). A free container holds at most 3 workspaces: if creating one is
   refused, ask the owner to free one.
   After «unknown» never repeat: ask the owner to look (Tag Manager › Workspaces, GA4 › Admin › Key events), then
   `python3 scripts/draft.py checked --changes ... --work work --took-effect yes|no [--id <the ID the owner sees>] --note "<what the owner sees>"`
   (for a workspace, trigger or tag that took effect, give its ID, so the next apply can go on from it).
5. Tell the owner: «The workspace <name> holds the changes. Open it, run Preview, check, then publish or delete it.»
   After the owner publishes, run `page-check` again and report what changed.

## Never

- Never publishes, never creates a container version, never asks for the publish or version scopes; the
  script refuses any such call.
- Never deletes a workspace, a container, a tag, a trigger or a variable (a duplicate is paused, not deleted);
  un-marking a key event happens only as a listed change with the owner's yes. Never changes users or permissions.
- Never applies without `--owner-yes` naming a real yes on the item; never applies a finished set twice.

## Checks

- `prepare` prints `ok`; every change has why and undo.
- `work/actions.log` has one line per write with its result, and no secrets.

## Artefacts

- `work/changes-<name>.json`, `out/changes-<name>.md`, `work/actions.log`.

## Hand-over

- **To the owner:** the prepared set for a yes; after apply, the workspace to review and publish.
- **To the developer:** changes that belong in the site code (a dataLayer event, a send in the code), not in tags.
- **To `page-check`:** the published fix, to confirm.

## Sources

- Tag Manager API v2 reference: workspaces, tags.update with fingerprint, scopes (Google, CC BY 4.0),
  https://developers.google.com/tag-platform/tag-manager/api/v2, modified.
- Google Analytics Admin API: keyEvents, dataRetentionSettings (Google, CC BY 4.0),
  https://developers.google.com/analytics/devguides/config/admin/v1, modified.
- google-tag-manager-mcp-server (Stape, Apache-2.0), https://github.com/stape-io/google-tag-manager-mcp-server:
  ideas only (work in a workspace, never live; an update replaces the whole entity, so read it first; publishing
  needs the user's explicit yes).

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
