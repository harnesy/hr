#!/usr/bin/env python3
"""Compare two snapshots and write the daily Search Console report, only when there is something to say.

  report.py --cur work/snapshots/<today>.json [--prev work/snapshots/<earlier>.json] --out out/
            [--watchlist work/watchlist.json] [--drop-pct 30] [--min-impressions 50] [--min-clicks 10]
            [--slow-points 10] [--stale-days 14] [--always]

--prev defaults to the snapshot the current one names as its previous. Without one, the report is a baseline.

What counts as something to say (thresholds are our working defaults, not Google's):
  - a URL that was indexed and now is not (dropped), or one newly indexed;
  - a new problem on a URL: fetch error, robots.txt block, noindex, Google picking another canonical;
  - URLs added to or removed from the sitemap; a sitemap with new errors or warnings, or one Google stopped reading
    (last read more than --stale-days days before the snapshot date, newly so since the previous snapshot);
  - pages newly «Crawled - currently not indexed» (listed for the SEO content strategist);
  - search: site clicks or impressions down by --drop-pct or more week over week, or a page down that much from at
    least --min-impressions impressions (or --min-clicks clicks), newly so since the previous snapshot;
  - a page whose PageSpeed lab score fell by --slow-points or more, or whose field data turned worse;
  - watch-list pages past their deadline (details come from index-watchlist).
Quiet day: prints «quiet» and writes nothing, unless --always.
Writes out/report-<snapshot name>.md, never overwrites. Python 3 standard library only, no network.
"""
import argparse, datetime as dt, json, os, sys

PROBLEM_FETCH = {"NOT_FOUND", "SOFT_404", "SERVER_ERROR", "REDIRECT_ERROR", "ACCESS_DENIED", "ACCESS_FORBIDDEN",
                 "BLOCKED_4XX", "BLOCKED_ROBOTS_TXT", "INVALID_URL"}
RANK = {"GOOD": 0, "FAST": 0, "AVERAGE": 1, "NEEDS_IMPROVEMENT": 1, "SLOW": 2, "POOR": 2}


def indexed(st):
    return bool(st) and st.get("verdict") == "PASS"


def problems(st):
    out = []
    if not st:
        return out
    if st.get("pageFetchState") in PROBLEM_FETCH:
        out.append(f"fetch {st['pageFetchState']}")
    if st.get("robotsTxtState") == "DISALLOWED":
        out.append("blocked by robots.txt")
    if st.get("indexingState") in ("BLOCKED_BY_META_TAG", "BLOCKED_BY_HTTP_HEADER"):
        out.append("noindex (" + ("meta tag" if st["indexingState"] == "BLOCKED_BY_META_TAG" else "HTTP header") + ")")
    gc, uc = st.get("googleCanonical"), st.get("userCanonical")
    if gc and uc and gc != uc:
        out.append(f"Google chose canonical {gc}")
    return out


def pct(new, old):
    return (new - old) / old * 100 if old else 0.0


def search_flags(snap, a):
    s = snap.get("search") or {}
    if "cur" not in s or "prev" not in s:
        return {}, {}
    flags = {}
    for m, floor in (("clicks", a.min_clicks), ("impressions", a.min_impressions)):
        o, n = s["prev"]["totals"].get(m, 0), s["cur"]["totals"].get(m, 0)
        if o >= floor and pct(n, o) <= -a.drop_pct:
            flags[("site", m)] = (o, n)
    for url, p in s["prev"]["pages"].items():
        c = s["cur"]["pages"].get(url, {"clicks": 0, "impressions": 0})
        for m, floor in (("clicks", a.min_clicks), ("impressions", a.min_impressions)):
            if p.get(m, 0) >= floor and pct(c.get(m, 0), p[m]) <= -a.drop_pct:
                flags[(url, m)] = (p[m], c.get(m, 0))
    return flags, s


def worse_field(old, new):
    out = []
    for k in ("field_lcp", "field_inp", "field_cls"):
        o, n = (old or {}).get(k) or {}, (new or {}).get(k) or {}
        if o.get("category") and n.get("category") and RANK.get(n["category"], 0) > RANK.get(o["category"], 0):
            out.append(f"{k[6:].upper()} {o['category'].lower()} -> {n['category'].lower()} (p75 {o.get('p75')} -> {n.get('p75')})")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cur", required=True); ap.add_argument("--prev"); ap.add_argument("--out", required=True)
    ap.add_argument("--watchlist")
    ap.add_argument("--drop-pct", type=float, default=30, help="our working default 30")
    ap.add_argument("--min-impressions", type=int, default=50, help="our working default 50")
    ap.add_argument("--min-clicks", type=int, default=10, help="our working default 10")
    ap.add_argument("--slow-points", type=int, default=10, help="our working default 10")
    ap.add_argument("--stale-days", type=int, default=14, help="a sitemap not read by Google for this many days (our working default 14)")
    ap.add_argument("--always", action="store_true", help="write the report even on a quiet day")
    a = ap.parse_args()
    if "out" not in os.path.abspath(a.out).split(os.sep):
        sys.exit("error: --out must be a folder named out (or inside one)")
    cur = json.load(open(a.cur, encoding="utf-8"))
    prev_path = a.prev or (os.path.join(os.path.dirname(a.cur), cur["previous"]) if cur.get("previous") else None)
    prev = json.load(open(prev_path, encoding="utf-8")) if prev_path else None
    out_path = os.path.join(a.out, f"report-{cur['name']}.md")
    if os.path.exists(out_path):
        sys.exit(f"error: {out_path} exists; reports are never overwritten")

    ci, pi = cur.get("inspections") or {}, (prev or {}).get("inspections") or {}
    ran = cur.get("inspected_this_run") or []
    attention, good, tech, notes = [], [], [], []

    # index changes among URLs inspected this run
    dropped = [u for u in ran if u in pi and indexed(pi[u]) and not indexed(ci[u])]
    newly = [u for u in ran if u in pi and not indexed(pi[u]) and indexed(ci[u])]
    first_seen = [u for u in ran if u not in pi]
    moved = [u for u in ran if u in pi and not indexed(ci[u]) and not indexed(pi[u])
             and ci[u].get("coverageState") != pi[u].get("coverageState")]
    new_prob = {u: [p for p in problems(ci[u]) if p not in problems(pi.get(u))] for u in ran}
    new_prob = {u: p for u, p in new_prob.items() if p}
    for u in dropped:
        attention.append(f"Dropped from the index: {u} (now «{ci[u].get('coverageState')}», was «{pi[u].get('coverageState')}»)")
        tech.append(f"{u}: dropped from the index, now «{ci[u].get('coverageState')}»; " + ", ".join(problems(ci[u]) or ["no fetch or robots problem in Google's answer"]))
    for u, p in new_prob.items():
        if u not in dropped:
            attention.append(f"New problem on {u}: {', '.join(p)}")
            tech.append(f"{u}: {', '.join(p)}")
    for u in newly:
        good.append(f"Indexed: {u} (was «{pi[u].get('coverageState')}»)")
    crawled_not = lambda st: "crawled - currently not indexed" in ((st or {}).get("coverageState") or "").lower()
    content = [u for u in ran if crawled_not(ci[u]) and not crawled_not(pi.get(u))]
    for u in (content if prev else []):  # a baseline lists them only in the content strategist's section
        attention.append(f"Crawled, not indexed: {u} (last crawl {ci[u].get('lastCrawlTime') or 'unknown'})")

    # sitemap URL set
    cu, pu = cur.get("sitemap_urls") or {}, (prev or {}).get("sitemap_urls") or {}
    added = sorted(set(cu) - set(pu)) if prev else []
    removed = sorted(set(pu) - set(cu)) if prev else []
    changed = sorted(u for u in cu if u in pu and cu[u] != pu[u]) if prev else []

    # sitemaps in Search Console
    sm_lines = []
    psm = {s["path"]: s for s in ((prev or {}).get("sitemaps") or [])}
    for s in cur.get("sitemaps") or []:
        o = psm.get(s["path"], {})
        sub = sum(int(c.get("submitted", 0) or 0) for c in s.get("contents") or [])
        now_n = (cur.get("sitemap_counts") or {}).get(s["path"])
        line = (f"{s['path']}: last read by Google {s.get('lastDownloaded') or 'never'}, submitted {s.get('lastSubmitted') or '-'}, "
                f"{sub} URLs at that read" + (f" (the file has {now_n} now)" if now_n is not None and now_n != sub else "") + f", errors {s.get('errors', 0)}, warnings {s.get('warnings', 0)}" + (", processing" if s.get("isPending") else ""))
        sm_lines.append(line)
        if prev and int(s.get("errors", 0) or 0) > int(o.get("errors", 0) or 0):
            attention.append(f"Sitemap {s['path']}: errors {o.get('errors', 0)} -> {s.get('errors')}")
            tech.append(f"sitemap {s['path']}: {s.get('errors')} errors in Search Console")
        if prev and int(s.get("warnings", 0) or 0) > int(o.get("warnings", 0) or 0):
            attention.append(f"Sitemap {s['path']}: warnings {o.get('warnings', 0)} -> {s.get('warnings')}")
        def stale(sm, day):
            last = (sm or {}).get("lastDownloaded") or ""
            return bool(last) and (dt.date.fromisoformat(day) - dt.date.fromisoformat(last[:10])).days > a.stale_days
        if stale(s, cur["date"]):
            line += f"; not read by Google for more than {a.stale_days} days (our working default)"
            sm_lines[-1] = line
            if not (prev and stale(o, prev["date"])):
                attention.append(f"Sitemap {s['path']}: Google has not read it since {s['lastDownloaded'][:10]}")
                tech.append(f"sitemap {s['path']}: not read by Google since {s['lastDownloaded'][:10]}")
        if prev and o.get("lastDownloaded") and s.get("lastDownloaded") != o.get("lastDownloaded"):
            notes.append(f"Google read {s['path']} again at {s['lastDownloaded']}.")
    if cur.get("sitemaps") is None:
        notes.append("Search Console's sitemap list could not be read this run (see Data problems).")

    # search
    flags, s = search_flags(cur, a)
    pflags, _ = search_flags(prev, a) if prev else ({}, None)
    new_flags = {k: v for k, v in flags.items() if k not in pflags}
    for (url, m), (o, n) in sorted(new_flags.items()):
        who = "Site total" if url == "site" else url
        attention.append(f"{who}: {m} {o:g} -> {n:g} ({pct(n, o):+.0f}% week over week)")

    # speed
    for u, ps in (cur.get("psi") or {}).items():
        po = ((prev or {}).get("psi") or {}).get(u)
        if not po:
            continue
        msg = []
        if po.get("lab_score") is not None and ps.get("lab_score") is not None and po["lab_score"] - ps["lab_score"] >= a.slow_points:
            msg.append(f"lab score {po['lab_score']} -> {ps['lab_score']}")
        msg += worse_field(po, ps)
        if msg:
            attention.append(f"Page got slower: {u}: " + "; ".join(msg))
            tech.append(f"{u}: slower ({'; '.join(msg)})")

    # watch list
    wl_lines, overdue = [], 0
    wl_path = a.watchlist or os.path.join(os.path.dirname(os.path.dirname(a.cur)), "watchlist.json")
    if os.path.exists(wl_path):
        for w in json.load(open(wl_path, encoding="utf-8")).get("urls", []):
            if w["status"] == "dropped":
                continue
            st = ci.get(w["url"])
            state = "indexed" if indexed(st) else (st or {}).get("coverageState", "not inspected yet")
            late = not indexed(st) and cur["date"] > w["deadline"]
            newly_late = late and (prev is None or prev["date"] <= w["deadline"])
            overdue += newly_late
            wl_lines.append(f"{w['url']}: {state}; deadline {w['deadline']}" + (" (overdue)" if late else ""))
        if overdue:
            attention.append(f"{overdue} watched page(s) passed the deadline without being indexed: diagnosis in the watch-list report")

    something = bool(attention or good or added or removed or (prev is None))
    if not something and not a.always:
        print(f"quiet: nothing to report for {cur['name']} (no file written)")
        return

    # write
    known = {u: st for u, st in ci.items() if u in cu}
    n_idx = sum(1 for st in known.values() if indexed(st))
    states = {}
    for st in known.values():
        if not indexed(st):
            states[st.get("coverageState") or "unknown"] = states.get(st.get("coverageState") or "unknown", 0) + 1
    L = [f"# Search Console daily: {cur['site']}, {cur['name']}", ""]
    if prev is None:
        L.append("Baseline: the first snapshot. From the next one on, this report shows only what changed.")
    elif attention:
        L.append(f"{len(attention)} thing(s) need a look; {len(good)} good news.")
    elif good or added or removed:
        L.append(f"Nothing broke. {len(good)} good news, {len(added)} new and {len(removed)} removed sitemap URLs.")
    else:
        L.append("Quiet day: nothing changed since the previous snapshot (written with --always).")
    L += ["", f"Compared with: {prev['name'] if prev else 'nothing (baseline)'}. Access: {cur.get('access')}.", ""]
    if attention:
        L += ["## Needs a look", ""] + [f"- {x}" for x in attention] + [""]
    if good:
        L += ["## Good news", ""] + [f"- {x}" for x in good] + [""]
    L += ["## Index (URL Inspection)", "",
          f"- Sitemap URLs: {len(cu)}. With a known state: {len(known)}; indexed {n_idx}, not indexed {len(known) - n_idx}.",
          f"- Inspected this run: {len(ran)} (first time: {len(first_seen)}). The rest keep the state from the date they were last checked."]
    if cur.get("inspection_note"):
        L.append(f"- Inspection note: {cur['inspection_note']}")
    for k, v in sorted(states.items(), key=lambda kv: -kv[1]):
        L.append(f"- Not indexed, «{k}»: {v}")
    if moved:
        L += [f"- State changed (still not indexed): {u}: «{pi[u].get('coverageState')}» -> «{ci[u].get('coverageState')}»" for u in moved]
    if prev:
        L += [f"- Sitemap URLs added: {len(added)}, removed: {len(removed)}, lastmod changed: {len(changed)}."]
        L += [f"  - added: {u}" for u in added[:20]] + [f"  - removed: {u}" for u in removed[:20]]
    L += ["", "## Sitemaps", ""] + ([f"- {x}" for x in sm_lines] or ["- none listed in Search Console"]) + [f"- {x}" for x in notes] + [""]
    if s and "cur" in s:
        t, o = s["cur"]["totals"], s["prev"]["totals"]
        L += ["## Search (Google web search, final data)", "",
              f"- {s['windows']['cur'][0]}..{s['windows']['cur'][1]}: {t.get('clicks', 0):g} clicks, {t.get('impressions', 0):g} impressions, "
              f"average position {t.get('position', 0):.1f}.",
              f"- {s['windows']['prev'][0]}..{s['windows']['prev'][1]}: {o.get('clicks', 0):g} clicks, {o.get('impressions', 0):g} impressions, "
              f"average position {o.get('position', 0):.1f}.",
              f"- Change: clicks {pct(t.get('clicks', 0), o.get('clicks', 0)):+.0f}%, impressions {pct(t.get('impressions', 0), o.get('impressions', 0)):+.0f}%."
              f" Drop alarm at -{a.drop_pct:g}% from at least {a.min_impressions} impressions or {a.min_clicks} clicks (our working default).",
              ""]
        if flags and not new_flags:
            L += [f"- Still below the alarm line since an earlier report: {len(flags)} item(s)", ""]
    if cur.get("psi"):
        L += ["## Speed signal (PageSpeed Insights, mobile)", ""]
        for u, ps in cur["psi"].items():
            fo = ps.get("field_overall") or "no field data"
            L.append(f"- {u}: lab score {ps.get('lab_score')}, lab LCP {ps.get('lab_lcp_ms')} ms, field {fo.lower()}")
        L.append("")
    if wl_lines:
        L += ["## Watch list", ""] + [f"- {x}" for x in wl_lines] + [""]
    if tech:
        L += ["## For the technical SEO specialist", ""] + [f"- {x}" for x in tech] + [""]
    if content:
        L += ["## For the SEO content strategist", ""] +              [f"- {u}: Google crawled it and chose not to index it; make it more useful and distinct" for u in content] + [""]
    if cur.get("errors"):
        L += ["## Data problems this run", ""] + [f"- {e}" for e in cur["errors"]] + [""]
    L += ["## Notes", "",
          "- Search data lags a few days; the windows above end before the snapshot date.",
          "- Index states come from URL Inspection of the URLs listed above, not from the Page indexing report, which has no API.",
          "- Nothing was submitted or requested from Google. Pages worth a manual «Request indexing» are on the owner's list."]
    os.makedirs(a.out, exist_ok=True)
    with open(out_path, "x", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(f"wrote {out_path}: {len(attention)} to look at, {len(good)} good news")


if __name__ == "__main__":
    main()
