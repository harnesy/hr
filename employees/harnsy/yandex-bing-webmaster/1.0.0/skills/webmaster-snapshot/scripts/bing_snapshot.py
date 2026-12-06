#!/usr/bin/env python3
"""Take a read-only snapshot of what Bing Webmaster Tools knows about one site, for the monthly report.

  bing_snapshot.py --site https://example.com --work work/ [--check] [--tag T] [--lag-days 2] [--month YYYY-MM]

Reads (GET only): the account's sites (verified or not; verification codes are not kept), daily clicks and
impressions, daily crawl statistics (pages in the index, crawl errors, answer codes), crawl issues per URL, query and
page statistics, Sitemap and feed files, inbound link counts per page, and the URL submission quota.

Bing's dates carry a US Pacific offset, so its day is a Pacific day. Query and page statistics are weekly rows
(Bing updates them once a week); traffic and crawl statistics are daily. The month compared is the last calendar
month that ends on or before the earlier of: the last day in Bing's daily answer, and today minus --lag-days (our
working default 2). Days after that are missing, not small; a --month that ends later is refused.

--check reads the site list only, prints the access route, and writes nothing.
Writes work/snapshots/bing-<Pacific date>[-<tag>].json; never overwrites one. MIT licence (see LICENSE).
"""
import argparse
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wm_client import Client, Refused, Unknown, bdate, bing_site, today_pacific  # noqa: E402

ISSUES = [(1, "Code301"), (2, "Code302"), (4, "Code4xx"), (8, "Code5xx"), (16, "BlockedByRobotsTxt"),
          (32, "ContainsMalware"), (64, "ImportantUrlBlockedByRobotsTxt"), (128, "DnsErrors"), (256, "TimeOutErrors")]


def flags(n):
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        return ["unreadable"]
    return [name for bit, name in ISSUES if n & bit] or ["None"]


def month_bounds(y, m):
    first = dt.date(y, m, 1)
    nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
    return first, nxt - dt.timedelta(days=1)


def safe_work(path):
    full = os.path.abspath(path)
    if "work" not in full.split(os.sep):
        sys.exit("error: --work must be a folder named work (or inside one): this skill writes only there")
    return full


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--tag", default="")
    ap.add_argument("--lag-days", type=int, default=2, help="our working default: 2")
    ap.add_argument("--month", default="", help="YYYY-MM to report; must be complete in Bing's data")
    a = ap.parse_args()
    work = safe_work(a.work)
    site = bing_site(a.site)

    try:
        cl = Client("bing")
        sites = cl.call("GET", "GetUserSites")
    except Refused as e:
        sys.exit(f"refused: {e}. Tell the owner on the item: the API key may be wrong or deleted.")
    except Unknown as e:
        sys.exit(f"no answer from Bing: {e}. Try once more later.")
    sites = sites if isinstance(sites, list) else []
    mine = [s for s in sites if bing_site(s.get("Url", "")) == site]
    if not mine:
        listed = ", ".join(s.get("Url", "?") for s in sites) or "none"
        sys.exit(f"error: {site} is not among this account's sites in Bing Webmaster Tools (it has: {listed})")
    if not mine[0].get("IsVerified"):
        sys.exit(f"error: {site} is in Bing Webmaster Tools but not verified; ask the owner to verify it there first")
    print(f"access: {cl.describe()}; site {site} verified")
    if a.check:
        print("check only: nothing written")
        return

    today = today_pacific()
    snap = {"engine": "bing", "site": site, "taken_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "date": today.isoformat(), "access": cl.describe(), "problems": [], "settings": {"lag_days": a.lag_days}}

    def get(name, method, params=None):
        try:
            return cl.call("GET", method, dict({"siteUrl": site}, **(params or {})))
        except Refused as e:
            snap["problems"].append(f"{name}: not read, refused ({e.status} {e.code})")
        except Unknown as e:
            snap["problems"].append(f"{name}: not read, no answer ({e}); try again later")
        return None

    traffic = get("daily clicks and impressions", "GetRankAndTrafficStats") or []
    snap["traffic_daily"] = {str(bdate(r.get("Date"))): {"clicks": r.get("Clicks"), "impressions": r.get("Impressions")}
                             for r in traffic if bdate(r.get("Date"))}
    crawl = get("crawl statistics", "GetCrawlStats") or []
    snap["crawl_daily"] = {str(bdate(r.get("Date"))): {k: r.get(k) for k in (
        "InIndex", "CrawledPages", "CrawlErrors", "Code2xx", "Code301", "Code302", "Code4xx", "Code5xx",
        "BlockedByRobotsTxt", "ContainsMalware", "DnsFailures", "ConnectionTimeout", "AllOtherCodes", "InLinks")}
        for r in crawl if bdate(r.get("Date"))}
    issues = get("crawl issues", "GetCrawlIssues") or []
    snap["crawl_issues"] = [{"url": r.get("Url"), "http": r.get("HttpCode"), "issues": flags(r.get("Issues")),
                             "inlinks": r.get("InLinks")} for r in issues]

    # --- the month: complete in Bing's daily data ------------------------------------------------
    days = sorted(snap["traffic_daily"])
    if not days:
        snap["problems"].append("traffic: Bing returned no daily rows; no month to report")
    else:
        last = dt.date.fromisoformat(days[-1])
        end = min(last, today - dt.timedelta(days=a.lag_days))
        if a.month:
            y, m = map(int, a.month.split("-"))
        else:
            probe = end + dt.timedelta(days=1)
            y, m = (probe.year, probe.month)
            y, m = (y - (m == 1), (m - 2) % 12 + 1)  # the month before the one 'end + 1 day' falls in
        cur = month_bounds(y, m)
        if cur[1] > end:
            sys.exit(f"error: {y}-{m:02d} ends {cur[1]}, after {end}, the last complete day in Bing's data; "
                     "days not counted yet would read as a drop")
        prev = month_bounds(y - (m == 1), (m - 2) % 12 + 1)
        snap["period"] = {"current": [cur[0].isoformat(), cur[1].isoformat()],
                          "previous": [prev[0].isoformat(), prev[1].isoformat()], "last_data_date": last.isoformat(),
                          "rule": f"last calendar month ending on or before the earlier of the last day with data "
                                  f"({last}) and today minus {a.lag_days} days (our working default); Pacific dates"}

    for key, method, name in (("queries", "GetQueryStats", "query statistics"), ("pages", "GetPageStats", "page statistics")):
        rows = get(name, method) or []
        snap[key] = [{"key": r.get("Query"), "week": str(bdate(r.get("Date"))), "clicks": r.get("Clicks"),
                      "impressions": r.get("Impressions"), "imp_pos": r.get("AvgImpressionPosition"),
                      "click_pos": r.get("AvgClickPosition")} for r in rows if bdate(r.get("Date"))]
    feeds = get("Sitemap and feed files", "GetFeeds") or []
    snap["feeds"] = [{"url": f.get("Url"), "type": f.get("Type"), "status": f.get("Status"),
                      "last_read": str(bdate(f.get("LastCrawled"))) if bdate(f.get("LastCrawled")) else None,
                      "urls": f.get("UrlCount")} for f in feeds]
    links = get("inbound link counts", "GetLinkCounts", {"page": 0})
    if links is not None:
        snap["links"] = {"top": [{"url": x.get("Url"), "count": x.get("Count")} for x in links.get("Links") or []],
                         "pages_of_results": links.get("TotalPages")}
    quota = get("URL submission quota", "GetUrlSubmissionQuota")
    if quota is not None:
        snap["url_submission_quota"] = {"daily": quota.get("DailyQuota"), "monthly": quota.get("MonthlyQuota"),
                                        "pacific_date": today.isoformat()}

    os.makedirs(os.path.join(work, "snapshots"), exist_ok=True)
    path = os.path.join(work, "snapshots", f"bing-{today.isoformat()}" + (f"-{a.tag}" if a.tag else "") + ".json")
    if os.path.exists(path):
        sys.exit(f"error: {path} exists; snapshots are never overwritten. Use --tag for a second run today")
    with open(path, "x", encoding="utf-8") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)
    print(f"wrote {path}")
    if snap.get("period"):
        p = snap["period"]
        print(f"month {p['current'][0]}..{p['current'][1]} vs {p['previous'][0]}..{p['previous'][1]} "
              f"(last day with data {p['last_data_date']})")
    for p in snap["problems"]:
        print("problem:", p)


if __name__ == "__main__":
    main()
