#!/usr/bin/env python3
"""Prepare tracking fixes as a change set for the owner's yes; with that yes, write them as a Tag Manager workspace
draft and single GA4 settings. Never publishes.

  draft.py collect --name fix-double-lead --out work/changes-fix-double-lead.json work/*-findings-*.json
           [--account 123 --container 456] [--property 789]
  draft.py prepare --changes work/changes-fix-double-lead.json --out out/changes-fix-double-lead.md
  draft.py apply   --changes work/changes-fix-double-lead.json --work work --owner-yes "where and when the owner said yes"
           --hash <the set hash in the posted file> [--api-base 127.0.0.1:PORT]
  draft.py checked --changes work/changes-fix-double-lead.json --work work --took-effect yes|no [--id N] --note "what the owner sees"

collect gathers the changes the audit prepared (pause a tag, set a tag's consent check, mark a key event, set data
retention) into one change set; add create_tag / create_trigger entries by hand from the plan. prepare checks the set
and writes, for the owner, every change with why, the exact call and how to undo it, and the set's hash. apply, only
with --owner-yes and that --hash (it refuses if the set changed since):
  Tag Manager: creates a NEW workspace named after the change set (scope tagmanager.edit.containers) and makes the
  changes there. The live container does not change: the owner opens the workspace, runs Preview and publishes, or
  deletes the workspace. This script has no publish call and never asks for the publish scope.
  GA4: creates or deletes a key event, or sets data retention (scope analytics.edit).
Both through the owner's service-account key file (GOOGLE_APPLICATION_CREDENTIALS); harnsy's Google key is read-only.
Every call is one line in work/actions.log (no secrets). A 4xx stops the run: refused, that change did not happen.
A 5xx or no answer stops the run: unknown, it may have happened. After «unknown» the same change set is refused
until `checked` records what the owner sees in Tag Manager or GA4 (did that step take effect: yes or no). A new
apply resumes after the steps done (one workspace per change set, no step sent twice); a change set that finished
is never applied again. Python 3 standard library only, plus openssl for the key file.
"""
import argparse, datetime as dt, hashlib, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gclient import Client, Refused, Unknown, redact  # noqa: E402

GTM_OPS = {"pause_tag", "set_consent", "create_tag", "create_trigger"}
GA4_OPS = {"create_key_event", "delete_key_event", "set_retention"}
RETENTION = {"TWO_MONTHS", "FOURTEEN_MONTHS", "TWENTY_SIX_MONTHS", "THIRTY_EIGHT_MONTHS", "FIFTY_MONTHS"}
CONSENT_TYPES = {"ad_storage", "analytics_storage", "ad_user_data", "ad_personalization", "functionality_storage",
                 "personalization_storage", "security_storage"}
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,60}$")


def set_hash(cs):
    """The change set's fingerprint: the owner's yes is for exactly this content."""
    return hashlib.sha256(json.dumps(cs, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def inside(path, folder, what):
    if folder not in os.path.abspath(path).split(os.sep):
        die(f"{what} must be inside a folder named {folder}")


def die(msg, code=2):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError) as e:
        die(f"cannot read {p}: {e}")


def validate(cs):
    err = []
    if not NAME_RE.match(cs.get("name", "")):
        err.append("name: lower-case letters, digits and dashes (it names the workspace)")
    gtm, ga4 = cs.get("gtm") or {}, cs.get("ga4") or {}
    if gtm.get("changes") and not (str(gtm.get("account", "")).isdigit() and str(gtm.get("container", "")).isdigit()):
        err.append("gtm.account and gtm.container: the numeric IDs from the container's address in Tag Manager")
    if ga4.get("changes") and not str(ga4.get("property", "")).isdigit():
        err.append("ga4.property: the numeric property ID")
    for i, c in enumerate(gtm.get("changes") or []):
        w = f"gtm.changes[{i}] {c.get('op')}"
        if c.get("op") not in GTM_OPS:
            err.append(f"{w}: op is one of {sorted(GTM_OPS)}")
        if c.get("op") in ("pause_tag", "set_consent") and not str(c.get("tag_id", "")).isdigit():
            err.append(f"{w}: tag_id")
        if c.get("op") == "set_consent":
            if not c.get("consent_types") or set(c["consent_types"]) - CONSENT_TYPES:
                err.append(f"{w}: consent_types from {sorted(CONSENT_TYPES)}")
            if c.get("note", "").startswith("type to be confirmed"):
                err.append(f"{w}: the consent type is not confirmed: ask the owner (and the privacy specialist), then remove the note")
        if c.get("op") in ("create_tag", "create_trigger"):
            b = c.get("body") or {}
            if not b.get("name") or not b.get("type"):
                err.append(f"{w}: body with name and type, as the Tag Manager API takes it")
            if c["op"] == "create_tag" and not (b.get("firingTriggerId") or c.get("trigger_ref")):
                err.append(f"{w}: a firing trigger (firingTriggerId, or trigger_ref to a create_trigger's ref in this set)")
        if not c.get("why"):
            err.append(f"{w}: why (the finding it fixes)")
    for i, c in enumerate(ga4.get("changes") or []):
        w = f"ga4.changes[{i}] {c.get('op')}"
        if c.get("op") not in GA4_OPS:
            err.append(f"{w}: op is one of {sorted(GA4_OPS)}")
        if c.get("op") in ("create_key_event", "delete_key_event") and not re.match(r"^[A-Za-z][A-Za-z0-9_]{0,39}$", c.get("event", "")):
            err.append(f"{w}: event name")
        if c.get("op") == "create_key_event" and c.get("counting", "ONCE_PER_EVENT") not in ("ONCE_PER_EVENT", "ONCE_PER_SESSION"):
            err.append(f"{w}: counting ONCE_PER_EVENT or ONCE_PER_SESSION")
        if c.get("op") == "set_retention" and c.get("event_data_retention") not in RETENTION:
            err.append(f"{w}: event_data_retention from {sorted(RETENTION)}")
        if not c.get("why"):
            err.append(f"{w}: why (the finding it fixes)")
    if not (gtm.get("changes") or ga4.get("changes")):
        err.append("no changes")
    return err


def describe(cs, c, kind):
    """(what, call, undo) for the owner."""
    g, p = cs.get("gtm") or {}, (cs.get("ga4") or {}).get("property")
    ws = f"tagmanager/v2/accounts/{g.get('account')}/containers/{g.get('container')}/workspaces/<new workspace>"
    op = c["op"]
    if op == "pause_tag":
        return (f"pause tag {c['tag_id']} «{c.get('tag_name', '')}» in the draft", f"GET then PUT {ws}/tags/{c['tag_id']} with paused: true",
                "delete the workspace, or un-pause the tag in it")
    if op == "set_consent":
        return (f"tag {c['tag_id']} «{c.get('tag_name', '')}» waits for {', '.join(c['consent_types'])}", f"GET then PUT {ws}/tags/{c['tag_id']} with consentSettings needed",
                "delete the workspace, or revert the tag in it")
    if op == "create_tag":
        return (f"new tag «{c['body']['name']}» ({c['body']['type']})", f"POST {ws}/tags", "delete the workspace, or delete the tag in it")
    if op == "create_trigger":
        return (f"new trigger «{c['body']['name']}» ({c['body']['type']})", f"POST {ws}/triggers", "delete the workspace, or delete the trigger in it")
    if op == "create_key_event":
        return (f"mark `{c['event']}` as a key event, counted {c.get('counting', 'ONCE_PER_EVENT')}", f"POST v1beta/properties/{p}/keyEvents",
                "delete the key event (Admin > Events > Key events); GA4 counts it as a key event only from now on")
    if op == "delete_key_event":
        return (f"un-mark `{c['event']}` as a key event", f"DELETE v1beta/properties/{p}/keyEvents/<id of {c['event']}>",
                "mark it again; the reports keep no key-event counts for the days in between")
    if op == "set_retention":
        return (f"keep event data for {c['event_data_retention'].replace('_', ' ').lower()}", f"PATCH v1beta/properties/{p}/dataRetentionSettings?updateMask=eventDataRetention",
                "set it back; data older than the shorter window is deleted by Google and cannot come back")
    return (op, "?", "?")


def cmd_collect(a):
    inside(a.out, "work", "--out")
    if os.path.exists(a.out):
        die(f"{a.out} exists; never overwritten")
    cs = {"name": a.name, "created": dt.date.today().isoformat(),
          "gtm": {"account": a.account or "", "container": a.container or "", "changes": []},
          "ga4": {"property": a.property or "", "changes": []}}
    for p in a.findings:
        d = load(p)
        if not a.property and d.get("property"):
            cs["ga4"]["property"] = d["property"]
        for k in ("account", "container"):
            if not cs["gtm"][k] and d.get(k):
                cs["gtm"][k] = d[k]
        for f in d.get("findings") or []:
            ch = f.get("change")
            if not ch:
                continue
            c = {k: v for k, v in ch.items() if k != "kind"}
            c["why"] = f"{f['title']} ({f['id']})"
            cs["gtm" if ch.get("kind") == "gtm" else "ga4"]["changes"].append(c)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(cs, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"wrote {a.out}: {len(cs['gtm']['changes'])} Tag Manager and {len(cs['ga4']['changes'])} GA4 changes. Edit it, then run prepare.")


def cmd_prepare(a):
    cs = load(a.changes)
    err = validate(cs)
    for e in err:
        print(f"error: {e}")
    if err:
        sys.exit(1)
    inside(a.out, "out", "--out")
    if os.path.exists(a.out):
        die(f"{a.out} exists; never overwritten")
    h = set_hash(cs)
    L = [f"# Change set «{cs['name']}»: waiting for your yes", "", f"Set hash: `{h}`", "",
         f"Nothing here is done yet. Reply on the item with yes to apply exactly this set (hash {h}). For only some of the numbers, say which: I prepare a smaller set and ask again.", ""]
    n = 0
    if (cs.get("gtm") or {}).get("changes"):
        g = cs["gtm"]
        L += [f"## Tag Manager: a new workspace draft «{cs['name']}» in container {g['container']}", "",
              "The live container does not change. You open the workspace in Tag Manager, run Preview, and publish it yourself, or delete it.", "",
              "| # | Change | Why | Call | Undo |", "|---|---|---|---|---|"]
        for c in g["changes"]:
            n += 1
            what, call, undo = describe(cs, c, "gtm")
            L.append(f"| {n} | {what} | {c['why']} | `{call}` | {undo} |")
        L.append("")
    if (cs.get("ga4") or {}).get("changes"):
        L += [f"## GA4 property {cs['ga4']['property']}", "", "These take effect at once (GA4 has no draft).", "",
              "| # | Change | Why | Call | Undo |", "|---|---|---|---|---|"]
        for c in cs["ga4"]["changes"]:
            n += 1
            what, call, undo = describe(cs, c, "ga4")
            L.append(f"| {n} | {what} | {c['why']} | `{call}` | {undo} |")
        L.append("")
    L += ["## What I need", "",
          f"- Your yes on the item for this set (hash {h}); for some numbers only, I prepare a smaller set first.",
          "- A service-account key file on this machine (path in GOOGLE_APPLICATION_CREDENTIALS, never in chat): its e-mail added in Tag Manager with Edit (not Publish) on this container, and as Editor on the GA4 property for GA4 changes.",
          "- After apply: you review the workspace in Preview and publish; I check the result with a new page check."]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"ok: {n} changes; set hash {h}; wrote {a.out}. Ask the owner on the item; apply only after the yes, with --hash {h}.")


def log(work, rec):
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "actions.log"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def history(work, name):
    """(last result, done steps {label: id}, the step left unknown) of this change set, from the whole log."""
    p = os.path.join(work, "actions.log")
    last, done, open_unknown = None, {}, None
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            if r.get("changes") != name:
                continue
            res = r.get("result")
            if res == "done":
                done[r["step"]] = r.get("id", "")
            elif res == "unknown":
                open_unknown = r["step"]
            elif res == "checked":
                if r.get("took_effect"):
                    done[r["step"]] = r.get("id", "")
                open_unknown = None
            if res in ("unknown", "checked", "finished", "refused"):
                last = res
    return last, done, open_unknown


def cmd_checked(a):
    cs = load(a.changes)
    last, _, step = history(a.work, cs["name"])
    if last != "unknown" or not step:
        die("nothing to record: the last apply of this change set did not end «unknown»")
    log(a.work, {"at": now(), "changes": cs["name"], "step": step, "result": "checked", "took_effect": a.took_effect == "yes",
                 "id": a.id or "", "detail": a.note})
    print(f"recorded for «{step}»: took effect {a.took_effect}; nothing was sent. A new apply of this set "
          + ("skips that step." if a.took_effect == "yes" else "may send that step again, because the owner saw it did not happen."))


def cmd_apply(a):
    cs = load(a.changes)
    err = validate(cs)
    if err:
        die("the change set has errors; run prepare first: " + "; ".join(err), 1)
    if "work" not in os.path.abspath(a.work).split(os.sep):
        die("--work must be a folder named work (or inside one)")
    if len(a.owner_yes.strip()) < 8:
        die("--owner-yes: where and when the owner said yes (e.g. 'item comment 2026-03-02 14:10')")
    if a.hash != set_hash(cs):
        die(f"the change set is not the one the owner said yes to: its hash is {set_hash(cs)}, the yes was for {a.hash}. "
            "Run prepare again, post it, and ask again.", 1)
    last, done, unknown_step = history(a.work, cs["name"])
    if last == "unknown":
        die(f"the last apply of this change set ended «unknown» at «{unknown_step}»: it may have taken effect. Ask the owner "
            "to look in Tag Manager (workspaces) or GA4, record it with `checked --took-effect yes|no --note ...`; "
            "never send it again before that.")
    if last == "finished":
        die("this change set was applied already; never applied twice. Make a new change set for anything left.")
    if done:
        print(f"resuming: {len(done)} steps of an earlier run are done and are skipped")
    base = {"changes": cs["name"], "owner_yes": a.owner_yes.strip()}

    def step(cl, label, method, api, path, body=None, query=None, id_field=None):
        if method != "GET" and label in done:
            print(f"skip (done before): {label}")
            return {"_id": done[label]}
        rec = dict(base, at=now(), step=label, call=f"{method} {path}")
        try:
            out = cl.call(method, api, path, body=body, query=query)
        except Refused as e:
            log(a.work, dict(rec, result="refused", detail=str(e)))
            die(f"refused (this change did not happen): {label}: {e}. Steps before it stay done; tell the owner. "
                "After the cause is fixed, apply again resumes after the done steps.", 4)
        except Unknown as e:
            if method == "GET":   # a read changes nothing: no «unknown» to record
                die(f"unknown: {label}: {e}. A read only; nothing changed by it. Try again later.", 5)
            log(a.work, dict(rec, result="unknown", detail=str(e)))
            die(f"unknown: {label}: {e}. It may have happened. Do not repeat: ask the owner to look, then record it with `checked`.", 5)
        except Exception as e:   # anything unforeseen after the call left: treat as unknown, never repeat blindly
            if method == "GET":
                die(f"unknown: {label}: {type(e).__name__}: {e}. A read only; nothing changed by it.", 5)
            log(a.work, dict(rec, result="unknown", detail=redact(f"{type(e).__name__}: {e}")))
            die(f"unknown: {label}: {type(e).__name__}. It may have happened. Do not repeat: ask the owner to look, then record it with `checked`.", 5)
        if method != "GET":
            out["_id"] = str(out.get(id_field, "")) if id_field else ""
            log(a.work, dict(rec, result="done", id=out["_id"]))
        return out

    g = cs.get("gtm") or {}
    if g.get("changes"):
        cl = Client("gtm", "file", write=True, api_base=a.api_base, timeout=a.timeout)
        base_path = f"tagmanager/v2/accounts/{g['account']}/containers/{g['container']}"
        ws = step(cl, "create workspace", "POST", "gtm", f"{base_path}/workspaces", id_field="workspaceId",
                  body={"name": f"{cs['name']} (draft for review)", "description": f"Prepared by the tracking specialist; owner yes: {a.owner_yes.strip()}. Review in Preview; publish or delete."})
        if not ws["_id"]:
            die("Tag Manager did not return the new workspace's ID; ask the owner to look at the container's workspaces")
        wp = f"{base_path}/workspaces/{ws['_id']}"
        refs = {}
        for c in g["changes"]:
            if c["op"] == "create_trigger":
                t = step(cl, f"create trigger {c['body']['name']}", "POST", "gtm", f"{wp}/triggers", body=c["body"], id_field="triggerId")
                if c.get("ref"):
                    refs[c["ref"]] = t["_id"]
        for c in g["changes"]:
            if c["op"] in ("pause_tag", "set_consent"):
                label = f"{c['op']} {c['tag_id']}"
                if label in done:
                    print(f"skip (done before): {label}")
                    continue
                tag = step(cl, f"read tag {c['tag_id']}", "GET", "gtm", f"{wp}/tags/{c['tag_id']}")
                if c["op"] == "pause_tag":
                    tag["paused"] = True
                else:
                    tag["consentSettings"] = {"consentStatus": "needed", "consentType": {"type": "list", "list": [{"type": "template", "value": t} for t in c["consent_types"]]}}
                step(cl, label, "PUT", "gtm", f"{wp}/tags/{c['tag_id']}", body=tag, query={"fingerprint": tag.get("fingerprint", "")}, id_field="tagId")
            elif c["op"] == "create_tag":
                body = dict(c["body"])
                if c.get("trigger_ref"):
                    if not refs.get(c["trigger_ref"]):
                        die(f"trigger_ref {c['trigger_ref']} names no create_trigger of this set with an ID")
                    body["firingTriggerId"] = [refs[c["trigger_ref"]]]
                step(cl, f"create tag {body['name']}", "POST", "gtm", f"{wp}/tags", body=body, id_field="tagId")
        print(f"Tag Manager: workspace {ws['_id']} «{cs['name']} (draft for review)» holds the changes; the live container is unchanged. "
              "The owner reviews it in Preview and publishes or deletes it.")
    p = (cs.get("ga4") or {}).get("property")
    if (cs.get("ga4") or {}).get("changes"):
        cl = Client("ga4", "file", write=True, api_base=a.api_base, timeout=a.timeout)
        for c in cs["ga4"]["changes"]:
            if c["op"] == "create_key_event":
                step(cl, f"create key event {c['event']}", "POST", "ga4-admin", f"v1beta/properties/{p}/keyEvents", id_field="name",
                     body={"eventName": c["event"], "countingMethod": c.get("counting", "ONCE_PER_EVENT")})
            elif c["op"] == "delete_key_event":
                label = f"delete key event {c['event']}"
                if label in done:
                    print(f"skip (done before): {label}")
                    continue
                kes = step(cl, "list key events", "GET", "ga4-admin", f"v1beta/properties/{p}/keyEvents").get("keyEvents", [])
                hit = [k for k in kes if k.get("eventName") == c["event"]]
                if not hit:
                    log(a.work, dict(base, at=now(), step=label, result="done", id="", detail="not a key event now; nothing sent"))
                    print(f"nothing to do: {c['event']} is not a key event now")
                    continue
                step(cl, label, "DELETE", "ga4-admin", hit[0]["name"].replace("properties/", "v1beta/properties/", 1))
            elif c["op"] == "set_retention":
                step(cl, "set data retention", "PATCH", "ga4-admin", f"v1beta/properties/{p}/dataRetentionSettings",
                     body={"eventDataRetention": c["event_data_retention"]}, query={"updateMask": "eventDataRetention"})
        print(f"GA4: {len(cs['ga4']['changes'])} changes on property {p} done.")
    log(a.work, dict(base, at=now(), step="all", result="finished"))
    print("finished; see work/actions.log")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect"); c.add_argument("--name", required=True); c.add_argument("--out", required=True)
    c.add_argument("--account"); c.add_argument("--container"); c.add_argument("--property"); c.add_argument("findings", nargs="+")
    p = sub.add_parser("prepare"); p.add_argument("--changes", required=True); p.add_argument("--out", required=True)
    y = sub.add_parser("apply"); y.add_argument("--changes", required=True); y.add_argument("--work", required=True)
    y.add_argument("--owner-yes", required=True); y.add_argument("--api-base", default="")
    y.add_argument("--timeout", type=int, default=60, help="seconds to wait for each answer (our working default 60)")
    y.add_argument("--hash", required=True, help="the set hash in the file the owner said yes to (printed by prepare)")
    k = sub.add_parser("checked"); k.add_argument("--changes", required=True); k.add_argument("--work", required=True); k.add_argument("--note", required=True)
    k.add_argument("--took-effect", required=True, choices=["yes", "no"], help="what the owner sees: did the unknown step happen?")
    k.add_argument("--id", default="", help="for a workspace, trigger or tag the owner sees: its ID")
    a = ap.parse_args()
    {"collect": cmd_collect, "prepare": cmd_prepare, "apply": cmd_apply, "checked": cmd_checked}[a.cmd](a)


if __name__ == "__main__":
    main()
