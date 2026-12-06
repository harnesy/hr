#!/usr/bin/env python3
"""Small client for the Yandex Webmaster API v4 and the Bing Webmaster API: one request at a time.

Two routes, picked per client:

  proxy  harnsy's key proxy on this machine, set by harnsy for a seated agent: HARNSY_AGENT_ADDR (host:port) and
         HARNSY_PROXY_TOKEN (the seat token). harnsy adds the owner's key to each call; this script never sees it.
         Key names (lowercase, as the owner named them in harnsy):
           yandex  YANDEX_KEY_NAME, default "yandex-webmaster" (host api.webmaster.yandex.net,
                   header Authorization, format "OAuth {key}")
           bing    BING_KEY_NAME, default "bing-webmaster" (host ssl.bing.com, query parameter apikey)
  file   a file the owner placed on this machine that holds only the token: YANDEX_WEBMASTER_TOKEN_FILE (a Yandex
         OAuth token) or BING_WEBMASTER_KEY_FILE (a Bing Webmaster API key). Read at call time, kept in memory.

Reads use the proxy when this seat has the read key, else the file. Writes (only a Yandex recrawl request) use the
file when the owner gave one, else a harnsy key that is not read-only: YANDEX_WRITE_KEY_NAME (default
"yandex-webmaster-recrawl"), then the read key if the owner left it writable. With none of these, a write is refused
before anything is sent, and the message says what the owner can set up.

The seat token, the key file's content and every key stay in memory: never printed, logged or written to a file.
A 4xx answer is Refused (the call did not take effect); a 5xx, a timeout or no answer is Unknown (it may have).
Redirects are never followed. Python 3 standard library only. MIT licence (see LICENSE).
"""
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

ENGINES = {
    "yandex": {"host": "api.webmaster.yandex.net", "key_env": "YANDEX_KEY_NAME", "key": "yandex-webmaster",
               "file_env": "YANDEX_WEBMASTER_TOKEN_FILE", "write_env": "YANDEX_WRITE_KEY_NAME",
               "write_key": "yandex-webmaster-recrawl"},
    "bing": {"host": "ssl.bing.com", "key_env": "BING_KEY_NAME", "key": "bing-webmaster",
             "file_env": "BING_WEBMASTER_KEY_FILE", "write_env": None, "write_key": None},
}
BING_PREFIX = "webmaster/api.svc/json/"
MSK = dt.timezone(dt.timedelta(hours=3))  # Yandex's day: Moscow time, UTC+3 all year


class Refused(Exception):
    """The service or the proxy said no (4xx), or no route may make this call. Nothing took effect."""
    def __init__(self, status, code, detail):
        super().__init__(f"refused: HTTP {status} {code}: {detail}".replace("HTTP 0 ", ""))
        self.status, self.code, self.detail = status, code, detail


class Unknown(Exception):
    """5xx, timeout or no answer: the outcome is not known."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def today_msk():
    return dt.datetime.now(MSK).date()


def today_pacific():
    """Bing's dates carry a US Pacific offset; its day is counted in Pacific time."""
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/Los_Angeles")).date()
    except Exception:  # no time-zone data on this machine: use UTC-8, at most an hour off in summer
        return dt.datetime.now(dt.timezone(dt.timedelta(hours=-8))).date()


def ydate(value):
    """'2026-11-30T00:00:00,000+0300' or '2026-11-30T00:00:00.000+03:00' -> date (Yandex gives Moscow dates)."""
    if not value:
        return None
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def bdate(value):
    """'/Date(1316156400000-0700)/' -> the date in the offset Bing wrote (its own day)."""
    m = re.match(r"/Date\((-?\d+)([+-]\d{4})?\)/", str(value or ""))
    if not m:
        return None
    t = dt.datetime.fromtimestamp(int(m.group(1)) / 1000, dt.timezone.utc)
    if m.group(2):
        sign = 1 if m.group(2)[0] == "+" else -1
        t = t + sign * dt.timedelta(hours=int(m.group(2)[1:3]), minutes=int(m.group(2)[3:5]))
    return t.date()


class Client:
    def __init__(self, engine, write=False, timeout=60):
        if engine not in ENGINES:
            raise SystemExit(f"error: unknown engine {engine!r}")
        if write and engine != "yandex":
            raise SystemExit("error: this client writes only Yandex recrawl requests")
        self.engine, self.write, self.timeout = engine, write, timeout
        self.cfg = ENGINES[engine]
        self._seat_keys = None
        self.route, self.key_name = self._pick()

    # --- which route -------------------------------------------------------------------------------
    def _has_seat(self):
        return bool(os.environ.get("HARNSY_AGENT_ADDR") and os.environ.get("HARNSY_PROXY_TOKEN"))

    def seat_keys(self):
        """{name: read_only} of the keys this seat may call, from harnsy's proxy list (a local read)."""
        if self._seat_keys is None:
            self._seat_keys = {}
            if self._has_seat():
                url = urllib.parse.urlunsplit(("http", os.environ["HARNSY_AGENT_ADDR"], "/proxy/", "", ""))
                req = urllib.request.Request(url, headers={"X-Harnsy-Seat": os.environ["HARNSY_PROXY_TOKEN"]})
                try:
                    with _OPENER.open(req, timeout=15) as r:
                        for k in json.load(r).get("keys", []):
                            self._seat_keys[k.get("name", "")] = bool(k.get("read_only"))
                except (urllib.error.URLError, OSError, ValueError):
                    pass
        return self._seat_keys

    def _file(self):
        return os.environ.get(self.cfg["file_env"], "")

    def _pick(self):
        read_key = os.environ.get(self.cfg["key_env"]) or self.cfg["key"]
        keys = self.seat_keys()
        if not self.write:
            if read_key in keys:
                return "proxy", read_key
            if self._file():
                return "file", None
            raise SystemExit(self._setup_text(read_key))
        if self._file():
            return "file", None
        write_key = os.environ.get(self.cfg["write_env"] or "", "") or self.cfg["write_key"]
        for name in (write_key, read_key):
            if name in keys and not keys[name]:
                return "proxy", name
        raise Refused(0, "no_write_route",
                      f"no way to send a write: the harnsy key '{read_key}' is read-only or missing and no "
                      f"'{write_key}' key or {self.cfg['file_env']} file is set. Nothing was sent. The owner can add a "
                      f"harnsy key '{write_key}' (not read-only, path prefix .../recrawl/) or name a token file")

    def _setup_text(self, key):
        where = "Settings > Services for agents > Keys"
        if self.engine == "yandex":
            how = (f"add a key named '{key}' in harnsy ({where}): host api.webmaster.yandex.net, header Authorization, "
                   "format 'OAuth {key}', read-only on, access for this role; or set YANDEX_WEBMASTER_TOKEN_FILE to a "
                   "file holding the token")
        else:
            how = (f"add a key named '{key}' in harnsy ({where}): host ssl.bing.com, query parameter apikey, "
                   "read-only on, access for this role; or set BING_WEBMASTER_KEY_FILE to a file holding the API key")
        return f"error: no access to {self.engine.title()} Webmaster for this seat. Ask the owner to {how}."

    def describe(self):
        if self.route == "proxy":
            ro = self.seat_keys().get(self.key_name)
            return f"harnsy key proxy, key '{self.key_name}'" + (" (read-only)" if ro else " (writable)")
        return f"token file named by {self.cfg['file_env']}"

    # --- secrets ------------------------------------------------------------------------------------
    def _secret(self):
        path = os.path.expanduser(self._file())
        try:
            st = os.stat(path)
            if st.st_mode & 0o077:
                raise SystemExit(f"error: the file named by {self.cfg['file_env']} is readable by other users: "
                                 "ask the owner to run chmod 600 on it")
            with open(path, encoding="utf-8") as f:
                value = f.read().strip()
        except OSError as e:
            raise SystemExit(f"error: cannot read the file named by {self.cfg['file_env']} ({type(e).__name__})")
        if not value or len(value.split()) != 1:
            raise SystemExit(f"error: the file named by {self.cfg['file_env']} must hold only the token, one line")
        return value

    def redact(self, text):
        text = str(text)
        for v in (os.environ.get("HARNSY_PROXY_TOKEN"),):
            if v:
                text = text.replace(v, "<redacted>")
        text = re.sub(r"(?i)(apikey=)[^&\s\"']+", r"\1<redacted>", text)
        text = re.sub(r"(?i)(oauth\s+)[0-9A-Za-z._-]{8,}", r"\1<redacted>", text)
        return text

    # --- calls --------------------------------------------------------------------------------------
    def call(self, method, path, params=None, body=None):
        """path without a leading slash: 'v4/user' (yandex) or 'GetQueryStats' (bing). Returns parsed JSON."""
        params = list((params or {}).items()) if isinstance(params, dict) else list(params or [])
        if self.engine == "bing":
            path = BING_PREFIX + path
        if self.write is False and method not in ("GET", "HEAD"):
            raise SystemExit("error: a read-only client never sends " + method)
        headers = {"Accept": "application/json"}
        if self.route == "proxy":
            query = urllib.parse.urlencode(params, doseq=True)
            url = urllib.parse.urlunsplit(("http", os.environ["HARNSY_AGENT_ADDR"],
                                           f"/proxy/{urllib.parse.quote(self.key_name, safe='')}/{path}", query, ""))
            headers.update({"X-Harnsy-Seat": os.environ["HARNSY_PROXY_TOKEN"], "X-Harnsy-Host": self.cfg["host"]})
        else:
            secret = self._secret()
            if self.engine == "bing":
                params = params + [("apikey", secret)]
            else:
                headers["Authorization"] = "OAuth " + secret
            url = urllib.parse.urlunsplit(("https", self.cfg["host"], "/" + path,
                                           urllib.parse.urlencode(params, doseq=True), ""))
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with _OPENER.open(req, timeout=self.timeout) as resp:
                raw = resp.read()
                status = resp.status
        except urllib.error.HTTPError as e:
            raw = e.read()[:4000].decode("utf-8", "replace")
            code, msg = "", raw[:200]
            try:
                j = json.loads(raw)
                code = j.get("error_code") or j.get("code") or j.get("ErrorCode") or ""
                msg = j.get("error_message") or j.get("message") or j.get("Message") or j.get("error") or msg
            except ValueError:
                pass
            if e.code >= 500:
                raise Unknown(self.redact(f"HTTP {e.code} {code}: {msg}"))
            if 300 <= e.code < 400:
                raise Refused(e.code, "redirect", "a redirect was not followed")
            err = Refused(e.code, str(code), self.redact(str(msg)[:300]))
            try:
                err.body = json.loads(raw)
            except ValueError:
                err.body = {}
            raise err
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            raise Unknown(self.redact(f"no answer: {e}"))
        out = json.loads(raw) if raw.strip() else {}
        if self.engine == "bing" and isinstance(out, dict) and "d" in out:
            out = out["d"]
        if isinstance(out, dict):
            out.setdefault("_status", status)
        return out

    # --- Yandex helpers -----------------------------------------------------------------------------
    def yandex_host(self, site, host_id=None):
        """Return (user_id, host dict) for the site; SystemExit with a plain message when not found or not verified."""
        uid = self.call("GET", "v4/user").get("user_id")
        if not uid:
            raise SystemExit("error: Yandex did not return a user id for this token")
        hosts = self.call("GET", f"v4/user/{uid}/hosts").get("hosts", [])
        want = host_id or yandex_host_id(site)
        for h in hosts:
            if h.get("host_id") == want:
                if not h.get("verified"):
                    raise SystemExit(f"error: {want} is in Yandex Webmaster but not verified for this account; "
                                     "ask the owner to verify the site there first")
                return uid, h
        listed = ", ".join(h.get("host_id", "?") for h in hosts) or "none"
        raise SystemExit(f"error: {want} is not among this account's sites in Yandex Webmaster (it has: {listed})")


def yandex_host_id(site):
    """https://example.com/ -> https:example.com:443 (Yandex's host id)."""
    u = urllib.parse.urlsplit(site if "://" in site else "https://" + site)
    port = u.port or (443 if u.scheme == "https" else 80)
    return f"{u.scheme}:{(u.hostname or '').lower()}:{port}"


def bing_site(site):
    """Bing names a site by its URL with a trailing slash: https://example.com/."""
    u = urllib.parse.urlsplit(site if "://" in site else "https://" + site)
    return f"{u.scheme}://{(u.netloc or '').lower()}/"
