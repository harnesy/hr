#!/usr/bin/env python3
"""Audit a Google Tag Manager web container, read-only, against the tracking plan.

  gtm_audit.py --plan work/plan.json --work work --account 123 --container 456 [--workspace 7] [--tag NAME]
               [--api-base 127.0.0.1:PORT]
  gtm_audit.py --plan work/plan.json --work work --export container.json [--tag NAME]

Source, one of:
  - the Tag Manager API (scope tagmanager.readonly, the owner's service-account key file named by
    GOOGLE_APPLICATION_CREDENTIALS, added as a user with Read access on the container): the live (published)
    version by default, or a workspace (the unpublished draft) with --workspace;
  - an export file the owner made in Tag Manager (Admin > Export container): no key needed.
Writes work/gtm-<date>[-tag].json (the container as read) and work/gtm-findings[-tag].json; never overwritten.

Checks: tags that can never fire (no firing trigger, not a setup or cleanup tag); paused tags; more than one Google
tag for one measurement ID; two GA4 event tags sending one event to one ID on overlapping triggers; a GA4 event tag
sending page_view next to a Google tag that already sends it; tags other than Google's with consent not set; no tag
on the Consent Initialization trigger while the plan has a banner; Custom HTML tags; measurement IDs typed into tags
instead of a variable; triggers and variables nothing uses; key events and GTM-sent events of the plan that no tag
sends; GA4 events tags send that the plan does not list.
Exit 0 done; 4 refused (4xx); 5 unknown (5xx or no answer: try once later). Reads only.
"""
import argparse, datetime as dt, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gclient import Client, Refused, Unknown  # noqa: E402

ALL_PAGES = "2147479553"   # Tag Manager's built-in All Pages trigger
GOOGLE_TYPES = {"googtag", "gaawe", "gaawc", "awct", "sp", "gclidw", "flc", "fls", "ua", "awcc", "awud"}
GA_CONFIG = {"googtag", "gaawc"}
VAR_RE = re.compile(r"\{\{([^}]+)\}\}")
ID_RE = re.compile(r"\bG-[A-Z0-9]{6,12}\b")


def die(msg, code=2):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def norm(s):
    return str(s or "").replace("_", "").lower()


def params(ent):
    return {p.get("key"): p for p in ent.get("parameter") or []}


def pval(ent, *keys):
    ps = params(ent)
    for k in keys:
        if k in ps and ps[k].get("value") not in (None, ""):
            return ps[k]["value"]
    return ""


def settings_table(ent, key):
    """Rows of a GA4 settings table (list of maps with parameter / parameterValue)."""
    out = {}
    p = params(ent).get(key)
    for m in (p or {}).get("list") or []:
        kv = {x.get("key"): x.get("value") for x in m.get("map") or []}
        if kv.get("parameter"):
            out[kv["parameter"]] = kv.get("parameterValue", "")
    return out


class Audit:
    def __init__(self, source):
        self.source, self.findings = source, []

    def add(self, fid, severity, title, evidence, fix, who, change=None):
        f = {"id": fid, "area": "gtm", "severity": severity, "title": title, "evidence": evidence,
             "evidence_kind": self.source, "fix": fix, "who": who}
        if change:
            f["change"] = change
        self.findings.append(f)


def read_api(a):
    cl = Client("gtm", "file", api_base=a.api_base)
    base = f"tagmanager/v2/accounts/{a.account}/containers/{a.container}"
    if a.workspace:
        ws = f"{base}/workspaces/{a.workspace}"
        cv = {"tag": cl.list_all("gtm", f"{ws}/tags", "tag"), "trigger": cl.list_all("gtm", f"{ws}/triggers", "trigger"),
              "variable": cl.list_all("gtm", f"{ws}/variables", "variable"),
              "builtInVariable": cl.list_all("gtm", f"{ws}/built_in_variables", "builtInVariable")}
        what = f"workspace {a.workspace} (unpublished draft)"
    else:
        cv = cl.call("GET", "gtm", f"{base}/versions:live")
        what = f"live version {cv.get('containerVersionId', '?')}"
    return cv, what, cl.describe()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--plan", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--account"); ap.add_argument("--container"); ap.add_argument("--workspace")
    ap.add_argument("--export"); ap.add_argument("--tag", default=""); ap.add_argument("--api-base", default="")
    a = ap.parse_args()
    if "work" not in os.path.abspath(a.work).split(os.sep):
        die("--work must be a folder named work (or inside one)")
    if not a.export and not (a.account and a.container):
        die("give --account and --container (Tag Manager API), or --export <file> (Admin > Export container)")
    plan = json.load(open(a.plan, encoding="utf-8"))
    os.makedirs(a.work, exist_ok=True)
    today = dt.date.today().isoformat()
    suf = f"-{a.tag}" if a.tag else ""
    snap_p, find_p = os.path.join(a.work, f"gtm-{today}{suf}.json"), os.path.join(a.work, f"gtm-findings-{today}{suf}.json")
    for p in (snap_p, find_p):
        if os.path.exists(p):
            die(f"{p} exists; never overwritten. Run again with --tag <name>.")
    try:
        if a.export:
            cv = json.load(open(a.export, encoding="utf-8")).get("containerVersion") or {}
            what, access = f"export file {os.path.basename(a.export)}", "export file (no key)"
            source = "read from the owner's export"
        else:
            cv, what, access = read_api(a)
            source = "read from the Tag Manager API" + (" (DEMO: local test server)" if a.api_base else "")
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        sys.exit(4)
    except Unknown as e:
        print(f"unknown: {e}. Every call here reads; try once more later.", file=sys.stderr)
        sys.exit(5)
    au = Audit(source)
    tags, trigs, vars_ = cv.get("tag") or [], cv.get("trigger") or [], cv.get("variable") or []
    trig_by = {t.get("triggerId"): t for t in trigs}
    consts = {v.get("name"): pval(v, "value") for v in vars_ if norm(v.get("type")) == "c"}

    def resolve(val):
        m = VAR_RE.fullmatch(str(val).strip())
        return consts.get(m.group(1), val) if m else val

    def tname(t):
        return f"«{t.get('name')}» (tag {t.get('tagId')})"

    def trig_names(ids):
        return ", ".join("All Pages" if i == ALL_PAGES else (trig_by.get(i, {}).get("name") or f"built-in {i}") for i in ids) or "none"

    active = [t for t in tags if not t.get("paused")]
    seq = {s.get("tagName") for t in tags for s in (t.get("setupTag") or []) + (t.get("teardownTag") or [])}
    for t in active:
        if not t.get("firingTriggerId") and t.get("name") not in seq:
            au.add("gtm-no-trigger", "medium", f"{tname(t)} has no firing trigger and never fires",
                   f"type {t.get('type')}; firingTriggerId empty; not a setup or cleanup tag of another tag",
                   "Give it the trigger the plan names, or pause it if it is no longer needed (prepared on request).", "owner")
    for t in tags:
        if t.get("paused"):
            au.add("gtm-paused", "low", f"{tname(t)} is paused", f"type {t.get('type')}",
                   "Paused tags hide old intent; remove it from the container if nobody needs it (the owner decides).", "owner")
    # Google tags per measurement ID
    by_id = {}
    for t in active:
        if norm(t.get("type")) in GA_CONFIG:
            mid = resolve(pval(t, "tagId", "measurementId"))
            by_id.setdefault(mid, []).append(t)
    for mid, ts in by_id.items():
        if len(ts) > 1:
            au.add("gtm-double-config", "high", f"{len(ts)} Google tags load measurement ID {mid}",
                   "; ".join(f"{tname(t)} on {trig_names(t.get('firingTriggerId') or [])}" for t in ts),
                   "Keep one Google tag per ID; pause the others in a workspace draft (prepared below).", "owner",
                   {"kind": "gtm", "op": "pause_tag", "tag_id": ts[-1].get("tagId"), "tag_name": ts[-1].get("name")})
    # GA4 event tags
    ev_tags = {}
    for t in active:
        if norm(t.get("type")) == "gaawe":
            name = resolve(pval(t, "eventName"))
            mid = resolve(pval(t, "measurementIdOverride", "measurementId"))
            ev_tags.setdefault((name, mid), []).append(t)
    for (name, mid), ts in ev_tags.items():
        if len(ts) > 1:
            trig_sets = [set(t.get("firingTriggerId") or []) for t in ts]
            overlap = any(trig_sets[i] & trig_sets[j] for i in range(len(ts)) for j in range(i + 1, len(ts)))
            au.add("gtm-double-event", "high" if overlap else "medium",
                   f"{len(ts)} tags send `{name}` to {mid or 'the Google tag'}" + (" on the same trigger" if overlap else ""),
                   "; ".join(f"{tname(t)} on {trig_names(t.get('firingTriggerId') or [])}" for t in ts),
                   "One tag per event and destination; pause the extra one in a workspace draft (prepared below)." if overlap
                   else "Check on the page (page-check) that both never fire for one action.", "owner",
                   {"kind": "gtm", "op": "pause_tag", "tag_id": ts[-1].get("tagId"), "tag_name": ts[-1].get("name")} if overlap else None)
        if name == "page_view":
            cfg = by_id.get(mid) or (list(by_id.values())[0] if len(by_id) == 1 and not mid else [])
            for c in cfg:
                spv = settings_table(c, "configSettingsTable").get("send_page_view", "true")
                if str(spv).lower() != "false":
                    au.add("gtm-double-pageview", "high", f"page_view is sent twice: {tname(c)} sends it and {tname(ts[0])} sends it again",
                           f"{tname(c)}: send_page_view not set to false", "Set send_page_view to false on the Google tag, or stop the event tag (prepared on request).", "owner")
    # consent
    for t in active:
        ty = norm(t.get("type"))
        status = norm((t.get("consentSettings") or {}).get("consentStatus") or "notset")
        if ty not in GOOGLE_TYPES and status == "notset":
            au.add("gtm-consent-notset", "medium", f"{tname(t)} has no consent check",
                   f"type {t.get('type')}; consentSettings.consentStatus not set",
                   "Ask the owner (and a privacy specialist) which consent it needs; we prepare «needed» with that type in a draft.", "privacy specialist",
                   {"kind": "gtm", "op": "set_consent", "tag_id": t.get("tagId"), "tag_name": t.get("name"), "consent_types": ["ad_storage"], "note": "type to be confirmed by the owner"})
    consent = plan.get("consent") or {}
    if consent.get("banner"):
        ci_trigs = {t.get("triggerId") for t in trigs if norm(t.get("type")) == "consentinit"}
        has_ci = any(set(t.get("firingTriggerId") or []) & ci_trigs for t in active) or any(norm(t.get("type")).startswith("cvt") and "consent" in str(t.get("name", "")).lower() for t in active)
        if not has_ci:
            au.add("gtm-consent-init", "medium", "no tag sets the consent default on the Consent Initialization trigger",
                   "no active tag fires on a consentInit trigger and no consent template tag was found by name",
                   "The banner may set it in the site code instead: confirm with page-check (denied run). If not, the developer adds the banner's template on Consent Initialization.", "developer")
    for t in active:
        if norm(t.get("type")) == "html":
            html = pval(t, "html")
            sends = [k for k, pat in (("gtag event", r"gtag\(\s*['\"]event"), ("dataLayer push", r"dataLayer\.push"),
                                      ("Meta pixel", r"fbq\("), ("GA4 collect", r"/g/collect")) if re.search(pat, html)]
            au.add("gtm-custom-html", "low", f"{tname(t)} is Custom HTML" + (f" and sends analytics ({', '.join(sends)})" if sends else ""),
                   f"{len(html)} characters of HTML",
                   "Custom HTML runs any code; a gallery template does the same with declared permissions. Analytics sent here bypasses the plan's tags.", "developer")
    hard = [t for t in active if any(ID_RE.search(str(p.get("value", ""))) for p in t.get("parameter") or [])]
    if len(hard) > 1:
        au.add("gtm-hardcoded-id", "low", f"{len(hard)} tags have the measurement ID typed in",
               ", ".join(tname(t) for t in hard[:10]), "Keep the ID in one Constant variable so one change updates every tag.", "owner")
    used_trig = {i for t in tags for i in (t.get("firingTriggerId") or []) + (t.get("blockingTriggerId") or [])}
    for tr in trigs:
        if tr.get("triggerId") not in used_trig:
            au.add("gtm-unused-trigger", "low", f"trigger «{tr.get('name')}» (trigger {tr.get('triggerId')}) is used by no tag",
                   f"type {tr.get('type')}", "Remove it in a later clean-up (the owner decides).", "owner")
    blob = {id(x): json.dumps(x) for x in tags + trigs + vars_}
    for v in vars_:
        ref = "{{" + str(v.get("name")) + "}}"
        if not any(ref in s for k, s in blob.items() if k != id(v)):
            au.add("gtm-unused-variable", "low", f"variable «{v.get('name')}» is used nowhere", f"type {v.get('type')}",
                   "Remove it in a later clean-up (the owner decides).", "owner")
    sent = {n for (n, _) in ev_tags}
    for (name, mid), ts in ev_tags.items():
        e = next((x for x in plan.get("events") or [] if x.get("name") == name), None)
        if not e:
            continue
        for t in ts:
            have = set(settings_table(t, "eventSettingsTable")) | set(settings_table(t, "eventParameters"))
            missing = [p["name"] for p in e.get("params") or [] if p.get("required") and p["name"] not in have]
            if missing:
                au.add("gtm-param-missing", "medium", f"{tname(t)} sends `{name}` without {', '.join(missing)}",
                       f"event parameters on the tag: {', '.join(sorted(have)) or 'none'}",
                       "Add the parameter to the tag from its dataLayer variable (prepared on request).", "developer")
    for e in plan.get("events") or []:
        n = e.get("name")
        if e.get("status") == "remove" or e.get("source") != "gtm":
            continue
        if n not in sent:
            au.add("gtm-plan-missing", "high" if e.get("key_event") else "medium",
                   f"the plan sends `{n}` from Tag Manager, but no active GA4 event tag sends it",
                   f"GA4 event tags send: {', '.join(sorted(sent)) or 'nothing'}",
                   "Prepare the tag and trigger in a workspace draft from the plan (the developer gives the dataLayer event).", "developer")
    plan_names = {e.get("name") for e in plan.get("events") or []}
    extra = sorted(n for n in sent if n not in plan_names and not VAR_RE.search(str(n)))
    if extra:
        au.add("gtm-unplanned-event", "low", f"tags send {len(extra)} events the plan does not list", ", ".join(extra),
               "Add them to the plan or stop them (the owner decides).", "owner")
    snap = {"what": what, "access": access, "read_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "container": {k: (cv.get("container") or {}).get(k) for k in ("publicId", "name", "usageContext")},
            "tag": tags, "trigger": trigs, "variable": vars_, "builtInVariable": cv.get("builtInVariable") or []}
    json.dump(snap, open(snap_p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump({"area": "gtm", "account": a.account or "", "container": a.container or "", "what": what, "access": access, "read_at": snap["read_at"], "notes": [], "findings": au.findings},
              open(find_p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    sev = {}
    for f in au.findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    print(f"gtm: {what}: {len(tags)} tags ({len(active)} active), {len(trigs)} triggers, {len(vars_)} variables; findings {sev}; access: {access}")
    print(f"wrote {snap_p} and {find_p}")


if __name__ == "__main__":
    main()
