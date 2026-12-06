#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Generate one take of one approved shot with Runway or the Gemini API, on the hirer's own key.

usage:
  python3 gen.py run  <shots.json> --shot <id> --take <n> [--budget <work>/budget.json] [--work work]
                      [--dry-run] [--first-live] [options]
  python3 gen.py poll <shots.json> --shot <id> --take <n> [--budget <work>/budget.json] [--work work] [options]

run --dry-run  Builds the exact request (method, URL, headers, JSON body) and prints it and writes
               it to <work>/requests/<shot>-t<n>.json, with the key shown only by where it comes
               from (harnsy's key proxy or an environment variable) and each inline image as its
               file name, size and SHA-256.
               Sends nothing and needs no key. Logs a "dry-run" line in the ledger (cost 0).
run            The paid call. Refuses unless: the budget file exists and is not for dry runs only,
               the shot list is the one approved (same SHA-256), this shot and take number are in
               the budget, this take was never attempted before, and committed spend plus this
               take's estimate stays within the cap. Before the first live call to a provider it
               also needs --first-live (one cheap shot the owner picked; see SKILL.md). Then:
               submit, poll, download to <work>/takes/<shot>-t<n>.mp4, and log every step with
               the estimated and actual cost in <work>/ledger.jsonl.
poll           Resumes a take that was submitted but not finished (Runway task id or Gemini file
               in <work>/takes/<shot>-t<n>.json). Never submits again. Needs the budget file (default
               <work>/budget.json) for the cost figures.

Providers (request shapes from the official API references, read 2026-12-06):
  runway  POST {base}/v1/text_to_video or /v1/image_to_video, headers Authorization: Bearer,
          X-Runway-Version: 2024-11-06; poll GET {base}/v1/tasks/{id} (not more often than every
          5 s); download output[0] (a signed URL; the key is not sent there). Key: RUNWAYML_API_SECRET.
  gemini  POST {base}/v1beta/interactions (model gemini-omni-1.2-flash, response_format video,
          delivery uri), header x-goog-api-key; the call returns when the video is made; then poll
          GET {base}/v1beta/files/{id} until ACTIVE and download {id}:download?alt=media.
          Key: GEMINI_API_KEY.

Keys, two ways (the first that is set wins):
  harnsy's key proxy  RUNWAY_KEY_NAME / GEMINI_KEY_NAME name a key the hirer keeps in harnsy (for
          example runway, gemini). The request goes to the proxy on this machine
          (HARNSY_AGENT_ADDR, path /proxy/<name>/<path>) with the seat token from HARNSY_PROXY_TOKEN
          in X-Harnsy-Seat and the real host in X-Harnsy-Host; harnsy adds the key, so this script
          never sees it and sends no Authorization or x-goog-api-key header. The proxy carries at
          most 10 MB a request and waits at most 10 minutes: --gen-timeout is capped at 590 s and
          a request body over 9 MB (inline reference images) is refused in this mode.
  environment         RUNWAYML_API_SECRET / GEMINI_API_KEY exported in the shell that started you.
Neither is ever printed or written to a file or log; any text this script prints or logs has the
key's and the seat token's value replaced by ***. A key is sent only over https, or over http to
this machine (the proxy, or the local test server mock_server.py).

Retries: a create request is repeated only on an answer the provider documents as not started
(Runway 429, 502, 503, 504; Gemini 429), at most --retries times with growing waits. After the
retries, a 4xx answer is logged "refused" (cost 0; the take may be sent again once fixed). Any
other outcome, a 5xx (the proxy's 502 and 504 included), a timeout or a lost connection, is
logged "unknown" and NOT repeated: the work may have started and may be charged; check the
provider's dashboard first. A failed task is never resubmitted by this script (a moderated task
may be charged: Runway charges input-moderation failures).

options:
  --runway-base URL   default https://api.dev.runwayml.com
  --gemini-base URL   default https://generativelanguage.googleapis.com
  --poll-every S      seconds between status checks (default 6, at least 5 against Runway's host)
  --max-wait S        give up polling after this long; the take stays resumable (default 1200)
  --retries N         retries of a rejected create or a failed status check (default 3)
  --backoff S         first retry wait in seconds, doubled each time, plus up to 50% jitter (default 2)
  --gen-timeout S     HTTP timeout of the Gemini create call (default 900; at most 590 through the proxy)
  --mock-port N       send both providers' requests to mock_server.py on this machine's port N

Exit code: 0 ok, 1 usage or setup error, 3 refused by the gate, 4 the provider refused or the
task failed, 5 still running or the outcome is unknown (see the message).
"""
import argparse
import base64
import datetime as dt
import hashlib
import ipaddress
import json
import os
import random
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

RUNWAY_BASE = 'https://api.dev.runwayml.com'
GEMINI_BASE = 'https://generativelanguage.googleapis.com'
RUNWAY_VERSION = '2024-11-06'
KEYS = {'runway': 'RUNWAYML_API_SECRET', 'gemini': 'GEMINI_API_KEY'}
KEY_NAME = {'runway': 'RUNWAY_KEY_NAME', 'gemini': 'GEMINI_KEY_NAME'}
PROXY_MAX_BODY = 9_000_000      # bytes; the proxy takes at most 10 MB a request
PROXY_MAX_WAIT = 590            # seconds; the proxy waits at most 10 minutes for an answer
VEO = {'veo3.1', 'veo3.1_fast'}
MIME = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
SECRETS = []


class Transport(Exception):
    """No HTTP answer: timeout, refused or dropped connection."""


def scrub(text):
    text = str(text)
    for s in SECRETS:
        if s:
            text = text.replace(s, '***')
    return text


def say(msg):
    print(scrub(msg), flush=True)


def die(msg, code=1):
    say(msg)
    sys.exit(code)


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def sha_file(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def is_local(url):
    host = urllib.parse.urlsplit(url).hostname or ''
    if host == 'localhost':
        return True
    try:
        return all(ipaddress.ip_address(a[4][0]).is_loopback for a in socket.getaddrinfo(host, None))
    except (OSError, ValueError):
        return False


def safe_base(url, name):
    u = urllib.parse.urlsplit(url)
    if u.scheme == 'https' or (u.scheme == 'http' and is_local(url)):
        return url.rstrip('/')
    die(f'{name}: a key goes only over https, or over http to this machine; refused {u.scheme}://{u.netloc}')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None          # never forward a key to another address


OPENER = urllib.request.build_opener(NoRedirect)


def http(method, url, headers=None, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=dict(headers or {}))
    if data is not None:
        req.add_header('Content-Type', 'application/json')
    try:
        with OPENER.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read() or b''
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError) as e:
        raise Transport(str(getattr(e, 'reason', e)))


def wait_for(attempt, o, headers=None):
    ra = (headers or {}).get('Retry-After') or (headers or {}).get('retry-after')
    if ra and str(ra).isdigit():
        delay = float(ra)
    else:
        delay = o.backoff * (2 ** attempt)
        delay += random.uniform(0, delay / 2)
    say(f'  waiting {delay:.1f} s before retry {attempt + 1} of {o.retries}')
    time.sleep(delay)


def jbody(raw):
    try:
        return json.loads(raw.decode() or '{}')
    except ValueError:
        return {'raw': raw[:300].decode(errors='replace')}


# ---------- requests ----------

def inline(path):
    with open(path, 'rb') as f:
        data = f.read()
    mime = MIME.get(os.path.splitext(path)[1].lower())
    if not mime:
        die(f'{path}: only JPEG, PNG or WebP reference images')
    return mime, base64.b64encode(data).decode(), {'file': path, 'bytes': len(data),
                                                    'sha256': hashlib.sha256(data).hexdigest()}


def build(doc, shot, base_dir, o):
    """Return (provider, method, url, headers without key, body, body for display)."""
    prov, model, mode = shot['provider'], shot['model'], shot.get('mode', 'text')
    extra = shot.get('extra') or {}
    if 'contentModeration' in json.dumps(extra):
        die('refused: "extra" may not change the provider\'s content moderation', 3)
    refs = sorted(shot.get('references') or [], key=lambda r: {'first': 0, 'last': 1}.get(r.get('role'), 2))
    imgs = []
    for r in refs:
        p = r['path'] if os.path.isabs(r['path']) else os.path.join(base_dir, r['path'])
        m, b, info = inline(p)
        imgs.append((r, m, b, info | {'file': r['path']}))
    if prov == 'runway':
        base = safe_base(o.runway_base, '--runway-base')
        endpoint = 'image_to_video' if mode == 'image' else 'text_to_video'
        body = {'model': model, 'promptText': shot['prompt'], 'ratio': shot['ratio'], 'duration': shot['seconds']}
        show = dict(body)
        if model in VEO:
            body['audio'] = show['audio'] = bool(shot.get('audio', True))
            if shot.get('negative'):
                body['negativePrompt'] = show['negativePrompt'] = shot['negative']
        if 'seed' in shot:
            body['seed'] = show['seed'] = shot['seed']
        if mode == 'image':
            body['promptImage'] = [{'uri': f'data:{m};base64,{b}', 'position': r['role']} for r, m, b, _ in imgs]
            show['promptImage'] = [{'uri': f'<data URI of {i["file"]}: {i["bytes"]} bytes, sha256 {i["sha256"][:16]}...>',
                                    'position': r['role']} for r, m, b, i in imgs]
        body.update(extra); show.update(extra)
        tags = f'project:{doc.get("project", "")[:40]},shot:{shot["id"]}'
        headers = {'X-Runway-Version': RUNWAY_VERSION, 'X-Runway-Tags': tags}
        return prov, 'POST', f'{base}/v1/{endpoint}', headers, body, show
    if prov == 'gemini':
        base = safe_base(o.gemini_base, '--gemini-base')
        rf = {'type': 'video', 'aspect_ratio': shot.get('aspect', '16:9'), 'resolution': shot.get('resolution', '720p'),
              'duration': f'{int(shot["seconds"])}s', 'delivery': 'uri'}
        if imgs:
            inp = [{'type': 'image', 'data': b, 'mime_type': m} for r, m, b, _ in imgs] + [{'type': 'text', 'text': shot['prompt']}]
            sinp = [{'type': 'image', 'data': f'<base64 of {i["file"]}: {i["bytes"]} bytes, sha256 {i["sha256"][:16]}...>',
                     'mime_type': m} for r, m, b, i in imgs] + [{'type': 'text', 'text': shot['prompt']}]
        else:
            inp = sinp = shot['prompt']
        body = {'model': model, 'input': inp, 'response_format': rf}
        show = {'model': model, 'input': sinp, 'response_format': rf}
        body.update(extra); show.update(extra)
        return prov, 'POST', f'{base}/v1beta/interactions', {}, body, show
    die(f'unknown provider {prov!r}')


class Cred:
    """How a provider call is authorised: through harnsy's key proxy, or with a key from the environment."""

    def __init__(self, prov):
        self.prov = prov
        self.name = os.environ.get(KEY_NAME[prov])
        self.proxy = bool(self.name)
        self.key = None if self.proxy else os.environ.get(KEYS[prov])

    def ready(self):
        """Die with what is missing; register every secret for scrubbing."""
        if self.proxy:
            miss = [v for v in ('HARNSY_AGENT_ADDR', 'HARNSY_PROXY_TOKEN') if not os.environ.get(v)]
            if miss:
                die(f'{KEY_NAME[self.prov]} is set, but {", ".join(miss)} is not: run inside a harnsy seat, '
                    f'or unset {KEY_NAME[self.prov]} and use {KEYS[self.prov]} in the environment')
            SECRETS.append(os.environ['HARNSY_PROXY_TOKEN'])
        else:
            if not self.key:
                die(f'no key: set {KEY_NAME[self.prov]} to the name of the key the hirer keeps in harnsy, or have the '
                    f'hirer export {KEYS[self.prov]}; never paste a key into chat or a file')
            SECRETS.append(self.key)

    def wrap(self, url, headers=None):
        """Return (url to call, headers with authorisation) for a request meant for url."""
        headers = dict(headers or {})
        if not self.proxy:
            if self.prov == 'runway':
                headers['Authorization'] = f'Bearer {self.key}'
            else:
                headers['x-goog-api-key'] = self.key
            return url, headers
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or is_local(url):
            die(f'{KEY_NAME[self.prov]} is set, but {u.netloc} is not a public https host: harnsy\'s key proxy calls '
                f'only public https hosts; for the local mock, unset {KEY_NAME[self.prov]}')
        proxied = urllib.parse.urlunsplit(('http', os.environ['HARNSY_AGENT_ADDR'],
                                           '/proxy/' + urllib.parse.quote(self.name, safe='') + u.path, u.query, ''))
        headers['X-Harnsy-Seat'] = os.environ['HARNSY_PROXY_TOKEN']
        headers['X-Harnsy-Host'] = u.hostname or ''
        return proxied, headers

    def label(self, url):
        """Headers and address for the dry run, with no secret in them."""
        if self.proxy:
            u = urllib.parse.urlsplit(url)
            return ({'X-Harnsy-Seat': '<HARNSY_PROXY_TOKEN from the environment, not shown>',
                     'X-Harnsy-Host': u.hostname},
                    f'harnsy key proxy: <HARNSY_AGENT_ADDR>/proxy/{self.name}{u.path} (harnsy adds the key "{self.name}")')
        if self.prov == 'runway':
            return {'Authorization': f'Bearer <{KEYS[self.prov]} from the environment, not shown>'}, 'direct'
        return {'x-goog-api-key': f'<{KEYS[self.prov]} from the environment, not shown>'}, 'direct'


def outcome(status):
    """refused: a 4xx answer, the work did not start; unknown: anything else that is not 200."""
    return 'ok' if status == 200 else 'refused' if 400 <= status < 500 else 'unknown'


# ---------- ledger and gate ----------

class Ledger:
    def __init__(self, path):
        self.path = path

    def events(self):
        out = {}
        if os.path.exists(self.path):
            with open(self.path, encoding='utf-8') as f:
                for line in f:
                    if line.strip():
                        e = json.loads(line)
                        out.setdefault((e['shot'], e['take']), []).append(e)
        return out

    def add(self, **e):
        e = {'t': now(), **e}
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, 'a', encoding='utf-8') as f:
            f.write(scrub(json.dumps(e)) + '\n')


def committed(evs):
    last = evs[-1]
    if last['event'] == 'dry-run':
        return 0.0
    if last.get('actual_usd') is not None:
        return float(last['actual_usd'])
    return max([float(e.get('est_usd') or 0) for e in evs] + [float(e.get('provider_est_usd') or 0) for e in evs])


def gate(o, shots_path, shot, ledger):
    """Return (ok, message, budget line)."""
    if not o.budget or not os.path.exists(o.budget):
        return False, 'no budget file: the owner has not approved a cost estimate (cost-gate approve)', None
    with open(o.budget, encoding='utf-8') as f:
        b = json.load(f)
    if b.get('shots_sha256') != sha_file(shots_path):
        return False, 'the shot list changed after the owner approved it: estimate and ask again', None
    line = (b.get('shots') or {}).get(shot['id'])
    if not line:
        return False, f'shot {shot["id"]} is not in the approved budget', None
    if o.take < 1 or o.take > int(line['takes']):
        return False, f'take {o.take} of shot {shot["id"]}: take numbers run from 1 to {line["takes"]}, as the owner approved', line
    evs = ledger.events()
    prior = [e for e in evs.get((shot['id'], o.take), []) if e['event'] != 'dry-run']
    if prior and prior[-1]['event'] != 'refused':      # a refused create never started: it may be sent again
        return False, (f'take {o.take} of shot {shot["id"]} was already attempted (last: {prior[-1]["event"]}); '
                       'use poll to resume it, or ask before a new take number'), line
    spent = sum(committed(v) for v in evs.values())
    est = float(line['usd_per_take'])
    if spent + est > float(b['cap_usd']) + 1e-9:
        return False, (f'over the cap: committed USD {spent:.2f} + this take USD {est:.2f} > cap USD '
                       f'{float(b["cap_usd"]):.2f}; ask the owner'), line
    if b.get('dry_run_only'):
        return False, 'the budget is for dry runs only (example rates): fill real rates and ask the owner again', line
    return True, f'gate ok: committed USD {spent:.2f} + this take USD {est:.2f} <= cap USD {float(b["cap_usd"]):.2f}', line


# ---------- providers ----------

def submit(o, method, url, headers, body, retried_codes, timeout):
    for attempt in range(o.retries + 1):
        status, h, raw = http(method, url, headers, body, timeout)   # Transport propagates: outcome unknown
        if status in retried_codes and attempt < o.retries:
            say(f'  provider answered {status} (documented as not started)')
            wait_for(attempt, o, h)
            continue
        return status, h, jbody(raw)
    return status, h, jbody(raw)


def get_json(o, url, headers):
    fails = 0
    while True:
        try:
            status, h, raw = http('GET', url, headers, None, 60)
        except Transport as e:
            status, h, raw = 0, {}, str(e).encode()
        if status == 200:
            return jbody(raw)
        if status in (0, 429, 500, 502, 503, 504) and fails < o.retries:
            say(f'  status check answered {status or "no connection"}')
            wait_for(fails, o, h)
            fails += 1
            continue
        raise Transport(f'status check failed: {status} {raw[:200].decode(errors="replace")}')


def download(url, dest, cred=None):
    """Fetch url to dest. With cred, the request is authorised (directly or through the proxy) only
    while it stays on the key's host; a redirect elsewhere is followed without any key or token."""
    if os.path.exists(dest):
        die(f'refusing to overwrite {dest}')
    host = urllib.parse.urlsplit(url).netloc
    for hop in range(4):
        u = urllib.parse.urlsplit(url)
        if not (u.scheme == 'https' or (u.scheme == 'http' and is_local(url))):
            die(f'refusing to download over {u.scheme}: {u.netloc}')
        if cred is not None and u.netloc == host:
            call, headers = cred.wrap(url)
        else:
            call, headers = url, {}
        req = urllib.request.Request(call, headers=headers)
        try:
            with OPENER.open(req, timeout=300) as r, open(dest + '.part', 'wb') as f:
                while True:
                    chunk = r.read(1 << 16)
                    if not chunk:
                        break
                    f.write(chunk)
            os.replace(dest + '.part', dest)
            return
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get('Location'):
                url = urllib.parse.urljoin(url, e.headers['Location'])   # another host: no key, no token
                continue
            raise Transport(f'download failed: HTTP {e.code}')
    raise Transport('download failed: too many redirects')


def runway_run(o, ctx, cred):
    est = ctx['est']
    led, shot, take = ctx['ledger'], ctx['shot']['id'], o.take
    led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='submitting', est_usd=est)
    url, headers = cred.wrap(ctx['url'], ctx['headers'])
    try:
        status, h, resp = submit(o, 'POST', url, headers, ctx['body'], {429, 502, 503, 504}, 120)
    except Transport as e:
        led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='unknown', est_usd=est,
                note=f'no answer to the create request ({e}); not repeated')
        die('the create request got no answer: the task may exist and may cost money. Check the tasks in the '
            'Runway developer portal before any new call. Not repeated.', 5)
    said = str(resp.get('error', resp))[:300]
    if outcome(status) == 'refused':
        led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='refused', est_usd=est,
                actual_usd=0.0, note=f'HTTP {status}: {said}')
        die(f'refused before any work started: HTTP {status}: {said}', 4)
    if status != 200 or 'id' not in resp:
        led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='unknown', est_usd=est,
                note=f'HTTP {status}: {said}; not repeated')
        die(f'the create request ended with HTTP {status} ({said}): the task may have started and may be charged. '
            'Check the tasks in the Runway developer portal before any new call. Not repeated.', 5)
    pe = (resp.get('estimatedCost') or {}).get('credits')
    meta = ctx['meta'] | {'task_id': resp['id'], 'status': 'submitted', 'submitted_at': now(),
                          'provider_estimate_credits': pe}
    ctx['save'](meta)
    led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='submitted', est_usd=est,
            provider_est_usd=None if pe is None or ctx['usd_per_unit'] is None else pe * ctx['usd_per_unit'],
            task_id=resp['id'])
    say(f'  submitted: task {resp["id"]}' + (f', provider estimate up to {pe} credits' if pe is not None else ''))
    return runway_poll(o, ctx, cred, meta)


def runway_poll(o, ctx, cred, meta):
    led, shot, take, est = ctx['ledger'], ctx['shot']['id'], o.take, ctx['est']
    base = safe_base(o.runway_base, '--runway-base')
    every = o.poll_every if is_local(base) else max(o.poll_every, 5)
    start = time.time()
    while True:
        try:
            t = get_json(o, *cred.wrap(f'{base}/v1/tasks/{meta["task_id"]}', {'X-Runway-Version': RUNWAY_VERSION}))
        except Transport as e:
            led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='timeout', est_usd=est,
                    task_id=meta['task_id'], note=str(e)[:200])
            die(f'{e}; the task keeps running at the provider. Resume with: gen.py poll ... --shot {shot} --take {take}', 5)
        st = t.get('status')
        say(f'  task {meta["task_id"]}: {st}' + (f' {round(100 * t["progress"])}%' if isinstance(t.get('progress'), (int, float)) else ''))
        if st in ('SUCCEEDED', 'FAILED', 'CANCELLED'):
            break
        if time.time() - start > o.max_wait:
            led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='timeout', est_usd=est,
                    task_id=meta['task_id'], note=f'still {st} after {o.max_wait} s')
            die(f'still {st} after {o.max_wait} s; resume with: gen.py poll ... --shot {shot} --take {take}', 5)
        time.sleep(every)
    credits = (t.get('cost') or {}).get('credits')
    actual = None if credits is None or ctx['usd_per_unit'] is None else credits * ctx['usd_per_unit']
    if st != 'SUCCEEDED':
        note = f'{st}: {t.get("failureCode", "")} {t.get("failure", "")}'.strip()
        ctx['save'](meta | {'status': st.lower(), 'failure': note, 'cost_credits': credits})
        led.add(shot=shot, take=take, provider='runway', model=ctx['shot']['model'], event='failed', est_usd=est,
                actual_usd=actual, task_id=meta['task_id'], note=note[:300] + ('' if actual is not None else '; cost not reported'))
        die(f'the task ended {note}. Not resubmitted: a moderated task may be charged (Runway charges '
            'input-moderation failures). Rewrite the prompt with the owner if it was moderated.', 4)
    outs = t.get('output') or []
    if not outs:
        die('the task succeeded but returned no output URL', 4)
    try:
        download(outs[0], ctx['dest'])
    except Transport as e:
        die(f'{e}; output URLs expire in 24 to 48 hours: resume with poll to fetch fresh URLs', 5)
    finish(ctx, meta, actual, credits_note=f'{credits} credits' if credits is not None else 'cost not reported')
    return 0


def gemini_run(o, ctx, cred):
    led, shot, take, est = ctx['ledger'], ctx['shot']['id'], o.take, ctx['est']
    led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='submitting', est_usd=est)
    url, headers = cred.wrap(ctx['url'])
    try:
        status, h, resp = submit(o, 'POST', url, headers, ctx['body'], {429}, o.gen_timeout)
    except Transport as e:
        led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='unknown', est_usd=est,
                note=f'no answer to the create request ({e}); not repeated')
        die('the create request got no answer: the video may have been made and billed. Check usage in Google AI '
            'Studio before any new call. Not repeated.', 5)
    if outcome(status) == 'refused':
        led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='refused', est_usd=est,
                actual_usd=0.0, note=f'HTTP {status}: {str(resp)[:300]}')
        die(f'refused before any work started: HTTP {status}: {str(resp)[:300]}', 4)
    if status != 200:
        led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='unknown', est_usd=est,
                note=f'HTTP {status}: {str(resp)[:300]}; not repeated')
        die(f'the create request ended with HTTP {status}: the video may have been made and charged. Check usage in '
            'Google AI Studio before any new call. Not repeated.', 5)
    istatus = resp.get('status')
    usage = resp.get('usage') or {}
    meta = ctx['meta'] | {'interaction_id': resp.get('id'), 'status': istatus, 'usage': usage, 'submitted_at': now()}
    if istatus != 'completed':
        ctx['save'](meta)
        led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='failed', est_usd=est,
                note=f'interaction {istatus}: {str(resp.get("errors", ""))[:300]}')
        die(f'the interaction ended {istatus}: {str(resp.get("errors", ""))[:300]}. Not resubmitted.', 4)
    video = find_video(resp)
    if video is None:
        ctx['save'](meta)
        led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='failed', est_usd=est,
                note='completed without a video (a safety filter or a regional limit may have blocked it)')
        die('the interaction completed without a video: a safety filter or a regional limit may have blocked it.', 4)
    if video.get('data'):
        if os.path.exists(ctx['dest']):
            die(f'refusing to overwrite {ctx["dest"]}')
        with open(ctx['dest'], 'wb') as f:
            f.write(base64.b64decode(video['data']))
    else:
        m = re.search(r'files/([A-Za-z0-9_-]+)', video.get('uri', ''))
        if not m:
            die(f'unexpected video reference: {video.get("uri", "")[:120]}', 4)
        meta['file_id'] = m.group(1)
        ctx['save'](meta)
        led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='submitted', est_usd=est,
                task_id=meta['file_id'])
        return gemini_fetch(o, ctx, cred, meta)
    finish(ctx, meta, gemini_actual(ctx, usage), credits_note=f'usage {usage}' if usage else 'usage not reported')
    return 0


def find_video(resp):
    if isinstance(resp.get('output_video'), dict):
        return resp['output_video']
    for step in resp.get('steps') or []:
        if step.get('type') == 'model_output':
            for c in step.get('content') or []:
                if c.get('type') == 'video':
                    return c
    return None


def gemini_actual(ctx, usage):
    rate = ctx['line'].get('usd_per_million_output_tokens') if ctx['line'] else None
    toks = usage.get('total_output_tokens')
    return None if rate is None or toks is None else float(toks) * float(rate) / 1e6


def gemini_fetch(o, ctx, cred, meta):
    base = safe_base(o.gemini_base, '--gemini-base')
    led, shot, take, est = ctx['ledger'], ctx['shot']['id'], o.take, ctx['est']
    start = time.time()
    while True:
        try:
            f = get_json(o, *cred.wrap(f'{base}/v1beta/files/{meta["file_id"]}'))
        except Transport as e:
            led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='timeout', est_usd=est,
                    task_id=meta['file_id'], note=str(e)[:200])
            die(f'{e}; resume with: gen.py poll ... --shot {shot} --take {take}', 5)
        st = f.get('state')
        say(f'  file {meta["file_id"]}: {st}')
        if st == 'ACTIVE':
            break
        if st == 'FAILED':
            led.add(shot=shot, take=take, provider='gemini', model=ctx['shot']['model'], event='failed', est_usd=est,
                    task_id=meta['file_id'], note='file processing FAILED')
            die('the video file failed processing at the provider. Not resubmitted.', 4)
        if time.time() - start > o.max_wait:
            die(f'file still {st} after {o.max_wait} s; resume with poll', 5)
        time.sleep(o.poll_every)
    try:
        download(f'{base}/v1beta/files/{meta["file_id"]}:download?alt=media', ctx['dest'], cred)
    except Transport as e:
        die(f'{e}; resume with poll', 5)
    usage = meta.get('usage') or {}
    finish(ctx, meta, gemini_actual(ctx, usage), credits_note=f'usage {usage}' if usage else 'usage not reported')
    return 0


def finish(ctx, meta, actual, credits_note):
    meta = meta | {'status': 'succeeded', 'file': os.path.basename(ctx['dest']), 'sha256': sha_file(ctx['dest']),
                   'finished_at': now(), 'actual_usd': actual}
    ctx['save'](meta)
    ctx['ledger'].add(shot=ctx['shot']['id'], take=meta['take'], provider=meta['provider'], model=meta['model'],
                      event='succeeded', est_usd=ctx['est'], actual_usd=actual, task_id=meta.get('task_id') or meta.get('file_id'),
                      note=credits_note + ('' if actual is not None else '; counted at the estimate until the actual cost is known'))
    if ctx['real_host']:
        proven = {}
        if os.path.exists(ctx['proven']):
            with open(ctx['proven'], encoding='utf-8') as f:
                proven = json.load(f)
        proven.setdefault(meta['provider'], {'first_take': f'{meta["shot"]}-t{meta["take"]}', 'at': now()})
        with open(ctx['proven'], 'w', encoding='utf-8') as f:
            json.dump(proven, f, indent=2)
    say(f'  saved {ctx["dest"]} ({os.path.getsize(ctx["dest"])} bytes); estimate USD {ctx["est"]:.2f}, '
        f'actual {"USD %.2f" % actual if actual is not None else "not reported (" + credits_note + ")"}')


# ---------- main ----------

def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip()); return 0 if len(sys.argv) > 1 else 1
    cmd = sys.argv[1]
    if cmd not in ('run', 'poll'):
        die(f'unknown command {cmd!r}')
    ap = argparse.ArgumentParser(prog=f'gen.py {cmd}')
    ap.add_argument('shots'); ap.add_argument('--shot', required=True); ap.add_argument('--take', type=int, required=True)
    ap.add_argument('--budget', help='default <work>/budget.json'); ap.add_argument('--work', default='work')
    ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--first-live', action='store_true')
    ap.add_argument('--runway-base', default=RUNWAY_BASE); ap.add_argument('--gemini-base', default=GEMINI_BASE)
    ap.add_argument('--poll-every', type=float, default=6); ap.add_argument('--max-wait', type=float, default=1200)
    ap.add_argument('--retries', type=int, default=3); ap.add_argument('--backoff', type=float, default=2)
    ap.add_argument('--gen-timeout', type=float, default=900); ap.add_argument('--mock-port', type=int)
    o = ap.parse_args(sys.argv[2:])
    if o.mock_port:
        o.runway_base = o.gemini_base = urllib.parse.urlunsplit(('http', f'127.0.0.1:{o.mock_port}', '', '', ''))
    o.budget = o.budget or os.path.join(o.work, 'budget.json')
    with open(o.shots, encoding='utf-8') as f:
        doc = json.load(f)
    shot = next((s for s in doc.get('shots', []) if s.get('id') == o.shot), None)
    if shot is None:
        die(f'no shot {o.shot!r} in {o.shots}')
    base_dir = os.path.dirname(os.path.abspath(o.shots))
    work = os.path.abspath(o.work)
    for r in shot.get('references') or []:
        p = os.path.abspath(r['path'] if os.path.isabs(r['path']) else os.path.join(base_dir, r['path']))
        if os.path.commonpath([p, work]) == work:
            die(f'reference {r["path"]} is inside the work folder; keep the owner\'s files outside work/')
    for d in ('requests', 'takes'):
        os.makedirs(os.path.join(work, d), exist_ok=True)
    name = f'{shot["id"]}-t{o.take}'
    ledger = Ledger(os.path.join(work, 'ledger.jsonl'))
    prov, method, url, headers, body, show = build(doc, shot, base_dir, o)
    real_host = not is_local(url)          # the provider's host decides, not the proxy's local address
    cred = Cred(prov)
    if cred.proxy:
        o.gen_timeout = min(o.gen_timeout, PROXY_MAX_WAIT)
        size = len(json.dumps(body))
        if size > PROXY_MAX_BODY:
            die(f'the request is {size} bytes with its inline reference images; harnsy\'s key proxy carries at most '
                f'10 MB: use smaller reference images (under {PROXY_MAX_BODY} bytes in all)', 3)
    budget_line = None
    if o.budget and os.path.exists(o.budget):
        with open(o.budget, encoding='utf-8') as f:
            budget_line = (json.load(f).get('shots') or {}).get(shot['id'])
    est = float(budget_line['usd_per_take']) if budget_line else 0.0
    meta_path = os.path.join(work, 'takes', name + '.json')

    def save(meta):
        with open(meta_path, 'w', encoding='utf-8') as f:
            f.write(scrub(json.dumps(meta, indent=2)) + '\n')

    ctx = {'shot': shot, 'url': url, 'headers': headers, 'body': body, 'ledger': ledger, 'est': est,
           'line': budget_line,
           'usd_per_unit': None if (budget_line or {}).get('usd_per_unit') is None else float(budget_line['usd_per_unit']),
           'dest': os.path.join(work, 'takes', name + '.mp4'), 'save': save, 'real_host': real_host,
           'proven': os.path.join(work, 'live-proven.json'),
           'meta': {'shot': shot['id'], 'take': o.take, 'provider': prov, 'model': shot['model'], 'generated': True,
                    'ai_label': doc.get('ai_label'), 'prompt': shot['prompt'], 'request': f'requests/{name}.json',
                    'host': urllib.parse.urlsplit(url).netloc, 'via': 'harnsy key proxy' if cred.proxy else 'direct'}}

    if cmd == 'poll':
        if not os.path.exists(meta_path):
            die(f'no record of {name}: nothing to resume')
        with open(meta_path, encoding='utf-8') as f:
            meta = json.load(f)
        if meta.get('status') == 'succeeded':
            die(f'{name} is already downloaded: {meta.get("file")}', 0)
        if budget_line is None:
            die(f'no budget line for {shot["id"]} in {o.budget}: poll needs the approved budget for the cost figures')
        cred.ready()
        ctx['meta'] = meta
        if prov == 'runway' and meta.get('task_id'):
            return runway_poll(o, ctx, cred, meta)
        if prov == 'gemini' and meta.get('file_id'):
            return gemini_fetch(o, ctx, cred, meta)
        die(f'{name} has no task or file to resume (status {meta.get("status")})')

    auth_shown, route = cred.label(url)
    shown = {'method': method, 'url': url, 'sent': route,
             'headers': {**auth_shown, 'Content-Type': 'application/json', **headers}, 'body': show}
    with open(os.path.join(work, 'requests', name + '.json'), 'w', encoding='utf-8') as f:
        json.dump(shown, f, indent=2)
        f.write('\n')
    ok, msg, _ = gate(o, o.shots, shot, ledger)
    sent = [r['path'] for r in shot.get('references') or []]
    if o.dry_run:
        say(f'DRY RUN {name}: nothing is sent. This request would go to {urllib.parse.urlsplit(url).netloc}:')
        say(json.dumps(shown, indent=2))
        say(f'it would send the prompt ({len(shot["prompt"])} characters)' + (f' and {", ".join(sent)}' if sent else '')
            + f' to {prov}; {msg if ok else "a live call would be refused: " + msg}')
        ledger.add(shot=shot['id'], take=o.take, provider=prov, model=shot['model'], event='dry-run', est_usd=est,
                   actual_usd=0.0, note='request built, not sent')
        return 0
    if not ok:
        die('REFUSED: ' + msg, 3)
    proven = {}
    if os.path.exists(ctx['proven']):
        with open(ctx['proven'], encoding='utf-8') as f:
            proven = json.load(f)
    if real_host and prov not in proven and not o.first_live:
        die(f'REFUSED: no live call to {prov} has succeeded from this work folder yet. This client was built from the '
            'official API reference and tested against a local mock, not the live service: start with the one cheap '
            'shot the owner picked for the first live call and pass --first-live.', 3)
    cred.ready()
    cred.wrap(url)                         # a proxy key with a local address stops here, before the ledger
    say(f'{msg}\nsending {name} to {urllib.parse.urlsplit(url).netloc}'
        + (' through harnsy\'s key proxy' if cred.proxy else '')
        + f': the prompt ({len(shot["prompt"])} characters)' + (f' and {", ".join(sent)}' if sent else ''))
    save(ctx['meta'] | {'status': 'submitting'})
    return runway_run(o, ctx, cred) if prov == 'runway' else gemini_run(o, ctx, cred)


if __name__ == '__main__':
    sys.exit(main())
