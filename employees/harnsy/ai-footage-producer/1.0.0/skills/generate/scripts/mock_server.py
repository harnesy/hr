#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""A local test server that imitates the documented Runway and Gemini API video flows, for
checking gen.py without a key and without spending money. It is a test aid, not the services:
a run against it proves the client's request, polling, retry, failure and download code paths,
not that the live services accept the requests.

usage: python3 mock_server.py --clip <any small .mp4> [--port 0] [--key test-key] [--flaky]
                              [--create-status CODE] [--proxy-token TOKEN]

  Runway  POST /v1/text_to_video, /v1/image_to_video -> {"id", "estimatedCost": {"credits"}}
          GET  /v1/tasks/{id} -> PENDING, RUNNING, then SUCCEEDED with output [download URL] and
               cost.credits; a prompt containing MOCK_FAIL ends FAILED with a failureCode
          GET  /download/{id}.mp4 -> the clip (no key needed, like a signed URL)
  Gemini  POST /v1beta/interactions -> status completed, a model_output video with a files/ uri
          GET  /v1beta/files/{id} -> PROCESSING, then ACTIVE
          GET  /v1beta/files/{id}:download?alt=media -> the clip

Checks the key header (Authorization: Bearer <key> or x-goog-api-key), X-Runway-Version, the
model and the duration field, and answers 401 or 400 like the services. --flaky answers the
first create request with 503 and the first status check with 429, to exercise retries.
--create-status answers every create request with that HTTP status (for example 500 or 400), to
check how gen.py logs an outcome that may or may not have been charged.

--proxy-token also stands in for harnsy's key proxy: /proxy/runway/<path> (X-Harnsy-Host
api.dev.runwayml.com) and /proxy/gemini/<path> (X-Harnsy-Host generativelanguage.googleapis.com)
need X-Harnsy-Seat: <token> (else 401 seat_token_required), a known key name (else 403
key_not_allowed) and the key's host (else 403 host_refused), and refuse a request that carries
its own Authorization or x-goog-api-key header; then the key is added, as harnsy does. Point
gen.py at it with HARNSY_AGENT_ADDR=127.0.0.1:<port> and HARNSY_PROXY_TOKEN=<token>.
Prints "listening on 127.0.0.1:<port>" and every request line; binds to 127.0.0.1 only.
"""
import argparse
import json
import re
import urllib.parse
import sys
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROXY_KEYS = {'runway': 'api.dev.runwayml.com', 'gemini': 'generativelanguage.googleapis.com'}
STATE = {'tasks': {}, 'files': {}, 'flaky_post': False, 'flaky_get': False, 'log': []}


def local(handler, path):
    """A plain-http address on this machine, as the real services give signed https URLs."""
    return urllib.parse.urlunsplit(('http', handler.headers.get('Host'), path.split('?')[0],
                                    path.split('?')[1] if '?' in path else '', ''))


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, code, obj=None, raw=None, ctype='application/json'):
        data = raw if raw is not None else json.dumps(obj or {}).encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def note(self):
        line = f'{self.command} {self.path}'
        STATE['log'].append(line)
        print(line, flush=True)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        try:
            return json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            return None

    def proxy_in(self):
        """Unwrap /proxy/<key>/<path> like harnsy's key proxy. False: answered already."""
        self.proxied = False
        m = re.match(r'/proxy/([^/]+)(/.*)$', self.path)
        if not m:
            return True
        if not self.server.proxy_token:
            self.send(404, {'error': 'no proxy here'}); return False
        if self.headers.get('X-Harnsy-Seat') != self.server.proxy_token:
            self.send(401, {'code': 'seat_token_required'}); return False
        if m.group(1) not in PROXY_KEYS:
            self.send(403, {'code': 'key_not_allowed'}); return False
        if self.headers.get('X-Harnsy-Host') != PROXY_KEYS[m.group(1)]:
            self.send(403, {'code': 'host_refused'}); return False
        if self.headers.get('Authorization') or self.headers.get('x-goog-api-key'):
            self.send(400, {'error': 'mock proxy: the client sent its own credentials'}); return False
        self.path, self.proxied = m.group(2), True
        STATE['log'].append(f'  (via proxy key {m.group(1)})')
        print(f'  (via proxy key {m.group(1)})', flush=True)
        return True

    def runway_ok(self):
        if self.proxied:
            return self.headers.get('X-Runway-Version') == '2024-11-06' or self.send(400, {'error': 'X-Runway-Version header is required'})
        if self.headers.get('Authorization') != f'Bearer {self.server.key}':
            self.send(401, {'error': 'Invalid API key'}); return False
        if self.headers.get('X-Runway-Version') != '2024-11-06':
            self.send(400, {'error': 'X-Runway-Version header is required'}); return False
        return True

    def gemini_ok(self):
        if self.proxied:
            return True
        if self.headers.get('x-goog-api-key') != self.server.key:
            self.send(401 if not self.headers.get('x-goog-api-key') else 403, {'error': {'message': 'API key not valid'}})
            return False
        return True

    def do_POST(self):
        self.note()
        if not self.proxy_in():
            return
        if self.path in ('/v1/text_to_video', '/v1/image_to_video'):
            if not self.runway_ok():
                return
            if self.server.flaky and not STATE['flaky_post']:
                STATE['flaky_post'] = True
                self.send(503, {'error': 'shedding load'}); return
            b = self.body()
            if self.server.create_status:
                self.send(self.server.create_status, {'error': f'mock status {self.server.create_status}'}); return
            if not b or 'model' not in b or 'duration' not in b or 'ratio' not in b:
                self.send(400, {'error': 'model, ratio and duration are required'}); return
            if self.path == '/v1/image_to_video' and not b.get('promptImage'):
                self.send(400, {'error': 'promptImage is required'}); return
            tid = str(uuid.uuid4())
            credits = int(b['duration']) * 10
            STATE['tasks'][tid] = {'polls': 0, 'fail': 'MOCK_FAIL' in (b.get('promptText') or ''), 'credits': credits}
            self.send(200, {'id': tid, 'estimatedCost': {'credits': credits}})
            return
        if self.path == '/v1beta/interactions':
            if not self.gemini_ok():
                return
            b = self.body()
            if self.server.create_status:
                self.send(self.server.create_status, {'error': {'message': f'mock status {self.server.create_status}'}}); return
            rf = (b or {}).get('response_format') or {}
            if not b or b.get('model') != 'gemini-omni-1.2-flash' or not re.fullmatch(r'\d+s', str(rf.get('duration', '10s'))):
                self.send(400, {'error': {'message': 'invalid argument'}}); return
            fid = uuid.uuid4().hex[:12]
            STATE['files'][fid] = {'polls': 0}
            secs = int(str(rf.get('duration', '10s'))[:-1])
            self.send(200, {'id': 'v1_' + fid, 'status': 'completed', 'model': b['model'], 'object': 'interaction',
                            'usage': {'total_output_tokens': secs * 5792},
                            'steps': [{'type': 'user_input', 'content': [{'type': 'text', 'text': '...'}]},
                                      {'type': 'model_output', 'content': [{'type': 'video', 'mime_type': 'video/mp4',
                                       'uri': local(self, f'/v1beta/files/{fid}:download?alt=media')}]}]})
            return
        self.send(404, {'error': 'not found'})

    def do_GET(self):
        self.note()
        if not self.proxy_in():
            return
        m = re.fullmatch(r'/v1/tasks/([0-9a-f-]+)', self.path)
        if m:
            if not self.runway_ok():
                return
            if self.server.flaky and not STATE['flaky_get']:
                STATE['flaky_get'] = True
                self.send(429, {'error': 'rate limited'}); return
            t = STATE['tasks'].get(m.group(1))
            if not t:
                self.send(404, {'error': 'not found'}); return
            t['polls'] += 1
            base = {'id': m.group(1), 'createdAt': '2026-12-06T00:00:00Z'}
            if t['polls'] == 1:
                self.send(200, base | {'status': 'PENDING'}); return
            if t['polls'] == 2:
                self.send(200, base | {'status': 'RUNNING', 'progress': 0.5}); return
            if t['fail']:
                self.send(200, base | {'status': 'FAILED', 'failure': 'mock moderation', 'failureCode': 'SAFETY.INPUT.TEXT',
                                       'cost': {'credits': t['credits']}}); return
            self.send(200, base | {'status': 'SUCCEEDED', 'cost': {'credits': t['credits']},
                                   'output': [local(self, f'/download/{m.group(1)}.mp4')]})
            return
        m = re.fullmatch(r'/download/([0-9a-f-]+)\.mp4', self.path)
        if m and m.group(1) in STATE['tasks']:
            if self.headers.get('Authorization'):
                self.send(400, {'error': 'a signed URL takes no Authorization header'}); return
            self.send(200, raw=self.server.clip, ctype='video/mp4'); return
        m = re.fullmatch(r'/v1beta/files/([0-9a-f]+)(:download\?alt=media)?', self.path)
        if m and m.group(1) in STATE['files']:
            if not self.gemini_ok():
                return
            f = STATE['files'][m.group(1)]
            if m.group(2):
                self.send(200, raw=self.server.clip, ctype='video/mp4'); return
            f['polls'] += 1
            self.send(200, {'name': f'files/{m.group(1)}', 'state': 'PROCESSING' if f['polls'] < 2 else 'ACTIVE'})
            return
        self.send(404, {'error': 'not found'})


def main():
    if any(a in ('-h', '--help') for a in sys.argv[1:]):
        print(__doc__.strip()); return 0
    ap = argparse.ArgumentParser()
    ap.add_argument('--clip', required=True); ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--key', default='test-key'); ap.add_argument('--flaky', action='store_true')
    ap.add_argument('--create-status', type=int); ap.add_argument('--proxy-token')
    o = ap.parse_args()
    srv = ThreadingHTTPServer(('127.0.0.1', o.port), H)
    with open(o.clip, 'rb') as f:
        srv.clip = f.read()
    srv.key, srv.flaky, srv.create_status, srv.proxy_token = o.key, o.flaky, o.create_status, o.proxy_token
    print(f'listening on 127.0.0.1:{srv.server_address[1]} (use gen.py --mock-port {srv.server_address[1]})', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
