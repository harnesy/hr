#!/usr/bin/env python3
"""Render the draft of the weekly Yandex or monthly Bing webmaster report from snapshots. Reads files only.

  report.py --engine yandex --work work/ --out out/ [--current FILE] [--previous FILE] [--note "one line"]
  report.py --engine bing   --work work/ --out out/ [--current FILE] [--note "one line"]

Yandex: compares the newest snapshot with the one before it (index, excluded pages by reason, diagnostics, Sitemap
files) and, inside the newest snapshot, the search period with the 7 days before (dates the snapshot chose so that
Yandex's late days are left out). Bing: the month in the snapshot with the month before (traffic, pages in the
index, crawl errors, weekly query and page rows that start in each month), crawl issues, Sitemap files, links.

Every threshold below is our working default, printed in the report. The draft has marked places
[SPECIALIST: ...] for the reading, the next steps and the changes that need the owner's yes; check_report.py
refuses the report until they are written. Writes out/<engine>-<weekly|monthly>-<date>.md; never overwrites.
MIT licence (see LICENSE).
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys

T = {"drop_pct": 30, "min_shows": 100, "min_clicks": 20, "query_pct": 30, "query_min_shows": 50, "pos_worse": 3.0,
     "index_pages": 20, "index_pct": 5, "excluded_pages": 20, "stale_days": 14, "top": 10}

REASON = {  # Yandex excluded-page statuses: plain meaning, who fixes, whether a recrawl helps after the fix
    "NOTHING_FOUND": ("Yandex does not know the page, or could not reach it for a long time", "technical SEO specialist", "yes"),
    "HOST_ERROR": ("the robot failed to reach the server", "technical SEO specialist (hosting)", "no, it returns on its own"),
    "REDIRECT_NOTSEARCHABLE": ("the page redirects; the target is what Yandex indexes", "nobody if the redirect is meant", "no"),
    "HTTP_ERROR": ("the page answered with an error code", "technical SEO specialist", "yes, after the fix"),
    "NOT_CANONICAL": ("Yandex indexes the canonical address instead", "nobody if the canonical is meant", "no"),
    "NOT_MAIN_MIRROR": ("the page is on a secondary mirror of the site", "technical SEO specialist if the mirror is wrong", "no"),
    "PARSER_ERROR": ("the robot could not read the page's content", "technical SEO specialist", "yes, after the fix"),
    "ROBOTS_HOST_ERROR": ("robots.txt closes the whole site", "technical SEO specialist, urgently", "no, it returns on its own"),
    "ROBOTS_URL_ERROR": ("robots.txt closes this page", "technical SEO specialist if not meant", "no, it returns on its own"),
    "DUPLICATE": ("the page duplicates another page in search", "SEO content strategist", "only after the page changes"),
    "LOW_QUALITY": ("Yandex's algorithm judged the page low-value", "SEO content strategist", "only after a real content change"),
    "CLEAN_PARAMS": ("a Clean-param rule in robots.txt removed it", "nobody if the rule is meant", "no"),
    "NO_INDEX": ("the page has a robots noindex meta tag", "technical SEO specialist if not meant", "yes, after the fix"),
    "OTHER": ("Yandex has no fresh data for the page", "technical SEO specialist", "yes, once it answers 200"),
    "not given": ("Yandex's answer gives no reason", "technical SEO specialist", "unknown"),
}
BING_ISSUE = {
    "Code4xx": ("answers 4xx", "technical SEO specialist"), "Code5xx": ("answers 5xx", "technical SEO specialist"),
    "Code301": ("permanent redirect", "nobody if meant"), "Code302": ("temporary redirect", "technical SEO specialist"),
    "BlockedByRobotsTxt": ("blocked by robots.txt", "technical SEO specialist if not meant"),
    "ImportantUrlBlockedByRobotsTxt": ("an important page blocked by robots.txt", "technical SEO specialist, urgently"),
    "ContainsMalware": ("Bing found malware", "the owner and a developer, urgently"),
    "DnsErrors": ("DNS errors", "technical SEO specialist (hosting)"), "TimeOutErrors": ("timeouts", "technical SEO specialist (hosting)"),
}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def snapshots(work, engine):
    files = glob.glob(os.path.join(work, "snapshots", f"{engine}-*.json"))
    return sorted(files, key=lambda p: load(p).get("taken_at", ""))


def pct(a, b):
    if not a:
        return "n/a"
    return f"{(b - a) * 100.0 / a:+.0f}%"


def num(v):
    if v is None:
        return "n/a"
    if isinstance(v, float) and not v.is_integer():
        return f"{v:.1f}"
    return str(int(v))


def pos(v):
    return "n/a" if v is None else f"{v:.1f}"


def delta(a, b):
    if a is None or b is None:
        return "n/a"
    d = b - a
    return f"{d:+.1f}" if isinstance(d, float) and not float(d).is_integer() else f"{int(d):+d}"


def safe_out(path):
    full = os.path.abspath(path)
    if "out" not in full.split(os.sep):
        sys.exit("error: --out must be a folder named out (or inside one): reports are written only there")
    os.makedirs(full, exist_ok=True)
    return full


TAIL = [
    "## Suggested next steps", "",
    "[SPECIALIST: one to three steps, each with who does it and why. Only numbers that are in the tables.]", "",
    "### Changes that need your yes", "",
    "[SPECIALIST: the prepared IndexNow list or recrawl requests from owner-actions, each with why; or \"None this time.\"]", "",
]


def yandex_report(cur, prev, note):
    L, flags, tech, content = [], [], [], []
    sp = cur.get("search_period") or {}
    site = cur.get("site", "?")
    L += [f"# Yandex weekly report: {site}", ""]
    if note:
        L += [f"> {note}", ""]
    L += [f"Snapshot: {cur['date']} (Moscow date), taken {cur['taken_at']}" +
          (f"; compared with the snapshot taken {prev['taken_at']}." if prev else "; no earlier snapshot to compare."),
          ("Search period: " + f"{sp['current'][0]}..{sp['current'][1]} vs {sp['previous'][0]}..{sp['previous'][1]} "
           f"(Moscow dates; the last day with Yandex search data is {sp['last_data_date']})." if sp else
           "Search period: none (see How these numbers were read)."), "",
          "## In short", "", "[SPECIALIST: two or three lines: the change that matters, its likely cause or \"not known yet\", one action.]", ""]

    body = []
    # index
    s, ps = cur.get("summary") or {}, (prev or {}).get("summary") or {}
    body += ["## Index in Yandex", "", "| Measure | Previous snapshot | This snapshot | Change |", "|---|---|---|---|"]
    for label, k in (("Pages in search", "searchable_pages_count"), ("Excluded pages", "excluded_pages_count"),
                     ("Site quality index (SQI)", "sqi")):
        body.append(f"| {label} | {num(ps.get(k))} | {num(s.get(k))} | {delta(ps.get(k), s.get(k))} |")
    a, b = ps.get("searchable_pages_count"), s.get("searchable_pages_count")
    if a and b is not None and (abs(b - a) >= T["index_pages"] or abs(b - a) * 100.0 / a >= T["index_pct"]) and b < a:
        flags.append(f"Pages in search fell from {a} to {b} ({pct(a, b)}).")
    a2, b2 = ps.get("excluded_pages_count"), s.get("excluded_pages_count")
    if a2 is not None and b2 is not None and b2 - a2 >= T["excluded_pages"]:
        flags.append(f"Excluded pages rose from {a2} to {b2}.")
    seen_before = {(e["url"], e["event"], e["date"]) for e in (prev or {}).get("events", [])}
    new_events = [e for e in cur.get("events", []) if (e["url"], e["event"], e["date"]) not in seen_before]
    removed = [e for e in new_events if e["event"] == "REMOVED_FROM_SEARCH"]
    appeared = [e for e in new_events if e["event"] == "APPEARED_IN_SEARCH"]
    since_txt = "new since the previous snapshot" if prev else "in Yandex's examples (no earlier snapshot)"
    body += ["", f"Pages that left search, {since_txt}: {len(removed)}. Pages that appeared: {len(appeared)}.", ""]
    if removed:
        by = {}
        for e in removed:
            by.setdefault(e.get("reason") or "not given", []).append(e)
        body += ["| Yandex's reason | Pages | What it means | Who fixes | Recrawl helps |", "|---|---|---|---|---|"]
        for r, es in sorted(by.items(), key=lambda x: -len(x[1])):
            mean, who, rc = REASON.get(r, ("not described", "technical SEO specialist", "unknown"))
            body.append(f"| {r} | {len(es)} | {mean} | {who} | {rc} |")
            if r not in ("LOW_QUALITY", "DUPLICATE") and not who.startswith("nobody"):
                tech.append(f"{len(es)} page(s) out of Yandex with {r}")
            elif r in ("LOW_QUALITY", "DUPLICATE"):
                content.append(f"{len(es)} page(s) out of Yandex with {r}")
        body += ["", "| Page | Left search | Reason | Detail |", "|---|---|---|---|"]
        for e in removed[:T["top"]]:
            det = "; ".join(x for x in ((f"answered {e['http']}" if e.get("http") else ""),
                                        (f"Yandex uses {e['target']}" if e.get("target") else "")) if x)
            body.append(f"| {e['url']} | {e['date']} | {e.get('reason') or 'not given'} | {det or '-'} |")
        if len(removed) > T["top"]:
            body.append(f"| and {len(removed) - T['top']} more in the triage list | | | |")
    if appeared:
        body += ["", "Appeared in search: " + ", ".join(e["url"] for e in appeared[:T["top"]]) + "."]

    # diagnostics
    dg, pdg = cur.get("diagnostics") or {}, (prev or {}).get("diagnostics") or {}
    body += ["", "## Site problems (Yandex diagnostics)", ""]
    rows = []
    for k, v in sorted(dg.items(), key=lambda x: ("FATAL", "CRITICAL", "POSSIBLE_PROBLEM", "RECOMMENDATION").index(x[1].get("severity"))
                       if x[1].get("severity") in ("FATAL", "CRITICAL", "POSSIBLE_PROBLEM", "RECOMMENDATION") else 9):
        was = (pdg.get(k) or {}).get("state")
        if v.get("state") == "PRESENT" and was != "PRESENT":
            ch = "new" if prev else "present"
            if v.get("severity") in ("FATAL", "CRITICAL"):
                flags.append(f"New {v['severity']} problem in Yandex: {k}.")
            if v.get("severity") != "RECOMMENDATION":
                tech.append(f"new Yandex problem {k} ({v.get('severity')})")
        elif v.get("state") != "PRESENT" and was == "PRESENT":
            ch = "resolved"
        elif v.get("state") == "PRESENT":
            ch = "still present"
        else:
            continue
        rows.append(f"| {k} | {v.get('severity')} | {v.get('state')} | {v.get('since') or '-'} | {ch} |")
    body += (["| Problem | Severity | State | Since | Change |", "|---|---|---|---|---|"] + rows) if rows else ["No problems present."]

    low = [e for e in cur.get("events", []) if e.get("reason") == "LOW_QUALITY" and e["event"] == "REMOVED_FROM_SEARCH"]
    body += ["", "## Low-value pages (for the SEO content strategist)", ""]
    if low:
        body += [f"Yandex calls these pages low-value (LOW_QUALITY) and keeps them out of search: {len(low)} in its examples. "
                 "A recrawl does not help until the page itself changes.", "", "| Page | Left search |", "|---|---|"]
        body += [f"| {e['url']} | {e['date']} |" for e in low[:T["top"]]]
    else:
        body.append("None in Yandex's examples.")

    # search
    body += ["", "## Search queries (Yandex)", ""]
    if sp:
        daily = cur.get("search_daily") or {}

        def total(ind, rng):
            return sum(v or 0 for d, v in (daily.get(ind) or {}).items() if rng[0] <= d <= rng[1])
        ps_, cs_ = total("TOTAL_SHOWS", sp["previous"]), total("TOTAL_SHOWS", sp["current"])
        pc_, cc_ = total("TOTAL_CLICKS", sp["previous"]), total("TOTAL_CLICKS", sp["current"])
        body += [f"| Measure | {sp['previous'][0]}..{sp['previous'][1]} | {sp['current'][0]}..{sp['current'][1]} | Change |",
                 "|---|---|---|---|", f"| Shows | {num(ps_)} | {num(cs_)} | {pct(ps_, cs_)} |",
                 f"| Clicks | {num(pc_)} | {num(cc_)} | {pct(pc_, cc_)} |"]
        if ps_ >= T["min_shows"] and ps_ and (cs_ - ps_) * 100.0 / ps_ <= -T["drop_pct"]:
            flags.append(f"Yandex shows fell {pct(ps_, cs_)}, from {num(ps_)} to {num(cs_)}.")
        if pc_ >= T["min_clicks"] and pc_ and (cc_ - pc_) * 100.0 / pc_ <= -T["drop_pct"]:
            flags.append(f"Yandex clicks fell {pct(pc_, cc_)}, from {num(pc_)} to {num(cc_)}.")
        qc = {r["query"]: r for r in (cur.get("queries_current") or {}).get("rows", [])}
        qp = {r["query"]: r for r in (cur.get("queries_previous") or {}).get("rows", [])}
        body += ["", "| Query | Shows before | Shows now | Change | Clicks now | Avg show position before | now |",
                 "|---|---|---|---|---|---|---|"]
        for q, r in sorted(qc.items(), key=lambda x: -(x[1].get("shows") or 0))[:T["top"]]:
            p = qp.get(q, {})
            body.append(f"| {q} | {num(p.get('shows'))} | {num(r.get('shows'))} | {pct(p.get('shows'), r.get('shows') or 0)} | "
                        f"{num(r.get('clicks'))} | {pos(p.get('show_pos'))} | {pos(r.get('show_pos'))} |")
            if (p.get("shows") or 0) >= T["query_min_shows"]:
                if (r.get("shows") or 0) - p["shows"] <= -p["shows"] * T["query_pct"] / 100.0:
                    flags.append(f"Query \"{q}\": shows {num(p['shows'])} to {num(r.get('shows'))} ({pct(p['shows'], r.get('shows') or 0)}).")
                if r.get("show_pos") and p.get("show_pos") and r["show_pos"] - p["show_pos"] >= T["pos_worse"]:
                    flags.append(f"Query \"{q}\": average show position {pos(p['show_pos'])} to {pos(r['show_pos'])}.")
                    content.append(f"query \"{q}\" lost positions ({pos(p['show_pos'])} to {pos(r['show_pos'])})")
    else:
        body.append("No search period in this snapshot: Yandex returned no search data (see How these numbers were read).")

    # sitemaps
    body += ["", "## Sitemap files", ""]
    sms = cur.get("sitemaps")
    if sms:
        body += ["| File | Last read by Yandex | URLs | Errors | Flag |", "|---|---|---|---|---|"]
        today = dt.date.fromisoformat(cur["date"])
        for x in sms:
            fl = []
            if x.get("errors"):
                fl.append("errors")
                tech.append(f"Sitemap {x['url']} has {x['errors']} error(s) in Yandex")
            if x.get("last_read") and (today - dt.date.fromisoformat(x["last_read"])).days > T["stale_days"]:
                fl.append(f"not read for over {T['stale_days']} days")
                tech.append(f"Yandex has not read {x['url']} since {x['last_read']}")
            body.append(f"| {x['url']} | {x.get('last_read') or 'never'} | {num(x.get('urls'))} | {num(x.get('errors'))} | {', '.join(fl) or '-'} |")
    else:
        body.append("Not read this run, or Yandex lists no Sitemap files.")

    lh = cur.get("links_history") or {}
    body += ["", "## Links", ""]
    if len(lh) >= 2:
        ks = sorted(lh)
        body.append(f"External links Yandex counts: {num(lh[ks[-1]])} on {ks[-1]}, {num(lh[ks[-2]])} on {ks[-2]} "
                    f"({delta(lh[ks[-2]], lh[ks[-1]])}).")
    else:
        body.append("Not enough link history this run.")
    rq = cur.get("recrawl_quota") or {}
    body += ["", "## Recrawl", "",
             (f"Recrawl quota on {rq.get('moscow_date')} (Moscow day): {num(rq.get('remainder'))} of {num(rq.get('daily_quota'))} left."
              if rq else "Quota not read this run.")]
    tasks = cur.get("recrawl_tasks") or []
    if tasks:
        body += ["", "| Page | Asked | State |", "|---|---|---|"] + [f"| {t['url']} | {(t.get('added') or '')[:10]} | {t.get('state')} |" for t in tasks[:T["top"]]]

    L += ["## Flags", ""] + ([f"- {f}" for f in flags] or ["- Nothing crossed a threshold this week."]) + [""] + body
    L += ["", "## Hand-overs", ""]
    L += [f"- **Technical SEO specialist:** " + "; ".join(dict.fromkeys(tech)) + "." if tech else "- **Technical SEO specialist:** nothing new from Yandex."]
    L += [f"- **SEO content strategist:** " + "; ".join(dict.fromkeys(content)) + "." if content else "- **SEO content strategist:** nothing new from Yandex."]
    L += ["- **Search console and indexing monitor:** check whether the same pages are also missing from Google.",
          "- **Web analytics analyst:** search moves above, when the traffic report needs them.", ""]
    L += TAIL + how(cur, prev, "yandex")
    return L, flags


def bing_report(cur, note):
    L, flags, tech, content = [], [], [], []
    pr = cur.get("period") or {}
    L += [f"# Bing monthly report: {cur.get('site')}", ""]
    if note:
        L += [f"> {note}", ""]
    L += [f"Snapshot: {cur['date']} (Pacific date), taken {cur['taken_at']}.",
          ("Search period: " + f"{pr['current'][0]}..{pr['current'][1]} vs {pr['previous'][0]}..{pr['previous'][1]} "
           f"(Pacific dates; the last day with Bing data is {pr['last_data_date']})." if pr else "Search period: none."), "",
          "## In short", "", "[SPECIALIST: two or three lines: the change that matters, its likely cause or \"not known yet\", one action.]", ""]
    body = []
    if pr:
        cr, pv = pr["current"], pr["previous"]
        td = cur.get("traffic_daily") or {}

        def tsum(rng, k):
            vals = [v.get(k) or 0 for d, v in td.items() if rng[0] <= d <= rng[1]]
            return sum(vals), len(vals)
        pi, pn = tsum(pv, "impressions")
        ci, cn = tsum(cr, "impressions")
        pc, _ = tsum(pv, "clicks")
        cc, _ = tsum(cr, "clicks")
        body += ["## Traffic from Bing", "", f"| Measure | {pv[0]}..{pv[1]} | {cr[0]}..{cr[1]} | Change |", "|---|---|---|---|",
                 f"| Impressions | {num(pi)} | {num(ci)} | {pct(pi, ci)} |", f"| Clicks | {num(pc)} | {num(cc)} | {pct(pc, cc)} |",
                 f"| Days with data | {pn} | {cn} | |",
                 f"| Impressions per day | {pos(pi / pn if pn else None)} | {pos(ci / cn if cn else None)} | {pct(pi / pn if pn else 0, ci / cn if cn else 0)} |", ""]
        if pi >= T["min_shows"] and pi and (ci - pi) * 100.0 / pi <= -T["drop_pct"]:
            flags.append(f"Bing impressions fell {pct(pi, ci)}, from {num(pi)} to {num(ci)}.")
        if pc >= T["min_clicks"] and pc and (cc - pc) * 100.0 / pc <= -T["drop_pct"]:
            flags.append(f"Bing clicks fell {pct(pc, cc)}, from {num(pc)} to {num(cc)}.")
        cd = cur.get("crawl_daily") or {}

        def last_in(rng, k):
            ds = sorted(d for d in cd if rng[0] <= d <= rng[1])
            return cd[ds[-1]].get(k) if ds else None

        def csum(rng, k):
            return sum((v.get(k) or 0) for d, v in cd.items() if rng[0] <= d <= rng[1])
        body += ["## Index and crawl", "", f"| Measure | {pv[0]}..{pv[1]} | {cr[0]}..{cr[1]} | Change |", "|---|---|---|---|",
                 f"| Pages in the index (last day) | {num(last_in(pv, 'InIndex'))} | {num(last_in(cr, 'InIndex'))} | {delta(last_in(pv, 'InIndex'), last_in(cr, 'InIndex'))} |"]
        for label, k in (("Crawl errors", "CrawlErrors"), ("Answers 4xx", "Code4xx"), ("Answers 5xx", "Code5xx"),
                         ("Blocked by robots.txt", "BlockedByRobotsTxt")):
            body.append(f"| {label} (sum) | {num(csum(pv, k))} | {num(csum(cr, k))} | {delta(csum(pv, k), csum(cr, k))} |")
        if csum(cr, "CrawlErrors") > csum(pv, "CrawlErrors"):
            tech.append(f"Bing crawl errors rose from {csum(pv, 'CrawlErrors')} to {csum(cr, 'CrawlErrors')} in the month")
        for key, title, one in (("queries", "Queries", "Query"), ("pages", "Pages", "Page")):
            rows = cur.get(key) or []
            agg = {}
            for r in rows:
                for lab, rng in (("cur", cr), ("prev", pv)):
                    if rng[0] <= r["week"] <= rng[1]:
                        a = agg.setdefault(r["key"], {"cur": [0, 0, 0.0, set()], "prev": [0, 0, 0.0, set()]})[lab]
                        a[0] += r.get("impressions") or 0
                        a[1] += r.get("clicks") or 0
                        a[2] += (r.get("imp_pos") or 0) * (r.get("impressions") or 0)
                        a[3].add(r["week"])
            wc = len({r["week"] for r in rows if cr[0] <= r["week"] <= cr[1]})
            wp = len({r["week"] for r in rows if pv[0] <= r["week"] <= pv[1]})
            body += ["", f"## {title} (Bing, weekly rows that start in each month)", "",
                     f"Weeks: {wp} in the earlier month, {wc} in this month. Months hold 4 or 5 weekly rows, so the "
                     "table compares impressions per week.", "",
                     f"| {one} | Impressions per week before | per week now | Change | Clicks now (sum) | Avg position before | now |",
                     "|---|---|---|---|---|---|---|"]
            for k, v in sorted(agg.items(), key=lambda x: -x[1]["cur"][0])[:T["top"]]:
                c, p = v["cur"], v["prev"]
                cpos = c[2] / c[0] if c[0] else None
                ppos = p[2] / p[0] if p[0] else None
                pw = p[0] / wp if wp else 0
                cw = c[0] / wc if wc else 0
                body.append(f"| {k} | {pos(pw)} | {pos(cw)} | {pct(pw, cw)} | {num(c[1])} | {pos(ppos)} | {pos(cpos)} |")
                if p[0] >= T["query_min_shows"]:
                    if cw - pw <= -pw * T["query_pct"] / 100.0:
                        flags.append(f"Bing {one.lower()} \"{k}\": impressions per week {pos(pw)} to {pos(cw)} ({pct(pw, cw)}).")
                    if cpos and ppos and cpos - ppos >= T["pos_worse"]:
                        content.append(f"Bing {one.lower()} \"{k}\" lost positions ({pos(ppos)} to {pos(cpos)})")
    else:
        body.append("No month to report: see How these numbers were read.")
    ci_ = cur.get("crawl_issues") or []
    body += ["", "## Crawl issues (Bing)", ""]
    if ci_:
        body += ["| Page | Answer | Issues | What it means | Who fixes |", "|---|---|---|---|---|"]
        for r in ci_[:T["top"]]:
            means = "; ".join(BING_ISSUE.get(i, (i, ""))[0] for i in r["issues"])
            who = "; ".join(dict.fromkeys(BING_ISSUE.get(i, ("", "technical SEO specialist"))[1] for i in r["issues"]))
            body.append(f"| {r['url']} | {num(r.get('http'))} | {', '.join(r['issues'])} | {means} | {who} |")
            if any(i in ("ContainsMalware", "ImportantUrlBlockedByRobotsTxt") for i in r["issues"]):
                flags.append(f"Bing: {', '.join(r['issues'])} on {r['url']}.")
            if not who.startswith("nobody"):
                tech.append(f"{r['url']}: {', '.join(r['issues'])} in Bing")
        body.append("")
        body.append("Bing says a fixed issue may take a few days to leave this list.")
    else:
        body.append("Bing lists no crawl issues.")
    fd = cur.get("feeds") or []
    body += ["", "## Sitemap files", ""]
    if fd:
        today = dt.date.fromisoformat(cur["date"])
        body += ["| File | Status | Last read by Bing | URLs | Flag |", "|---|---|---|---|---|"]
        for x in fd:
            fl = []
            if x.get("status") and x["status"] != "Success":
                fl.append("status")
                tech.append(f"Bing reads {x['url']} with status {x['status']}")
            if x.get("last_read") and (today - dt.date.fromisoformat(x["last_read"])).days > T["stale_days"]:
                fl.append(f"not read for over {T['stale_days']} days")
            body.append(f"| {x['url']} | {x.get('status')} | {x.get('last_read') or 'never'} | {num(x.get('urls'))} | {', '.join(fl) or '-'} |")
    else:
        body.append("Bing lists no Sitemap files for this site.")
    lk = cur.get("links") or {}
    body += ["", "## Links", ""]
    body += (["| Page | Inbound links Bing counts |", "|---|---|"] + [f"| {x['url']} | {num(x['count'])} |" for x in lk.get("top", [])[:T["top"]]]
             if lk.get("top") else ["No link counts this run."])
    q = cur.get("url_submission_quota") or {}
    body += ["", "## URL submission quota", "",
             (f"Bing URL submission API, as of {q.get('pacific_date')}: {num(q.get('daily'))} a day, {num(q.get('monthly'))} a month. "
              "This employee notifies Bing through IndexNow, not through this API." if q else "Not read this run.")]
    L += ["## Flags", ""] + ([f"- {f}" for f in flags] or ["- Nothing crossed a threshold this month."]) + [""] + body
    L += ["", "## Hand-overs", ""]
    L += [f"- **Technical SEO specialist:** " + "; ".join(dict.fromkeys(tech)) + "." if tech else "- **Technical SEO specialist:** nothing new from Bing."]
    L += [f"- **SEO content strategist:** " + "; ".join(dict.fromkeys(content)) + "." if content else "- **SEO content strategist:** nothing new from Bing."]
    L += ["- **Web analytics analyst:** Bing search moves above, when the traffic report needs them.", ""]
    L += TAIL + how(cur, None, "bing")
    return L, flags


def how(cur, prev, engine):
    who = "Yandex" if engine == "yandex" else "Bing"
    per = cur.get("search_period") or cur.get("period") or {}
    out = ["## How these numbers were read", "",
           f"- Access: {cur.get('access')}; this run only read. Snapshot taken {cur.get('taken_at')}" +
           (f"; earlier snapshot taken {prev.get('taken_at')}." if prev else ".")]
    if per:
        out.append(f"- Period rule: {per.get('rule')}. Days after the last day with data are missing, not small, so they are left out.")
    if engine == "yandex":
        out.append("- Search queries are Yandex's top queries for each period (up to 500); totals come from Yandex's daily history. "
                   "Pages that left or entered search are Yandex's examples, not always every page.")
    else:
        out.append("- Query and page rows are weekly (Bing updates them once a week); traffic and crawl rows are daily.")
    out.append(f"- {who} counts its own search only. These numbers are shown side by side with other search engines, never added to them.")
    out.append("- Thresholds, all our working defaults: a drop of " + f"{T['drop_pct']}% or more from at least {T['min_shows']} "
               f"shows or {T['min_clicks']} clicks; a query moving {T['query_pct']}% from at least {T['query_min_shows']} shows; a position "
               f"worse by {T['pos_worse']:g} or more; {T['index_pages']} pages or {T['index_pct']}% fewer in search; {T['excluded_pages']} more "
               f"excluded pages; a Sitemap file not read for {T['stale_days']} days.")
    for p in cur.get("problems") or []:
        out.append(f"- Not read: {p}")
    return out + [""]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--engine", choices=["yandex", "bing"], required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--current", default="")
    ap.add_argument("--previous", default="")
    ap.add_argument("--note", default="", help="one line under the title, e.g. who asked")
    a = ap.parse_args()
    out = safe_out(a.out)
    files = snapshots(a.work, a.engine)
    cur_p = a.current or (files[-1] if files else "")
    if not cur_p:
        sys.exit(f"error: no {a.engine} snapshot in {a.work}/snapshots: run webmaster-snapshot first")
    cur = load(cur_p)
    if cur.get("engine") != a.engine:
        sys.exit(f"error: {cur_p} is not a {a.engine} snapshot")
    if a.engine == "yandex":
        prev_p = a.previous or next((f for f in reversed(files) if os.path.abspath(f) != os.path.abspath(cur_p)
                                     and load(f).get("taken_at", "") <= cur.get("taken_at", "")), "")
        prev = load(prev_p) if prev_p else None
        lines, flags = yandex_report(cur, prev, a.note)
        name = f"yandex-weekly-{cur['date']}.md"
    else:
        lines, flags = bing_report(cur, a.note)
        name = f"bing-monthly-{cur['date']}.md"
    path = os.path.join(out, name)
    if os.path.exists(path):
        sys.exit(f"error: {path} exists; reports are never overwritten (move it or pick another --out)")
    with open(path, "x", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"wrote {path} ({len(flags)} flag(s)); write the [SPECIALIST: ...] places, then run check_report.py")


if __name__ == "__main__":
    main()
