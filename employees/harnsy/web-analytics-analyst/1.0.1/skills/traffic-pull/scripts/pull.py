#!/usr/bin/env python3
"""Read traffic and search numbers for one period, read-only, into a provider-neutral snapshot (JSON).

  pull.py check  --scope work/scope.json [--env-file FILE]
          read-only access check: can we read, in which time zone, which key events exist, what the account may do
  pull.py fetch  --scope work/scope.json --source traffic|search --from YYYY-MM-DD --to YYYY-MM-DD --out work/<name>.json
          [--env-file FILE]
          one snapshot of one period from one provider

Providers (scope.json "traffic".provider / "search".provider):
  ga4        Google Analytics 4 Data API (runReport) and Admin API (key events list). Scope analytics.readonly.
  gsc        Google Search Console Search Analytics (searchAnalytics/query, sites list). Scope webmasters.readonly.
  plausible  Plausible Stats API v2 (POST /api/v2/query). Built from public docs; not yet run against a live site.
  umami      Umami API (websites/<id>/stats, pageviews, metrics). Built from public docs; not yet run against a live site.
  metrica    Yandex Metrica Reporting API (stat/v1/data). Built from public docs; not yet run against a live site.
  csv        Exports from any other tool (Cloudflare Web Analytics, Matomo, a spreadsheet): a folder with daily.csv and
             optionally sources.csv, pages.csv, events.csv, totals.csv (headers are listed in SKILL.md). No network.

Credentials, first that is set wins; nothing secret is ever printed or written:
  1. harnsy key proxy: the scope names a key ("key_name") and harnsy set HARNSY_AGENT_ADDR and HARNSY_PROXY_TOKEN
     for this seat. Calls go to harnsy's local address <HARNSY_AGENT_ADDR>/proxy/<key>/<path> and harnsy adds the key; the agent
     never sees it.
  2. A token in the environment: GOOGLE_ACCESS_TOKEN (ga4, gsc), PLAUSIBLE_API_KEY, UMAMI_API_KEY (Umami Cloud) or
     UMAMI_TOKEN (self-hosted), METRICA_TOKEN.
  3. Google only: GOOGLE_APPLICATION_CREDENTIALS, the path of a service-account JSON file the hirer keeps outside
     the project. A one-hour token is minted for the read-only scope alone (needs the openssl command).
  --env-file reads KEY=VALUE lines from a file outside the project (values already in the environment win).

Network: only the provider named in the scope (and Google's token endpoint for route 3). Only read calls are made:
GET, and the POST report queries the providers define as reads. A 4xx answer is "refused" (exit 4: fix access or the
request, do not retry blindly); a 5xx or no answer is "unknown" (exit 5: a read, safe to run again later).
Writes only under a work/ or out/ folder, never over an existing file.
Python 3.9+ standard library only (plus openssl for route 3). MIT licence (see LICENSE).
"""
import argparse, base64, csv, datetime as dt, ipaddress, json, os, socket, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request

SECRET_ENV = ("GOOGLE_ACCESS_TOKEN", "PLAUSIBLE_API_KEY", "UMAMI_API_KEY", "UMAMI_TOKEN", "METRICA_TOKEN",
              "HARNSY_PROXY_TOKEN")
SCOPES = {"ga4": "https://www.googleapis.com/auth/analytics.readonly",
          "gsc": "https://www.googleapis.com/auth/webmasters.readonly"}
GA4_DATA = "https://analyticsdata.googleapis.com"
GA4_ADMIN = "https://analyticsadmin.googleapis.com"
GSC = "https://www.googleapis.com"
BASES = {
    "ga4": "GA4: visitors whose browser ran the tag (and, with a consent banner, who accepted it)",
    "gsc": "Google Search Console: Google web search only (clicks and impressions, not visits)",
    "plausible": "Plausible: visitors whose browser ran its script",
    "umami": "Umami: visitors whose browser ran its script",
    "metrica": "Yandex Metrica: visitors whose browser ran the tag (and accepted it where asked)",
    "csv": "export from another tool (see its label)",
}
_TOKENS = {}
SECRETS = []  # values minted at run time, redacted from every message


def redact(msg):
    for k in SECRET_ENV:
        if len(os.environ.get(k) or "") >= 8:  # shorter values are not real secrets and would garble the text
            msg = msg.replace(os.environ[k], "<redacted>")
    for v in SECRETS:
        msg = msg.replace(v, "<redacted>")
    return msg


def die(msg, code=2):
    print("error: " + redact(str(msg)), file=sys.stderr)
    sys.exit(code)


def load_env_file(path):
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip('"').strip("'"))


def safe_out(path, inputs):
    p = os.path.abspath(path)
    if not any(part in ("work", "out") for part in p.split(os.sep)[:-1]):
        die(f"{path}: writes only under a work/ or out/ folder")
    if any(os.path.abspath(i) == p for i in inputs if i):
        die(f"{path} is an input of this run: pick another name")
    if os.path.exists(p):
        die(f"{path} exists: pick a new name; this script never overwrites a file")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    return p


def is_local(url):
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost" or host.endswith(".local"):
        return True
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(host, None)}
    except OSError:
        return False
    return all(ipaddress.ip_address(a.split("%")[0]).is_private or ipaddress.ip_address(a.split("%")[0]).is_loopback
               for a in addrs)


# ---------- HTTP ----------

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # never follow a redirect with credentials attached


OPENER = urllib.request.build_opener(_NoRedirect)


def http(method, url, headers, body=None, what=""):
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        headers = {"Content-Type": "application/json", **headers}
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with OPENER.open(req, timeout=120) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read()[:600].decode("utf-8", "replace")
        try:
            j = json.loads(detail)
            err = j.get("error", j)
            detail = (err.get("status", "") + " " + err.get("message", "")).strip() if isinstance(err, dict) else str(err)
        except ValueError:
            pass
        kind = "refused" if 400 <= e.code < 500 else "unknown"
        die(f"{what or url.split('?')[0]}: {kind}, HTTP {e.code}: {detail[:300]}", 4 if kind == "refused" else 5)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        die(f"{what or url.split('?')[0]}: unknown, no answer ({getattr(e, 'reason', e)})", 5)
    try:
        return json.loads(raw)
    except ValueError:
        die(f"{what}: the answer is not JSON ({raw[:120]!r})", 5)


def proxy_route(key_name, url):
    """The same call through harnsy's key proxy: harnsy adds the key, we never see it."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or is_local(url):
        die(f"key {key_name}: harnsy's key proxy calls only public https hosts, not {u.netloc}")
    addr = os.environ["HARNSY_AGENT_ADDR"].split("://", 1)[-1].rstrip("/")  # host:port, with or without a scheme
    path = "/proxy/" + urllib.parse.quote(key_name, safe="") + u.path
    return (urllib.parse.urlunsplit(("http", addr, path, u.query, "")),
            {"X-Harnsy-Seat": os.environ["HARNSY_PROXY_TOKEN"], "X-Harnsy-Host": u.hostname or ""})


def use_proxy(cfg):
    return bool(cfg.get("key_name") and os.environ.get("HARNSY_AGENT_ADDR") and os.environ.get("HARNSY_PROXY_TOKEN"))


def b64url(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def mint_google_token(scope):
    """Service-account JWT grant for one read-only scope; the private key never leaves openssl's stdin."""
    if scope in _TOKENS:
        return _TOKENS[scope]
    path = os.environ["GOOGLE_APPLICATION_CREDENTIALS"]
    try:
        with open(path, encoding="utf-8") as fh:
            sa = json.load(fh)
        email, pem, aud = sa["client_email"], sa["private_key"], sa.get("token_uri", "https://oauth2.googleapis.com/token")
    except (OSError, ValueError, KeyError):
        die("GOOGLE_APPLICATION_CREDENTIALS: not a readable service-account JSON file (client_email, private_key)")
    if not aud.startswith("https://"):
        die("the credential file's token_uri is not https")
    now = int(time.time())
    head = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    claims = b64url(json.dumps({"iss": email, "scope": scope, "aud": aud, "iat": now, "exp": now + 3600}).encode())
    signing_input = f"{head}.{claims}".encode()
    with tempfile.NamedTemporaryFile(delete=False) as tmp:  # the claims only, nothing secret
        tmp.write(signing_input)
    try:
        r = subprocess.run(["openssl", "dgst", "-sha256", "-sign", "/dev/stdin", tmp.name],
                           input=pem.encode(), capture_output=True)
    except FileNotFoundError:
        die("route 3 needs the openssl command; or use the harnsy key proxy or GOOGLE_ACCESS_TOKEN")
    finally:
        os.unlink(tmp.name)
    if r.returncode:
        die("openssl could not sign with the credential file's key")
    assertion = f"{head}.{claims}.{b64url(r.stdout)}"
    body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                   "assertion": assertion}).encode()
    SECRETS.append(assertion)
    tok = http("POST", aud, {"Content-Type": "application/x-www-form-urlencoded"}, body, "Google token endpoint")
    if "access_token" not in tok:
        die("Google token endpoint: refused, no access_token in the answer", 4)
    SECRETS.append(tok["access_token"])
    _TOKENS[scope] = tok["access_token"]
    return _TOKENS[scope]


def auth_note(kind, cfg):
    if use_proxy(cfg):
        return f"harnsy key proxy, key {cfg['key_name']}"
    env = {"ga4": "GOOGLE_ACCESS_TOKEN", "gsc": "GOOGLE_ACCESS_TOKEN", "plausible": "PLAUSIBLE_API_KEY",
           "metrica": "METRICA_TOKEN"}.get(kind)
    if kind == "umami":
        env = "UMAMI_API_KEY" if os.environ.get("UMAMI_API_KEY") else "UMAMI_TOKEN"
    if env and os.environ.get(env):
        return f"token from {env}"
    if kind in SCOPES and os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        return f"service-account file, scope {SCOPES[kind].rsplit('/', 1)[1]}"
    return None


def call(kind, cfg, method, url, body=None, what=""):
    if use_proxy(cfg):
        url2, headers = proxy_route(cfg["key_name"], url)
        return http(method, url2, headers, body, what)
    if urllib.parse.urlsplit(url).scheme != "https" and not is_local(url):
        die(f"refuses to send a key over http to {urllib.parse.urlsplit(url).netloc}: use https")
    if kind in SCOPES:
        tok = os.environ.get("GOOGLE_ACCESS_TOKEN") or (
            mint_google_token(SCOPES[kind]) if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") else None)
        headers = {"Authorization": "Bearer " + tok} if tok else None
    elif kind == "plausible":
        headers = {"Authorization": "Bearer " + os.environ["PLAUSIBLE_API_KEY"]} if os.environ.get("PLAUSIBLE_API_KEY") else None
    elif kind == "umami":
        headers = ({"x-umami-api-key": os.environ["UMAMI_API_KEY"]} if os.environ.get("UMAMI_API_KEY") else
                   {"Authorization": "Bearer " + os.environ["UMAMI_TOKEN"]} if os.environ.get("UMAMI_TOKEN") else None)
    elif kind == "metrica":
        headers = {"Authorization": "OAuth " + os.environ["METRICA_TOKEN"]} if os.environ.get("METRICA_TOKEN") else None
    else:
        headers = None
    if headers is None:
        die(f"no credentials for {kind}: name a harnsy key in the scope (key_name) and run inside a harnsy seat, "
            "or set the provider's token (see pull.py --help)")
    return http(method, url, headers, body, what)


# ---------- helpers ----------

def num(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else round(f, 4)


def ga_day(v):
    return f"{v[:4]}-{v[4:6]}-{v[6:]}" if len(v) == 8 and v.isdigit() else v


def days(frm, to):
    a, b = dt.date.fromisoformat(frm), dt.date.fromisoformat(to)
    return [(a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1)]


def new_snapshot(scope, source, provider, frm, to):
    return {"schema": "web-analytics-snapshot/v1", "site": scope["site"], "source": source, "provider": provider,
            "base": BASES[provider], "from": frm, "to": to, "timezone": scope.get("timezone"),
            "pulled_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "totals": {}, "daily": [], "quality": {"notes": []}, "calls": []}


# ---------- GA4 ----------

def ga4_report(scope, cfg, snap, name, body):
    prop = str(cfg["property"])
    r = call("ga4", cfg, "POST", f"{GA4_DATA}/v1beta/properties/{prop}:runReport", body, f"GA4 {name}")
    snap["calls"].append({"what": name, "api": "GA4 Data API runReport", "rows": r.get("rowCount", 0)})
    md = r.get("metadata", {})
    q = snap["quality"]
    if md.get("timeZone"):
        q["property_timezone"] = md["timeZone"]
    if md.get("subjectToThresholding"):
        q["thresholded"] = True
    if md.get("samplingMetadatas"):
        s = md["samplingMetadatas"][0]
        q["sampled"] = True
        q["sample_share"] = round(int(s.get("samplesReadCount", 0)) / max(int(s.get("samplingSpaceSize", 1)), 1), 4)
    if md.get("dataLossFromOtherRow"):
        q.setdefault("other_row_in", []).append(name)
    dh = [h["name"] for h in r.get("dimensionHeaders", [])]
    mh = [h["name"] for h in r.get("metricHeaders", [])]
    rows = [dict(zip(dh, [d["value"] for d in row.get("dimensionValues", [])]),
                 **dict(zip(mh, [num(m["value"]) for m in row.get("metricValues", [])])))
            for row in r.get("rows", [])]
    totals = dict(zip(mh, [num(m["value"]) for m in r["totals"][0]["metricValues"]])) if r.get("totals") else {}
    return rows, totals


def ga4_fetch(scope, cfg, snap, frm, to, top):
    dr = [{"startDate": frm, "endDate": to}]
    mets = ["sessions", "activeUsers", "newUsers", "screenPageViews", "engagedSessions", "keyEvents"]
    rows, tot = ga4_report(scope, cfg, snap, "daily", {
        "dateRanges": dr, "dimensions": [{"name": "date"}], "metrics": [{"name": m} for m in mets],
        "metricAggregations": ["TOTAL"], "orderBys": [{"dimension": {"dimensionName": "date"}}], "limit": 400})
    key = {"sessions": "sessions", "activeUsers": "users", "newUsers": "new_users", "screenPageViews": "pageviews",
           "engagedSessions": "engaged_sessions", "keyEvents": "key_events"}
    snap["totals"] = {key[m]: (tot.get(m) or 0) for m in mets}
    got = {ga_day(r["date"]): r for r in rows}
    snap["daily"] = [dict(date=d, **{key[m]: (got.get(d, {}).get(m) or 0) for m in mets}) for d in days(frm, to)]
    rows, _ = ga4_report(scope, cfg, snap, "channels", {
        "dateRanges": dr, "dimensions": [{"name": "sessionDefaultChannelGroup"}],
        "metrics": [{"name": "sessions"}, {"name": "activeUsers"}, {"name": "keyEvents"}],
        "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}], "limit": 50})
    snap["channels"] = [{"channel": r["sessionDefaultChannelGroup"], "sessions": r["sessions"], "users": r["activeUsers"],
                         "key_events": r["keyEvents"]} for r in rows]
    rows, _ = ga4_report(scope, cfg, snap, "sources", {
        "dateRanges": dr, "dimensions": [{"name": "sessionSource"}, {"name": "sessionMedium"}],
        "metrics": [{"name": "sessions"}, {"name": "activeUsers"}, {"name": "keyEvents"}],
        "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}], "limit": max(50, top)})
    snap["sources"] = [{"source": r["sessionSource"], "medium": r["sessionMedium"], "sessions": r["sessions"],
                        "users": r["activeUsers"], "key_events": r["keyEvents"]} for r in rows]
    rows, _ = ga4_report(scope, cfg, snap, "pages", {
        "dateRanges": dr, "dimensions": [{"name": "pagePath"}],
        "metrics": [{"name": "screenPageViews"}, {"name": "activeUsers"}],
        "orderBys": [{"metric": {"metricName": "screenPageViews"}, "desc": True}], "limit": max(50, top)})
    snap["pages"] = [{"page": r["pagePath"], "pageviews": r["screenPageViews"], "users": r["activeUsers"]} for r in rows]
    rows, _ = ga4_report(scope, cfg, snap, "landing", {
        "dateRanges": dr, "dimensions": [{"name": "landingPage"}],
        "metrics": [{"name": "sessions"}, {"name": "keyEvents"}],
        "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}], "limit": max(50, top)})
    snap["landing"] = [{"page": r["landingPage"], "sessions": r["sessions"], "key_events": r["keyEvents"]} for r in rows]
    names = scope.get("key_events") or []
    snap["events"], snap["events_daily"] = [], []
    if names:
        rows, _ = ga4_report(scope, cfg, snap, "key events by day", {
            "dateRanges": dr, "dimensions": [{"name": "date"}, {"name": "eventName"}],
            "metrics": [{"name": "eventCount"}],
            "dimensionFilter": {"filter": {"fieldName": "eventName", "inListFilter": {"values": names}}}, "limit": 5000})
        per = {}
        for r in rows:
            snap["events_daily"].append({"date": ga_day(r["date"]), "name": r["eventName"], "count": r["eventCount"]})
            per[r["eventName"]] = per.get(r["eventName"], 0) + (r["eventCount"] or 0)
        snap["events"] = [{"name": n, "count": per.get(n, 0)} for n in names]
        snap["events_daily"].sort(key=lambda x: (x["date"], x["name"]))
    q = snap["quality"]
    q.setdefault("sampled", False)
    q.setdefault("thresholded", False)
    q["notes"].append("users over the period come from GA4's own total, never a sum of daily users")
    if q.get("property_timezone") and scope.get("timezone") and q["property_timezone"] != scope["timezone"]:
        q["notes"].append(f"the property's time zone is {q['property_timezone']}, the scope says {scope['timezone']}: "
                          "days are the property's")


def ga4_check(scope, cfg):
    prop = str(cfg["property"])
    y = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    r = call("ga4", cfg, "POST", f"{GA4_DATA}/v1beta/properties/{prop}:runReport",
             {"dateRanges": [{"startDate": y, "endDate": y}], "metrics": [{"name": "sessions"}]}, "GA4 runReport")
    md = r.get("metadata", {})
    tz = md.get("timeZone")
    print(f"ga4 property {prop}: readable; time zone {tz}; currency {md.get('currencyCode')}")
    if tz and tz != scope.get("timezone"):
        print(f"  note: scope.timezone is {scope.get('timezone')}: set it to {tz} so days match the property")
    ke = call("ga4", cfg, "GET", f"{GA4_ADMIN}/v1beta/properties/{prop}/keyEvents?pageSize=200", None, "GA4 key events")
    have = sorted(k.get("eventName", "") for k in ke.get("keyEvents", []))
    print(f"  key events marked in the property: {', '.join(have) or 'none'}")
    want = scope.get("key_events") or []
    miss = [w for w in want if w not in have]
    if miss:
        print(f"  note: scope.key_events not marked as key events in the property: {', '.join(miss)} "
              "(they are still counted as events; the owner decides whether to mark them)")


# ---------- Search Console ----------

def gsc_path(site):
    if site.startswith("sc-domain:"):
        return site  # written plainly: the key proxy refuses % in a path
    return urllib.parse.quote(site, safe="")


def gsc_query(cfg, snap, name, body):
    site = cfg["site"]
    if use_proxy(cfg) and not site.startswith("sc-domain:"):
        die("the harnsy key proxy reads only sc-domain: properties; use a domain property or another route")
    r = call("gsc", cfg, "POST", f"{GSC}/webmasters/v3/sites/{gsc_path(site)}/searchAnalytics/query", body,
             f"Search Console {name}")
    snap["calls"].append({"what": name, "api": "Search Console searchAnalytics.query", "rows": len(r.get("rows", []))})
    return r.get("rows", [])


def gsc_row(r, key=None):
    out = {key: r["keys"][0]} if key else {}
    out.update(clicks=num(r.get("clicks")) or 0, impressions=num(r.get("impressions")) or 0,
               ctr=round(float(r.get("ctr", 0)), 4), position=round(float(r.get("position", 0)), 1))
    return out


def today_in(tz):
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(tz)).date()
    except Exception:
        return dt.date.today()


def gsc_fetch(scope, cfg, snap, frm, to, top):
    lag = int(scope.get("thresholds", {}).get("search_lag_days", 3))
    # Search Console days are Pacific time days, whatever the scope's time zone
    if (today_in("America/Los_Angeles") - dt.date.fromisoformat(to)).days < lag:
        die(f"search: {to} is inside Search Console's {lag}-day delay; days not final yet would read as 0. "
            "Use the search dates from scope.py period.")
    base = {"startDate": frm, "endDate": to, "dataState": "final", "type": "web"}
    rows = gsc_query(cfg, snap, "totals", dict(base))
    snap["totals"] = gsc_row(rows[0]) if rows else {"clicks": 0, "impressions": 0, "ctr": 0.0, "position": 0.0}
    rows = gsc_query(cfg, snap, "daily", dict(base, dimensions=["date"], rowLimit=400))
    got = {r["keys"][0]: gsc_row(r) for r in rows}
    snap["daily"] = [dict(date=d, **got.get(d, {"clicks": 0, "impressions": 0, "ctr": 0.0, "position": 0.0}))
                     for d in days(frm, to)]
    snap["queries"] = [gsc_row(r, "query") for r in gsc_query(cfg, snap, "queries", dict(base, dimensions=["query"],
                                                                                           rowLimit=max(50, top)))]
    snap["pages"] = [gsc_row(r, "page") for r in gsc_query(cfg, snap, "pages", dict(base, dimensions=["page"],
                                                                                        rowLimit=max(50, top)))]
    named, start, capped = 0, 0, False
    while True:  # page through every named query, 25 000 rows a call (the API's limit)
        page = gsc_query(cfg, snap, "query share" + (f" from row {start}" if start else ""),
                         dict(base, dimensions=["query"], rowLimit=25000, startRow=start))
        named += sum(num(r.get("clicks")) or 0 for r in page)
        start += len(page)
        if len(page) < 25000:
            break
        if start >= 250000:  # our working cap: 10 calls
            capped = True
            break
    total = snap["totals"]["clicks"]
    q = snap["quality"]
    q["anonymized_click_share"] = round(1 - named / total, 3) if total else None
    if capped:
        q["anonymized_share_label"] = ("is the share of clicks from queries Google does not name (anonymised, or beyond "
                                       f"the first {start} rows read)")
    q["notes"] += ["dates are Pacific Time days (Search Console's own)",
                   "query rows leave out anonymised (rare) queries, so they add up to less than the total",
                   "totals by property and by page are counted differently; compare like with like",
                   "dataState final: the last days before the lag ends are not in yet"]


def gsc_check(scope, cfg):
    r = call("gsc", cfg, "GET", f"{GSC}/webmasters/v3/sites", None, "Search Console sites")
    sites = {s["siteUrl"]: s.get("permissionLevel") for s in r.get("siteEntry", [])}
    want = cfg["site"]
    if want not in sites:
        die(f"Search Console: {want} is not among the properties this account sees ({', '.join(sorted(sites)) or 'none'})", 4)
    lvl = sites[want]
    print(f"gsc {want}: readable; the account's level there is {lvl}")
    if lvl in ("siteOwner", "siteFullUser"):
        print("  note: that level could change settings; this employee only reads (scope webmasters.readonly when it "
              "mints its own token); a restricted user is enough")


# ---------- Plausible (from public docs; unproven against a live site) ----------

def plausible_q(cfg, snap, name, body):
    base = cfg.get("base_url", "https://plausible.io").rstrip("/")
    r = call("plausible", cfg, "POST", f"{base}/api/v2/query", dict(body, site_id=cfg["site_id"]), f"Plausible {name}")
    snap["calls"].append({"what": name, "api": "Plausible Stats API v2", "rows": len(r.get("results", []))})
    return r.get("results", [])


def plausible_fetch(scope, cfg, snap, frm, to, top):
    dr = [frm, to]
    m = ["visitors", "visits", "pageviews"]
    res = plausible_q(cfg, snap, "totals", {"metrics": m, "date_range": dr})
    t = dict(zip(m, res[0]["metrics"])) if res else {}
    snap["totals"] = {"sessions": t.get("visits", 0), "users": t.get("visitors", 0), "pageviews": t.get("pageviews", 0)}
    got = {r["dimensions"][0][:10]: dict(zip(m, r["metrics"])) for r in plausible_q(
        cfg, snap, "daily", {"metrics": m, "date_range": dr, "dimensions": ["time:day"]})}
    snap["daily"] = [{"date": d, "sessions": got.get(d, {}).get("visits", 0), "users": got.get(d, {}).get("visitors", 0),
                      "pageviews": got.get(d, {}).get("pageviews", 0)} for d in days(frm, to)]
    snap["sources"] = [{"source": r["dimensions"][0], "medium": "", "users": r["metrics"][0], "sessions": r["metrics"][1]}
                       for r in plausible_q(cfg, snap, "sources", {"metrics": ["visitors", "visits"], "date_range": dr,
                                                                    "dimensions": ["visit:source"]})]
    snap["pages"] = [{"page": r["dimensions"][0], "users": r["metrics"][0], "pageviews": r["metrics"][1]}
                     for r in plausible_q(cfg, snap, "pages", {"metrics": ["visitors", "pageviews"], "date_range": dr,
                                                               "dimensions": ["event:page"]})]
    names = scope.get("key_events") or []
    snap["events"], snap["events_daily"] = [], []
    if names:
        rows = plausible_q(cfg, snap, "goals by day", {"metrics": ["events"], "date_range": dr,
                                                       "dimensions": ["time:day", "event:goal"]})
        per = {}
        for r in rows:
            if r["dimensions"][1] in names:
                snap["events_daily"].append({"date": r["dimensions"][0][:10], "name": r["dimensions"][1], "count": r["metrics"][0]})
                per[r["dimensions"][1]] = per.get(r["dimensions"][1], 0) + r["metrics"][0]
        snap["events"] = [{"name": n, "count": per.get(n, 0)} for n in names]
        snap["totals"]["key_events"] = sum(per.values())
    snap["quality"]["notes"].append("adapter built from Plausible's public API docs; check the first report against the dashboard")


# ---------- Umami (from public docs; unproven against a live site) ----------

def umami_get(cfg, snap, name, path, params):
    base = cfg["base_url"].rstrip("/")
    url = f"{base}/websites/{cfg['website_id']}/{path}?" + urllib.parse.urlencode(params)
    r = call("umami", cfg, "GET", url, None, f"Umami {name}")
    snap["calls"].append({"what": name, "api": "Umami API", "rows": len(r) if isinstance(r, list) else 1})
    return r


def ms_range(frm, to, tz):
    from zoneinfo import ZoneInfo
    z = ZoneInfo(tz or "UTC")
    a = dt.datetime.combine(dt.date.fromisoformat(frm), dt.time(), z)
    b = dt.datetime.combine(dt.date.fromisoformat(to) + dt.timedelta(days=1), dt.time(), z)
    return int(a.timestamp() * 1000), int(b.timestamp() * 1000) - 1


def umami_fetch(scope, cfg, snap, frm, to, top):
    a, b = ms_range(frm, to, scope.get("timezone"))
    p = {"startAt": a, "endAt": b}
    st = umami_get(cfg, snap, "totals", "stats", p)
    v = lambda k: (st.get(k, {}) or {}).get("value", 0) if isinstance(st.get(k), dict) else (st.get(k) or 0)
    snap["totals"] = {"sessions": v("visits"), "users": v("visitors"), "pageviews": v("pageviews")}
    pv = umami_get(cfg, snap, "daily", "pageviews", dict(p, unit="day", timezone=scope.get("timezone") or "UTC"))
    pick = lambda series: {str(x.get("x", x.get("t", "")))[:10]: x.get("y", 0) for x in pv.get(series, [])}
    views, sess = pick("pageviews"), pick("sessions")
    snap["daily"] = [{"date": d, "users": sess.get(d, 0), "pageviews": views.get(d, 0)} for d in days(frm, to)]
    snap["quality"]["notes"].append("Umami's daily series gives visitors (sessions series) and views, not visits")
    met = lambda t: umami_get(cfg, snap, t, "metrics", dict(p, type=t, limit=max(50, top)))
    snap["sources"] = [{"source": x.get("x") or "(direct)", "medium": "", "users": x.get("y", 0)} for x in met("referrer")]
    snap["pages"] = [{"page": x.get("x"), "pageviews": x.get("y", 0)} for x in met(cfg.get("page_type", "url"))]
    names = scope.get("key_events") or []
    ev = {x.get("x"): x.get("y", 0) for x in met("event")} if names else {}
    snap["events"] = [{"name": n, "count": ev.get(n, 0)} for n in names]
    snap["events_daily"] = []
    if names:
        snap["totals"]["key_events"] = sum(e["count"] for e in snap["events"])
    snap["quality"]["notes"].append("adapter built from Umami's public API docs; newer Umami names the page metric "
                                    "'path' (set traffic.page_type); check the first report against the dashboard")


# ---------- Yandex Metrica (from public docs; unproven against a live counter) ----------

def metrica_get(cfg, snap, name, params):
    base = cfg.get("base_url", "https://api-metrika.yandex.net").rstrip("/")
    q = dict(params, ids=cfg["counter"], accuracy="full", limit=params.get("limit", 100))
    r = call("metrica", cfg, "GET", f"{base}/stat/v1/data?" + urllib.parse.urlencode(q), None, f"Metrica {name}")
    snap["calls"].append({"what": name, "api": "Yandex Metrica stat/v1/data", "rows": len(r.get("data", []))})
    if r.get("sampled"):
        snap["quality"]["sampled"] = True
        snap["quality"]["sample_share"] = r.get("sample_share")
    return r


def metrica_fetch(scope, cfg, snap, frm, to, top):
    names = scope.get("key_events") or []  # goal ids
    goals = [f"ym:s:goal{g}reaches" for g in names]
    m = ["ym:s:visits", "ym:s:users", "ym:s:pageviews"] + goals
    d = {"date1": frm, "date2": to}
    r = metrica_get(cfg, snap, "daily", dict(d, metrics=",".join(m), dimensions="ym:s:date", sort="ym:s:date", limit=400))
    t = r.get("totals", [0] * len(m))
    snap["totals"] = {"sessions": num(t[0]), "users": num(t[1]), "pageviews": num(t[2])}
    if goals:
        snap["totals"]["key_events"] = sum(num(x) or 0 for x in t[3:])
        snap["events"] = [{"name": g, "count": num(x) or 0} for g, x in zip(names, t[3:])]
    got = {row["dimensions"][0]["name"]: row["metrics"] for row in r.get("data", [])}
    snap["daily"] = []
    snap["events_daily"] = []
    for day in days(frm, to):
        x = got.get(day, [0] * len(m))
        snap["daily"].append({"date": day, "sessions": num(x[0]), "users": num(x[1]), "pageviews": num(x[2]),
                              **({"key_events": sum(num(v) or 0 for v in x[3:])} if goals else {})})
        snap["events_daily"] += [{"date": day, "name": g, "count": num(v) or 0} for g, v in zip(names, x[3:])]
    r = metrica_get(cfg, snap, "sources", dict(d, metrics="ym:s:visits,ym:s:users", dimensions="ym:s:lastTrafficSource",
                                                 sort="-ym:s:visits", limit=50))
    snap["sources"] = [{"source": row["dimensions"][0]["name"], "medium": "", "sessions": num(row["metrics"][0]),
                        "users": num(row["metrics"][1])} for row in r.get("data", [])]
    r = metrica_get(cfg, snap, "pages", dict(d, metrics="ym:pv:pageviews,ym:pv:users", dimensions="ym:pv:URLPath",
                                               sort="-ym:pv:pageviews", limit=max(50, top)))
    snap["pages"] = [{"page": row["dimensions"][0]["name"], "pageviews": num(row["metrics"][0]),
                      "users": num(row["metrics"][1])} for row in r.get("data", [])]
    snap["quality"].setdefault("sampled", False)
    snap["quality"]["notes"].append("users over the period come from Metrica's own total, never a sum of daily users")
    snap["quality"]["notes"].append("adapter built from Metrica's public API docs; check the first report against the dashboard")


# ---------- CSV exports (any other tool) ----------

def read_csv(folder, name):
    p = os.path.join(folder, name)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8-sig", newline="") as fh:
        return [{k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items()} for row in csv.DictReader(fh)]


def csv_fetch(scope, cfg, snap, frm, to, top):
    folder = cfg["folder"]
    snap["base"] = f"{cfg['label']}: export from that tool"
    daily = read_csv(folder, "daily.csv")
    if daily is None:
        die(f"{folder}/daily.csv is missing (columns: date, sessions, users, pageviews, key_events)")
    keep = [r for r in daily if frm <= r.get("date", "") <= to]
    fields = [k for k in ("sessions", "users", "pageviews", "key_events") if daily and k in daily[0]]
    snap["daily"] = [dict(date=r["date"], **{k: num(r.get(k)) or 0 for k in fields}) for r in keep]
    snap["totals"] = {k: sum(r[k] for r in snap["daily"]) for k in fields if k != "users"}
    tot = read_csv(folder, "totals.csv")
    row = next((r for r in tot or [] if r.get("from") == frm and r.get("to") == to), None)
    snap["totals"]["users"] = num(row.get("users")) if row else None
    if row is None and "users" in fields:
        snap["quality"]["notes"].append("no totals.csv row for this period: users over the period are unknown "
                                        "(daily users are never added up)")
    for name, key in (("sources.csv", "sources"), ("pages.csv", "pages")):
        rows = read_csv(folder, f"{key}-{frm}-{to}.csv") or read_csv(folder, name)
        if rows is not None:
            snap[key] = [{k: (num(v) if k not in ("source", "medium", "page", "channel") else v) for k, v in r.items()}
                         for r in rows]
    ev = read_csv(folder, "events.csv")
    if ev is not None:
        snap["events_daily"] = [{"date": r["date"], "name": r["name"], "count": num(r["count"]) or 0}
                                for r in ev if frm <= r.get("date", "") <= to]
        names = scope.get("key_events") or sorted({e["name"] for e in snap["events_daily"]})
        snap["events"] = [{"name": n, "count": sum(e["count"] for e in snap["events_daily"] if e["name"] == n)} for n in names]
    have = {r["date"] for r in snap["daily"]}
    gaps = [d for d in days(frm, to) if d not in have]
    if gaps:
        snap["quality"]["notes"].append(f"daily.csv has no row for {', '.join(gaps)}")
    snap["calls"].append({"what": "csv", "api": f"files in {folder}", "rows": len(snap["daily"])})


FETCH = {"ga4": ga4_fetch, "gsc": gsc_fetch, "plausible": plausible_fetch, "umami": umami_fetch,
         "metrica": metrica_fetch, "csv": csv_fetch}


def load_scope(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        die(f"cannot read {path}: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--scope", required=True); c.add_argument("--env-file")
    f = sub.add_parser("fetch"); f.add_argument("--scope", required=True); f.add_argument("--env-file")
    f.add_argument("--source", choices=["traffic", "search"], required=True)
    f.add_argument("--from", dest="frm", required=True); f.add_argument("--to", required=True)
    f.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.env_file:
        load_env_file(a.env_file)
    scope = load_scope(a.scope)
    if a.cmd == "check":
        for src in ("traffic", "search"):
            cfg = scope.get(src)
            if not cfg:
                print(f"{src}: not in the scope")
                continue
            kind = cfg["provider"]
            if kind == "csv":
                print(f"traffic: csv files in {cfg['folder']} ({'found' if os.path.isdir(cfg['folder']) else 'MISSING'})")
                continue
            how = auth_note(kind, cfg)
            print(f"{src}: {kind}, credentials: {how or 'NONE FOUND'}")
            if not how:
                continue
            if kind == "ga4":
                ga4_check(scope, cfg)
            elif kind == "gsc":
                gsc_check(scope, cfg)
            else:
                print(f"  {kind}: no separate check call; the first fetch shows whether reading works")
        return
    cfg = scope.get(a.source) or die(f"the scope has no '{a.source}' block")
    for d in (a.frm, a.to):
        try:
            dt.date.fromisoformat(d)
        except ValueError:
            die(f"dates are YYYY-MM-DD, got {d!r}")
    out = safe_out(a.out, [a.scope, a.env_file])
    kind = cfg["provider"]
    if kind != "csv" and not auth_note(kind, cfg):
        die(f"no credentials for {kind}: see pull.py --help")
    snap = new_snapshot(scope, a.source, kind, a.frm, a.to)
    snap["auth"] = auth_note(kind, cfg) if kind != "csv" else "files"
    FETCH[kind](scope, cfg, snap, a.frm, a.to, int(scope.get("top_n", 5)))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=1, ensure_ascii=False); fh.write("\n")
    t = ", ".join(f"{k} {v}" for k, v in snap["totals"].items())
    print(f"{a.source} {kind} {a.frm}..{a.to}: {t} -> {a.out} ({len(snap['calls'])} read calls)")
    for n in snap["quality"].get("notes", []):
        print("  note: " + n)


if __name__ == "__main__":
    main()
