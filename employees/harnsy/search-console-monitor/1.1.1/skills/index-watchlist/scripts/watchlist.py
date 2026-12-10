#!/usr/bin/env python3
"""Watch new pages until Google indexes them; past the deadline, say why not and who fixes it.

  watchlist.py add URL [URL ...] --work work/ [--days 7] [--note TEXT] [--date YYYY-MM-DD]
  watchlist.py check --work work/ --snapshot work/snapshots/<name>.json --out out/
  watchlist.py drop URL [URL ...] --work work/ [--note TEXT]
  watchlist.py list --work work/

The list lives in work/watchlist.json. `check` reads the URL Inspection states of a snapshot (search-snapshot),
marks pages indexed, and for every page still not indexed after its deadline writes a diagnosis: the likely cause
from Google's own fields, what to fix, and who fixes it (the technical SEO specialist for crawl, canonical,
robots and noindex causes; the SEO content strategist when Google crawled the page and chose not to index it).
The report goes to out/watchlist-<snapshot name>.md and is never overwritten.

7 days is our working default deadline: Google gives no promised time for indexing. Nothing here asks Google to
index anything; a page worth a manual «Request indexing» goes to the owner's list (owner-actions).
Python 3 standard library only, no network.
"""
import argparse, datetime as dt, json, os, sys
from zoneinfo import ZoneInfo


def pacific_today():
    return dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()  # Google's day, as Search Console dates are

FETCH_CAUSE = {
    "NOT_FOUND": "the page answers 404 Not Found to Googlebot",
    "SOFT_404": "Google reads the page as empty or an error page (soft 404)",
    "SERVER_ERROR": "the server answered 5xx to Googlebot",
    "REDIRECT_ERROR": "a redirect loop, chain or bad redirect target",
    "ACCESS_DENIED": "Googlebot got 401 (login required)",
    "ACCESS_FORBIDDEN": "Googlebot got 403 Forbidden",
    "BLOCKED_4XX": "Googlebot got another 4xx answer",
    "BLOCKED_ROBOTS_TXT": "robots.txt blocks the page",
    "INTERNAL_CRAWL_ERROR": "Google had an internal crawl error (often passes on its own)",
    "INVALID_URL": "the address is not valid",
}
TECH, CONTENT = "technical SEO specialist", "SEO content strategist"


def inside(path, folder):
    return folder in os.path.abspath(path).split(os.sep)


def load(work):
    p = os.path.join(work, "watchlist.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"schema": "watchlist/1", "urls": []}


def save(work, wl):
    if not inside(work, "work"):
        sys.exit("error: --work must be a folder named work (or inside one)")
    os.makedirs(work, exist_ok=True)
    p = os.path.join(work, "watchlist.json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(wl, f, indent=1, ensure_ascii=False)
    os.replace(p + ".tmp", p)


def diagnose(st, in_sitemap):
    """Return a list of (cause, fix, who) from one URL Inspection state.
    in_sitemap: True/False from the snapshot's sitemap files, None when no sitemap was read that run."""
    out = []
    cov = (st.get("coverageState") or "").lower()
    fetch = st.get("pageFetchState") or ""
    if st.get("robotsTxtState") == "DISALLOWED":
        out.append(("robots.txt blocks the page", "allow it in robots.txt", TECH))
    if st.get("indexingState") in ("BLOCKED_BY_META_TAG", "BLOCKED_BY_HTTP_HEADER"):
        where = "a robots meta tag" if st["indexingState"] == "BLOCKED_BY_META_TAG" else "an X-Robots-Tag header"
        out.append((f"noindex in {where}", "remove the noindex if the page should be found", TECH))
    if fetch and fetch not in ("SUCCESSFUL", "PAGE_FETCH_STATE_UNSPECIFIED") and fetch != "BLOCKED_ROBOTS_TXT":
        out.append((FETCH_CAUSE.get(fetch, f"fetch failed: {fetch}"),
                    "make the page answer 200 with its content to a plain request", TECH))
    gc, uc = st.get("googleCanonical") or "", st.get("userCanonical") or ""
    if gc and uc and gc != uc:
        out.append((f"Google chose another canonical ({gc}) than the page declares ({uc})",
                    "make the page clearly distinct, or point its canonical and links at the version Google picked", TECH))
    if "alternate page with proper canonical" in cov:
        out.append(("the page declares another page as canonical, so Google indexes that one",
                    "expected if intended; otherwise fix the canonical tag", TECH))
    if "duplicate" in cov and not (gc and uc and gc != uc):
        out.append(("Google sees the page as a duplicate", "make it distinct or set a canonical on purpose", TECH))
    if "crawled - currently not indexed" in cov:
        out.append(("Google crawled the page and chose not to index it (often thin or too similar content)",
                    "make the page more useful and distinct; add links to it from strong pages", CONTENT))
    if "discovered - currently not indexed" in cov:
        out.append(("Google knows the address but has not crawled it yet",
                    "link to it from indexed pages; the owner may press «Request indexing» once", TECH))
    if "unknown to google" in cov:
        out.append(("Google has not found the address yet",
                    "link to it from indexed pages and keep it in the sitemap; the owner may press «Request indexing» once", TECH))
    if in_sitemap is False and not st.get("inSitemaps"):
        out.append(("the page is in no sitemap", "add it to the sitemap", TECH))
    if st.get("referringUrls") == 0 and "unknown to google" not in cov:
        out.append(("Google's answer lists no page linking to it", "add internal links from related indexed pages", TECH))
    if not out:
        out.append((st.get("coverageState") or "no reason in Google's answer",
                    "look at the page in Search Console's URL Inspection; re-check in a few days", TECH))
    if in_sitemap is None and not st.get("inSitemaps"):
        out.append(("sitemap not read this run; cannot say", "re-check once the sitemap file is read", TECH))
    return out


def md_escape(s):
    return str(s).replace("|", "\\|")


def cmd_add(a):
    wl = load(a.work)
    have = {w["url"] for w in wl["urls"]}
    added = dt.date.fromisoformat(a.date)
    n = 0
    for u in a.urls:
        if not u.startswith("https://"):
            print(f"skip {u}: only https addresses")
            continue
        if u in have:
            print(f"skip {u}: already watched")
            continue
        wl["urls"].append({"url": u, "added": added.isoformat(), "days": a.days,
                           "deadline": (added + dt.timedelta(days=a.days)).isoformat(),
                           "status": "waiting", "note": a.note or "", "history": []})
        n += 1
    save(a.work, wl)
    print(f"watching {n} new URL(s); {len(wl['urls'])} in the list")


def cmd_drop(a):
    wl = load(a.work)
    for w in wl["urls"]:
        if w["url"] in a.urls and w["status"] != "dropped":
            w["status"] = "dropped"
            w["history"].append({"date": pacific_today().isoformat(), "event": "dropped", "note": a.note or ""})
    save(a.work, wl)
    print("done")


def cmd_list(a):
    for w in load(a.work)["urls"]:
        print(f"{w['status']:9} deadline {w['deadline']}  {w['url']}")


def cmd_check(a):
    if not inside(a.out, "out"):
        sys.exit("error: --out must be a folder named out (or inside one)")
    snap = json.load(open(a.snapshot, encoding="utf-8"))
    today = dt.date.fromisoformat(snap["date"])
    insp, sm = snap.get("inspections") or {}, snap.get("sitemap_urls") or {}
    wl = load(a.work)
    rows, overdue, newly = [], [], []
    for w in wl["urls"]:
        if w["status"] in ("dropped",):
            continue
        st = insp.get(w["url"])
        if w["status"] == "indexed":
            rows.append((w, st, "indexed", ""))
            continue
        if not st:
            rows.append((w, None, "not inspected yet", ""))
            continue
        if st.get("verdict") == "PASS":
            w["status"] = "indexed"
            w["history"].append({"date": st.get("checked", today.isoformat()), "event": "indexed"})
            newly.append(w["url"])
            rows.append((w, st, "indexed", ""))
            continue
        late = today > dt.date.fromisoformat(w["deadline"])
        w["status"] = "overdue" if late else "waiting"
        rows.append((w, st, "overdue" if late else "waiting", st.get("coverageState", "")))
        if late:
            overdue.append((w, st, diagnose(st, (w["url"] in sm) if sm else None)))
    out_path = os.path.join(a.out, f"watchlist-{snap['name']}.md")
    if os.path.exists(out_path):
        sys.exit(f"error: {out_path} exists; reports are never overwritten")
    L = [f"# Watch list, {snap['site']}, {snap['name']}", ""]
    counts = {}
    for _, _, s, _ in rows:
        counts[s] = counts.get(s, 0) + 1
    L.append("Watched: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())) if rows else "Watched: none")
    if newly:
        L += ["", "## Indexed since the last check", ""] + [f"- {u}" for u in newly]
    if overdue:
        L += ["", "## Not indexed after the deadline", ""]
        for w, st, dx in overdue:
            L.append(f"### {w['url']}")
            L.append(f"Watched since {w['added']}, deadline {w['deadline']}. Google: «{st.get('coverageState') or 'no state'}», "
                     f"last crawl {st.get('lastCrawlTime') or 'never'}, checked {st.get('checked')}.")
            for cause, fix, who in dx:
                L.append(f"- Cause: {cause}. Fix: {fix}. Who: {who}.")
            L.append("")
        tech = [(w, dx) for w, _, dx in overdue if any(who == TECH for _, _, who in dx)]
        cont = [(w, dx) for w, _, dx in overdue if any(who == CONTENT for _, _, who in dx)]
        if tech:
            L += ["## For the technical SEO specialist", ""] + \
                 [f"- {w['url']}: " + "; ".join(c for c, _, who in dx if who == TECH) for w, dx in tech] + [""]
        if cont:
            L += ["## For the SEO content strategist", ""] + \
                 [f"- {w['url']}: " + "; ".join(c for c, _, who in dx if who == CONTENT) for w, dx in cont] + [""]
    waiting = [(w, cov) for w, _, s, cov in rows if s == "waiting"]
    if waiting:
        L += ["", "## Still within the deadline", "", "| URL | deadline | Google says |", "|---|---|---|"]
        L += [f"| {md_escape(w['url'])} | {w['deadline']} | {md_escape(cov)} |" for w, cov in waiting]
    L += ["", f"Source: URL Inspection states in snapshot {snap['name']}; deadline {a.deadline_note}."]
    os.makedirs(a.out, exist_ok=True)
    with open(out_path, "x", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    save(a.work, wl)
    print(f"wrote {out_path}: {len(newly)} newly indexed, {len(overdue)} overdue, {len(waiting)} waiting")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("urls", nargs="+"); p.add_argument("--work", required=True)
    p.add_argument("--days", type=int, default=7, help="deadline in days (our working default 7)")
    p.add_argument("--note", default=""); p.add_argument("--date", default=pacific_today().isoformat())
    p = sub.add_parser("check"); p.add_argument("--work", required=True); p.add_argument("--snapshot", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("drop"); p.add_argument("urls", nargs="+"); p.add_argument("--work", required=True)
    p.add_argument("--note", default="")
    p = sub.add_parser("list"); p.add_argument("--work", required=True)
    a = ap.parse_args()
    a.deadline_note = "per URL as set when added (our working default 7 days)"
    {"add": cmd_add, "check": cmd_check, "drop": cmd_drop, "list": cmd_list}[a.cmd](a)


if __name__ == "__main__":
    main()
