#!/usr/bin/env python3
"""Small Google API client for GA4 (Admin API, Data API) and Google Tag Manager. One request at a time.

Routes, chosen by Client(service, route):

  proxy  harnsy's key proxy on this machine (GA4 reads only). harnsy sets HARNSY_AGENT_ADDR (host:port) and
         HARNSY_PROXY_TOKEN (the seat token) for a seated agent; the key's name is --key (default "web-analytics").
         harnsy adds the Google token; this script never sees it. The proxy reads only: GET and the report POSTs
         (:runReport ...). harnsy's Google key does not reach Tag Manager today, so GTM never uses this route.
  file   a Google service-account key file the owner placed on this machine: GOOGLE_APPLICATION_CREDENTIALS=<path>.
         Used for GTM always, for GA4 when there is no seat or with --auth file, and for every write.
         The script signs a short token request with `openssl` (needed only for this route) and asks for the
         narrowest scope: analytics.readonly or tagmanager.readonly to read; analytics.edit or
         tagmanager.edit.containers only when the caller writes. Never tagmanager.publish or
         tagmanager.edit.containerversions: nothing here can make or publish a container version.
  mock   --api-base 127.0.0.1:<port>: a local test server on this machine, plain HTTP, no credentials at all (for
         demos and tests).

The key file, the seat token and every access token stay in memory: never printed, logged or written to a file.
A 4xx answer is Refused (nothing took effect); a 5xx, a timeout, a TLS or connection error, a cut answer, or a 2xx
whose body is not JSON is Unknown (a write may have taken effect). Redirects are never followed. Python 3 standard library only, plus `openssl` for the file route.
"""
import base64, http.client, json, os, subprocess, time, urllib.error, urllib.parse, urllib.request

SCOPE = "https://www.googleapis.com/auth/"
SCOPES = {  # (service, write) -> the one scope asked for
    ("ga4", False): SCOPE + "analytics.readonly",
    ("ga4", True): SCOPE + "analytics.edit",
    ("gtm", False): SCOPE + "tagmanager.readonly",
    ("gtm", True): SCOPE + "tagmanager.edit.containers",
}
NEVER = ("tagmanager.publish", "tagmanager.edit.containerversions", "tagmanager.delete.containers",
         "tagmanager.manage.users", "tagmanager.manage.accounts")
HOSTS = {"ga4-admin": "analyticsadmin.googleapis.com", "ga4-data": "analyticsdata.googleapis.com",
         "gtm": "tagmanager.googleapis.com"}
FORBIDDEN_PATH_PARTS = (":publish", ":create_version", ":quick_preview", "/versions/", ":reauthorize",
                        "/user_permissions", ":set_latest", ":undelete")
SECRET_ENV = ("HARNSY_PROXY_TOKEN",)
assert not any(n in s for s in SCOPES.values() for n in NEVER)


class Refused(Exception):
    """The service or the proxy said no (4xx, or a redirect not followed). Nothing took effect."""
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


def is_local(hostport):
    host = hostport.rsplit(":", 1)[0].strip("[]") if ":" in hostport else hostport
    return host in ("127.0.0.1", "localhost", "::1") and "/" not in hostport


class Client:
    def __init__(self, service, route="auto", write=False, key="web-analytics", api_base="", timeout=60):
        if service not in ("ga4", "gtm"):
            raise SystemExit(f"error: unknown service {service}")
        self.service, self.write, self.key, self.timeout = service, write, key, timeout
        self.api_base = api_base.strip().rstrip("/")
        if self.api_base and not is_local(self.api_base):
            raise SystemExit("error: --api-base takes only a local test server on this machine: 127.0.0.1:<port>")
        self.route = self._pick(route)
        self._token, self._token_exp = None, 0

    def _pick(self, route):
        if self.api_base:
            return "mock"
        has_proxy = bool(os.environ.get("HARNSY_AGENT_ADDR") and os.environ.get("HARNSY_PROXY_TOKEN"))
        has_file = bool(os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))
        needs_file = self.service == "gtm" or self.write
        if route == "proxy":
            if needs_file:
                raise SystemExit("error: harnsy's Google key reads GA4 only; Tag Manager and every write need the "
                                 "owner's service-account key file (GOOGLE_APPLICATION_CREDENTIALS)")
            if not has_proxy:
                raise SystemExit("error: --auth proxy needs a harnsy seat (HARNSY_AGENT_ADDR, HARNSY_PROXY_TOKEN)")
            return "proxy"
        if route == "file" or needs_file:
            if not has_file:
                what = "Tag Manager" if self.service == "gtm" else "a GA4 change"
                raise SystemExit(f"error: {what} needs the owner's service-account key file: ask the owner to place "
                                 "it on this machine and set GOOGLE_APPLICATION_CREDENTIALS to its path "
                                 "(harnsy's Google key does not reach it)")
            return "file"
        if has_proxy:
            return "proxy"
        if has_file:
            return "file"
        raise SystemExit(f"error: no access to GA4. Hire with the harnsy key '{self.key}', or set "
                         "GOOGLE_APPLICATION_CREDENTIALS to a service-account key file the owner placed on this machine")

    def describe(self):
        if self.route == "mock":
            return f"local test server {self.api_base} (DEMO, no credentials)"
        if self.route == "proxy":
            return f"harnsy key proxy, key '{self.key}' (read-only)"
        return "service-account key file, scope " + SCOPES[(self.service, self.write)].rsplit("/", 1)[1]

    # --- token for the file route ---------------------------------------------------------------
    def _access_token(self):
        if self._token and time.time() < self._token_exp - 60:
            return self._token
        path = os.path.expanduser(os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
        try:
            info = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"error: cannot read the key file named by GOOGLE_APPLICATION_CREDENTIALS ({type(e).__name__})")
        if info.get("type") != "service_account" or "private_key" not in info:
            raise SystemExit("error: GOOGLE_APPLICATION_CREDENTIALS is not a service-account key file")
        now = int(time.time())
        claims = {"iss": info["client_email"], "scope": SCOPES[(self.service, self.write)],
                  "aud": info.get("token_uri", "https://oauth2.googleapis.com/token"), "iat": now, "exp": now + 3600}
        signing_input = _b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + b"." + _b64(json.dumps(claims).encode())
        r, w = os.pipe()  # the private key reaches openssl through a pipe, never a file or an argument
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
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as e:
            raise SystemExit(f"error: Google's token service did not answer: {type(e).__name__}")
        self._token, self._token_exp = tok["access_token"], time.time() + int(tok.get("expires_in", 3600))
        return self._token

    # --- calls ----------------------------------------------------------------------------------
    def call(self, method, api, path, body=None, query=None):
        """api: ga4-admin, ga4-data or gtm. path without a leading slash, e.g. 'v1beta/properties/1/keyEvents'.
        Returns parsed JSON ({} for an empty body)."""
        if any(p in path for p in FORBIDDEN_PATH_PARTS):
            raise SystemExit(f"error: {path} makes, publishes or manages container versions or users; "
                             "this employee never does that: the owner does it in Tag Manager")
        if self.service == "gtm" and method == "DELETE":
            raise SystemExit(f"error: DELETE {path}: this employee never deletes anything in Tag Manager (a duplicate is paused)")
        if method != "GET" and not self.write and not path.endswith((":runReport", ":batchRunReports")):
            raise SystemExit(f"error: {method} {path} writes; this client was opened read-only")
        host = HOSTS[api]
        qs = ("?" + urllib.parse.urlencode(query)) if query else ""
        if self.route == "mock":
            url = urllib.parse.urlunsplit(("http", self.api_base, f"/{host}/{path}", qs.lstrip("?"), ""))
            headers = {}
        elif self.route == "proxy":
            addr = os.environ["HARNSY_AGENT_ADDR"].split("://", 1)[-1].rstrip("/")
            key = urllib.parse.quote(self.key, safe="")
            url = urllib.parse.urlunsplit(("http", addr, f"/proxy/{key}/{path}", qs.lstrip("?"), ""))
            headers = {"X-Harnsy-Seat": os.environ["HARNSY_PROXY_TOKEN"], "X-Harnsy-Host": host}
        else:
            url = f"https://{host}/{path}{qs}"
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
            code, msg = "", raw[:200]
            try:
                j = json.loads(raw)
                err = j.get("error")
                code = j.get("code") or (err.get("status") if isinstance(err, dict) else "") or ""
                msg = err if isinstance(err, str) else (err or {}).get("message", "") or j.get("message", "")
            except ValueError:
                pass
            if e.code >= 500:
                raise Unknown(redact(f"HTTP {e.code} {code}: {msg}"))
            raise Refused(e.code, str(code), redact(str(msg)[:300]))
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            # timeouts (socket.timeout on 3.9), TLS errors, broken or cut answers: the call may have reached Google
            raise Unknown(redact(f"no answer: {type(e).__name__}: {e}"))
        try:
            return json.loads(raw) if raw.strip() else {}
        except ValueError:
            raise Unknown("answer not readable after a 2xx")

    def list_all(self, api, path, field, query=None):
        """GET a list and follow nextPageToken; returns the items of `field`."""
        out, q = [], dict(query or {})
        for _ in range(50):
            page = self.call("GET", api, path, query=q or None)
            out += page.get(field, [])
            tok = page.get("nextPageToken")
            if not tok:
                return out
            q["pageToken"] = tok
        return out
