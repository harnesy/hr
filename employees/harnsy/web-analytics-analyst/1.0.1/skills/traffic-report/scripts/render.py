#!/usr/bin/env python3
"""Render the traffic report (Markdown) from the scope, the snapshots and the movers files. No network.

  render.py --scope work/scope.json --traffic-current work/traffic-cur.json --traffic-previous work/traffic-prev.json
            --traffic-movers work/movers-traffic.json
            [--search-current work/search-cur.json --search-previous work/search-prev.json
             --search-movers work/movers-search.json]
            --out out/report-YYYY-MM-DD.md

Every number in the report is copied from those files; nothing is typed by hand. The report keeps each tool's
numbers in its own table with its base named, and never adds them up. It leaves marked places ([ANALYST: ...])
for the parts only a person-like reading can write: the short summary's judgement, the reading of why things
moved, and the suggested next steps. check-report.py refuses a report that still has one.

Writes only under a work/ or out/ folder, never over an existing file or an input.
Python 3.9+ standard library only. MIT licence (see LICENSE).
"""
import argparse, datetime as dt, json, os, sys

LABEL = {"sessions": "Visits (sessions)", "users": "Visitors (users)", "new_users": "New visitors",
         "pageviews": "Page views", "engaged_sessions": "Engaged visits", "key_events": "Key events (property's own)",
         "clicks": "Clicks from Google", "impressions": "Impressions in Google", "ctr": "Click-through rate",
         "position": "Average position"}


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


def f(v, metric=""):
    if v is None:
        return "n/a"
    if metric == "ctr":
        return f"{v * 100:.1f}%"
    if isinstance(v, float) and not v.is_integer():
        return f"{v:.1f}"
    return f"{int(v):,}".replace(",", " ")


def ch(v, metric=""):
    if v is None:
        return "n/a"
    if metric == "ctr":
        return f"{v * 100:+.1f} pp"
    return f"{v:+.1f}" if isinstance(v, float) and not v.is_integer() else f"{int(v):+d}"


def pc(v):
    return "n/a" if v is None else f"{v:+.1f}%"


def rng(s):
    return f"{s['from']} to {s['to']}"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * len(head)) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in r) + " |" for r in rows]
    return out


def totals_table(mv):
    rows = [[LABEL.get(t["metric"], t["metric"]), f(t["previous"], t["metric"]), f(t["current"], t["metric"]),
             ch(t["change"], t["metric"]), pc(t["change_pct"]) if t["metric"] != "ctr" else "", t["verdict"]]
            for t in mv["totals"]]
    return table(["Metric", rng(mv["previous"]), rng(mv["current"]), "Change", "Change %", "Verdict"], rows)


def drivers_block(mv, measure_name):
    out = []
    names = {"channels": "channel", "sources": "source / medium", "landing": "landing page", "pages": "page",
             "queries": "query"}
    for dim, rows in mv["drivers"].items():
        if not rows:
            continue
        m = "page views" if dim == "pages" and mv["source"] == "traffic" else measure_name
        out += [f"**{m.capitalize()} by {names.get(dim, dim)}** (largest changes first)", ""]
        out += table([names.get(dim, dim).capitalize(), "Before", "Now", "Change", "Share of the change"],
                     [[r["key"], f(r["previous"]), f(r["current"]), ch(r["change"]),
                       "n/a" if r["share_of_change"] is None else f"{r['share_of_change']}%"] for r in rows])
        new, gone = mv["new"].get(dim) or [], mv["gone"].get(dim) or []
        if new or gone:
            out += ["", f"New in the top: {', '.join(new) or 'none'}. Left the top: {', '.join(gone) or 'none'}."]
        out.append("")
    return out


def top_block(snap, dim, cols, top, title):
    rows = snap.get(dim) or []
    if not rows:
        return []
    out = [f"**{title}**", ""]
    out += table([c[1] for c in cols], [[f(r.get(c[0]), c[0]) if c[0] not in ("page", "source", "medium", "query")
                                          else r.get(c[0]) for c in cols] for r in rows[:top]])
    return out + [""]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("scope", "traffic-current", "traffic-previous", "traffic-movers", "out"):
        ap.add_argument("--" + n, required=True)
    for n in ("search-current", "search-previous", "search-movers"):
        ap.add_argument("--" + n)
    a = ap.parse_args()
    ins = [a.scope, a.traffic_current, a.traffic_previous, a.traffic_movers, a.search_current, a.search_previous,
           a.search_movers]
    out = safe_out(a.out, ins)
    scope, tc, tp, tm = load(a.scope), load(a.traffic_current), load(a.traffic_previous), load(a.traffic_movers)
    if (tm["current"], tm["previous"]) != ({"from": tc["from"], "to": tc["to"]}, {"from": tp["from"], "to": tp["to"]}):
        die("the traffic movers file was made from other periods than the snapshots given")
    search = all((a.search_current, a.search_previous, a.search_movers))
    if any((a.search_current, a.search_previous, a.search_movers)) and not search:
        die("give all three --search-* files, or none")
    sc = load(a.search_current) if search else None
    sm = load(a.search_movers) if search else None
    top = int(scope.get("top_n", 5))
    today = dt.date.today().isoformat()
    L = [f"# Traffic report: {scope['site']}, {rng(tm['current'])}",
         "",
         f"Compared with {rng(tm['previous'])}. Prepared {today} by an AI agent (web analytics analyst), read-only: "
         "nothing was changed in any account. Time zone of the days: "
         f"{tc.get('quality', {}).get('property_timezone') or tc.get('timezone')}"
         + (" (Search Console: Pacific Time)." if search else "."),
         "",
         "## In short",
         "",
         "[ANALYST: two or three lines a busy owner reads first: the one move that matters, the likely why or "
         "\"not explained yet\", and one thing to do. Every number here must also be in a table below.]",
         "",
         f"## Site traffic ({tc['provider']})",
         "",
         f"Base: {tc['base']}.",
         ""]
    L += totals_table(tm) + [""]
    if tm.get("events"):
        L += ["## Leads and other agreed events", "",
              "The events the owner counts as leads (scope key_events), counted as events, both periods:", ""]
        L += table(["Event", "Before", "Now", "Change", "Verdict"],
                   [[e["name"], f(e["previous"]), f(e["current"]), ch(e["change"]), e["verdict"]] for e in tm["events"]])
        L += [""]
    L += ["## Where the change came from", ""] + drivers_block(tm, "visits")
    L += ["## This period's top lists", ""]
    L += top_block(tc, "sources", [("source", "Source"), ("medium", "Medium"), ("sessions", "Visits"),
                                   ("key_events", "Key events")], top, "Top sources")
    L += top_block(tc, "landing", [("page", "Landing page"), ("sessions", "Visits"), ("key_events", "Key events")],
                   top, "Top landing pages")
    L += top_block(tc, "pages", [("page", "Page"), ("pageviews", "Views"), ("users", "Visitors")], top, "Top pages")
    if search:
        L += [f"## Google Search ({sc['provider']}), {rng(sm['current'])}", "",
              f"Compared with {rng(sm['previous'])}." + ("" if sm["current"] == tm["current"] else
              " Search Console's own, earlier period, because its last days are not final yet."), "", f"Base: {sc['base']}. A separate count: never added to the site traffic above.", ""]
        L += totals_table(sm) + [""]
        L += top_block(sc, "queries", [("query", "Query"), ("clicks", "Clicks"), ("impressions", "Impressions"),
                                       ("ctr", "CTR"), ("position", "Position")], top, "Top queries")
        if not sc.get("queries"):
            L += ["**Top queries**: none named this period (Google leaves out rare, anonymised queries).", ""]
        L += top_block(sc, "pages", [("page", "Page"), ("clicks", "Clicks"), ("impressions", "Impressions"),
                                     ("ctr", "CTR"), ("position", "Position")], top, "Top pages in Google")
        L += drivers_block(sm, "clicks")
    if tm.get("cross"):
        x = tm["cross"]
        tp_, sp_ = x.get("traffic_periods"), x.get("search_periods")
        L += [f"## Side by side, not added ({rng(sp_[1])} against {rng(sp_[0])})" if sp_ else "## Side by side, not added", ""]
        own = tp_ and sp_ and tp_ != sp_
        L += table(["Count", "Before", "Now"],
                   [["Google organic visits in the site tool" + (f" ({rng(tp_[0])}, {rng(tp_[1])})" if own else ""),
                     f(x["traffic_google_organic_sessions"][0]), f(x["traffic_google_organic_sessions"][1])],
                    ["Clicks from Google in Search Console" + (f" ({rng(sp_[0])}, {rng(sp_[1])})" if own else ""),
                     f(x["search_console_clicks"][0]), f(x["search_console_clicks"][1])]])
        L += ["", f"Same direction: {'yes' if x['same_direction'] else 'no, worth a look'}. {x['note'][0].upper() + x['note'][1:]}.", ""]
    L += ["## What moved and the likely why", ""]
    whys = tm.get("why", []) + (sm.get("why", []) if search else [])
    if not whys:
        L += ["No headline number moved beyond the working thresholds "
              f"({tm['thresholds']['move_pct']}% on a base of at least {tm['thresholds']['min_base']}).", ""]
    for w in whys:
        L += [f"- **{w['move']}**. Where: {'; '.join(w['where']) or 'spread thin'}."]
        if w["likely"]:
            L += [f"  Likely: {'; '.join(w['likely'])}."]
        if w["unknown"]:
            L += ["  Not explained by the calendar we have."]
    ctx = tm.get("context", [])
    if ctx:
        L += ["", "Calendar entries in these weeks:", ""]
        L += [f"- {c.get('date') or (c.get('from') + ' to ' + c.get('to'))} ({c.get('kind')}): {c.get('note')}" for c in ctx]
    L += ["", "[ANALYST: your reading of the moves above, in plain words: what is real, what is noise or data, "
          "and how sure you are. Say \"unknown\" where it is.]", ""]
    L += ["## Data health and caveats", ""]
    flags = tm.get("flags", []) + (sm.get("flags", []) if search else [])
    L += [f"- Check: {fl['text']}." for fl in flags]
    notes = [scope.get("consent_note")] if scope.get("consent_note") else []
    for s in (tc, sc) if search else (tc,):
        q = s.get("quality", {})
        notes += [f"{s['provider']}: {n}" for n in q.get("notes", [])]
        notes.append(f"{s['provider']}: sampled: {'yes, share ' + str(q.get('sample_share')) if q.get('sampled') else 'no'}"
                     + (f"; thresholded: {'yes' if q.get('thresholded') else 'no'}" if s["provider"] == "ga4" else ""))
    notes.append("each tool counts its own base; numbers from different tools are shown side by side, never added")
    notes.append(f"verdicts use our working thresholds: a move counts at {tm['thresholds']['move_pct']}% or more on a "
                 f"base of at least {tm['thresholds']['min_base']}; smaller bases are \"too small\" to call")
    L += [f"- {n}." if not n.endswith(".") else f"- {n}" for n in notes]
    L += ["", "## Suggested next steps", "",
          "[ANALYST: one to three steps, each with who does it (owner, marketer, SEO, developer) and why. "
          "Anything that changes an account (a filter, a key event, an annotation) goes under the next heading.]",
          "", "### Changes that need your yes", "",
          "[ANALYST: each prepared change with where, what, why and how to undo it, or \"None this week.\"]", "",
          "## How these numbers were read", ""]
    for s in (tc, tp, sc, load(a.search_previous)) if search else (tc, tp):
        L += [f"- {s['source']} {s['provider']} {rng(s)}: {len(s['calls'])} read calls "
              f"({', '.join(c['what'] for c in s['calls'])}), pulled {s['pulled_at']}, access: {s.get('auth', 'n/a')}."]
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L).rstrip() + "\n")
    print(f"wrote {a.out}: fill the [ANALYST: ...] places, then run check-report.py {a.out}")


if __name__ == "__main__":
    main()
