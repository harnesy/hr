#!/usr/bin/env python3
"""Sort the pages Yandex or Bing keeps out of search into who fixes what, and whether a recrawl helps.

  triage.py --yandex work/snapshots/yandex-DATE.json [--bing work/snapshots/bing-DATE.json] --work work/ --out out/

Reads snapshot files only. For each page Yandex removed from search (its newest event per page, when that event is
a removal) and each page Bing lists with crawl issues, it writes the engine's own reason, what it means in plain
words, who fixes it (technical SEO specialist, SEO content strategist, or nobody when the exclusion is meant),
and whether asking the engine to look again helps:
  yes          after the fix ships, a recrawl request (Yandex) or an IndexNow notice (Bing, Yandex) helps;
  after-change only after the page itself changes (low-value or duplicate content): not before;
  no           the engine comes back on its own, or the exclusion is meant.
A reason the answer does not give is never guessed: the page is listed as "reason not given".

Writes out/triage-<date>.md (for people) and work/triage-<date>.json (owner-actions reads it to skip pages a
recrawl will not help); never overwrites either. MIT licence (see LICENSE).
"""
import argparse
import json
import os
import sys

YANDEX = {
    "NOTHING_FOUND": ("Yandex does not know the page, or could not reach it for a long time; check it answers 200, "
                      "is in the Sitemap and has links to it", "technical SEO specialist", "yes"),
    "HOST_ERROR": ("the robot failed to reach the server; make sure the hosting lets Yandex's robot in",
                   "technical SEO specialist (hosting)", "no"),
    "REDIRECT_NOTSEARCHABLE": ("the page redirects; Yandex indexes the target instead", "nobody if the redirect is meant", "no"),
    "HTTP_ERROR": ("the page answered with an error code", "technical SEO specialist", "yes"),
    "NOT_CANONICAL": ("the page points to another canonical address, which Yandex indexes", "nobody if the canonical is meant", "no"),
    "NOT_MAIN_MIRROR": ("the page is on a secondary mirror of the site", "technical SEO specialist if the main mirror is wrong", "no"),
    "PARSER_ERROR": ("the robot could not read the page's content", "technical SEO specialist", "yes"),
    "ROBOTS_HOST_ERROR": ("robots.txt closes the whole site to Yandex", "technical SEO specialist, urgently", "no"),
    "ROBOTS_URL_ERROR": ("robots.txt closes this page", "technical SEO specialist if not meant", "no"),
    "DUPLICATE": ("the page repeats another page that is in search", "SEO content strategist", "after-change"),
    "LOW_QUALITY": ("Yandex's algorithm judged the page low-value for searchers; it can return on its own if Yandex "
                    "finds it useful", "SEO content strategist", "after-change"),
    "CLEAN_PARAMS": ("a Clean-param rule in robots.txt folded this address into another", "nobody if the rule is meant", "no"),
    "NO_INDEX": ("the page carries a robots noindex meta tag", "technical SEO specialist if not meant", "yes"),
    "OTHER": ("Yandex has no fresh data for the page; check its answer and that nothing blocks the robot",
              "technical SEO specialist", "yes"),
}
BING = {
    "Code4xx": ("answers 4xx", "technical SEO specialist", "yes"),
    "Code5xx": ("answers 5xx", "technical SEO specialist", "yes"),
    "Code301": ("permanent redirect", "nobody if the redirect is meant", "no"),
    "Code302": ("temporary redirect; use a permanent one if the move is for good", "technical SEO specialist", "no"),
    "BlockedByRobotsTxt": ("blocked by robots.txt", "technical SEO specialist if not meant", "no"),
    "ImportantUrlBlockedByRobotsTxt": ("an important page blocked by robots.txt", "technical SEO specialist, urgently", "yes"),
    "ContainsMalware": ("Bing found malware on the page", "the owner and a developer, urgently", "yes"),
    "DnsErrors": ("DNS errors", "technical SEO specialist (hosting)", "no"),
    "TimeOutErrors": ("the server timed out", "technical SEO specialist (hosting)", "no"),
}
ORDER = {"yes": 0, "after-change": 1, "no": 2}


def safe(path, name):
    full = os.path.abspath(path)
    if name not in full.split(os.sep):
        sys.exit(f"error: --{name} must be a folder named {name} (or inside one)")
    os.makedirs(full, exist_ok=True)
    return full


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--yandex", default="")
    ap.add_argument("--bing", default="")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if not (a.yandex or a.bing):
        sys.exit("error: give --yandex and/or --bing snapshot files")
    work, out = safe(a.work, "work"), safe(a.out, "out")
    rows, date, notes = [], "", []
    if a.yandex:
        y = json.load(open(a.yandex, encoding="utf-8"))
        date = y.get("date", "")
        newest = {}
        for e in y.get("events", []):
            if e["url"] not in newest or e["date"] >= newest[e["url"]]["date"]:
                newest[e["url"]] = e
        for e in newest.values():
            if e["event"] != "REMOVED_FROM_SEARCH":
                continue
            r = e.get("reason")
            mean, who, rc = YANDEX.get(r, ("reason not given in Yandex's answer", "technical SEO specialist", "no"))
            detail = []
            if e.get("http"):
                detail.append(f"answered {e['http']}")
            if e.get("target"):
                detail.append(f"Yandex uses {e['target']}")
            rows.append({"engine": "yandex", "url": e["url"], "since": e["date"], "reason": r or "not given",
                         "means": mean, "who": who, "recrawl": rc, "detail": "; ".join(detail)})
        if (y.get("events_total") or 0) > len(y.get("events", [])):
            notes.append(f"Yandex lists {y['events_total']} examples; this snapshot read {len(y['events'])}.")
    if a.bing:
        b = json.load(open(a.bing, encoding="utf-8"))
        date = date or b.get("date", "")
        for r in b.get("crawl_issues", []):
            for i in r.get("issues", []):
                if i == "None":
                    continue
                mean, who, rc = BING.get(i, ("issue not described", "technical SEO specialist", "no"))
                rows.append({"engine": "bing", "url": r["url"], "since": "", "reason": i, "means": mean, "who": who,
                             "recrawl": rc, "detail": f"answered {r.get('http')}; {r.get('inlinks') or 0} inbound links"})
    rows.sort(key=lambda r: (ORDER.get(r["recrawl"], 3), r["who"], r["url"]))
    jpath = os.path.join(work, f"triage-{date}.json")
    mpath = os.path.join(out, f"triage-{date}.md")
    for p in (jpath, mpath):
        if os.path.exists(p):
            sys.exit(f"error: {p} exists; never overwritten")
    with open(jpath, "x", encoding="utf-8") as f:
        json.dump({"date": date, "rows": rows}, f, ensure_ascii=False, indent=1)
    L = [f"# Pages out of search: who fixes what ({date})", "",
         "Each engine's own reason, in plain words. \"Recrawl helps\": yes = ask the engine to look again once the fix "
         "ships; after-change = only after the page itself changes; no = it comes back on its own, or the exclusion is meant.", ""]
    by_who = {}
    for r in rows:
        by_who.setdefault(r["who"], []).append(r)
    for who, rs in sorted(by_who.items(), key=lambda x: (x[0].startswith("nobody"), x[0])):
        L += [f"## {who[0].upper() + who[1:]} ({len(rs)})", "", "| Engine | Page | Reason | What it means | Recrawl helps | Detail |",
              "|---|---|---|---|---|---|"]
        L += [f"| {r['engine']} | {r['url']} | {r['reason']} | {r['means']} | {r['recrawl']} | {r['detail'] or '-'} |" for r in rs]
        L.append("")
    if not rows:
        L += ["No page is out of search in these snapshots.", ""]
    L += notes
    with open(mpath, "x", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print(f"wrote {mpath} and {jpath}: {len(rows)} page reason(s); "
          f"{sum(r['recrawl'] == 'yes' for r in rows)} where a recrawl helps after the fix")


if __name__ == "__main__":
    main()
