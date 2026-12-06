#!/usr/bin/env python3
"""Read the page_check.mjs records of one round and find double counts, broken events and consent problems.

  analyse_hits.py --plan work/plan.json --work work work/pages/home-granted.json work/pages/home-denied.json ...
                  [--tag NAME]

Writes work/page-findings-<date>[-tag].json and prints a table of what each run sent; never overwrites.
Checks, per run (one page, one consent state):
  - page_view or any planned once-per-page event sent more than once on load, or one click sending an event twice
    (a request resent with the same address and the same body is a retry and counts once; two events in one
    batched request count as two); banner: false in the plan skips the consent checks;
  - more than one Google loader for one measurement ID;
  - with consent denied or not given: any hit of a tool other than Google's, GA4 hits that say analytics storage
    is granted or carry no consent fields, analytics cookies set; in basic mode (the plan) any GA4 hit at all;
    in advanced mode cookieless GA4 pings are expected and only noted;
  - with consent granted: no GA4 hit at all;
  - measurement IDs that the plan does not list;
  - planned events with a check (path and click) not seen there, required parameters missing, events outside
    the plan, names breaking the naming rule.
A run with one page load is evidence for that page and that moment only: say so in the report.
"""
import argparse, collections, datetime as dt, json, os, re, sys
from urllib.parse import urlsplit

GOOGLE = {"ga4", "google-ads", "google-analytics-ua"}
ANALYTICS_COOKIES = re.compile(r"^(_ga|_ga_.*|_gid|_gat.*|_gcl_.*|_fbp|_fbc|_ym_.*|_uetsid|_uetvid|_clck|_clsk|_ttp|li_fat_id|mp_.*|ph_.*|_pk_.*)$")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
GA4_AUTO = {"page_view", "user_engagement", "scroll", "click", "first_visit", "session_start", "form_start",
            "form_submit", "file_download", "view_search_results", "video_start", "video_progress", "video_complete"}


def die(msg, code=2):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def granted_analytics(gcs):
    """gcs looks like G1xy: x = ad_storage, y = analytics_storage (1 granted, 0 denied, - not set)."""
    return bool(gcs) and len(gcs) >= 4 and gcs[3] == "1"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--plan", required=True); ap.add_argument("--work", required=True); ap.add_argument("--tag", default="")
    ap.add_argument("pages", nargs="+")
    a = ap.parse_args()
    if "work" not in os.path.abspath(a.work).split(os.sep):
        die("--work must be a folder named work (or inside one)")
    out_p = os.path.join(a.work, f"page-findings-{dt.date.today().isoformat()}{'-' + a.tag if a.tag else ''}.json")
    if os.path.exists(out_p):
        die(f"{out_p} exists; never overwritten. Run again with --tag <name>.")
    plan = json.load(open(a.plan, encoding="utf-8"))
    events = {e["name"]: e for e in plan.get("events") or [] if e.get("name")}
    mode = (plan.get("consent") or {}).get("mode", "unknown")
    banner = (plan.get("consent") or {}).get("banner", True)   # banner: false = no consent step; consent checks are skipped
    plan_ids = set(((plan.get("tools") or {}).get("ga4") or {}).get("measurement_ids") or [])
    uses_ga4 = bool(plan_ids) or any("ga4" in (e.get("destinations") or []) for e in events.values())
    findings, runs = [], []

    def add(fid, sev, title, evidence, fix, who, run):
        findings.append({"id": fid, "area": "page", "severity": sev, "title": title, "evidence": evidence,
                         "evidence_kind": f"observed in a headless browser, {run}", "fix": fix, "who": who})

    seen_ids, seen_events = set(), collections.Counter()
    for p in a.pages:
        r = json.load(open(p, encoding="utf-8"))
        path = urlsplit(r.get("final_url") or r["url"]).path or "/"
        run = f"{path}, consent {r['consent']}, {r['started_at'][:10]}"
        hits = [h for h in r.get("hits") or [] if h.get("vendor") != "blocked-by-option"]
        # A request resent with the same address and the same body (same sig) is a transport retry: counted once.
        # Every event line of a kept request counts, so two events in one batched request count as two.
        ga, first_req = [], {}
        for h in hits:
            if h["vendor"] != "ga4":
                continue
            sig, req = h.get("sig"), h.get("req")
            if sig and first_req.setdefault(sig, req) != req:
                continue
            ga.append(h)
        runs.append({"file": os.path.basename(p), "page": path, "consent": r["consent"], "hits": len(hits),
                     "by_event": dict(collections.Counter(f"{h['vendor']}:{h.get('en', '-')}" for h in hits)),
                     "cookies": [c["name"] for c in r.get("cookies") or []], "problems": r.get("problems") or [],
                     "sandbox": r.get("sandbox", "on"), "stopped_own": sum(1 for h in r.get("hits") or [] if h.get("vendor") == "blocked-by-option")})
        for pr in r.get("problems") or []:
            if "consent" in pr and "could not be set" in pr:
                add("page-consent-unset", "medium", f"the {r['consent']} button was not found on {path}", pr,
                    "Fix --accept/--reject for this banner and run again; until then this run says nothing about consent.", "tracking specialist", run)
        for h in ga:
            if h.get("tid"):
                seen_ids.add(h["tid"])
            seen_events[h.get("en", "")] += 1
        # double counts
        pv = collections.Counter(h.get("tid") for h in ga if h.get("en") == "page_view" and h["phase"] in ("load", "consent"))
        runs[-1]["page_views"] = dict(pv)
        for tid, n in pv.items():
            per_phase = collections.Counter(h["phase"] for h in ga if h.get("en") == "page_view" and h.get("tid") == tid and h["phase"] in ("load", "consent"))
            if n > 1 and max(per_phase.values()) < n:   # split over load and consent: not caught per phase below
                add("page-double", "high", f"`page_view` sent {n} times to {tid} in one page load",
                    f"phases {', '.join(f'{k} x{v}' for k, v in per_phase.items())}",
                    "Find the second sender (a config sent twice, a consent update that sends a page_view again) and stop one.", "developer", run)
        by_phase = collections.defaultdict(collections.Counter)
        for h in ga:
            by_phase[h["phase"]][(h.get("tid"), h.get("en"))] += 1
        for phase, cnt in by_phase.items():
            for (tid, en), n in cnt.items():
                if n < 2:
                    continue
                e = events.get(en, {})
                once = en == "page_view" or e.get("once_per") in ("page", "action")
                if (phase in ("load", "consent") and once) or phase.startswith("click"):
                    add("page-double", "high", f"`{en}` sent {n} times to {tid} in one {('click' if phase.startswith('click') else 'page load')}",
                        f"phase {phase}: {n} hits with the same event name and measurement ID",
                        "Find the second sender (two tags, a tag plus GA4's own enhanced measurement, or the site code plus a tag) and stop one.", "developer", run)
        pairs = (("click", re.compile(r"outbound|external|exit|link")), ("file_download", re.compile(r"download")),
                 ("form_submit", re.compile(r"submit|lead|sign_?up|contact|form")))
        for phase in {h["phase"] for h in ga if h["phase"].startswith("click")}:
            names = {h.get("en") for h in ga if h["phase"] == phase}
            for auto, pat in pairs:
                twins = sorted(n for n in names if n != auto and n and pat.search(n))
                if auto in names and twins:
                    add("page-two-names", "high", f"one action counted twice under two names: GA4's own `{auto}` and `{twins[0]}`",
                        f"{phase}: both sent for the same click", f"Keep one: turn off the matching enhanced-measurement setting for the stream (the owner), or stop sending `{twins[0]}` (the developer); then the plan names the one that stays.",
                        "owner", run)
        loaders = collections.Counter(l.get("id") for l in r.get("loaders") or [] if l["vendor"] in ("gtag-loader", "gtm-loader") and l.get("id"))
        for lid, n in loaders.items():
            if n > 1:
                add("page-double-loader", "medium", f"the Google loader for {lid} loads {n} times", f"{n} requests for gtag/js or gtm.js with id {lid}",
                    "Load each tag or container once.", "developer", run)
        # consent
        if r["consent"] in ("denied", "none") and not banner:
            pass
        elif r["consent"] in ("denied", "none"):
            other = [h for h in hits if h["vendor"] not in GOOGLE]
            if other:
                add("page-consent-other", "high", f"{len(other)} hits of {', '.join(sorted({h['vendor'] for h in other}))} without consent",
                    f"consent {r['consent']}; first: {other[0]['vendor']} on {other[0]['phase']}",
                    "These tools have no Google consent mode: hold them until the visitor accepts. Whether the law needs it is for the privacy specialist.", "developer", run)
            bad = [h for h in ga if not h.get("gcs") or granted_analytics(h.get("gcs"))]
            if bad:
                add("page-consent-ga4", "high", f"{len(bad)} GA4 hits say analytics storage is granted, or carry no consent state, while the visitor did not accept",
                    f"gcs values: {', '.join(sorted({h.get('gcs') or 'none' for h in bad}))}",
                    "Set the consent default to denied before the Google tag loads.", "developer", run)
            elif ga and mode == "basic":
                add("page-consent-basic", "high", f"{len(ga)} GA4 hits sent before consent, though the plan says basic mode (nothing before consent)",
                    f"gcs {', '.join(sorted({h.get('gcs') for h in ga}))}", "Load the Google tag only after the visitor accepts, or change the plan with the owner and a privacy specialist.", "developer", run)
            elif ga:
                add("page-consent-advanced", "info", f"{len(ga)} cookieless GA4 pings before consent (advanced mode)",
                    f"gcs {', '.join(sorted({h.get('gcs') for h in ga}))}", "Expected in advanced mode; whether advanced mode fits the site's countries is for the owner and a privacy specialist.", "privacy specialist", run)
            ck = [c for c in runs[-1]["cookies"] if ANALYTICS_COOKIES.match(c)]
            if ck:
                add("page-consent-cookies", "high", f"analytics cookies set without consent: {', '.join(sorted(set(ck)))}",
                    f"cookie names at the end of the run (consent {r['consent']})", "Hold these tags until the visitor accepts.", "developer", run)
        elif r["consent"] == "granted" and uses_ga4 and not ga:
            add("page-granted-silent", "high", "no GA4 hit after the visitor accepted",
                f"{len(hits)} hits of other tools; loaders: {', '.join(sorted(loaders)) or 'none'}",
                "The Google tag does not load or does not send: check the consent update and the tag.", "developer", run)
        # plan comparison
        for en, e in events.items():
            chk = e.get("check") or {}
            if not chk or chk.get("path", path) != path or r["consent"] != "granted":
                continue
            phases = [ph["phase"] for ph in r.get("phases") or [] if ph.get("selector") == chk.get("click")] if chk.get("click") else ["load", "consent"]
            got = [h for h in ga if h.get("en") == en and h["phase"] in phases]
            if not got and chk.get("click"):  # GA4 may hold an event back and send it with the page-hide batch
                got = [h for h in ga if h.get("en") == en and h["phase"] == "leave"]
            if not got and phases:
                add("page-event-missing", "high" if e.get("key_event") else "medium", f"`{en}` was not sent where the plan expects it",
                    f"expected on {'click ' + chk['click'] if chk.get('click') else 'load'}; GA4 hits in that phase: {', '.join(sorted({h.get('en') for h in ga if h['phase'] in phases})) or 'none'}",
                    "Check the trigger or the site code that should send it.", "developer", run)
            elif not phases:
                add("page-click-missing", "medium", f"could not click {chk.get('click')} for `{en}`", "the selector matched nothing or was refused", "Fix the selector in the plan's check and run again.", "tracking specialist", run)
            for g in got:
                missing = [p["name"] for p in e.get("params") or [] if p.get("required") and f"ep.{p['name']}" not in g and f"epn.{p['name']}" not in g]
                if missing:
                    add("page-param-missing", "medium", f"`{en}` arrives without {', '.join(missing)}", f"phase {g['phase']}",
                        "Pass the parameter from the dataLayer or the tag.", "developer", run)
                    break
    if plan_ids and seen_ids - plan_ids:
        findings.append({"id": "page-unknown-id", "area": "page", "severity": "high", "title": f"hits go to measurement IDs outside the plan: {', '.join(sorted(seen_ids - plan_ids))}",
                         "evidence": f"seen: {', '.join(sorted(seen_ids))}", "evidence_kind": "observed in a headless browser", "fix": "Find what sends them (an old tag, a copied snippet) and remove it, or add the ID to the plan.", "who": "developer"})
    extra = sorted(n for n in seen_events if n and n not in events and n not in GA4_AUTO)
    if extra:
        findings.append({"id": "page-unplanned", "area": "page", "severity": "low", "title": f"{len(extra)} events sent on these pages are not in the plan",
                         "evidence": ", ".join(extra), "evidence_kind": "observed in a headless browser", "fix": "Add them to the plan or stop them.", "who": "owner"})
    badn = sorted(n for n in seen_events if n and not NAME_RE.match(n))
    if badn:
        findings.append({"id": "page-naming", "area": "page", "severity": "low", "title": "event names outside the naming rule", "evidence": ", ".join(badn),
                         "evidence_kind": "observed in a headless browser", "fix": "Rename at the source with the plan's rule.", "who": "developer"})
    passed = []
    quiet = [r for r in runs if r["consent"] in ("denied", "none")]
    if quiet and banner and not any(f["id"].startswith("page-consent") for f in findings):
        passed.append(f"before or without consent ({len(quiet)} runs: {', '.join(sorted({r['page'] + ' ' + r['consent'] for r in quiet}))}): no analytics hit and no analytics cookie")
    loud = [r for r in runs if r["consent"] == "granted"]
    one_pv = bool(loud) and all(r.get("page_views") and all(n == 1 for n in r["page_views"].values()) for r in loud)
    if loud and not any(f["id"] in ("page-double", "page-double-loader") for f in findings):
        passed.append(f"after consent ({len(loud)} runs): " + ("one page_view per page load and measurement ID, " if one_pv else "")
                      + "no Google loader twice, no event name sent twice for one load or click")
    if loud and not any(f["id"] in ("page-event-missing", "page-param-missing", "page-click-missing") for f in findings):
        checked_ev = sorted(n for n, e in events.items() if e.get("check"))
        if checked_ev:
            passed.append(f"planned events with a check arrived with their required parameters: {', '.join(checked_ev)}")
    # one finding per (id, title) and run is enough
    uniq, keys = [], set()
    for f in findings:
        k = (f["id"], f["title"], f["evidence_kind"])
        if k not in keys:
            keys.add(k); uniq.append(f)
    json.dump({"area": "page", "runs": runs, "passed": passed, "notes": ["Each run is one page load in a fresh headless browser; hits to the known analytics tools were answered inside the browser."],
               "findings": uniq}, open(out_p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("| page | consent | hits | sent (vendor:event x count) | cookies |")
    print("|---|---|---|---|---|")
    for r in runs:
        print(f"| {r['page']} | {r['consent']} | {r['hits']} | {', '.join(f'{k} x{v}' for k, v in sorted(r['by_event'].items())) or '-'} | {', '.join(r['cookies']) or '-'} |")
    for ps in passed:
        print(f"passed: {ps}")
    sev = collections.Counter(f["severity"] for f in uniq)
    print(f"findings {dict(sev)}; wrote {out_p}")


if __name__ == "__main__":
    main()
