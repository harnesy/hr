#!/usr/bin/env python3
"""Take today's read-only snapshot of what Yandex Webmaster knows about one site.

  yandex_snapshot.py --site https://example.com --work work/ [--check] [--tag T]
                     [--lag-days 4] [--to YYYY-MM-DD] [--events-limit 1000]

Reads (GET only): the user id and site list, site statistics (pages in search, excluded pages, site quality index,
problems by severity), diagnostics, the pages-in-search history, pages that appeared in or left search with Yandex's
reason (low-value pages are LOW_QUALITY), search queries with shows, clicks and average positions, Sitemap files,
the external-link count history, the recrawl quota and recent recrawl tasks.

Search numbers come late. The search period ends at the earlier of two days: the last day with shows in Yandex's
answer, and today minus --lag-days (our working default 4). Days after that are missing, not small; a --to after
that earlier day is refused. The weekly period is the 7 days to that end, compared with the 7 days before.
Dates are Yandex's: Moscow time.

--check reads the user id and the site list only, prints the access route, and writes nothing.
Writes work/snapshots/yandex-<Moscow date>[-<tag>].json; never overwrites one. MIT licence (see LICENSE).
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wm_client import Client, Refused, Unknown, today_msk, ydate  # noqa: E402

INDICATORS = ["TOTAL_SHOWS", "TOTAL_CLICKS", "AVG_SHOW_POSITION", "AVG_CLICK_POSITION"]


def iso_msk(d):
    return f"{d.isoformat()}T00:00:00+03:00"


def series(points):
    out = {}
    for p in points or []:
        d = ydate(p.get("date"))
        if d is not None:
            out[d.isoformat()] = p.get("value")
    return dict(sorted(out.items()))


def safe_work(path):
    full = os.path.abspath(path)
    if "work" not in full.split(os.sep):
        sys.exit("error: --work must be a folder named work (or inside one): this skill writes only there")
    return full


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, help="the site's address, e.g. https://example.com")
    ap.add_argument("--host-id", default="", help="Yandex's host id when it differs, e.g. https:www.example.com:443")
    ap.add_argument("--work", required=True)
    ap.add_argument("--check", action="store_true", help="check access only; write nothing")
    ap.add_argument("--tag", default="")
    ap.add_argument("--lag-days", type=int, default=4, help="our working default: 4")
    ap.add_argument("--to", default="", help="end of the search period (Moscow date); not after the earlier of the last day with data and today minus --lag-days")
    ap.add_argument("--events-limit", type=int, default=1000, help="pages-in/out-of-search examples to read (max 50000)")
    a = ap.parse_args()
    work = safe_work(a.work)

    try:
        cl = Client("yandex")
        uid, host = cl.yandex_host(a.site, a.host_id or None)
    except Refused as e:
        sys.exit(f"refused: {e}. Tell the owner on the item; the token may lack the webmaster:hostinfo permission.")
    except Unknown as e:
        sys.exit(f"no answer from Yandex: {e}. Try once more later.")
    hid = host["host_id"]
    print(f"access: {cl.describe()}; user {uid}; site {hid} verified")
    if a.check:
        print("check only: nothing written")
        return

    today = today_msk()
    snap = {"engine": "yandex", "site": a.site, "host_id": hid, "taken_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "date": today.isoformat(), "access": cl.describe(), "problems": [], "settings": {"lag_days": a.lag_days}}
    base = f"v4/user/{uid}/hosts/{hid}"

    def get(name, path, params=None):
        try:
            return cl.call("GET", f"{base}/{path}" if path else base, params)
        except Refused as e:
            snap["problems"].append(f"{name}: not read, refused ({e.status} {e.code})")
        except Unknown as e:
            snap["problems"].append(f"{name}: not read, no answer ({e}); try again later")
        return None

    s = get("site statistics", "summary")
    if s:
        snap["summary"] = {k: s.get(k) for k in ("sqi", "searchable_pages_count", "excluded_pages_count", "site_problems")}
    d = get("diagnostics", "diagnostics")
    if d is not None:
        snap["diagnostics"] = {k: {"severity": v.get("severity"), "state": v.get("state"),
                                   "since": (ydate(v.get("last_state_update")) or dt.date.min).isoformat()
                                   if v.get("last_state_update") else None}
                               for k, v in (d.get("problems") or {}).items()}
    frm = today - dt.timedelta(days=60)
    h = get("pages in search history", "search-urls/in-search/history",
            {"date_from": iso_msk(frm), "date_to": iso_msk(today)})
    if h is not None:
        snap["in_search_history"] = series(h.get("history"))
    eh = get("search events history", "search-urls/events/history", {"date_from": iso_msk(frm), "date_to": iso_msk(today)})
    if eh is not None:
        snap["events_history"] = {k: series(v) for k, v in (eh.get("indicators") or {}).items()}

    events, offset = [], 0
    limit = max(1, min(a.events_limit, 50000))
    while offset < limit:
        page = get("pages in and out of search", "search-urls/events/samples", {"offset": offset, "limit": min(100, limit - offset)})
        if not page:
            break
        rows = page.get("samples") or []
        for r in rows:
            events.append({"url": r.get("url"), "title": r.get("title"), "event": r.get("event"),
                           "date": (ydate(r.get("event_date")) or dt.date.min).isoformat(),
                           "last_access": (ydate(r.get("last_access")) or dt.date.min).isoformat(),
                           "reason": r.get("excluded_url_status"), "http": r.get("bad_http_status"),
                           "target": r.get("target_url")})
        snap["events_total"] = page.get("count")
        offset += len(rows)
        if not rows or offset >= (page.get("count") or 0):
            break
    snap["events"] = events
    if (snap.get("events_total") or 0) > len(events):
        snap["problems"].append(f"pages in and out of search: read {len(events)} of {snap['events_total']} examples")

    # --- search queries: period ends where Yandex has data -------------------------------------------
    qh = get("search totals history", "search-queries/all/history",
             [("query_indicator", "TOTAL_SHOWS"), ("query_indicator", "TOTAL_CLICKS"),
              ("date_from", iso_msk(today - dt.timedelta(days=40))), ("date_to", iso_msk(today))])
    if qh is not None:
        ind = {k: series(v) for k, v in (qh.get("indicators") or {}).items()}
        shows = ind.get("TOTAL_SHOWS", {})
        with_data = [k for k, v in shows.items() if v]
        if not with_data:
            snap["problems"].append("search queries: Yandex has no shows for the last 40 days; no search period")
        else:
            last = dt.date.fromisoformat(max(with_data))
            end = min(last, today - dt.timedelta(days=a.lag_days))
            if a.to:
                want = dt.date.fromisoformat(a.to)
                if want > end:
                    sys.exit(f"error: --to {want} is after {end}, the last day Yandex has counted in full (the earlier of "
                             f"{last} and today minus {a.lag_days} days); "
                             "days not counted yet would read as a drop")
                end = want
            cur = (end - dt.timedelta(days=6), end)
            prev = (end - dt.timedelta(days=13), end - dt.timedelta(days=7))
            snap["search_period"] = {"current": [cur[0].isoformat(), cur[1].isoformat()],
                                     "previous": [prev[0].isoformat(), prev[1].isoformat()],
                                     "last_data_date": last.isoformat(),
                                     "rule": f"ends at the earlier of the last day with data ({last}) and today minus "
                                             f"{a.lag_days} days (our working default); Moscow dates"}
            snap["search_daily"] = {k: {d2: ind.get(k, {}).get(d2) for d2 in sorted(ind.get(k, {}))
                                        if prev[0].isoformat() <= d2 <= cur[1].isoformat()} for k in ind}
            for label, (f, t) in (("current", cur), ("previous", prev)):
                q = get(f"top queries ({label})", "search-queries/popular",
                        [("order_by", "TOTAL_SHOWS")] + [("query_indicator", i) for i in INDICATORS] +
                        [("date_from", iso_msk(f)), ("date_to", iso_msk(t)), ("limit", 500)])
                if q is not None:
                    snap[f"queries_{label}"] = {
                        "date_from": q.get("date_from"), "date_to": q.get("date_to"), "count": q.get("count"),
                        "rows": [{"query": r.get("query_text"), "shows": r.get("indicators", {}).get("TOTAL_SHOWS"),
                                  "clicks": r.get("indicators", {}).get("TOTAL_CLICKS"),
                                  "show_pos": r.get("indicators", {}).get("AVG_SHOW_POSITION"),
                                  "click_pos": r.get("indicators", {}).get("AVG_CLICK_POSITION")}
                                 for r in q.get("queries") or []]}

    sm = get("Sitemap files", "sitemaps", {"limit": 100})
    if sm is not None:
        snap["sitemaps"] = [{"url": x.get("sitemap_url"), "last_read": (ydate(x.get("last_access_date")) or dt.date.min).isoformat()
                             if x.get("last_access_date") else None, "errors": x.get("errors_count"),
                             "urls": x.get("urls_count"), "children": x.get("children_count"),
                             "sources": x.get("sources"), "type": x.get("sitemap_type")} for x in sm.get("sitemaps") or []]
    lh = get("external links history", "links/external/history", {"indicator": "LINKS_TOTAL_COUNT"})
    if lh is not None:
        snap["links_history"] = series((lh.get("indicators") or {}).get("LINKS_TOTAL_COUNT"))
    rq = get("recrawl quota", "recrawl/quota")
    if rq is not None:
        snap["recrawl_quota"] = {"daily_quota": rq.get("daily_quota"), "remainder": rq.get("quota_remainder"),
                                 "moscow_date": today.isoformat()}
    rt = get("recrawl tasks", "recrawl/queue", {"date_from": iso_msk(today - dt.timedelta(days=14)),
                                                "date_to": iso_msk(today + dt.timedelta(days=1)), "limit": 100})
    if rt is not None:
        snap["recrawl_tasks"] = [{"url": t.get("url"), "added": t.get("added_time"), "state": t.get("state")}
                                 for t in rt.get("tasks") or []]

    os.makedirs(os.path.join(work, "snapshots"), exist_ok=True)
    name = f"yandex-{today.isoformat()}" + (f"-{a.tag}" if a.tag else "") + ".json"
    path = os.path.join(work, "snapshots", name)
    if os.path.exists(path):
        sys.exit(f"error: {path} exists; snapshots are never overwritten. Use --tag for a second run today")
    with open(path, "x", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)
    print(f"wrote {path}")
    sp = snap.get("search_period")
    if sp:
        print(f"search period {sp['current'][0]}..{sp['current'][1]} vs {sp['previous'][0]}..{sp['previous'][1]} "
              f"(last day with data {sp['last_data_date']})")
    for p in snap["problems"]:
        print("problem:", p)


if __name__ == "__main__":
    main()
