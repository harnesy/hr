#!/usr/bin/env python3
"""Write, check and date a traffic report's scope file (scope.json). No network, no keys.

  scope.py init   --out work/scope.json            write a scope template to fill in with the owner
  scope.py check  work/scope.json                  check it; prints "ok" or what to fix
  scope.py period work/scope.json [--today YYYY-MM-DD] [--from YYYY-MM-DD --to YYYY-MM-DD]
                                                   print the report period and the period it is compared with (JSON)

The scope says what the report covers: the site, the owner's time zone, the cadence, which provider answers
for traffic (ga4, plausible, umami, metrica, or a CSV export) and for search (gsc), which events count as leads,
how many top rows to show, and the working thresholds the movers step uses. `init` writes a filled-in example.

Periods: weekly = the last complete week (week start from the scope) against the week before it; daily =
yesterday against the same weekday one week earlier (a Monday is compared with a Monday). --from/--to give a
custom period, compared with the same number of days right before it. "Today" is taken in the scope's time zone;
for search it is taken in America/Los_Angeles, because Search Console days are Pacific time days.
With a search provider it also prints search_current and search_previous: weekly, the last full week ending at
least thresholds.search_lag_days (our working default 3) days ago and the week before it; daily, the day that many
days ago against the same weekday a week earlier. Search Console has not got those days final yet.

Writes only under a work/ or out/ folder and never over an existing file.
Python 3.9+ standard library only. MIT licence (see LICENSE).
"""
import argparse, datetime as dt, json, os, sys

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None

TRAFFIC = ("ga4", "plausible", "umami", "metrica", "csv")
SEARCH = ("gsc",)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

TEMPLATE = {
    "site": "example.com",
    "owner": "the person who receives the report",
    "timezone": "Europe/Berlin",
    "cadence": "weekly",
    "week_starts": "monday",
    "traffic": {"provider": "ga4", "property": "123456789", "key_name": "web-analytics"},
    "search": {"provider": "gsc", "site": "sc-domain:example.com", "key_name": "google-search-console"},
    "key_events": ["generate_lead", "sign_up"],
    "own_hosts": ["example.com", "www.example.com"],
    "top_n": 5,
    "thresholds": {"min_base": 30, "move_pct": 20, "share_pp": 5, "search_lag_days": 3},
    "context_file": "work/context.json",
    "consent_note": "",
}


def die(msg, code=2):
    print("error: " + msg, file=sys.stderr)
    sys.exit(code)


def safe_out(path):
    p = os.path.abspath(path)
    if not any(part in ("work", "out") for part in p.split(os.sep)[:-1]):
        die(f"{path}: writes only under a work/ or out/ folder")
    if os.path.exists(p):
        die(f"{path} exists: pick a new name; this script never overwrites a file")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        die(f"cannot read {path}: {e}")


def problems(s):
    out = []
    if not isinstance(s.get("site"), str) or not s["site"].strip():
        out.append("site: the site's host name, e.g. example.com")
    tz = s.get("timezone")
    if not isinstance(tz, str):
        out.append("timezone: an IANA name such as Europe/Berlin (use the analytics property's own time zone)")
    elif ZoneInfo is not None:
        try:
            ZoneInfo(tz)
        except Exception:
            out.append(f"timezone: {tz!r} is not an IANA time zone name")
    if s.get("cadence") not in ("weekly", "daily"):
        out.append("cadence: weekly or daily")
    if s.get("cadence") == "weekly" and s.get("week_starts", "monday") not in WEEKDAYS:
        out.append("week_starts: a weekday name in lower case, e.g. monday")
    t = s.get("traffic")
    if not isinstance(t, dict) or t.get("provider") not in TRAFFIC:
        out.append(f"traffic.provider: one of {', '.join(TRAFFIC)}")
    else:
        need = {"ga4": ["property"], "plausible": ["site_id"], "umami": ["website_id", "base_url"],
                "metrica": ["counter"], "csv": ["folder", "label"]}[t["provider"]]
        out += [f"traffic.{k}: required for {t['provider']}" for k in need if not t.get(k)]
        if t["provider"] == "ga4" and not str(t.get("property", "")).isdigit():
            out.append("traffic.property: the GA4 property id, digits only (not the G- measurement id)")
    q = s.get("search")
    if q is not None:
        if not isinstance(q, dict) or q.get("provider") not in SEARCH:
            out.append("search.provider: gsc (or leave search out)")
        elif not str(q.get("site", "")).startswith(("sc-domain:", "https://")):
            out.append("search.site: sc-domain:example.com (a domain property) or the URL property's https:// address")
    ke = s.get("key_events", [])
    if not isinstance(ke, list) or not all(isinstance(x, str) and x for x in ke):
        out.append("key_events: a list of event (or goal) names that count as leads; [] means none agreed yet")
    n = s.get("top_n", 5)
    if not isinstance(n, int) or not 1 <= n <= 25:
        out.append("top_n: 1..25")
    th = s.get("thresholds", {})
    for k in ("min_base", "move_pct", "share_pp", "search_lag_days"):
        if k in th and not isinstance(th[k], (int, float)):
            out.append(f"thresholds.{k}: a number")
    return out


def today_in(tz):
    if ZoneInfo is None:
        return dt.date.today()
    return dt.datetime.now(ZoneInfo(tz)).date()


def parse_day(v, name):
    try:
        return dt.date.fromisoformat(v)
    except (TypeError, ValueError):
        die(f"{name}: want YYYY-MM-DD, got {v!r}")


GSC_TZ = "America/Los_Angeles"  # Search Console counts its days in Pacific time


def period(s, today, frm=None, to=None, search_today=None):
    notes = []
    if frm or to:
        a, b = parse_day(frm, "--from"), parse_day(to, "--to")
        if b < a:
            die("--to is before --from")
        n = (b - a).days + 1
        cur, prev = (a, b), (a - dt.timedelta(days=n), a - dt.timedelta(days=1))
        if b >= today:
            notes.append("the period includes today or later: its numbers are not final")
    elif s["cadence"] == "daily":
        y = today - dt.timedelta(days=1)
        cur, prev = (y, y), (y - dt.timedelta(days=7), y - dt.timedelta(days=7))
        notes.append("daily: compared with the same weekday one week earlier")
    else:
        start = WEEKDAYS.index(s.get("week_starts", "monday"))
        back = (today.weekday() - start) % 7  # days since this week's start
        this_start = today - dt.timedelta(days=back)
        a = this_start - dt.timedelta(days=7)
        cur = (a, a + dt.timedelta(days=6))
        prev = (a - dt.timedelta(days=7), a - dt.timedelta(days=1))
    fmt = lambda r: {"from": r[0].isoformat(), "to": r[1].isoformat(), "days": (r[1] - r[0]).days + 1}
    out = {"today": today.isoformat(), "timezone": s["timezone"], "current": fmt(cur), "previous": fmt(prev)}
    if s.get("search"):
        lag = int(s.get("thresholds", {}).get("search_lag_days", 3))
        st = search_today or today  # today in Search Console's own days (Pacific time)
        cutoff = st - dt.timedelta(days=lag)  # the last day that is final in Search Console
        out["search_today"], out["search_timezone"] = st.isoformat(), GSC_TZ
        if frm or to:
            scur, sprev = cur, prev
            if cur[1] > cutoff:
                notes.append(f"search: {cur[1].isoformat()} is inside Search Console's {lag}-day delay; pick a period "
                             f"ending on {cutoff.isoformat()} or earlier for search")
        elif s["cadence"] == "daily":
            scur, sprev = (cutoff, cutoff), (cutoff - dt.timedelta(days=7), cutoff - dt.timedelta(days=7))
        else:
            start = WEEKDAYS.index(s.get("week_starts", "monday"))
            ws = cutoff - dt.timedelta(days=(cutoff.weekday() - start) % 7)  # start of the week holding the cutoff
            if ws + dt.timedelta(days=6) > cutoff:
                ws -= dt.timedelta(days=7)  # that week is not final yet: take the week before
            scur, sprev = (ws, ws + dt.timedelta(days=6)), (ws - dt.timedelta(days=7), ws - dt.timedelta(days=1))
        out["search_current"], out["search_previous"] = fmt(scur), fmt(sprev)
        notes.append(f"search uses its own period, ending at least {lag} days back (Search Console delay; our working "
                     f"default {lag} days): days not final yet are missing, not small")
    out["notes"] = notes
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--out", required=True)
    c = sub.add_parser("check"); c.add_argument("scope")
    p = sub.add_parser("period"); p.add_argument("scope"); p.add_argument("--today")
    p.add_argument("--from", dest="frm"); p.add_argument("--to")
    a = ap.parse_args()
    if a.cmd == "init":
        out = safe_out(a.out)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(TEMPLATE, fh, indent=2); fh.write("\n")
        print(f"wrote {a.out}: fill it in with the owner, then run: scope.py check {a.out}")
        return
    s = load(a.scope)
    bad = problems(s)
    if a.cmd == "check":
        if bad:
            print("fix:\n  " + "\n  ".join(bad))
            sys.exit(1)
        if not s.get("key_events"):
            print("note: no key events agreed: the report will show traffic but no leads")
        print(f"ok: {s['site']}, {s['cadence']}, traffic from {s['traffic']['provider']}"
              + (f", search from {s['search']['provider']}" if s.get("search") else ", no search provider"))
        return
    if bad:
        die("scope has problems; run: scope.py check " + a.scope)
    today = parse_day(a.today, "--today") if a.today else today_in(s["timezone"])
    search_today = today if a.today else today_in(GSC_TZ)  # --today stands for both calendars
    if bool(a.frm) != bool(a.to):
        die("give both --from and --to, or neither")
    print(json.dumps(period(s, today, a.frm, a.to, search_today), indent=2))


if __name__ == "__main__":
    main()
