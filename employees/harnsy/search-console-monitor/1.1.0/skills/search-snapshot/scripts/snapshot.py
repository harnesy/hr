#!/usr/bin/env python3
"""Take today's read-only snapshot of what Google sees on one site, for a later diff.

  snapshot.py --site sc-domain:example.com --work work/ [--sitemap URL ...] [--budget 200] [--daily-cap 1800]
              [--days 7] [--lag 3] [--date YYYY-MM-DD] [--tag b] [--auth auto|proxy|file]
              [--no-inspect] [--psi URL ... --psi-ok] [--check]

What it reads (all read-only):
  1. The site's own sitemap files, fetched over https like any visitor (URLs and lastmod). Default: the sitemaps
     the property lists in Search Console; --sitemap names them instead.
  2. Search Console: the sitemaps the property knows (last read by Google, errors, warnings, URL counts).
  3. Search Console: clicks and impressions, site total and per page, for the last --days days of final data
     (ending --lag days before --date) and the --days days before that.
  4. URL Inspection, at most --budget URLs this run and --daily-cap a day per property (Google allows 2000 a day
     and 600 a minute per property; 1800 and 200 are our working defaults, keeping headroom for the owner).
     Order: the watch list, URLs new or changed in the sitemap since the last snapshot, never inspected,
     longest since inspected. The other URLs keep their last known state with its date.
  5. Only with --psi and --psi-ok: PageSpeed Insights (mobile, performance only) for the named pages, as a
     "page got slow" signal. It sends those page addresses to Google's PageSpeed service, so the agent passes
     --psi-ok only after the owner said yes.

Writes work/snapshots/<date>[-<tag>].json and work/quota/<property>-<date>.json; refuses to overwrite a snapshot
and to write anywhere but inside a folder named work. Never submits a sitemap, never requests indexing, never
calls the Google Indexing API. Python 3 standard library only (plus openssl for the key-file route).
"""
import argparse, datetime as dt, gzip, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
import signal
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gsc_client import Client, Refused, Unknown  # noqa: E402

UA = "search-snapshot/1.0 (sitemap reader)"
INSPECT_KEEP = ("verdict", "coverageState", "robotsTxtState", "indexingState", "pageFetchState", "lastCrawlTime",
                "googleCanonical", "userCanonical", "crawledAs")


def inside_work(path):
    parts = os.path.abspath(path).split(os.sep)
    return "work" in parts


def write_new(path, data):
    if not inside_work(path):
        sys.exit(f"error: refuses to write {path}: outputs go only inside a folder named work")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False, sort_keys=True)


def write_state(path, data):
    if not inside_work(path):
        sys.exit(f"error: refuses to write {path}: outputs go only inside a folder named work")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False, sort_keys=True)
    os.replace(tmp, path)


# --- sitemap files -----------------------------------------------------------------------------
def fetch(url, limit=50 * 1024 * 1024):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("only https sitemaps are read")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("larger than 50 MB")
    if data[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as g:
            data = g.read(limit + 1)
        if len(data) > limit:
            raise ValueError("unpacks to more than 50 MB")
    return data


def local(tag):
    return tag.rsplit("}", 1)[-1]


def child_text(el, name):
    for c in el:
        if local(c.tag) == name:
            return (c.text or "").strip()
    return ""


def read_sitemaps(roots, max_files=50):
    urls, sources, errors, queue, seen = {}, {}, [], list(roots), set()
    while queue and len(seen) < max_files:
        sm = queue.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        try:
            root = ET.fromstring(fetch(sm))
        except (urllib.error.URLError, ValueError, ET.ParseError, OSError) as e:
            errors.append(f"{sm}: {e}")
            continue
        n0 = len(urls)
        if local(root.tag) == "sitemapindex":
            queue += [child_text(e, "loc") for e in root if local(e.tag) == "sitemap"]
        else:
            for e in root:
                loc = child_text(e, "loc") if local(e.tag) == "url" else ""
                if loc:
                    urls[loc] = child_text(e, "lastmod")
        sources[sm] = len(urls) - n0
    if queue:
        errors.append(f"stopped after {max_files} sitemap files; {len(queue)} not read")
    return urls, sources, errors


# --- Search Console --------------------------------------------------------------------------------
def search_window(cl, site, start, end):
    path = cl.site_path(site) + "/searchAnalytics/query"
    base = {"startDate": start, "endDate": end, "dataState": "final", "type": "web"}
    tot = cl.call("POST", path, base).get("rows") or [{}]
    totals = {k: tot[0].get(k, 0) for k in ("clicks", "impressions", "ctr", "position")}
    pages, start_row = {}, 0
    while start_row < 100000:
        rows = cl.call("POST", path, {**base, "dimensions": ["page"], "rowLimit": 25000,
                                      "startRow": start_row}).get("rows") or []
        for r in rows:
            pages[r["keys"][0]] = {"clicks": r.get("clicks", 0), "impressions": r.get("impressions", 0),
                                   "position": round(r.get("position", 0), 1)}
        if len(rows) < 25000:
            break
        start_row += 25000
    return totals, pages


def inspect(cl, site, url):
    res = cl.call("POST", "v1/urlInspection/index:inspect", {"inspectionUrl": url, "siteUrl": site, "languageCode": "en"})
    ir = (res.get("inspectionResult") or {}).get("indexStatusResult") or {}
    out = {k: ir.get(k, "") for k in INSPECT_KEEP}
    out["inSitemaps"] = ir.get("sitemap") or []
    # None when Google's answer has no referringUrls field: then nothing can be said about links
    out["referringUrls"] = len(ir["referringUrls"]) if isinstance(ir.get("referringUrls"), list) else None
    return out


def psi(url):
    q = urllib.parse.urlencode({"url": url, "strategy": "mobile", "category": "PERFORMANCE"})
    req = urllib.request.Request("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?" + q,
                                 headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            j = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code >= 500:
            raise Unknown(f"PageSpeed HTTP {e.code}")
        raise Refused(e.code, "", e.read()[:200].decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError) as e:
        raise Unknown(f"PageSpeed did not answer: {e}")
    lh = j.get("lighthouseResult") or {}
    audits = lh.get("audits") or {}
    score = ((lh.get("categories") or {}).get("performance") or {}).get("score")
    field = (j.get("loadingExperience") or {}).get("metrics") or {}
    def f(name):
        m = field.get(name) or {}
        return {"p75": m.get("percentile"), "category": m.get("category")} if m else None
    return {"lab_score": round(score * 100) if score is not None else None,
            "lab_lcp_ms": round((audits.get("largest-contentful-paint") or {}).get("numericValue") or 0),
            "lab_cls": round((audits.get("cumulative-layout-shift") or {}).get("numericValue") or 0, 3),
            "field_lcp": f("LARGEST_CONTENTFUL_PAINT_MS"), "field_inp": f("INTERACTION_TO_NEXT_PAINT"),
            "field_cls": f("CUMULATIVE_LAYOUT_SHIFT_SCORE"),
            "field_overall": (j.get("loadingExperience") or {}).get("overall_category")}


# --- main ----------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, help="Search Console property, e.g. sc-domain:example.com")
    ap.add_argument("--work", required=True, help="the agent's own work folder (must be named work or be inside one)")
    ap.add_argument("--sitemap", action="append", default=[], help="sitemap URL (https); default: those listed in Search Console")
    ap.add_argument("--watchlist", help="watch list file (default: <work>/watchlist.json if present)")
    ap.add_argument("--budget", type=int, default=200, help="URL inspections this run (our working default 200)")
    ap.add_argument("--daily-cap", type=int, default=1800, help="URL inspections a day for this property (Google: 2000; our working default 1800)")
    ap.add_argument("--days", type=int, default=7, help="search window in days (our working default 7)")
    ap.add_argument("--lag", type=int, default=3, help="days of Search Console data delay (our working default 3)")
    ap.add_argument("--date", default=dt.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat(),
                    help="Google's Pacific-time day (default today there); names the snapshot and the quota file")
    ap.add_argument("--tag", default="", help="suffix for a second snapshot on the same date")
    ap.add_argument("--auth", choices=["auto", "proxy", "file"], default="auto")
    ap.add_argument("--no-inspect", action="store_true", help="skip URL Inspection (keep last known states)")
    ap.add_argument("--check", action="store_true", help="only check access (sitemap list, one search query); writes nothing")
    ap.add_argument("--psi", action="append", default=[], help="page for a PageSpeed Insights reading (needs --psi-ok)")
    ap.add_argument("--psi-ok", action="store_true", help="the owner agreed to send these page addresses to PageSpeed Insights")
    a = ap.parse_args()
    if a.tag and not re.fullmatch(r"[a-z0-9]{1,8}", a.tag):
        sys.exit("error: --tag is 1-8 lowercase letters or digits")
    if not inside_work(a.work):
        sys.exit("error: --work must be a folder named work (or inside one): the agent writes nowhere else")
    if len(a.psi) > 5:
        sys.exit("error: at most 5 --psi pages a run (our working default): it is a signal, not an audit")
    if a.psi and not a.psi_ok:
        sys.exit("error: --psi sends page addresses to Google's PageSpeed service; add --psi-ok only after the owner said yes")
    if a.budget < 0 or a.daily_cap > 2000:
        sys.exit("error: --budget must be >= 0 and --daily-cap at most 2000 (Google's daily URL Inspection quota per property)")
    name = a.date + (f"-{a.tag}" if a.tag else "")
    snap_dir = os.path.join(a.work, "snapshots")
    out_path = os.path.join(snap_dir, name + ".json")
    if os.path.exists(out_path) and not a.check:
        sys.exit(f"error: {out_path} exists; snapshots are never overwritten (use --tag for a second one today)")
    prev = None
    if os.path.isdir(snap_dir):
        olds = sorted(f for f in os.listdir(snap_dir) if f.endswith(".json") and f[:-5] < name)
        if olds:
            prev = json.load(open(os.path.join(snap_dir, olds[-1]), encoding="utf-8"))
            prev["_file"] = olds[-1]

    signal.signal(signal.SIGTERM, signal.default_int_handler)  # a stop keeps what was read and counts the quota
    cl = Client(a.auth)
    if a.check:
        try:
            n = len(cl.call("GET", cl.site_path(a.site) + "/sitemaps").get("sitemap") or [])
            d = (dt.date.fromisoformat(a.date) - dt.timedelta(days=a.lag)).isoformat()
            cl.call("POST", cl.site_path(a.site) + "/searchAnalytics/query", {"startDate": d, "endDate": d, "rowLimit": 1})
        except (Refused, Unknown) as e:
            sys.exit(f"access check failed via {cl.describe()}: {e}")
        home = "https://" + a.site[len("sc-domain:"):] + "/" if a.site.startswith("sc-domain:") else a.site
        try:  # one read of the home page: shows whether per-page states are reachable on this route
            inspect(cl, a.site, home)
            insp = "URL Inspection readable"
        except (Refused, Unknown) as e:
            insp = f"URL Inspection not reachable: {e}"
        print(f"access ok via {cl.describe()}: {n} sitemap(s) listed, search data readable; {insp}"
              + (f" ({cl.note})" if cl.note else ""))
        return
    errors = []
    snap = {"schema": "search-snapshot/1", "site": a.site, "date": a.date, "name": name, "access": cl.describe(),
            "taken_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "previous": prev["_file"] if prev else None}
    print(f"snapshot {name} of {a.site} via {cl.describe()}")

    # 2. sitemaps known to Search Console
    try:
        sms = cl.call("GET", cl.site_path(a.site) + "/sitemaps").get("sitemap") or []
        snap["sitemaps"] = [{k: s.get(k) for k in ("path", "lastSubmitted", "lastDownloaded", "isPending",
                                                   "isSitemapsIndex", "type", "warnings", "errors", "contents")}
                            for s in sms]
        print(f"  search console lists {len(sms)} sitemap(s)")
    except Refused as e:
        if e.status in (401, 403):
            sys.exit(f"error: no access to {a.site} ({e}); no snapshot written. Ask the owner to check the key or the "
                     "property's users in Search Console")
        snap["sitemaps"] = None
        errors.append(f"sitemaps list: {e}")
        sms = []
    except Unknown as e:
        snap["sitemaps"] = None
        errors.append(f"sitemaps list: {e}")
        sms = []

    # 1. the sitemap files themselves
    roots = a.sitemap or [s["path"] for s in sms if s.get("path", "").startswith("https://")]
    urls, sources, sm_err = read_sitemaps(roots) if roots else ({}, [], ["no sitemap to read: pass --sitemap"])
    snap["sitemap_urls"], snap["sitemap_sources"], snap["sitemap_counts"] = urls, list(sources), sources
    errors += [f"sitemap file: {e}" for e in sm_err]
    print(f"  sitemap files: {len(sources)} read, {len(urls)} URLs")

    # 3. search performance
    end = dt.date.fromisoformat(a.date) - dt.timedelta(days=a.lag)
    cur = (end - dt.timedelta(days=a.days - 1), end)
    prv = (cur[0] - dt.timedelta(days=a.days), cur[0] - dt.timedelta(days=1))
    snap["search"] = {"windows": {"cur": [d.isoformat() for d in cur], "prev": [d.isoformat() for d in prv]}}
    try:
        for key, (s, e) in (("cur", cur), ("prev", prv)):
            tot, pages = search_window(cl, a.site, s.isoformat(), e.isoformat())
            snap["search"][key] = {"totals": tot, "pages": pages}
        print(f"  search: {snap['search']['cur']['totals'].get('impressions', 0)} impressions in {cur[0]}..{cur[1]}, "
              f"{snap['search']['prev']['totals'].get('impressions', 0)} in {prv[0]}..{prv[1]}")
    except (Refused, Unknown) as e:
        errors.append(f"search analytics: {e}")

    # 4. URL inspection
    known = dict((prev or {}).get("inspections") or {})
    snap["inspections"], snap["inspected_this_run"], snap["inspection_note"] = known, [], None
    wl_path = a.watchlist or os.path.join(a.work, "watchlist.json")
    watch = []
    if os.path.exists(wl_path):
        watch = [w["url"] for w in json.load(open(wl_path, encoding="utf-8")).get("urls", []) if w.get("status") not in ("indexed", "dropped")]
    quota_path = os.path.join(a.work, "quota", re.sub(r"[^A-Za-z0-9.-]", "_", a.site) + f"-{a.date}.json")
    used = json.load(open(quota_path, encoding="utf-8"))["inspections"] if os.path.exists(quota_path) else 0
    allowed = max(0, min(a.budget, a.daily_cap - used))
    if a.no_inspect:
        snap["inspection_note"] = "skipped (--no-inspect)"
    elif allowed == 0:
        snap["inspection_note"] = f"skipped: daily cap reached ({used} of {a.daily_cap} used today)"
    else:
        prev_urls = (prev or {}).get("sitemap_urls") or {}
        changed = [u for u in urls if prev and (u not in prev_urls or prev_urls[u] != urls[u])]
        never = sorted((u for u in urls if u not in known), key=lambda u: urls[u], reverse=True)
        oldest = sorted((u for u in urls if u in known), key=lambda u: known[u].get("checked", ""))
        order = []
        for u in watch + changed + never + oldest:
            if u not in order:
                order.append(u)
        todo = order[:allowed]
        print(f"  inspecting {len(todo)} of {len(order)} URLs (watch list {len(watch)}, new or changed {len(changed)}; "
              f"{used} inspections already used today)")
        done, forbidden = 0, 0  # done: calls that reached Google (a refusal by harnsy's proxy does not count)
        proxy_codes = ("path_refused", "key_write_refused", "host_refused", "key_not_allowed", "seat_token_required",
                       "rate_limited", "key_unusable", "module_off")
        try:
            for i, u in enumerate(todo, 1):
                try:
                    st = inspect(cl, a.site, u)
                    done += 1
                except Unknown:
                    done += 1  # it may have reached Google: count it
                    raise
                except Refused as e:
                    by_proxy = e.code in proxy_codes
                    done += 0 if by_proxy else 1
                    if by_proxy or e.status in (401, 429):
                        snap["inspection_note"] = f"stopped: {e}"
                        if e.code in ("path_refused", "key_write_refused"):
                            snap["inspection_note"] += (" (this harnsy's key proxy does not allow URL Inspection: per-URL "
                                                        "states need harnsy 0.12 or later, or a key file from the owner, "
                                                        "see SKILL.md)")
                        break
                    if e.status == 403:  # one URL outside the property is refused alone; three in a row means no access
                        forbidden += 1
                        if forbidden >= 3:
                            snap["inspection_note"] = f"stopped after 3 refusals in a row: {e}"
                            break
                    errors.append(f"inspect {u}: {e}")
                    continue
                forbidden = 0
                st["checked"] = a.date
                known[u] = st
                snap["inspected_this_run"].append(u)
                if i % 20 == 0:
                    print(f"    {i}/{len(todo)}")
                time.sleep(0.15)  # stays well under 600 a minute
        except Unknown as e:
            snap["inspection_note"] = f"stopped: Google did not answer ({e})"
        except KeyboardInterrupt:
            snap["inspection_note"] = "stopped: interrupted; the URLs inspected so far are kept"
        finally:
            write_state(quota_path, {"site": a.site, "date": a.date, "inspections": used + done})
        print(f"  inspected {len(snap['inspected_this_run'])}; " + (snap["inspection_note"] or "done"))

    # 5. PageSpeed signal
    snap["psi"] = {}
    for u in a.psi:
        try:
            snap["psi"][u] = psi(u)
            print(f"  pagespeed {u}: lab score {snap['psi'][u]['lab_score']}")
        except (Refused, Unknown) as e:
            errors.append(f"pagespeed {u}: {e}")

    snap["errors"] = errors
    if cl.note:
        snap["access"] = cl.describe()
        snap["access_note"] = cl.note
    write_new(out_path, snap)
    for e in errors:
        print("  problem: " + e)
    print(f"wrote {out_path}")


if __name__ == "__main__":
    main()
