#!/usr/bin/env python3
"""Prepare a sitemap submit for the owner's yes; run it only with that yes.

  submit_sitemap.py --site sc-domain:example.com --sitemap https://example.com/sitemap.xml --work work/
                    [--owner-yes "where and when the owner said yes"] [--checked "what the Sitemaps page shows"]

Without --owner-yes (the default) it only checks the sitemap answers 200 with XML and prints the exact call it
would make: PUT webmasters/v3/sites/<site>/sitemaps/<sitemap>, which needs the full `webmasters` scope.
With --owner-yes it makes that one call through the owner's service-account key file (GSC_CREDENTIALS_FILE);
the harnsy key proxy is read-only and would refuse it. The script asks for the full scope only for this call.

Outcome, written to work/actions.log (one JSON line per attempt, no secrets):
  done     Google answered 2xx.
  refused  Google answered 4xx; nothing changed. Read the reason, fix it, ask the owner again.
  unknown  5xx, a timeout or no answer: it may have worked. The script never repeats it; check the Sitemaps page
           in Search Console first and record it with --checked "<what it shows>"; until then a new attempt for
           the same sitemap is refused.
Submitting is not needed after every change: Google reads a known sitemap again on its own. Never submits pages to
the Google Indexing API, which is only for job-posting and livestream pages.
Python 3 standard library only, plus openssl for the key file.
"""
import argparse, datetime as dt, json, os, sys, urllib.error, urllib.parse, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gsc_client import Client, Refused, Unknown  # noqa: E402


def log(work, rec):
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, "actions.log"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True); ap.add_argument("--sitemap", required=True); ap.add_argument("--work", required=True)
    ap.add_argument("--owner-yes", default="", help="where and when the owner said yes; without it nothing is sent")
    ap.add_argument("--checked", default="", help="after an «unknown»: what the Sitemaps page in Search Console shows (sends nothing)")
    a = ap.parse_args()
    if "work" not in os.path.abspath(a.work).split(os.sep):
        sys.exit("error: --work must be a folder named work (or inside one)")
    if urllib.parse.urlsplit(a.sitemap).scheme != "https":
        sys.exit("error: the sitemap address must be https")
    logp = os.path.join(a.work, "actions.log")
    last = None
    if os.path.exists(logp):
        for line in open(logp, encoding="utf-8"):
            r = json.loads(line)
            if r.get("sitemap") == a.sitemap:  # the whole log, any day: an «unknown» stays open until checked
                last = r.get("result")
    if a.checked:
        log(a.work, {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "action": "checked after unknown",
                     "site": a.site, "sitemap": a.sitemap, "result": "checked", "detail": a.checked})
        print("recorded what the Sitemaps page shows; nothing was sent")
        return
    if last == "unknown":
        sys.exit("error: the last submit of this sitemap ended «unknown». Look at the Sitemaps page in Search Console, "
                 "then record it with --checked \"<what it shows>\"; if it was accepted, there is nothing to repeat.")
    try:
        req = urllib.request.Request(a.sitemap, headers={"User-Agent": "submit-sitemap/1.0 (check)"})
        with urllib.request.urlopen(req, timeout=60) as r:
            head = r.read(512)
            ok = r.status == 200 and (b"<urlset" in head or b"<sitemapindex" in head or b"<?xml" in head or head[:2] == b"\x1f\x8b")
    except (urllib.error.URLError, TimeoutError) as e:
        sys.exit(f"error: the sitemap does not answer ({e}); fix that first")
    if not ok:
        sys.exit("error: the sitemap does not look like sitemap XML; fix that first")
    path = f"sitemaps/{urllib.parse.quote(a.sitemap, safe='')}"
    if not a.owner_yes:
        print("prepared, not sent. The sitemap answers 200 with XML.")
        print(f"  call: PUT webmasters/v3/sites/{a.site}/{path}")
        print("  needs: the full webmasters scope, through the owner's key file (GSC_CREDENTIALS_FILE)")
        print("  ask the owner; with a yes run again with --owner-yes \"<where and when>\"")
        return
    cl = Client("file", write=True)
    rec = {"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "action": "sitemap submit",
           "site": a.site, "sitemap": a.sitemap, "owner_yes": a.owner_yes}
    try:
        cl.call("PUT", cl.site_path(a.site) + "/" + path)
        rec["result"] = "done"
        print("done: Google accepted the sitemap submit")
    except Refused as e:
        rec["result"], rec["detail"] = "refused", str(e)
        log(a.work, rec)
        sys.exit(f"refused (nothing changed): {e}")
    except Unknown as e:
        rec["result"], rec["detail"] = "unknown", str(e)
        log(a.work, rec)
        sys.exit(f"unknown: {e}. It may have worked: check the Sitemaps page in Search Console; do not repeat it")
    log(a.work, rec)


if __name__ == "__main__":
    main()
