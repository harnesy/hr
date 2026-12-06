#!/usr/bin/env python3
"""Prepare the owner's short list of pages worth a manual «Request indexing» click in Search Console.

  request_list.py --snapshot work/snapshots/<name>.json --work work/ --out out/ [--max 10] [--repeat-days 7]

Search Console has no API for «Request indexing»: only a person with owner or full rights presses the button in
the URL Inspection tool. This script picks the pages where a click can help and writes them with a direct link:
  - watched pages (work/watchlist.json) not indexed yet, overdue first, then sitemap URLs Google does not know or
    has not crawled yet («URL is unknown to Google», «Discovered - currently not indexed»);
  - skipped: pages with a fetch error, a robots.txt block, a noindex or a canonical Google overrides (fix those
    first; a click will not help),
    pages Google crawled and chose not to index (the page needs work first; list it again after the fix),
    pages already indexed, and pages listed in the last --repeat-days days (asking again does not speed a crawl).
At most --max pages (10 is our working default; Google limits manual requests per property and does not publish
the number). Writes out/request-indexing-<snapshot name>.md, never overwrites, and remembers what it listed in
work/requests.json. It sends nothing to Google. Python 3 standard library only, no network.
"""
import argparse, datetime as dt, json, os, sys, urllib.parse

BLOCK_FETCH = {"NOT_FOUND", "SOFT_404", "SERVER_ERROR", "REDIRECT_ERROR", "ACCESS_DENIED", "ACCESS_FORBIDDEN",
               "BLOCKED_4XX", "BLOCKED_ROBOTS_TXT", "INVALID_URL"}


def blocked(st):
    gc, uc = st.get("googleCanonical"), st.get("userCanonical")
    return (st.get("pageFetchState") in BLOCK_FETCH or st.get("robotsTxtState") == "DISALLOWED"
            or st.get("indexingState") in ("BLOCKED_BY_META_TAG", "BLOCKED_BY_HTTP_HEADER") or bool(gc and uc and gc != uc))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--snapshot", required=True); ap.add_argument("--work", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--max", type=int, default=10, help="our working default 10")
    ap.add_argument("--repeat-days", type=int, default=7, help="our working default 7")
    a = ap.parse_args()
    if "out" not in os.path.abspath(a.out).split(os.sep) or "work" not in os.path.abspath(a.work).split(os.sep):
        sys.exit("error: --out must be a folder named out and --work one named work (or inside them)")
    snap = json.load(open(a.snapshot, encoding="utf-8"))
    today = dt.date.fromisoformat(snap["date"])
    out_path = os.path.join(a.out, f"request-indexing-{snap['name']}.md")
    if os.path.exists(out_path):
        sys.exit(f"error: {out_path} exists; lists are never overwritten")
    insp = snap.get("inspections") or {}
    req_path = os.path.join(a.work, "requests.json")
    hist = json.load(open(req_path, encoding="utf-8")) if os.path.exists(req_path) else {"listed": {}}
    recent = {u for u, d in hist["listed"].items() if (today - dt.date.fromisoformat(d)).days < a.repeat_days}
    wl_path = os.path.join(a.work, "watchlist.json")
    watched = json.load(open(wl_path, encoding="utf-8")).get("urls", []) if os.path.exists(wl_path) else []

    cand, skipped = [], []
    def consider(u, why):
        st = insp.get(u)
        if not st or u in [c[0] for c in cand]:
            return
        if st.get("verdict") == "PASS":
            return
        if blocked(st):
            why = [x for x in (st.get("pageFetchState") if st.get("pageFetchState") in BLOCK_FETCH else "",
                               "robots.txt" if st.get("robotsTxtState") == "DISALLOWED" else "",
                               "noindex" if st.get("indexingState") in ("BLOCKED_BY_META_TAG", "BLOCKED_BY_HTTP_HEADER") else "",
                               "canonical" if st.get("googleCanonical") and st.get("userCanonical")
                               and st["googleCanonical"] != st["userCanonical"] else "") if x]
            skipped.append((u, "fix first: " + ", ".join(why)))
            return
        if "crawled - currently not indexed" in (st.get("coverageState") or "").lower():
            skipped.append((u, "crawled, not indexed: improve the page first (SEO content strategist), then request once"))
            return
        if u in recent:
            skipped.append((u, f"already listed on {hist['listed'][u]}"))
            return
        cand.append((u, why, st.get("coverageState") or ""))
    for w in sorted((w for w in watched if w["status"] in ("waiting", "overdue")), key=lambda w: w["deadline"]):
        consider(w["url"], "watched, overdue" if snap["date"] > w["deadline"] else "watched")
    for u in snap.get("sitemap_urls") or {}:
        cov = (insp.get(u) or {}).get("coverageState", "").lower()
        if "unknown to google" in cov or "discovered - currently not indexed" in cov:
            consider(u, "in the sitemap, not crawled yet")
    pick = cand[:a.max]
    prop = urllib.parse.quote(snap["site"], safe="")
    L = [f"# For the owner: pages to request indexing, {snap['site']}, {snap['name']}", ""]
    if not pick:
        L.append("Nothing to click today.")
    else:
        L += ["Search Console has no API for this; only you can press the button. For each page: open the link, wait for the",
              "inspection to load, press «Request indexing». If a link does not open the page, paste the address into the",
              "inspection bar at the top of Search Console. Once per page is enough: asking again does not speed it up.", "",
              "| # | Page | Why | Google says now | Link |", "|---|---|---|---|---|"]
        for i, (u, why, cov) in enumerate(pick, 1):
            link = f"https://search.google.com/search-console/inspect?resource_id={prop}&id={urllib.parse.quote(u, safe='')}"
            L.append(f"| {i} | {u} | {why} | {cov} | [inspect]({link}) |")
            hist["listed"][u] = snap["date"]
    if len(cand) > len(pick):
        L += ["", f"{len(cand) - len(pick)} more could use a click; listed on the next days, at most {a.max} a day (our working default)."]
    if skipped:
        L += ["", "Not listed:"] + [f"- {u}: {why}" for u, why in skipped[:30]]
    L += ["", f"From snapshot {snap['name']} (URL Inspection states checked on the dates in the snapshot)."]
    os.makedirs(a.out, exist_ok=True)
    with open(out_path, "x", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    with open(req_path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(hist, f, indent=1)
    os.replace(req_path + ".tmp", req_path)
    print(f"wrote {out_path}: {len(pick)} page(s) for the owner, {len(skipped)} not listed")


if __name__ == "__main__":
    main()
