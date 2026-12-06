#!/usr/bin/env python3
"""Read a GA4 property's settings and event data, read-only, and compare them with the tracking plan.

  ga4_audit.py --property 123456789 --plan work/plan.json --work work [--days 28] [--auth auto|proxy|file]
               [--key web-analytics] [--tag NAME] [--api-base 127.0.0.1:PORT]

Reads (Admin API): the property (time zone, currency), web data streams and their measurement IDs, key events,
data retention, enhanced measurement per web stream, Google signals, custom dimensions.
Reads (Data API, one period ending yesterday, --days, our working default 28): event counts by name, and sessions
by source / medium / campaign / default channel group.
Writes work/ga4-<date>[-tag].json (the answers) and work/ga4-findings[-tag].json; both never overwritten.

Checks: plan key events missing in GA4 or counted differently; GA4 key events outside the plan; key events and live
plan events with no hits in the period; events outside the plan; event names that differ only in case or break
the naming rules; GA4's own enhanced-measurement events that a tag also sends (counted twice); measurement IDs that
differ from the plan; data retention at two months; UTM hygiene (case variants, missing medium, (not set),
spaces, values that look like personal data, Unassigned sessions). Internal-traffic and data filters have no API:
the findings name the owner's check instead.

Exit 0 done; 4 refused (a 4xx: access or ID wrong); 5 unknown (5xx or no answer: try once later). Reads only.
"""
import argparse, datetime as dt, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gclient import Client, Refused, Unknown  # noqa: E402

ENHANCED = {  # GA4 enhanced measurement setting -> events GA4 sends itself when it is on
    "pageChangesEnabled": ["page_view"], "scrollsEnabled": ["scroll"], "outboundClicksEnabled": ["click"],
    "siteSearchEnabled": ["view_search_results"], "videoEngagementEnabled": ["video_start", "video_progress", "video_complete"],
    "fileDownloadsEnabled": ["file_download"], "formInteractionsEnabled": ["form_start", "form_submit"]}
GA4_OWN = {"page_view", "session_start", "first_visit", "user_engagement", "scroll", "click", "file_download",
           "form_start", "form_submit", "view_search_results", "video_start", "video_progress", "video_complete"}
NOT_SET_SHARE = 0.05      # our working default: (not set) above 5 % of sessions is a finding
UNASSIGNED_SHARE = 0.05   # our working default
PII_RE = re.compile(r"@|\d{7,}|%40")


def die(msg, code=2):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def new_path(work, stem, tag, today):
    p = os.path.join(work, f"{stem}-{today}{'-' + tag if tag else ''}.json")
    if os.path.exists(p):
        die(f"{p} exists; never overwritten. Run again with --tag <name>.")
    return p


def safe(v):
    v = str(v)
    return "(hidden: looks like personal data)" if PII_RE.search(v) else v


class Audit:
    def __init__(self):
        self.findings, self.notes = [], []

    def add(self, fid, severity, title, evidence, fix, who, change=None):
        f = {"id": fid, "area": "ga4", "severity": severity, "title": title, "evidence": evidence,
             "evidence_kind": "read from the GA4 API", "fix": fix, "who": who}
        if change:
            f["change"] = change
        self.findings.append(f)


def report(cl, prop, body):
    return cl.call("POST", "ga4-data", f"v1beta/properties/{prop}:runReport", body=body)


def rows(resp, dims, mets):
    out = []
    for r in resp.get("rows", []):
        d = [x.get("value", "") for x in r.get("dimensionValues", [])]
        m = [float(x.get("value", 0) or 0) for x in r.get("metricValues", [])]
        out.append(dict(zip(dims, d)) | dict(zip(mets, m)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--property", required=True); ap.add_argument("--plan", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--days", type=int, default=28); ap.add_argument("--auth", default="auto", choices=["auto", "proxy", "file"])
    ap.add_argument("--key", default="web-analytics"); ap.add_argument("--tag", default=""); ap.add_argument("--api-base", default="")
    a = ap.parse_args()
    prop = a.property.replace("properties/", "")
    if not prop.isdigit():
        die("--property is the numeric GA4 property ID (Admin > Property details), not the G- measurement ID")
    if "work" not in os.path.abspath(a.work).split(os.sep):
        die("--work must be a folder named work (or inside one)")
    plan = json.load(open(a.plan, encoding="utf-8"))
    os.makedirs(a.work, exist_ok=True)
    today = dt.date.today().isoformat()
    snap_p, find_p = new_path(a.work, "ga4", a.tag, today), new_path(a.work, "ga4-findings", a.tag, today)
    cl = Client("ga4", a.auth, key=a.key, api_base=a.api_base)
    au, raw = Audit(), {"property": prop, "read_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "access": cl.describe(), "days": a.days}
    try:
        raw["property_info"] = {k: v for k, v in cl.call("GET", "ga4-admin", f"v1beta/properties/{prop}").items()
                                if k in ("timeZone", "currencyCode", "industryCategory", "serviceLevel", "propertyType")}
        raw["streams"] = [s for s in cl.list_all("ga4-admin", f"v1beta/properties/{prop}/dataStreams", "dataStreams")]
        raw["key_events"] = cl.list_all("ga4-admin", f"v1beta/properties/{prop}/keyEvents", "keyEvents")
        raw["retention"] = cl.call("GET", "ga4-admin", f"v1beta/properties/{prop}/dataRetentionSettings")
        raw["custom_dimensions"] = cl.list_all("ga4-admin", f"v1beta/properties/{prop}/customDimensions", "customDimensions")
        raw["enhanced"], raw["signals"] = {}, None
        for s in raw["streams"]:
            if s.get("type") == "WEB_DATA_STREAM":
                sid = s["name"].rsplit("/", 1)[1]
                try:
                    raw["enhanced"][sid] = cl.call("GET", "ga4-admin", f"v1alpha/properties/{prop}/dataStreams/{sid}/enhancedMeasurementSettings")
                except Refused as e:
                    au.notes.append(f"enhanced measurement of stream {sid} not readable ({e}); double counts by GA4's own events are not checked")
        try:
            raw["signals"] = cl.call("GET", "ga4-admin", f"v1alpha/properties/{prop}/googleSignalsSettings")
        except Refused as e:
            au.notes.append(f"Google signals setting not readable ({e})")
        dr = [{"startDate": f"{a.days}daysAgo", "endDate": "yesterday"}]
        ev = report(cl, prop, {"dateRanges": dr, "dimensions": [{"name": "eventName"}],
                               "metrics": [{"name": "eventCount"}, {"name": "keyEvents"}], "limit": 1000})
        raw["events"] = rows(ev, ["eventName"], ["eventCount", "keyEvents"])
        sm = report(cl, prop, {"dateRanges": dr, "dimensions": [{"name": "sessionSource"}, {"name": "sessionMedium"},
                               {"name": "sessionCampaignName"}, {"name": "sessionDefaultChannelGroup"}],
                               "metrics": [{"name": "sessions"}], "limit": 5000})
        raw["sources"] = rows(sm, ["source", "medium", "campaign", "channel"], ["sessions"])
        for r in raw["sources"]:  # never keep what looks like an e-mail or a phone number
            for k in ("source", "medium", "campaign"):
                r[k] = safe(r[k])
        for name, resp, got in (("event names", ev, raw["events"]), ("source / medium rows", sm, raw["sources"])):
            if int(resp.get("rowCount", 0) or 0) > len(got):
                au.notes.append(f"{name}: GA4 has {resp['rowCount']} rows, {len(got)} read (the row limit); the rarest are not checked")
        meta = [m for m in (ev.get("metadata"), sm.get("metadata")) if m]
        if any(m.get("dataLossFromOtherRow") for m in meta):
            au.notes.append("GA4 folded rare rows into (other): small counts may be hidden")
        if any(m.get("subjectToThresholding") for m in meta):
            au.notes.append("GA4 applied thresholds: rows with few users may be missing")
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        sys.exit(4)
    except Unknown as e:
        print(f"unknown: {e}. Every call here reads; try once more later.", file=sys.stderr)
        sys.exit(5)

    events = plan.get("events") or []
    plan_by = {e["name"]: e for e in events if e.get("name")}
    ke_ga4 = {k["eventName"]: k for k in raw["key_events"]}
    counts = {r["eventName"]: r["eventCount"] for r in raw["events"]}
    period = f"the last {a.days} days to yesterday"

    # key events
    for e in events:
        if not e.get("key_event") or e.get("status") == "remove":
            continue
        n, want = e["name"], e.get("counting", "ONCE_PER_EVENT")
        if n not in ke_ga4:
            au.add("ga4-key-missing", "high", f"`{n}` is a key event in the plan but not in GA4",
                   f"GA4 key events: {', '.join(sorted(ke_ga4)) or 'none'}",
                   "Mark it as a key event in GA4 (prepared below; the owner says yes).", "owner",
                   {"kind": "ga4", "op": "create_key_event", "event": n, "counting": want})
        elif ke_ga4[n].get("countingMethod") not in (want, None, "COUNTING_METHOD_UNSPECIFIED"):
            au.add("ga4-key-counting", "medium", f"`{n}` is counted {ke_ga4[n]['countingMethod']} in GA4, the plan says {want}",
                   f"key event {ke_ga4[n].get('name')}", "Change the counting method in GA4 Admin > Events > Key events (the owner).", "owner")
    defaults = sorted(n for n, k in ke_ga4.items() if not k.get("custom") and n not in plan_by)
    if defaults:
        au.add("ga4-key-defaults", "info", f"GA4's own default key events, outside the plan: {', '.join(defaults)}",
               "key events GA4 made itself (not custom); hits in the period: " + ", ".join(f"{n} {int(counts.get(n, 0))}" for n in defaults),
               "Harmless while nothing sends them; if the site starts sending one, add it to the plan.", "owner")
    start = (dt.date.today() - dt.timedelta(days=a.days)).isoformat()
    for n, k in sorted(ke_ga4.items()):
        if n in defaults:
            continue
        if n not in plan_by:
            au.add("ga4-key-unplanned", "medium", f"`{n}` is a key event in GA4 but not in the plan",
                   f"key event {k.get('name')}, counting {k.get('countingMethod')}, marked {str(k.get('createTime', ''))[:10]}; {int(counts.get(n, 0))} hits in {period}",
                   "Confirm with the owner: add it to the plan, or un-mark it in GA4 (prepared on request).", "owner")
        elif counts.get(n, 0) == 0:
            au.add("ga4-key-silent", "high", f"key event `{n}` had no hits in {period}",
                   "Data API: eventCount 0", "Check that its tag still fires (page-check), then that the site still has the action.", "developer")
        if str(k.get("createTime", ""))[:10] > start:
            au.notes.append(f"`{n}` was marked as a key event on {k['createTime'][:10]}: GA4 counts it as a key event only from then on, not for earlier days")
    # events vs plan
    for e in events:
        n = e.get("name")
        if e.get("status") == "live" and counts.get(n, 0) == 0 and not e.get("key_event"):
            au.add("ga4-live-silent", "medium", f"`{n}` is live in the plan but had no hits in {period}",
                   "Data API: eventCount 0", "Check it on the page (page-check); if it was removed, update the plan.", "developer")
    lower = {}
    for n in counts:
        lower.setdefault(n.lower(), []).append(n)
    for k, names in lower.items():
        if len(names) > 1:
            au.add("ga4-case-variants", "medium", f"one event under {len(names)} spellings: {', '.join(names)}",
                   "; ".join(f"{n}: {int(counts[n])}" for n in names),
                   "Send one spelling (the plan's); GA4 never merges the old rows.", "developer")
    unplanned = sorted(n for n in counts if n not in plan_by and n not in GA4_OWN)
    if unplanned:
        au.add("ga4-unplanned-events", "low", f"{len(unplanned)} event names in GA4 are not in the plan",
               ", ".join(f"{n} ({int(counts[n])})" for n in unplanned[:20]) + (" ..." if len(unplanned) > 20 else ""),
               "Add the useful ones to the plan; ask the developer where the others come from.", "owner")
    bad = [n for n in counts if not re.match(r"^[a-z][a-z0-9_]*$", n)]
    if bad:
        au.add("ga4-naming", "low", "event names outside the snake_case rule", ", ".join(sorted(bad)[:20]),
               "Rename at the source when it is next touched; reports keep the old name for the old rows.", "developer")
    # GA4's own events also sent by a tag
    for sid, em in raw["enhanced"].items():
        if not em.get("streamEnabled", True):
            continue
        for setting, names in ENHANCED.items():
            if not em.get(setting):
                continue
            for n in names:
                e = plan_by.get(n)
                if e and e.get("source") in ("gtm", "gtag", "server", "other"):
                    au.add("ga4-double-enhanced", "high", f"`{n}` may be counted twice: GA4 sends it itself and the plan sends it from a tag",
                           f"stream {sid}: enhanced measurement {setting} is on; plan source {e.get('source')}",
                           f"Either turn {setting} off for the stream (the owner, in Admin > Data streams) or stop the tag; confirm with page-check.", "owner")
    # the same action under two names: GA4's own event and a custom one
    twins = (("outboundClicksEnabled", "click", r"outbound|external|exit"), ("fileDownloadsEnabled", "file_download", r"download"),
             ("formInteractionsEnabled", "form_submit", r"submit|lead|sign_?up|contact"))
    for sid, em in raw["enhanced"].items():
        if not em.get("streamEnabled", True):
            continue
        for setting, auto, pat in twins:
            other = sorted(n for n in counts if n != auto and re.search(pat, n))
            if em.get(setting) and counts.get(auto) and other:
                au.add("ga4-two-names", "medium", f"`{auto}` (GA4's own) and `{other[0]}` may count the same action twice",
                       f"stream {sid}: {setting} on; {auto} {int(counts[auto])}, {other[0]} {int(counts[other[0]])} in {period}",
                       "Confirm with page-check (one click, two events?); then keep one: the setting off (the owner) or the custom event stopped (the developer).", "owner")
    # measurement IDs
    ids = {s.get("webStreamData", {}).get("measurementId") for s in raw["streams"] if s.get("webStreamData")}
    want_ids = set((plan.get("tools") or {}).get("ga4", {}).get("measurement_ids") or [])
    if want_ids and not want_ids <= ids:
        au.add("ga4-stream-id", "high", "a measurement ID in the plan is not a web stream of this property",
               f"plan: {', '.join(sorted(want_ids))}; property streams: {', '.join(sorted(i for i in ids if i)) or 'none'}",
               "Check which property the site sends to; fix the plan or the tag.", "developer")
    # retention
    ret = raw["retention"].get("eventDataRetention")
    if ret == "TWO_MONTHS":
        au.add("ga4-retention", "low", "event data is kept for two months, the shortest setting",
               "dataRetentionSettings.eventDataRetention = TWO_MONTHS",
               "If the owner wants year-over-year explorations, 14 months (prepared below; a privacy specialist may have a say).", "owner",
               {"kind": "ga4", "op": "set_retention", "event_data_retention": "FOURTEEN_MONTHS"})
    if raw.get("signals") and raw["signals"].get("state") == "GOOGLE_SIGNALS_ENABLED" and (plan.get("consent") or {}).get("types_on_accept") == ["analytics_storage"]:
        au.add("ga4-signals", "medium", "Google signals is on, while the plan grants only analytics storage",
               "googleSignalsSettings.state = GOOGLE_SIGNALS_ENABLED",
               "A question for the privacy specialist and the owner, not a fix we make.", "privacy specialist")
    # custom dimensions
    reg = {d.get("parameterName") for d in raw["custom_dimensions"]}
    for e in events:
        for p in e.get("params") or []:
            if p.get("register") and p["name"] not in reg:
                au.add("ga4-dimension-missing", "low", f"parameter `{p['name']}` is not registered as a custom dimension",
                       f"event {e['name']}", "Register it in GA4 Admin > Custom definitions so reports can show it (the owner).", "owner")
    # internal traffic: no API
    au.add("ga4-filters-unreadable", "info", "internal-traffic rules and data filters are not readable by API",
           "the GA4 Admin API has no call for data filters", "Named check for the owner: Admin > Data streams > Configure tag settings > Define internal traffic, "
           "and Admin > Data settings > Data filters: is the office or team traffic filter Active (not Testing)? Reply on the item.", "owner")
    # UTM hygiene
    total = sum(r["sessions"] for r in raw["sources"]) or 0
    if total:
        groups = {}
        for r in raw["sources"]:
            for k in ("source", "medium"):
                groups.setdefault((k, r[k].lower()), {}).setdefault(r[k], 0)
                groups[(k, r[k].lower())][r[k]] += r["sessions"]
        for (k, _), spell in sorted(groups.items()):
            if len(spell) > 1:
                au.add("utm-case", "medium", f"one {k} under {len(spell)} spellings",
                       "; ".join(f"{s}: {int(n)} sessions" for s, n in spell.items()),
                       "Lower-case UTM values in every link (plan > UTM rules); old rows stay split.", "marketer")
        site_host = re.sub(r"^https?://", "", str(plan.get("site", ""))).split("/")[0].lower()
        local = [r for r in raw["sources"] if re.match(r"^(127\.|localhost|0\.0\.0\.0|10\.|192\.168\.)", r["source"]) or (site_host and r["source"].lower() in (site_host, "www." + site_host))]
        if local:
            n_local = sum(r["sessions"] for r in local)
            au.add("utm-self-referral", "medium", f"{int(n_local)} sessions come from the site itself or a local address",
                   "; ".join(f"{r['source']} ({int(r['sessions'])})" for r in sorted(local, key=lambda r: -r["sessions"])[:6]),
                   "Usually the team's own tools or a cross-domain jump: list them as unwanted referrals in the stream's tag settings, or mark the team's traffic as internal (the owner).", "owner")
        nm = [r for r in raw["sources"] if r["source"] not in ("(direct)", "(not set)") and r["medium"] in ("(not set)", "")]
        if nm:
            au.add("utm-no-medium", "medium", f"{len(nm)} sources arrive without a medium",
                   "; ".join(f"{r['source']} ({int(r['sessions'])})" for r in nm[:10]),
                   "Add utm_medium to those links (plan > UTM rules).", "marketer")
        ns = sum(r["sessions"] for r in raw["sources"] if r["source"] == "(not set)")
        if ns / total > NOT_SET_SHARE:
            au.add("utm-not-set", "medium", f"{ns / total:.0%} of sessions have source (not set)",
                   f"{int(ns)} of {int(total)} sessions; threshold {NOT_SET_SHARE:.0%} is our working default",
                   "Often a session that starts before the tag reads the page, or a consent update arriving late; check on the page.", "developer")
        sp = sorted({v for r in raw["sources"] for v in (r["source"], r["medium"], r["campaign"]) if re.search(r"\s|\+|%20", v) and not v.startswith("(")})
        if sp:
            au.add("utm-spaces", "low", "UTM values with spaces or '+'", ", ".join(sp[:10]),
                   "Use the plan's separator in links.", "marketer")
        pii = sum(r["sessions"] for r in raw["sources"] if "hidden" in r["campaign"] + r["source"] + r["medium"])
        if pii:
            au.add("utm-pii", "high", "UTM values that look like personal data (an e-mail or a long number)",
                   f"{int(pii)} sessions; the values are hidden in this report",
                   "Remove personal data from those links now; ask the privacy specialist whether GA4 data must be deleted.", "privacy specialist")
        un = sum(r["sessions"] for r in raw["sources"] if r["channel"] == "Unassigned")
        if un / total > UNASSIGNED_SHARE:
            top = sorted((r for r in raw["sources"] if r["channel"] == "Unassigned"), key=lambda r: -r["sessions"])[:5]
            au.add("utm-unassigned", "low", f"{un / total:.0%} of sessions land in the Unassigned channel",
                   "; ".join(f"{r['source']} / {r['medium']} ({int(r['sessions'])})" for r in top) + f"; threshold {UNASSIGNED_SHARE:.0%} is our working default",
                   "Use mediums GA4's default channels know, or ask the owner for a custom channel group.", "marketer")

    json.dump(raw, open(snap_p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    out = {"area": "ga4", "property": prop, "read_at": raw["read_at"], "access": raw["access"], "period": period,
           "notes": au.notes, "findings": au.findings}
    json.dump(out, open(find_p, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    sev = {}
    for f in au.findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    print(f"ga4: {len(raw['events'])} event names, {len(raw['key_events'])} key events, {len(raw['streams'])} streams, "
          f"{int(total)} sessions in {period}; findings {sev}; access: {raw['access']}")
    for n in au.notes:
        print(f"note: {n}")
    print(f"wrote {snap_p} and {find_p}")


if __name__ == "__main__":
    main()
