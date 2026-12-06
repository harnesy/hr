#!/usr/bin/env python3
"""Prepare an IndexNow notice of changed pages for the owner's yes; send it only with that yes.

  indexnow.py --site https://example.com --key-location https://example.com/<key>.txt --work work/ --out out/
              (--sitemap https://example.com/sitemap.xml | --sitemap-file FILE | --changes FILE)
              [--engine yandex|bing] [--max 100] [--daily-cap 1000]
              [--plan work/indexnow-<time>.json --owner-yes "where and when the owner said yes"]
  indexnow.py --site ... --key-location ... --work work/ --checked received|absent --note "what the owner saw"

IndexNow tells the participating search engines (Yandex, Bing and others; one engine shares a notice with the rest)
that pages were added, changed or deleted. The owner places the key file at the site root first; its name is the
key and its content is the key. The key is public by design, so it appears in the request.

Which pages: from a Sitemap file, the pages whose lastmod is on or after --since (default: the last day a notice was
sent; when that notice left pages over its cap, the earlier of its own since and those pages' dates, so they are
kept for the next notice; 7 days back on the first run, our working default; a page without lastmod is left out), or
from a changes
file with lines "URL [YYYY-MM-DD]". A page is also left out when it is on another host or outside the key file's
folder, or when it is unchanged since it was last sent: its date is not newer than the date sent then (a page with
no date that was sent before is left out). The whole run stops while any chosen page has an "unknown" send in the log, on any day: record what the owner saw first
with --checked. At most --max pages a run (our working default 100) and --daily-cap a UTC day (our working default
1000; IndexNow publishes no daily number; one notice may hold up to 10,000).

Without --owner-yes it checks the key file (the site's own public file), prints the exact request and saves the
list to work/indexnow-<time>.json, sending nothing. With --plan <that file> --owner-yes it builds the list again and
sends it only if it is exactly the saved list and the key file checks out; anything changed since is refused.
Outcome in work/indexnow.log (one JSON line per attempt): done (200 received; 202 received, key check pending),
refused (4xx: nothing changed), unknown (5xx, timeout, no answer: it may have arrived; never repeated).
Python 3 standard library only. MIT licence (see LICENSE).
"""
import argparse
import datetime as dt
import gzip
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ENDPOINTS = {"yandex": "https://yandex.com/indexnow", "bing": "https://www.bing.com/indexnow"}
MEANING = {400: "bad request (format)", 403: "key not valid: the key file is missing or does not hold the key",
           422: "pages not on this host, or the key does not match the protocol's format",
           429: "too many requests: the engine sees this as too frequent; wait before the next notice"}
MAX_SITEMAP = 50 * 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def safe(path, name):
    full = os.path.abspath(path)
    if name not in full.split(os.sep):
        sys.exit(f"error: --{name} must be a folder named {name} (or inside one)")
    os.makedirs(full, exist_ok=True)
    return full


def fetch(url, limit=MAX_SITEMAP):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("only https addresses are read")
    req = urllib.request.Request(url, headers={"User-Agent": "indexnow-prepare/1.0 (reads the site's own public file)"})
    with OPENER.open(req, timeout=30) as r:
        if r.status != 200:
            raise ValueError(f"answered {r.status}")
        raw = r.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("larger than 50 MB")
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.GzipFile(fileobj=__import__("io").BytesIO(raw)).read(limit + 1)
        if len(raw) > limit:
            raise ValueError("larger than 50 MB unpacked")
    return raw


def parse_sitemap(raw, host, depth=0):
    out = []
    root = ET.fromstring(raw)
    tag = root.tag.split("}")[-1]
    ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
    if tag == "sitemapindex":
        if depth:
            return out
        for sm in root.findall(f"{ns}sitemap")[:50]:
            loc = (sm.findtext(f"{ns}loc") or "").strip()
            if urllib.parse.urlsplit(loc).hostname == host:
                out += parse_sitemap(fetch(loc), host, depth + 1)
        return out
    for u in root.findall(f"{ns}url"):
        loc = (u.findtext(f"{ns}loc") or "").strip()
        lm = (u.findtext(f"{ns}lastmod") or "").strip()[:10] or None
        if loc:
            out.append((loc, lm))
    return out


def read_changes(path):
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        lm = parts[1] if len(parts) > 1 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[1]) else None
        out.append((parts[0], lm))
    return out


def state(logp):
    """url -> {"state": sent|unknown, "lastmod", "day"} from the whole log, any day."""
    st = {}
    if not os.path.exists(logp):
        return st
    for line in open(logp, encoding="utf-8"):
        r = json.loads(line)
        for u in r.get("urls", []):
            if r["result"] == "done":
                st[u["url"]] = {"state": "sent", "lastmod": u.get("lastmod"), "day": r["day"]}
            elif r["result"] == "unknown":
                st[u["url"]] = {"state": "unknown", "lastmod": u.get("lastmod"), "day": r["day"]}
            elif r["result"] == "checked-received" and st.get(u["url"], {}).get("state") == "unknown":
                st[u["url"]]["state"] = "sent"
            elif r["result"] == "checked-absent" and st.get(u["url"], {}).get("state") == "unknown":
                st.pop(u["url"], None)
    return st


def sent_on(logp, day):
    n = 0
    if os.path.exists(logp):
        for line in open(logp, encoding="utf-8"):
            r = json.loads(line)
            if r.get("day") == day and r["result"] in ("done", "unknown"):
                n += len(r.get("urls", []))
    return n


def default_since(logp):
    """From the last notice that went out: its day, or, when it left pages over its cap, the earlier of its own since
    and those pages' dates, so those pages are not lost."""
    last = None
    if os.path.exists(logp):
        for line in open(logp, encoding="utf-8"):
            r = json.loads(line)
            if r.get("result") == "done":
                last = r
    if not last:
        return ""
    over = [p.get("lastmod") for p in last.get("over_cap") or [] if p.get("lastmod")]
    if last.get("over_cap"):
        return min([d for d in [last.get("since")] + over if d] or [last["day"]])
    return last["day"]


def log(logp, rec):
    with open(logp, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True)
    ap.add_argument("--key-location", required=True, help="https address of the key file the owner placed")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", default="")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--sitemap", default="")
    src.add_argument("--sitemap-file", default="")
    src.add_argument("--changes", default="")
    ap.add_argument("--since", default="", help="Sitemap pages changed on or after this date; default: the last sent day")
    ap.add_argument("--engine", choices=sorted(ENDPOINTS), default="yandex")
    ap.add_argument("--max", type=int, default=100, help="pages a run; our working default 100")
    ap.add_argument("--daily-cap", type=int, default=1000, help="pages a UTC day; our working default 1000")
    ap.add_argument("--owner-yes", default="")
    ap.add_argument("--plan", default="", help="the prepared work/indexnow-<time>.json the owner said yes to")
    ap.add_argument("--checked", choices=["received", "absent"], help="after an unknown: what the owner saw")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    work = safe(a.work, "work")
    logp = os.path.join(work, "indexnow.log")
    site = urllib.parse.urlsplit(a.site if "://" in a.site else "https://" + a.site)
    host = (site.hostname or "").lower()
    kl = urllib.parse.urlsplit(a.key_location)
    key = os.path.basename(kl.path)[:-4] if kl.path.endswith(".txt") else ""
    if kl.scheme != "https" or (kl.hostname or "").lower() != host:
        sys.exit("error: --key-location must be an https address on the site's own host")
    if not re.fullmatch(r"[A-Za-z0-9-]{8,128}", key):
        sys.exit("error: the key file's name must be the key: 8 to 128 letters, digits or dashes, then .txt")
    key_dir = os.path.dirname(kl.path).rstrip("/") + "/"
    st = state(logp)
    today = now_utc().date().isoformat()

    if a.checked:
        pending = [{"url": u, "lastmod": v.get("lastmod")} for u, v in st.items() if v["state"] == "unknown"]
        if not pending:
            sys.exit("nothing to record: no page has an unknown send")
        log(logp, {"at": now_utc().isoformat(timespec="seconds"), "day": today, "result": f"checked-{a.checked}",
                   "urls": pending, "note": a.note})
        print(f"recorded '{a.checked}' for {len(pending)} page(s); nothing was sent")
        return

    if a.sitemap:
        try:
            cands = parse_sitemap(fetch(a.sitemap), host)
        except (ValueError, urllib.error.URLError, OSError, ET.ParseError) as e:
            sys.exit(f"error: cannot read the Sitemap file {a.sitemap}: {e}")
    elif a.sitemap_file:
        cands = parse_sitemap(open(a.sitemap_file, "rb").read(), host)
    elif a.changes:
        cands = read_changes(a.changes)
    else:
        sys.exit("error: give --sitemap, --sitemap-file or --changes")

    from_sitemap = bool(a.sitemap or a.sitemap_file)
    since = a.since or default_since(logp) or (now_utc().date() - dt.timedelta(days=7)).isoformat()
    plan, skipped, blocked, seen = [], [], [], set()
    for url, lm in cands:
        if url in seen:
            continue
        seen.add(url)
        u = urllib.parse.urlsplit(url)
        if (u.hostname or "").lower() != host:
            skipped.append((url, "another host"))
            continue
        if not (u.path or "/").startswith(key_dir):
            skipped.append((url, "outside the key file's folder"))
            continue
        s = st.get(url)
        if from_sitemap and not lm:
            skipped.append((url, "no lastmod in the Sitemap: name it in a --changes file if it changed"))
            continue
        if from_sitemap and lm < since and not (s and s["state"] == "unknown"):
            skipped.append((url, f"not changed since {since}"))
            continue
        if s and s["state"] == "unknown":
            blocked.append(url)
            continue
        if s and s["state"] == "sent" and not (lm and (not s.get("lastmod") or lm > s["lastmod"])):
            skipped.append((url, f"unchanged since sent on {s['day']}"))
            continue
        plan.append({"url": url, "lastmod": lm})
    if blocked:
        print("refused: a send of these pages ended unknown and was not checked yet:")
        for b in blocked[:20]:
            print("  " + b)
        sys.exit("Ask the owner to look in Bing Webmaster Tools (IndexNow page) or Yandex Webmaster, then run with "
                 "--checked received|absent --note \"<what they saw>\". Nothing was sent.")
    room = max(0, a.daily_cap - sent_on(logp, today))
    cap = min(a.max, room, 10000)
    if len(plan) > cap:
        skipped += [(p["url"], f"over this run's cap of {cap} (our working default); kept for the next notice")
                    for p in plan[cap:]]
        over_cap = plan[cap:]
        plan = plan[:cap]
    else:
        over_cap = []

    body = {"host": host, "key": key, "keyLocation": a.key_location, "urlList": [p["url"] for p in plan]}
    try:
        got = fetch(a.key_location, limit=1024).decode("utf-8", "replace").strip()
        key_ok, key_note = got == key, ("the key file holds the key" if got == key else "the key file does not hold the key")
    except (ValueError, urllib.error.URLError, OSError) as e:
        key_ok, key_note = False, f"the key file could not be read ({e})"

    print(f"pages chosen: {len(plan)}; left out: {len(skipped)}; key file: {key_note}")
    for url, why in skipped[:15]:
        print(f"  left out {url}: {why}")
    if not plan:
        print("nothing to send: no page changed since it was last sent")
        return
    request = f"POST {ENDPOINTS[a.engine]}\nContent-Type: application/json; charset=utf-8\n\n" + json.dumps(body, indent=1)
    saved = {"engine": a.engine, "host": host, "key_location": a.key_location, "since": since, "urls": plan,
             "over_cap": over_cap}
    if not a.owner_yes:
        print("prepared, not sent. The exact request:\n" + request)
        pp = os.path.join(work, f"indexnow-{now_utc().strftime('%Y-%m-%d-%H%M%S')}.json")
        with open(pp, "x", encoding="utf-8") as f:
            json.dump(saved, f, ensure_ascii=False, indent=1)
        print(f"saved the list to {pp}")
        if a.out:
            out = safe(a.out, "out")
            p = os.path.join(out, f"indexnow-{now_utc().strftime('%Y-%m-%d-%H%M%S')}.md")
            with open(p, "x", encoding="utf-8") as f:
                f.write(f"# IndexNow notice, prepared ({today})\n\nNot sent. Needs the owner's yes on the item.\n\n"
                        f"- Pages: {len(plan)} (left out: {len(skipped)})\n- Key file: {key_note}\n"
                        f"- Engine: {a.engine}; it shares the notice with the other IndexNow engines.\n\n"
                        "```\n" + request + "\n```\n\n| Page | Date |\n|---|---|\n" +
                        "\n".join(f"| {x['url']} | {x['lastmod'] or '-'} |" for x in plan) + "\n")
            print(f"wrote {p}")
        print(f"ask the owner; with a yes run the same command with --plan {pp} --owner-yes \"<where and when>\"")
        return
    if not a.plan:
        sys.exit("refused: --owner-yes needs --plan <the prepared work/indexnow-<time>.json the owner said yes to>; "
                 "nothing was sent")
    try:
        agreed = json.load(open(a.plan, encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"refused: cannot read --plan {a.plan} ({e}); nothing was sent")
    if any(agreed.get(k) != saved[k] for k in ("engine", "host", "key_location", "urls")):
        sys.exit("refused: the list built now differs from the prepared list the owner said yes to (pages, dates, "
                 "engine or key file changed since). Prepare again and ask again; nothing was sent")
    if not key_ok:
        sys.exit(f"refused: {key_note}. The owner places the key file first; nothing was sent")
    rec = {"at": now_utc().isoformat(timespec="seconds"), "day": today, "engine": a.engine, "owner_yes": a.owner_yes,
           "plan": os.path.basename(a.plan), "since": since, "urls": plan, "over_cap": over_cap}
    req = urllib.request.Request(ENDPOINTS[a.engine], data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with OPENER.open(req, timeout=60) as r:
            status = r.status
    except urllib.error.HTTPError as e:
        status = e.code
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        rec.update(result="unknown", detail=f"no answer: {e}")
        log(logp, rec)
        sys.exit(f"unknown: no answer ({e}). It may have arrived. Do not send again; ask the owner to check, then --checked")
    if status in (200, 202):
        rec.update(result="done", status=status, detail="received" if status == 200 else "received, key check pending")
        log(logp, rec)
        print(f"done: {rec['detail']} ({status}); {len(plan)} page(s). A received notice is not a promise to index.")
    elif 300 <= status < 500:
        rec.update(result="refused", status=status, detail=MEANING.get(status, "refused"))
        log(logp, rec)
        sys.exit(f"refused ({status}): {rec['detail']}; nothing changed")
    else:
        rec.update(result="unknown", status=status, detail="server error")
        log(logp, rec)
        sys.exit(f"unknown ({status}): it may have arrived. Do not send again; ask the owner to check, then --checked")


if __name__ == "__main__":
    main()
