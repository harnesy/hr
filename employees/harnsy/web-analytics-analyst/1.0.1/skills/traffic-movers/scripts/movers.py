#!/usr/bin/env python3
"""Compare two snapshots of the same provider: what moved, where, and what may explain it. No network.

  movers.py --current work/traffic-cur.json --previous work/traffic-prev.json --scope work/scope.json
            [--context work/context.json] [--search-current work/search-cur.json --search-previous work/search-prev.json]
            --out work/movers-traffic.json

Input snapshots come from traffic-pull (pull.py fetch). Both must be the same source, provider and base: this
script refuses to compare or add numbers from different tools.

What it writes (JSON) and prints (a short summary):
  totals    each headline metric: current, previous, change, change in %, and a verdict: up, down, flat, or
            "too small" when both periods are under thresholds.min_base (our working default 30; for CTR and
            position, when impressions are)
  drivers   for the headline metric (sessions for traffic, clicks for search): which channels, sources, landing
            pages, pages or queries moved most, with their share of the total change
  new/gone  rows in this period's top list that were not in the previous one, and the other way round
  flags     data-health signals to check before believing a move: a day with no data, a lead event that stopped,
            more unassigned traffic, internal or self-referral traffic, one visitor with many views, sampling,
            thresholds, anonymised search queries, a spike day carried by one event or visitor
  context   owner-supplied calendar entries (holidays, releases, campaigns, tracking changes, outages) that overlap
            either period, matched to the drivers they name
  why       per headline move: "likely" when a context entry pushes the right way (a release or campaign lifts its
            own period, a holiday or outage lowers it) and its "match" names a top driver that moved the same way with
            at least 10% of the change (our working default); "possible" for other overlapping entries and the
            data-health flags; "unknown" when nothing fits -- never a guess presented as a finding
  cross     with --search-*: Google organic sessions in the traffic tool next to Search Console clicks, side by side,
            only the direction compared; never added together

context.json: [{"date": "YYYY-MM-DD"} or {"from": ..., "to": ...}, "kind": holiday|release|campaign|tracking|outage|other,
               "note": "...", "match": "optional text found in a source, page or query"}]

Thresholds come from scope.json "thresholds" (all our working defaults): min_base 30, move_pct 20, share_pp 5.
Writes only under a work/ or out/ folder, never over an existing file or an input.
Python 3.9+ standard library only. MIT licence (see LICENSE).
"""
import argparse, json, os, statistics, sys

DEFAULTS = {"min_base": 30, "move_pct": 20, "share_pp": 5}
HEADLINE = {"traffic": "sessions", "search": "clicks"}
ORDER = {"traffic": ["sessions", "users", "pageviews", "key_events", "engaged_sessions", "new_users"],
         "search": ["clicks", "impressions", "ctr", "position"]}
DIMS = {"traffic": [("channels", "channel"), ("sources", "source/medium"), ("landing", "page"), ("pages", "page")],
        "search": [("queries", "query"), ("pages", "page")]}
LOCAL = ("127.0.0.1", "localhost", "0.0.0.0", "[::1]")


def die(msg, code=2):
    print("error: " + msg, file=sys.stderr)
    sys.exit(code)


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        die(f"cannot read {path}: {e}")


def safe_out(path, inputs):
    p = os.path.abspath(path)
    if not any(part in ("work", "out") for part in p.split(os.sep)[:-1]):
        die(f"{path}: writes only under a work/ or out/ folder")
    if any(i and os.path.abspath(i) == p for i in inputs):
        die(f"{path} is an input of this run: pick another name")
    if os.path.exists(p):
        die(f"{path} exists: pick a new name; this script never overwrites a file")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def pct(cur, prev):
    if prev in (None, 0) or cur is None:
        return None
    return round((cur - prev) / prev * 100, 1)


def same_kind(a, b, what):
    for k in ("source", "provider", "base", "site"):
        if a.get(k) != b.get(k):
            die(f"{what}: {k} differs ({a.get(k)!r} vs {b.get(k)!r}); compare only snapshots of one tool and one base")
    if a["from"] <= b["to"] and b["from"] <= a["to"]:
        die(f"{what}: the two periods overlap")


def row_key(dim, r):
    if dim == "sources":
        return f"{r.get('source')} / {r.get('medium')}" if r.get("medium") else str(r.get("source"))
    if dim == "channels":
        return str(r.get("channel"))
    return str(r.get("query") or r.get("page"))


def verdict(metric, cur, prev, th, base=None):
    if cur is None or prev is None:
        return "unknown"
    if metric in ("ctr", "position"):
        if base is not None and base < th["min_base"]:
            return "too small"
        if metric == "position":
            return "better" if cur < prev - 0.5 else "worse" if cur > prev + 0.5 else "flat"
        return "up" if cur > prev * 1.1 else "down" if cur < prev * 0.9 else "flat"
    if max(cur, prev) < th["min_base"]:
        return "too small"
    p = pct(cur, prev)
    if p is None:
        return "new" if cur else "flat"
    return "up" if p >= th["move_pct"] else "down" if p <= -th["move_pct"] else "flat"


def drivers(dim, measure, cur, prev, total_change, top):
    c = {row_key(dim, r): r.get(measure) or 0 for r in cur.get(dim, [])}
    p = {row_key(dim, r): r.get(measure) or 0 for r in prev.get(dim, [])}
    rows = []
    for k in set(c) | set(p):
        d = c.get(k, 0) - p.get(k, 0)
        if d:
            rows.append({"key": k, "current": c.get(k, 0), "previous": p.get(k, 0), "change": d,
                         "share_of_change": round(d / total_change * 100) if total_change else None})
    rows.sort(key=lambda r: (-abs(r["change"]), r["key"]))
    topc = [k for k, _ in sorted(c.items(), key=lambda x: -x[1])[:top]]
    topp = [k for k, _ in sorted(p.items(), key=lambda x: -x[1])[:top]]
    return rows[:top], [k for k in topc if k not in p], [k for k in topp if k not in c]


def health(src, cur, prev, scope, th):
    flags = []
    q = cur.get("quality", {})
    if q.get("sampled"):
        flags.append({"kind": "sampled", "text": f"this period's numbers are sampled (share {q.get('sample_share')}): "
                      "call them estimates"})
    if q.get("thresholded"):
        flags.append({"kind": "thresholded", "text": "the provider withheld small rows (thresholding): "
                      "rows and totals may not match"})
    if q.get("other_row_in"):
        flags.append({"kind": "other_row", "text": "some rows were folded into (other): " + ", ".join(q["other_row_in"])})
    if src == "search":
        share = q.get("anonymized_click_share")
        if share is not None and share >= 0.5:
            what = q.get("anonymized_share_label") or "of clicks come from anonymised queries"
            flags.append({"kind": "anonymized", "text": f"{round(share * 100)}% {what}: "
                          "the query table explains little of the total"})
        return flags
    daily = cur.get("daily", [])
    vals = [d.get("sessions") for d in daily if d.get("sessions") is not None]
    if len(vals) >= 3 and statistics.median(vals) >= 5:
        for d in daily:
            if d.get("sessions") == 0:
                flags.append({"kind": "zero_day", "text": f"{d['date']}: no sessions at all while a usual day has "
                              f"{statistics.median(vals):g}: a collection gap (tag, consent banner, outage)?"})
    pe = {e["name"]: e["count"] for e in prev.get("events", [])}
    for e in cur.get("events", []):
        if e["count"] == 0 and pe.get(e["name"], 0) >= 5:
            flags.append({"kind": "event_stopped", "text": f"{e['name']}: 0 this period, {pe[e['name']]} before, "
                          "while visits continued: check the tag before calling it a real drop"})
    by = {}
    for r in cur.get("events_daily", []):
        by.setdefault(r["name"], {})[r["date"]] = r["count"]
    dates = [d["date"] for d in daily]
    for name, per in by.items():
        seq = [per.get(d, 0) for d in dates]
        last = next((i for i in range(len(seq) - 1, -1, -1) if seq[i]), None)
        if last is not None and sum(seq[:last + 1]) >= 5 and len(seq) - 1 - last >= 2 and \
                all((daily[i].get("sessions") or 0) > 0 for i in range(last + 1, len(seq))):
            flags.append({"kind": "event_stopped", "text": f"{name}: none since {dates[last]} although visits "
                          "continued: possible tracking break"})
    for snap, label in ((cur, "this period"), (prev, "the period before")):
        tot = snap.get("totals", {}).get("sessions") or 0
        un = sum(r.get("sessions") or 0 for r in snap.get("channels", []) if r.get("channel") in ("Unassigned", "(not set)"))
        snap["_unassigned"] = round(un / tot * 100, 1) if tot else 0
    if cur["_unassigned"] - prev["_unassigned"] >= th["share_pp"]:
        flags.append({"kind": "unassigned", "text": f"unassigned traffic rose from {prev['_unassigned']}% to "
                      f"{cur['_unassigned']}% of sessions: untagged links or a broken session start?"})
    own = [h.lower() for h in scope.get("own_hosts", [])]
    for snap, label in ((cur, "this period"), (prev, "the period before")):
        tot = snap.get("totals", {}).get("sessions") or 0
        internal = [r for r in snap.get("sources", []) if str(r.get("source", "")).lower().split(":")[0] in LOCAL
                    or str(r.get("source", "")).lower() in own]
        if internal:
            n = sum(r.get("sessions") or 0 for r in internal)
            flags.append({"kind": "internal", "text": f"{label}: {n} of {tot} sessions ({round(n / tot * 100) if tot else 0}%) "
                          f"came from this site itself or a local address ({', '.join(sorted({r['source'] for r in internal}))}): "
                          "probably the team or a test setup; propose a filter to the owner"})
    for snap, label in ((cur, "this period"), (prev, "the period before")):
        for r in snap.get("pages", []):
            pv, us = r.get("pageviews") or 0, r.get("users") or 0
            if pv >= 10 and us and pv / us >= 10:
                flags.append({"kind": "heavy_visitor", "text": f"{label}: {r['page']} had {pv} views by {us} "
                              "visitor(s): one person reloading, a test or a bot, not wide interest"})
        pv = [d.get("pageviews") or 0 for d in snap.get("daily", [])]
        if len(pv) >= 5 and statistics.median(pv) > 0:
            med = statistics.median(pv)
            for d in snap["daily"]:
                if (d.get("pageviews") or 0) >= 3 * med and (d.get("pageviews") or 0) >= 20:
                    flags.append({"kind": "spike_day", "text": f"{label}: {d['date']} had {d['pageviews']} views, "
                                  f"over 3 times a usual day ({med:g}): one event, visitor or bot can carry the total"})
    return flags


def expected(c):
    """Which way an entry should push the numbers: a release or campaign lifts its own period, a holiday or outage
    lowers it; seen from this period, an entry only in the previous period pushes the other way."""
    push = {"release": 1, "campaign": 1, "holiday": -1, "outage": -1}.get(c.get("kind"))
    if push is None or len(c.get("periods", [])) != 1:
        return None
    return push if c["periods"] == ["current"] else -push


def match_context(ctx, cur, prev, drv):
    out = []
    for c in ctx:
        a, b = c.get("from", c.get("date")), c.get("to", c.get("date"))
        if not a or not b:
            continue
        where = [lbl for lbl, s in (("current", cur), ("previous", prev)) if a <= s["to"] and s["from"] <= b]
        if not where:
            continue
        m = (c.get("match") or "").lower()
        hits = sorted({f"{dim}: {r['key']}" for dim, rows in drv.items() for r in rows if m and m in r["key"].lower()})
        out.append({**c, "periods": where, "matches": hits})
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--current", required=True); ap.add_argument("--previous", required=True)
    ap.add_argument("--scope", required=True); ap.add_argument("--context")
    ap.add_argument("--search-current"); ap.add_argument("--search-previous")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = safe_out(a.out, [a.current, a.previous, a.scope, a.context, a.search_current, a.search_previous])
    cur, prev, scope = load(a.current), load(a.previous), load(a.scope)
    same_kind(cur, prev, "current vs previous")
    th = dict(DEFAULTS, **{k: v for k, v in scope.get("thresholds", {}).items() if k in DEFAULTS})
    top = int(scope.get("top_n", 5))
    src = cur["source"]
    head = HEADLINE[src]
    res = {"schema": "web-analytics-movers/v1", "site": cur["site"], "source": src, "provider": cur["provider"],
           "base": cur["base"], "current": {"from": cur["from"], "to": cur["to"]},
           "previous": {"from": prev["from"], "to": prev["to"]}, "thresholds": th, "totals": [], "drivers": {},
           "new": {}, "gone": {}}
    base = max(cur["totals"].get("impressions") or 0, prev["totals"].get("impressions") or 0) if src == "search" else None
    for m in ORDER[src]:
        c, p = cur["totals"].get(m), prev["totals"].get(m)
        if c is None and p is None:
            continue
        res["totals"].append({"metric": m, "current": c, "previous": p,
                              "change": None if c is None or p is None else round(c - p, 4),
                              "change_pct": pct(c, p), "verdict": verdict(m, c, p, th, base)})
    hc = (cur["totals"].get(head) or 0) - (prev["totals"].get(head) or 0)
    for dim, _ in DIMS[src]:
        if dim not in cur and dim not in prev:
            continue
        measure = "pageviews" if dim == "pages" and src == "traffic" else head
        change = hc if measure == head else (cur["totals"].get("pageviews") or 0) - (prev["totals"].get("pageviews") or 0)
        res["drivers"][dim], res["new"][dim], res["gone"][dim] = drivers(dim, measure, cur, prev, change, top)
    if cur.get("events") or prev.get("events"):
        pe = {e["name"]: e["count"] for e in prev.get("events", [])}
        res["events"] = [{"name": e["name"], "current": e["count"], "previous": pe.get(e["name"], 0),
                          "change": e["count"] - pe.get(e["name"], 0),
                          "verdict": verdict("events", e["count"], pe.get(e["name"], 0), th)}
                         for e in cur.get("events", [])]
    res["flags"] = health(src, cur, prev, scope, th)
    ctx = load(a.context) if a.context else []
    res["context"] = match_context(ctx, res["current"], res["previous"], res["drivers"])
    res["why"] = []
    for t in res["totals"]:
        if t["verdict"] not in ("up", "down", "better", "worse"):
            continue
        sign = 1 if t["verdict"] in ("up", "worse") else -1
        moved = {f"{dim}: {r['key']}": r for dim, rows in res["drivers"].items() for r in rows}
        def hits(c):  # matched drivers that moved the same way and carry at least 10% of the change (working default)
            return [h for h in c["matches"] if moved[h]["change"] * sign > 0 and abs(moved[h]["share_of_change"] or 0) >= 10]
        fits = lambda c: expected(c) == sign and bool(hits(c))
        likely = [f"{c.get('kind')}: {c.get('note')} ({'; '.join(hits(c))})" for c in res["context"] if fits(c)]
        possible = [f"{c.get('kind')}: {c.get('note')}" for c in res["context"] if not fits(c)]
        possible += [f"data: {f['text']}" for f in res["flags"]]
        dims = (["pages"] if t["metric"] == "pageviews" else ["sources", "landing"]) if src == "traffic" else ["queries", "pages"]
        where = [f"{dim}: {r['key']} {r['change']:+g}" for dim in dims for r in res["drivers"].get(dim, [])[:2]]
        res["why"].append({"move": f"{t['metric']} {t['verdict']} {t['change_pct']}%" if t["change_pct"] is not None
                           else f"{t['metric']} {t['verdict']}", "where": where, "likely": likely,
                           "possible": possible, "unknown": not likely})
    if a.search_current and a.search_previous:
        sc, sp = load(a.search_current), load(a.search_previous)
        same_kind(sc, sp, "search current vs previous")
        if src != "traffic" or sc["source"] != "search":
            die("--search-* go with traffic snapshots as --current/--previous")
        org = lambda s: sum(r.get("sessions") or 0 for r in s.get("sources", [])
                            if str(r.get("source")).lower() == "google" and r.get("medium") == "organic")
        gc, gp, kc, kp = org(cur), org(prev), sc["totals"].get("clicks"), sp["totals"].get("clicks")
        sign = lambda x: (x > 0) - (x < 0)
        res["cross"] = {"traffic_google_organic_sessions": [gp, gc], "search_console_clicks": [kp, kc],
                        "traffic_periods": [{"from": prev["from"], "to": prev["to"]}, {"from": cur["from"], "to": cur["to"]}],
                        "search_periods": [{"from": sp["from"], "to": sp["to"]}, {"from": sc["from"], "to": sc["to"]}],
                        "same_direction": sign(gc - gp) == sign((kc or 0) - (kp or 0)),
                        "note": "two different bases (consenting visitors vs all Google clicks): compare direction "
                                "only, never add or subtract them"}
    for s in (cur, prev):
        s.pop("_unassigned", None)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=1, ensure_ascii=False); fh.write("\n")
    print(f"{src} {cur['provider']} {cur['from']}..{cur['to']} vs {prev['from']}..{prev['to']} -> {a.out}")
    for t in res["totals"]:
        print(f"  {t['metric']}: {t['previous']} -> {t['current']} ({t['change_pct']}%) {t['verdict']}")
    for f in res["flags"]:
        print(f"  flag {f['kind']}: {f['text']}")
    for w in res["why"]:
        print(f"  why {w['move']}: likely {w['likely'] or '-'}; unknown={w['unknown']}")
    if "cross" in res:
        x = res["cross"]
        print(f"  cross: google organic sessions {x['traffic_google_organic_sessions']}, Search Console clicks "
              f"{x['search_console_clicks']}, same direction: {x['same_direction']}")


if __name__ == "__main__":
    main()
