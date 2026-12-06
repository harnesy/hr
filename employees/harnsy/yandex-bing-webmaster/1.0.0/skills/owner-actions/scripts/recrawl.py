#!/usr/bin/env python3
"""Prepare Yandex recrawl requests for the owner's yes; send them only with that yes.

  recrawl.py --site https://example.com --urls FILE --work work/ --out out/ [--triage work/triage-DATE.json]
             [--max 10] [--reserve 2] [--plan work/recrawl-<time>.json --owner-yes "where and when the owner said yes"]
  recrawl.py --site https://example.com --work work/ --reconcile

--urls: lines "URL [YYYY-MM-DD]" (the date the page changed or the fix shipped). Reads (always): the site, the
recrawl quota and Yandex's recrawl tasks of the last 30 days. A page is left out when it is on another host, already
in Yandex's queue, already recrawled from a request of the last 30 days or requested by us before (in both cases
unless the date given is newer), or when the newest triage says a
recrawl will not help (it comes back on its own, or the exclusion is meant) or helps only after the page changed and
the date given is not after Yandex's judgement. While any page has an "unknown" request in the log (any day), the run
stops: --reconcile reads Yandex's task list and records whether the request arrived; it sends nothing.

The quota is Yandex's, per Moscow day: at most the remainder minus --reserve (our working default 2, left for the
owner's own requests) and --max a run (our working default 10).
Without --owner-yes it prints the exact requests, saves the list to work/recrawl-<time>.json and sends nothing. With
--plan <that file> --owner-yes it builds the list again and sends it, one by one, only if it is exactly the saved
list, through the write route (wm_client.py): a token file the owner placed, or a harnsy key that is not read-only.
Yandex's task list is read page by page to the end; --reconcile never records «absent» while it may be incomplete.
Outcome per page in work/recrawl.log: done (202, with the task id), refused (4xx: nothing changed; 409 means already
queued, 429 the quota is used up), unknown (5xx, timeout, no answer: it may have been queued; the run stops and
nothing is repeated). Python 3 standard library only. MIT licence (see LICENSE).
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wm_client import MSK, Client, Refused, Unknown, today_msk, ydate  # noqa: E402

NO_HELP = {"no": "a recrawl does not help: the page comes back on its own, or the exclusion is meant",
           "after-change": "helps only after the page itself changed"}


def safe(path, name):
    full = os.path.abspath(path)
    if name not in full.split(os.sep):
        sys.exit(f"error: --{name} must be a folder named {name} (or inside one)")
    os.makedirs(full, exist_ok=True)
    return full


def read_log(logp):
    st, rows = {}, []
    if os.path.exists(logp):
        for line in open(logp, encoding="utf-8"):
            r = json.loads(line)
            rows.append(r)
            u = r["url"]
            if r["result"] == "done":
                st[u] = {"state": "sent", "lastmod": r.get("lastmod"), "day": r["day"]}
            elif r["result"] == "unknown":
                st[u] = {"state": "unknown", "lastmod": r.get("lastmod"), "day": r["day"], "at": r["at"]}
            elif r["result"] == "reconciled-found":
                st[u] = {"state": "sent", "lastmod": r.get("lastmod"), "day": r["day"]}
            elif r["result"] == "reconciled-absent":
                st.pop(u, None)
    return st, rows


def read_tasks(rd, base, first, today, limit=100, max_pages=200):
    """Yandex's recrawl tasks from `first` to today, every page of the list. Returns (tasks, complete)."""
    tasks, offset = [], 0
    for _ in range(max_pages):
        rows = rd.call("GET", f"{base}/queue", {"date_from": f"{first}T00:00:00+03:00",
                                                "date_to": f"{today + dt.timedelta(days=1)}T00:00:00+03:00",
                                                "offset": offset, "limit": limit}).get("tasks", [])
        tasks += rows
        if len(rows) < limit:
            return tasks, True
        offset += len(rows)
    return tasks, False


def log(logp, rec):
    with open(logp, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True)
    ap.add_argument("--host-id", default="")
    ap.add_argument("--urls", default="")
    ap.add_argument("--triage", default="")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--max", type=int, default=10, help="our working default 10")
    ap.add_argument("--reserve", type=int, default=2, help="quota left for the owner; our working default 2")
    ap.add_argument("--owner-yes", default="")
    ap.add_argument("--plan", default="", help="the prepared work/recrawl-<time>.json the owner said yes to")
    ap.add_argument("--reconcile", action="store_true")
    a = ap.parse_args()
    work = safe(a.work, "work")
    logp = os.path.join(work, "recrawl.log")
    st, _ = read_log(logp)
    try:
        rd = Client("yandex")
        uid, host = rd.yandex_host(a.site, a.host_id or None)
        base = f"v4/user/{uid}/hosts/{host['host_id']}/recrawl"
        today = today_msk()
        quota = rd.call("GET", f"{base}/quota")
        first = today - dt.timedelta(days=30)
        for v in st.values():  # reach back to the oldest unknown request, so reconcile can find it
            if v["state"] == "unknown":
                first = min(first, dt.date.fromisoformat(v["day"]) - dt.timedelta(days=1))
        tasks, complete = read_tasks(rd, base, first, today)
    except Refused as e:
        sys.exit(f"refused while reading: {e}")
    except Unknown as e:
        sys.exit(f"no answer while reading: {e}; try later. Nothing was sent")
    now = dt.datetime.now(MSK)

    if a.reconcile:
        pending = {u: v for u, v in st.items() if v["state"] == "unknown"}
        if not pending:
            print("nothing to reconcile: no request has an unknown outcome")
            return
        for u, v in pending.items():
            at = dt.datetime.fromisoformat(v["at"]) - dt.timedelta(minutes=10)
            hit = [t for t in tasks if t.get("url") == u and (ydate(t.get("added_time")) or dt.date.min) >= at.date()]
            if not hit and not complete:
                print(f"{u}: not found, but Yandex's task list was not read to the end; it stays unknown. Try later")
                continue
            res = "reconciled-found" if hit else "reconciled-absent"
            log(logp, {"at": now.isoformat(timespec="seconds"), "day": today.isoformat(), "url": u, "lastmod": v.get("lastmod"),
                       "result": res, "detail": (f"in Yandex's queue, state {hit[0].get('state')}" if hit else
                                                 "not in Yandex's task list for the last 30 days")})
            print(f"{u}: {'found in the queue: it arrived' if hit else 'not in the queue: it did not arrive; it may be asked again with a yes'}")
        return

    if not a.urls:
        sys.exit("error: give --urls FILE (lines: URL [YYYY-MM-DD])")
    blocked = [u for u, v in st.items() if v["state"] == "unknown"]
    if blocked:
        sys.exit("refused: these requests ended unknown and are not reconciled yet: " + ", ".join(blocked[:10]) +
                 ". Run with --reconcile (it only reads Yandex's task list). Nothing was sent.")
    tri = {}
    tpath = a.triage or (sorted(glob.glob(os.path.join(work, "triage-*.json")))[-1:] or [""])[0]
    if tpath:
        for r in json.load(open(tpath, encoding="utf-8")).get("rows", []):
            if r["engine"] == "yandex":
                tri[r["url"]] = r
    queued = {t.get("url") for t in tasks if t.get("state") == "IN_PROGRESS"}
    done_on = {}
    for t in tasks:
        d = ydate(t.get("added_time"))
        if t.get("state") == "DONE" and d and d.isoformat() > done_on.get(t.get("url"), ""):
            done_on[t.get("url")] = d.isoformat()
    site_host = urllib.parse.urlsplit(a.site if "://" in a.site else "https://" + a.site).hostname
    plan, skipped = [], []
    for line in open(a.urls, encoding="utf-8"):
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        url = parts[0]
        lm = parts[1] if len(parts) > 1 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]) else None
        if urllib.parse.urlsplit(url).hostname != site_host:
            skipped.append((url, "another host"))
        elif url in queued:
            skipped.append((url, "already in Yandex's queue"))
        elif url in tri and tri[url]["recrawl"] == "no":
            skipped.append((url, f"{tri[url]['reason']}: {NO_HELP['no']}"))
        elif url in tri and tri[url]["recrawl"] == "after-change" and not (lm and lm > tri[url]["since"]):
            skipped.append((url, f"{tri[url]['reason']}: {NO_HELP['after-change']} (after {tri[url]['since']}; give the change date)"))
        elif url in done_on and not (lm and lm > done_on[url]):
            skipped.append((url, f"Yandex recrawled it after a request of {done_on[url]}; no newer change date given"))
        elif url in st and st[url]["state"] == "sent" and not (lm and (not st[url].get("lastmod") or lm > st[url]["lastmod"])):
            skipped.append((url, f"unchanged since requested on {st[url]['day']}"))
        elif url in {p["url"] for p in plan}:
            continue
        else:
            plan.append({"url": url, "lastmod": lm})
    remainder = quota.get("quota_remainder")
    room = max(0, (remainder or 0) - a.reserve)
    cap = min(a.max, room)
    if len(plan) > cap:
        skipped += [(p["url"], f"over today's room of {cap} (quota left {remainder}, reserve {a.reserve}, max {a.max})")
                    for p in plan[cap:]]
        plan = plan[:cap]
    print(f"quota {today} (Moscow day): {remainder} of {quota.get('daily_quota')} left; chosen {len(plan)}; left out {len(skipped)}")
    for u, why in skipped:
        print(f"  left out {u}: {why}")
    if not plan:
        print("nothing to request")
        return
    reqs = [f"POST https://api.webmaster.yandex.net/{base}/queue\n  {json.dumps({'url': p['url']})}" for p in plan]
    if not a.owner_yes:
        print("prepared, not sent. The exact requests:\n" + "\n".join(reqs))
        if a.out:
            out = safe(a.out, "out")
            p = os.path.join(out, f"recrawl-{now.strftime('%Y-%m-%d-%H%M%S')}.md")
            with open(p, "x", encoding="utf-8") as f:
                f.write(f"# Yandex recrawl requests, prepared ({today}, Moscow day)\n\nNot sent. Needs the owner's yes on the item.\n\n"
                        f"Quota left today: {remainder} of {quota.get('daily_quota')}; this uses {len(plan)}, keeps {a.reserve} for you.\n\n"
                        "| Page | Changed | Why |\n|---|---|---|\n" +
                        "\n".join(f"| {x['url']} | {x['lastmod'] or '-'} | "
                                  f"{(tri.get(x['url']) or {}).get('reason', 'new or changed page')} |" for x in plan) +
                        "\n\n```\n" + "\n".join(reqs) + "\n```\n\nLeft out:\n\n" +
                        "\n".join(f"- {u}: {why}" for u, why in skipped) + "\n")
            print(f"wrote {p}")
        pp = os.path.join(work, f"recrawl-{now.strftime('%Y-%m-%d-%H%M%S')}.json")
        with open(pp, "x", encoding="utf-8") as f:
            json.dump({"host_id": host["host_id"], "urls": plan}, f, ensure_ascii=False, indent=1)
        print(f"saved the list to {pp}")
        print(f"ask the owner; with a yes run the same command with --plan {pp} --owner-yes \"<where and when>\"")
        return
    if not a.plan:
        sys.exit("refused: --owner-yes needs --plan <the prepared work/recrawl-<time>.json the owner said yes to>; "
                 "nothing was sent")
    try:
        agreed = json.load(open(a.plan, encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"refused: cannot read --plan {a.plan} ({e}); nothing was sent")
    if agreed.get("host_id") != host["host_id"] or agreed.get("urls") != plan:
        sys.exit("refused: the list built now differs from the prepared list the owner said yes to (pages, dates, "
                 "queue or quota changed since). Prepare again and ask again; nothing was sent")
    try:
        wr = Client("yandex", write=True)
    except Refused as e:
        sys.exit(f"{e}")
    print(f"write route: {wr.describe()}")
    for p in plan:
        rec = {"at": dt.datetime.now(MSK).isoformat(timespec="seconds"), "day": today.isoformat(), "url": p["url"],
               "lastmod": p["lastmod"], "owner_yes": a.owner_yes, "plan": os.path.basename(a.plan)}
        try:
            ans = wr.call("POST", f"{base}/queue", body={"url": p["url"]})
            rec.update(result="done", detail=f"task {ans.get('task_id')}, quota left {ans.get('quota_remainder')}")
            log(logp, rec)
            print(f"done: {p['url']} ({rec['detail']})")
        except Refused as e:
            rec.update(result="refused", detail=str(e))
            log(logp, rec)
            print(f"refused (nothing changed): {p['url']}: {e}")
            if e.status in (429, 401, 403) or e.code in ("QUOTA_EXCEEDED", "key_write_refused"):
                sys.exit("stopped: the rest were not sent")
        except Unknown as e:
            rec.update(result="unknown", detail=str(e))
            log(logp, rec)
            sys.exit(f"unknown: {p['url']}: {e}. It may have been queued. Stopped; the rest were not sent. "
                     "Run --reconcile before anything else")


if __name__ == "__main__":
    main()
