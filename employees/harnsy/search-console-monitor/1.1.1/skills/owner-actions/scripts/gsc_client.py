#!/usr/bin/env python3
"""Small Search Console API client: one request at a time, read-only unless a caller asks for writing.

Two ways to reach Google, chosen by `route()`:

  proxy  harnsy's key proxy on this machine. Set by harnsy for a seated agent: HARNSY_AGENT_ADDR (host:port) and
         HARNSY_PROXY_TOKEN (the seat token). The key's name in harnsy is GSC_KEY_NAME, default
         "google-search-console". harnsy adds the Google token; this script never sees it. The proxy is read-only:
         it allows GET under webmasters/v3/, POST .../searchAnalytics/query and, from harnsy 0.12, POST
         v1/urlInspection/index:inspect. A sitemap submit, and URL Inspection on an older harnsy, come back
         refused (path_refused or key_write_refused).
  file   a Google service-account key file the owner keeps outside the project: GSC_CREDENTIALS_FILE=<path>.
         In auto mode the proxy comes first for reading; a key file, when set, takes over a call the proxy refuses
         by its path (URL Inspection on an older harnsy) and every call after it, and is used for writing.
         The script signs a short-lived token request with `openssl` (needed only for this route) and asks for
         the webmasters.readonly scope; the full webmasters scope only when a caller passes write=True.

The key file, the seat token and every access token stay in memory: never printed, logged or written to a file.
A 4xx answer is "refused" (the call did not take effect); a 5xx, a timeout or no answer is "unknown" (it may have).
Redirects are never followed. Python 3 standard library only, plus `openssl` for the file route.
"""
import base64, json, os, subprocess, time, urllib.error, urllib.parse, urllib.request

READONLY = "https://www.googleapis.com/auth/webmasters.readonly"
FULL = "https://www.googleapis.com/auth/webmasters"
HOST = "searchconsole.googleapis.com"
SECRET_ENV = ("HARNSY_PROXY_TOKEN",)
FALLBACK_CODES = ("path_refused", "key_write_refused")  # the proxy refused the path itself: a key file may reach it


class Refused(Exception):
    """The service or the proxy said no (4xx). Nothing took effect."""
    def __init__(self, status, code, detail):
        super().__init__(f"refused: HTTP {status} {code}: {detail}")
        self.status, self.code, self.detail = status, code, detail


class Unknown(Exception):
    """5xx, timeout or no answer: the outcome is not known."""


def redact(text):
    for k in SECRET_ENV:
        v = os.environ.get(k)
        if v:
            text = text.replace(v, "<redacted>")
    return text


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


class Client:
    def __init__(self, route="auto", write=False, timeout=60):
        self.write, self.timeout = write, timeout
        self.auto = route == "auto"
        self.route = self._pick(route)
        self.note = ""  # set when auto mode moved from the proxy to the key file
        self._token, self._token_exp = None, 0

    def _pick(self, route):
        has_proxy = bool(os.environ.get("HARNSY_AGENT_ADDR") and os.environ.get("HARNSY_PROXY_TOKEN"))
        has_file = bool(os.environ.get("GSC_CREDENTIALS_FILE"))
        if route == "proxy" and not has_proxy:
            raise SystemExit("error: --auth proxy needs HARNSY_AGENT_ADDR and HARNSY_PROXY_TOKEN (a harnsy seat)")
        if route == "file" and not has_file:
            raise SystemExit("error: --auth file needs GSC_CREDENTIALS_FILE=<service-account key file>")
        if route == "auto":
            if has_file and self.write:
                return "file"  # writing needs the owner's key file; the proxy is read-only
            if has_proxy:
                return "proxy"
            if has_file:
                return "file"
            raise SystemExit("error: no access to Search Console. Hire with the key 'google-search-console' in harnsy, "
                             "or set GSC_CREDENTIALS_FILE to a service-account key file the owner gave you")
        return route

    def describe(self):
        if self.route == "proxy":
            return f"harnsy key proxy, key '{os.environ.get('GSC_KEY_NAME', 'google-search-console')}' (read-only)"
        return "service-account key file, scope " + ("webmasters (full)" if self.write else "webmasters.readonly")

    # --- token for the file route -------------------------------------------------------------
    def _access_token(self):
        if self._token and time.time() < self._token_exp - 60:
            return self._token
        path = os.path.expanduser(os.environ["GSC_CREDENTIALS_FILE"])
        try:
            info = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"error: cannot read the key file named by GSC_CREDENTIALS_FILE ({type(e).__name__})")
        if info.get("type") != "service_account" or "private_key" not in info:
            raise SystemExit("error: GSC_CREDENTIALS_FILE is not a service-account key file")
        now = int(time.time())
        claims = {"iss": info["client_email"], "scope": FULL if self.write else READONLY,
                  "aud": info.get("token_uri", "https://oauth2.googleapis.com/token"), "iat": now, "exp": now + 3600}
        signing_input = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + b"." + _b64(json.dumps(claims).encode())
        r, w = os.pipe()  # the private key goes to openssl through a pipe, never through a file or an argument
        try:
            os.write(w, info["private_key"].encode())
        finally:
            os.close(w)
        try:
            p = subprocess.run(["openssl", "dgst", "-sha256", "-sign", f"/dev/fd/{r}"], input=signing_input,
                               capture_output=True, pass_fds=(r,), timeout=30)
        except FileNotFoundError:
            raise SystemExit("error: the key-file route needs `openssl` on PATH")
        finally:
            os.close(r)
        if p.returncode:
            raise SystemExit("error: openssl could not sign the token request (the key file may be damaged)")
        assertion = (signing_input + b"." + _b64(p.stdout)).decode()
        body = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                       "assertion": assertion}).encode()
        req = urllib.request.Request(claims["aud"], data=body, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            with _OPENER.open(req, timeout=self.timeout) as resp:
                tok = json.load(resp)
        except urllib.error.HTTPError as e:
            detail = e.read()[:200].decode("utf-8", "replace")
            raise SystemExit(f"error: Google refused the token request (HTTP {e.code}): {detail}")
        except (urllib.error.URLError, TimeoutError) as e:
            raise SystemExit(f"error: Google's token service did not answer: {e}")
        self._token, self._token_exp = tok["access_token"], time.time() + int(tok.get("expires_in", 3600))
        return self._token

    # --- calls ---------------------------------------------------------------------------------
    def call(self, method, path, body=None, host=HOST):
        """path without a leading slash, e.g. 'webmasters/v3/sites'. Returns parsed JSON ({} for an empty body)."""
        try:
            return self._call(method, path, body, host)
        except Refused as e:
            if not (self.auto and self.route == "proxy" and e.code in FALLBACK_CODES
                    and os.environ.get("GSC_CREDENTIALS_FILE")):
                raise
            self.route = "file"
            self.note = f"the harnsy key proxy refused {path} ({e.code}); the key file is used from this call on"
            return self._call(method, path, body, host)

    def _call(self, method, path, body, host):
        if self.route == "proxy":
            addr = os.environ["HARNSY_AGENT_ADDR"]
            key = urllib.parse.quote(os.environ.get("GSC_KEY_NAME", "google-search-console"), safe="")
            url = urllib.parse.urlunsplit(("http", addr, f"/proxy/{key}/{path}", "", ""))
            headers = {"X-Harnsy-Seat": os.environ["HARNSY_PROXY_TOKEN"], "X-Harnsy-Host": host}
        else:
            url = f"https://{host}/{path}"
            headers = {"Authorization": "Bearer " + self._access_token()}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with _OPENER.open(req, timeout=self.timeout) as resp:
                raw = resp.read()
                if resp.status >= 300:
                    raise Refused(resp.status, "redirect", "a redirect was not followed")
        except urllib.error.HTTPError as e:
            raw = e.read()[:2000].decode("utf-8", "replace")
            code = ""
            try:
                j = json.loads(raw)
                code = j.get("code") or (j.get("error") or {}).get("status") or ""
                msg = j.get("error") if isinstance(j.get("error"), str) else (j.get("error") or {}).get("message", "")
            except ValueError:
                msg = raw[:200]
            if e.code >= 500:
                raise Unknown(redact(f"HTTP {e.code} {code}: {msg}"))
            raise Refused(e.code, str(code), redact(str(msg)[:300]))
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise Unknown(redact(f"no answer: {e}"))
        return json.loads(raw) if raw.strip() else {}

    def site_path(self, site):
        if site.startswith("sc-domain:"):
            return "webmasters/v3/sites/" + urllib.parse.quote(site, safe=":")
        if self.route == "proxy":
            raise SystemExit("error: the harnsy key proxy takes only domain properties (sc-domain:example.com); "
                             f"'{site}' is a URL-prefix property: ask the owner for the domain property or a key file")
        return "webmasters/v3/sites/" + urllib.parse.quote(site, safe="")
