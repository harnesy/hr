#!/usr/bin/env python3
"""Turn the plan check, the GA4 and Tag Manager findings and the page-check findings into one audit report.

  report.py draft --plan work/plan.json --out out/tracking-audit-2026-03-09.md work/ga4-findings-*.json \
                  work/gtm-findings-*.json work/page-findings-*.json
  report.py check out/tracking-audit-2026-03-09.md

draft writes the Markdown report (never over an existing file): what was checked and how (with the access used, and
DEMO marked), what was not checked, every finding by severity with its evidence and who fixes it, one section
per receiver (owner, developer, privacy specialist, marketer), the changes prepared for the owner's yes, and the
caveats. Two places are left for you to write (marked <!-- write: ... -->): the summary and the reading.
check fails while a «write» mark is left, when something looks like a key, a token or an e-mail, or when a
finding row has no evidence. Python 3 standard library only.
"""
import argparse, datetime as dt, json, os, re, sys

SEV = ["high", "medium", "low", "info"]
WHO_ORDER = ["owner", "developer", "privacy specialist", "marketer", "tracking specialist"]
SECRET_RE = re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY|ya29\.[A-Za-z0-9_-]{10,}|AIza[0-9A-Za-z_-]{20,}|\"private_key\"|Bearer\s+[A-Za-z0-9._-]{20,})")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def die(msg, code=2):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def cell(s):
    return str(s).replace("|", "/").replace("\n", " ")


def draft(a):
    plan = json.load(open(a.plan, encoding="utf-8"))
    if os.path.exists(a.out):
        die(f"{a.out} exists; never overwritten. Pick a new name.")
    if "out" not in os.path.abspath(a.out).split(os.sep):
        die("--out must be inside a folder named out")
    sources, findings, notes, passed = [], [], [], []
    for p in a.findings:
        d = json.load(open(p, encoding="utf-8"))
        area = d.get("area")
        if area == "ga4":
            sources.append(f"GA4 property {d.get('property')}: settings and {d.get('period')}, {d.get('access')}, read {d.get('read_at')}")
        elif area == "gtm":
            sources.append(f"Tag Manager {d.get('what')}, {d.get('access')}, read {d.get('read_at')}")
        elif area == "page":
            runs = d.get("runs") or []
            sb = {r.get("sandbox", "on") for r in runs}
            sources.append(f"page check: {len(runs)} page loads in a local headless browser ({', '.join(sorted({r['page'] + ' ' + r['consent'] for r in runs}))}); "
                           f"hits to the known analytics tools were answered inside the browser" + ("; browser sandbox " + "; ".join(sorted(sb)) if sb != {"on"} else ""))
        elif area == "plan":
            sources.append(f"tracking plan check (hash {d.get('hash')}): naming, reserved names, limits, consent and UTM rules")
        notes += d.get("notes") or []
        passed += d.get("passed") or []
        findings += d.get("findings") or []
    demo = any("DEMO" in s for s in sources) or any("DEMO" in f.get("evidence_kind", "") for f in findings)
    findings.sort(key=lambda f: (SEV.index(f.get("severity", "info")), f.get("area", ""), f.get("id", "")))
    approved = (plan.get("approved") or {}).get("at")
    areas = {json.load(open(p, encoding="utf-8")).get("area") for p in a.findings}
    not_checked = []
    if "gtm" not in areas:
        not_checked.append("Tag Manager: " + ("the plan names no container (the site's code loads the tags)." if not (plan.get("tools") or {}).get("gtm") else "no container read this time."))
    if "ga4" not in areas:
        not_checked.append("GA4 property settings and event data: not read this time.")
    if "page" not in areas:
        not_checked.append("Live pages: no page check this time.")
    not_checked += ["Server-side sends (a server container, Measurement Protocol, ad platforms' server APIs) leave no trace on the page: ask the developer whether any exist before calling an event missing.",
                    "Whether a hit reached GA4 and was counted: the page check stops hits on purpose; GA4's DebugView or Realtime with the owner shows arrival."]
    counts = ", ".join(f"{sum(1 for f in findings if f.get('severity') == s)} {s}" for s in SEV)
    L = [f"# Tracking audit: {plan.get('site')}", "",
         f"Date: {dt.date.today().isoformat()}. Tracking plan: {'approved ' + approved if approved else 'draft, not approved yet'}." + (" **Contains a DEMO part on made-up data (marked below).**" if demo else ""),
         "", "## Summary", "", "<!-- write: three to five plain sentences for the owner: what is wrong, what it does to the numbers, what to do first. -->", "",
         f"Findings: {counts}.", "",
         "## What was checked", ""] + [f"- {s}" for s in sources] + ["", "## Not checked", ""] + [f"- {s}" for s in not_checked]
    if notes:
        L += ["", "Notes from the reads:", ""] + [f"- {n}" for n in dict.fromkeys(notes)]
    if passed:
        L += ["", "## What works (observed)", ""] + [f"- {x}" for x in passed]
    L += ["", "## Findings", "", "| # | Severity | Finding | Evidence | How we know | Fix | Who |", "|---|---|---|---|---|---|---|"]
    for i, f in enumerate(findings, 1):
        f["n"] = i
        L.append(f"| {i} | {f.get('severity')} | {cell(f.get('title'))} | {cell(f.get('evidence'))} | {cell(f.get('evidence_kind'))} | {cell(f.get('fix'))} | {cell(f.get('who'))} |")
    L += ["", "## Reading", "", "<!-- write: which findings explain each other (e.g. a double page_view and a high views-per-session), what is most likely and what is unknown. Mark each claim observed, read from an API, reported by someone, or inferred. -->"]
    for who in WHO_ORDER:
        mine = [f for f in findings if f.get("who") == who and (f.get("severity") != "info" or who in ("owner", "privacy specialist"))]
        if not mine:
            continue
        title = {"owner": "For the owner (decisions and checks only you can do)", "developer": "For the developer (site code and tags)",
                 "privacy specialist": "For the privacy specialist (questions; we flag, we do not decide)", "marketer": "For the marketer (links and UTM)",
                 "tracking specialist": "For me (to redo)"}[who]
        L += ["", f"## {title}", ""] + [f"- #{f['n']} {f['title']}: {f['fix']}" for f in mine]
    ch = [f for f in findings if f.get("change")]
    L += ["", "## Changes prepared for your yes", ""]
    if ch:
        L += ["Nothing below is done yet. Tag Manager changes go into a new workspace draft that you review in Preview and publish yourself; GA4 changes are single settings. "
              "The exact calls and how to undo each are in the change set (draft-changes).", ""]
        L += [f"- #{f['n']}: {f['change'].get('op')} ({', '.join(f'{k} {v}' for k, v in f['change'].items() if k not in ('op', 'kind'))})" for f in ch]
    else:
        L.append("None this time.")
    L += ["", "## Caveats", "",
          "- A page check is one page load per page and consent state, in a fresh headless browser from this machine's location; consent banners that change by country may behave differently elsewhere.",
          "- GA4's data of the last one or two days may still change; key events count only from the day they were marked.",
          "- Thresholds marked «our working default» are ours, not Google's.",
          "- Consent and cookie questions are flagged for a lawyer or privacy specialist; this report decides none of them."]
    if demo:
        L.append("- The parts marked DEMO ran against a local test server with a made-up container: they show the method, not this site's state.")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"wrote {a.out}: {len(findings)} findings; now write the summary and the reading, then run check")


def check(a):
    t = open(a.report, encoding="utf-8").read()
    bad = []
    if "<!-- write:" in t:
        bad.append("a «write» mark is still there: write the summary and the reading")
    if SECRET_RE.search(t):
        bad.append("something looks like a key or token: remove it")
    if EMAIL_RE.search(t):
        bad.append("an e-mail address is in the report: remove it")
    for line in t.splitlines():
        if re.match(r"^\| \d+ \|", line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) < 7 or not cells[3] or not cells[4]:
                bad.append(f"finding without evidence: {line[:80]}")
    for b in bad:
        print(f"fix: {b}")
    print("ok" if not bad else f"{len(bad)} to fix")
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draft"); d.add_argument("--plan", required=True); d.add_argument("--out", required=True); d.add_argument("findings", nargs="+")
    c = sub.add_parser("check"); c.add_argument("report")
    a = ap.parse_args()
    draft(a) if a.cmd == "draft" else check(a)


if __name__ == "__main__":
    main()
