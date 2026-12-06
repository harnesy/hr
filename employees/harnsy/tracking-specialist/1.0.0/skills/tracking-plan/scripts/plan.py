#!/usr/bin/env python3
"""Tracking plan: write a template, check it, render it for the owner, record the owner's approval.

  plan.py init    --site https://example.com --out work/plan.json [--gtm] [--ga4-property 123]
  plan.py check   --plan work/plan.json
  plan.py render  --plan work/plan.json --out out/tracking-plan.md
  plan.py approve --plan work/plan.json --owner-yes "where and when the owner said yes" --hash <the plan hash>

The plan is the contract the audit and the page check compare against: events (name, when it fires, where,
parameters, key event and counting, destinations, how it is sent), naming rules, consent behaviour and UTM rules.
`check` applies GA4's published naming limits (event and parameter names: letters, digits and underscores, start
with a letter, at most 40 characters; at most 25 parameters per event; reserved names and prefixes) and the plan's
own rules; it exits 1 when something must change. A changed plan loses its approval (the content hash is kept); approve takes the hash the rendered plan shows and
refuses if the plan changed since.
Python 3 standard library only. Writes only the file named by --out (never over an existing one) or the plan itself
(approve).
"""
import argparse, datetime as dt, hashlib, json, os, re, sys

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
# GA4 reserved event names, parameter names and prefixes (Measurement Protocol reference, Google, CC BY 4.0).
RESERVED_EVENTS = {
    "ad_activeview", "ad_click", "ad_exposure", "ad_query", "ad_reward", "adunit_exposure", "app_clear_data",
    "app_exception", "app_install", "app_remove", "app_store_refund", "app_update", "app_upgrade",
    "dynamic_link_app_open", "dynamic_link_app_update", "dynamic_link_first_open", "error", "firebase_campaign",
    "firebase_in_app_message_action", "firebase_in_app_message_dismiss", "firebase_in_app_message_impression",
    "first_open", "first_visit", "notification_dismiss", "notification_foreground", "notification_open",
    "notification_receive", "notification_send", "os_update", "session_start", "user_engagement"}
APP_ONLY_EVENTS = {"ad_impression", "in_app_purchase", "screen_view"}
RESERVED_PARAMS = {"firebase_conversion"}
RESERVED_PREFIXES = ("_", "firebase_", "ga_", "google_", "gtag.")
# Sent by GA4 itself (automatically or by enhanced measurement): plan them with source "automatic" or
# "enhanced_measurement", never re-send them from a tag.
AUTOMATIC = {"page_view", "scroll", "click", "view_search_results", "video_start", "video_progress",
             "video_complete", "file_download", "form_start", "form_submit", "first_visit", "session_start",
             "user_engagement"}
SOURCES = {"automatic", "enhanced_measurement", "gtm", "gtag", "server", "other"}
COUNTING = {"ONCE_PER_EVENT", "ONCE_PER_SESSION"}
STATUSES = {"planned", "live", "change", "remove"}
CONSENT_MODES = {"basic", "advanced", "none", "unknown"}


def die(msg, code=2):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def content_hash(plan):
    p = {k: v for k, v in plan.items() if k != "approved"}
    return hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def load(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        die(f"cannot read {path}: {e}")


def inside(path, folder, what):
    if folder not in os.path.abspath(path).split(os.sep):
        die(f"{what} must be inside a folder named {folder}")


def write_new(path, text):
    if os.path.exists(path):
        die(f"{path} exists; never overwritten. Pick a new name or ask the owner before replacing it.")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def template(site, gtm, prop):
    return {
        "site": site,
        "owner_language": "en",
        "tools": {
            "ga4": {"property": prop or "", "measurement_ids": []},
            "gtm": {"account": "", "container": "", "public_id": ""} if gtm else None,
            "other": [],
        },
        "naming": {"style": "snake_case", "max_length": 40, "notes": "object_action, e.g. form_submitted; GA4 recommended names where one fits"},
        "consent": {
            "banner": True,
            "default": "denied",
            "mode": "basic",
            "types_on_accept": ["analytics_storage"],
            "regions": "",
            "notes": "our working default: nothing loads before the visitor accepts; a lawyer or privacy specialist confirms what the site's countries require",
        },
        "events": [
            {"name": "page_view", "description": "a page was shown", "fires_when": "every page load and route change",
             "where": "all pages", "params": [], "key_event": False, "destinations": ["ga4"], "source": "automatic",
             "once_per": "page", "status": "live"},
            {"name": "generate_lead", "description": "the contact form was sent and the site confirmed it",
             "fires_when": "the success message is shown (a confirmed send)", "where": "/contact",
             "params": [{"name": "form_id", "type": "string", "required": True, "example": "contact-main"}],
             "key_event": True, "counting": "ONCE_PER_EVENT", "destinations": ["ga4"], "source": "gtm",
             "once_per": "action", "status": "planned"},
        ],
        "utm": {"case": "lower", "separator": "-", "sources": ["newsletter", "linkedin", "partner-name"],
                "mediums": ["email", "social", "cpc", "referral", "affiliate"],
                "notes": "no personal data in any UTM value"},
        "approved": {"by": "", "at": "", "where": "", "hash": ""},
    }


def check(plan):
    """Returns (errors, warnings)."""
    err, warn = [], []
    if not str(plan.get("site", "")).startswith("https://"):
        err.append("site: give the https address of the site")
    naming = plan.get("naming") or {}
    max_len = min(int(naming.get("max_length") or 40), 40)
    consent = plan.get("consent")
    if not isinstance(consent, dict):
        err.append("consent: describe the banner and the consent behaviour (or write banner: false and why)")
    else:
        if consent.get("mode") not in CONSENT_MODES:
            err.append(f"consent.mode: one of {sorted(CONSENT_MODES)}")
        if consent.get("banner") and consent.get("default") not in ("denied", "granted"):
            err.append("consent.default: denied or granted (the state before the visitor chooses)")
        if consent.get("banner") and consent.get("default") == "granted":
            warn.append("consent.default is granted: tags run before the visitor chooses; ask a lawyer or privacy specialist whether that fits the site's countries")
        if consent.get("mode") == "advanced":
            warn.append("consent.mode advanced: Google tags send cookieless pings before consent; that is a legal choice for the owner with a lawyer, not ours")
    seen = set()
    events = plan.get("events")
    if not isinstance(events, list) or not events:
        err.append("events: list at least one event")
        events = []
    key_events = 0
    for i, e in enumerate(events):
        n = str(e.get("name", ""))
        where = f"events[{i}] {n or '(no name)'}"
        if not NAME_RE.match(n):
            err.append(f"{where}: letters, digits and underscores only, starting with a letter")
        if len(n) > max_len:
            err.append(f"{where}: {len(n)} characters, the limit is {max_len}")
        if n in RESERVED_EVENTS:
            err.append(f"{where}: reserved by GA4; pick another name")
        if n in APP_ONLY_EVENTS:
            err.append(f"{where}: GA4 allows this name only for app streams" + (" (use page_view on the web)" if n == "screen_view" else ""))
        if n.startswith(RESERVED_PREFIXES):
            err.append(f"{where}: names starting with {', '.join(RESERVED_PREFIXES)} are reserved")
        if naming.get("style", "snake_case") == "snake_case" and n != n.lower():
            err.append(f"{where}: the plan's style is snake_case (lower case); GA4 treats Sign_Up and sign_up as two events")
        if n.lower() in seen:
            err.append(f"{where}: listed twice (names differing only in case count as two events in GA4)")
        seen.add(n.lower())
        src = e.get("source")
        if src not in SOURCES:
            err.append(f"{where}: source is one of {sorted(SOURCES)} (how the event is sent)")
        if n in AUTOMATIC and src not in ("automatic", "enhanced_measurement"):
            warn.append(f"{where}: GA4 can send this event itself; sending it from a tag as well counts it twice unless the automatic one is off")
        if e.get("status", "planned") not in STATUSES:
            err.append(f"{where}: status is one of {sorted(STATUSES)}")
        if not e.get("fires_when"):
            err.append(f"{where}: fires_when: the exact moment (a confirmed success, not an attempt)")
        elif e.get("key_event") and re.search(r"\bclick", str(e["fires_when"]), re.I) and not re.search(r"success|confirm|complete|thank|reports", str(e["fires_when"]), re.I):
            warn.append(f"{where}: a key event on a click measures intent, not an outcome (a submit click also counts failed tries and bots); keep it only if the owner means intent, and say so")
        params = e.get("params") or []
        if len(params) > 25:
            err.append(f"{where}: {len(params)} parameters, GA4 takes at most 25 per event")
        pseen = set()
        for p in params:
            pn = str(p.get("name", ""))
            if not NAME_RE.match(pn) or len(pn) > 40:
                err.append(f"{where}: parameter '{pn}': letters, digits, underscores, starting with a letter, at most 40 characters")
            if pn in RESERVED_PARAMS or pn.startswith(RESERVED_PREFIXES):
                err.append(f"{where}: parameter '{pn}' is reserved by GA4")
            if pn in pseen:
                err.append(f"{where}: parameter '{pn}' twice")
            pseen.add(pn)
            if re.search(r"(e-?mail|phone|first_?name|last_?name|full_?name|address|ssn|passport)", pn, re.I):
                err.append(f"{where}: parameter '{pn}' looks like personal data; GA4's terms forbid sending it. Leave it out")
            ex = str(p.get("example", ""))
            if len(ex) > 100:
                warn.append(f"{where}: parameter '{pn}' example is {len(ex)} characters; GA4 keeps 100 (500 in GA4 360)")
        if e.get("key_event"):
            key_events += 1
            if e.get("counting", "ONCE_PER_EVENT") not in COUNTING:
                err.append(f"{where}: counting is ONCE_PER_EVENT or ONCE_PER_SESSION")
        if not e.get("destinations"):
            err.append(f"{where}: destinations: where it goes (ga4, google-ads, meta, ...)")
    if key_events == 0:
        warn.append("no key event: GA4 reports no leads or sales until the owner names at least one")
    utm = plan.get("utm") or {}
    if utm:
        for k in ("sources", "mediums"):
            for v in utm.get(k) or []:
                if utm.get("case", "lower") == "lower" and v != v.lower():
                    err.append(f"utm.{k}: '{v}' is not lower case; GA4 keeps 'LinkedIn' and 'linkedin' apart")
                if re.search(r"\s|\+|%20", v):
                    err.append(f"utm.{k}: '{v}' has a space or '+'; use '{utm.get('separator', '-')}'")
    if plan.get("approved", {}).get("hash") and plan["approved"]["hash"] != content_hash(plan):
        warn.append("the plan changed after the owner approved it: ask again")
    return err, warn


def render(plan):
    ok_hash = plan.get("approved", {}).get("hash") == content_hash(plan)
    a = plan.get("approved") or {}
    status = f"approved by {a.get('by') or 'the owner'} on {a.get('at')} ({a.get('where')})" if ok_hash and a.get("at") else "draft, waiting for the owner's yes"
    L = [f"# Tracking plan: {plan.get('site')}", "", f"Status: {status}. Plan hash {content_hash(plan)}.", ""]
    t = plan.get("tools") or {}
    ga4 = t.get("ga4") or {}
    gtm = t.get("gtm")
    L += ["## Tools", "",
          f"- GA4 property {ga4.get('property') or '(not given)'}; measurement IDs: {', '.join(ga4.get('measurement_ids') or []) or '(not given)'}",
          f"- Google Tag Manager: {('container ' + (gtm.get('public_id') or '(id not given)')) if gtm else 'not used (tags in the site code)'}"]
    if t.get("other"):
        L.append(f"- Other: {', '.join(t['other'])}")
    c = plan.get("consent") or {}
    L += ["", "## Consent", "",
          f"- Banner: {'yes' if c.get('banner') else 'no'}; state before a choice: {c.get('default', '?')}; mode: {c.get('mode', '?')}",
          f"- Granted on accept: {', '.join(c.get('types_on_accept') or []) or '(not given)'}",
          f"- Regions: {c.get('regions') or '(not given)'}"]
    if c.get("notes"):
        L.append(f"- Notes: {c['notes']}")
    L += ["- What the law requires in the site's countries is a question for a lawyer or privacy specialist; this plan records the choice, it does not make it.",
          "", "## Events", "", "| Event | Fires when | Where | Parameters | Key event | Sent by | Status |", "|---|---|---|---|---|---|---|"]
    for e in plan.get("events") or []:
        ps = ", ".join(f"{p['name']}{'*' if p.get('required') else ''}" for p in e.get("params") or []) or "-"
        ke = (e.get("counting", "ONCE_PER_EVENT").replace("ONCE_PER_", "once per ").lower()) if e.get("key_event") else "no"
        L.append(f"| `{e.get('name')}` | {e.get('fires_when', '')} | {e.get('where', '')} | {ps} | {ke} | {e.get('source', '')} | {e.get('status', 'planned')} |")
    L += ["", "`*` required parameter.", "", "## Naming rules", "",
          f"- Style: {(plan.get('naming') or {}).get('style', 'snake_case')}; at most {(plan.get('naming') or {}).get('max_length', 40)} characters; letters, digits and underscores, starting with a letter.",
          "- GA4 recommended names where one fits (sign_up, generate_lead, purchase); our own names as object_action.",
          "- No personal data in names, parameters or UTM values."]
    u = plan.get("utm") or {}
    if u:
        L += ["", "## UTM rules", "", f"- Case: {u.get('case', 'lower')}; word separator: `{u.get('separator', '-')}`.",
              f"- Sources: {', '.join(u.get('sources') or [])}", f"- Mediums: {', '.join(u.get('mediums') or [])}"]
        if u.get("notes"):
            L.append(f"- {u['notes']}")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("init"); a.add_argument("--site", required=True); a.add_argument("--out", required=True)
    a.add_argument("--gtm", action="store_true"); a.add_argument("--ga4-property", default="")
    c = sub.add_parser("check"); c.add_argument("--plan", required=True)
    c.add_argument("--findings", help="also write the result as work/plan-findings.json for the report (never overwritten)")
    r = sub.add_parser("render"); r.add_argument("--plan", required=True); r.add_argument("--out", required=True)
    y = sub.add_parser("approve"); y.add_argument("--plan", required=True); y.add_argument("--owner-yes", required=True)
    y.add_argument("--by", default="owner")
    y.add_argument("--hash", required=True, help="the plan hash in the rendered plan the owner said yes to")
    a = ap.parse_args()
    if a.cmd == "init":
        inside(a.out, "work", "--out")
        write_new(a.out, json.dumps(template(a.site, a.gtm, a.ga4_property), indent=2, ensure_ascii=False) + "\n")
        print(f"wrote {a.out}: a template. Replace the example events with the site's own, then run check.")
        return
    plan = load(a.plan)
    if a.cmd == "check":
        err, warn = check(plan)
        for w in warn:
            print(f"warning: {w}")
        for e in err:
            print(f"error: {e}")
        print(f"{'ok' if not err else 'fix'}: {len(plan.get('events') or [])} events, {len(err)} errors, {len(warn)} warnings; hash {content_hash(plan)}")
        if a.findings:
            inside(a.findings, "work", "--findings")
            fs = [{"id": "plan-error", "area": "plan", "severity": "high", "title": e, "evidence": "plan.py check", "evidence_kind": "read from the tracking plan",
                   "fix": "Change the plan, then ask the owner again.", "who": "tracking specialist"} for e in err]
            fs += [{"id": "plan-warning", "area": "plan", "severity": "medium", "title": w, "evidence": "plan.py check", "evidence_kind": "read from the tracking plan",
                    "fix": "Decide with the owner; write the decision in the plan.", "who": "owner"} for w in warn]
            write_new(a.findings, json.dumps({"area": "plan", "hash": content_hash(plan), "notes": [], "findings": fs}, indent=1, ensure_ascii=False) + "\n")
        sys.exit(1 if err else 0)
    if a.cmd == "render":
        inside(a.out, "out", "--out")
        write_new(a.out, render(plan))
        print(f"wrote {a.out}; plan hash {content_hash(plan)} (the owner's yes is for this hash: approve --hash {content_hash(plan)})")
        return
    if a.cmd == "approve":
        err, _ = check(plan)
        if err:
            die("the plan has errors; fix them (plan.py check) before asking for approval", 1)
        if len(a.owner_yes.strip()) < 8:
            die("--owner-yes: say where and when the owner said yes (e.g. 'item comment, 2026-03-02')")
        inside(a.plan, "work", "--plan")
        if a.hash != content_hash(plan):
            die(f"the plan changed since the owner saw it: its hash is {content_hash(plan)}, the yes was for {a.hash}. "
                "Render it again, post it, and ask again.", 1)
        plan["approved"] = {"by": a.by, "at": dt.date.today().isoformat(), "where": a.owner_yes.strip(), "hash": content_hash(plan)}
        tmp = a.plan + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
        os.replace(tmp, a.plan)
        print(f"approved: hash {plan['approved']['hash']}")


if __name__ == "__main__":
    main()
