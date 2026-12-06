#!/usr/bin/env node
// Copyright (c) 2026 Pavel Buchnev (harnsy)
// SPDX-License-Identifier: MIT
//
// capture.mjs: render a deterministic Three.js scene (scene.html + scene.mjs, or any page that
// exposes the same window.__scene contract) frame by frame in a headless Chromium, and save
// every frame as a PNG. Time comes only from the frame number: the page never runs its own loop.
//
// The project folder is served on 127.0.0.1 by this script; every request to any other host is
// blocked and listed, and a blocked request fails the capture (no network assets at render time).
// After the run it renders a few frames again in a shuffled order and compares their SHA-256:
// equal hashes mean the scene does not depend on the order frames were drawn in.
//
// Output: <out>/frame-00001.png ... and <out>/capture.json (frames, hashes, browser, three.js
// revision, blocked requests, the shuffled check). Next: the encode-deliver skill.

import crypto from 'node:crypto';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { parseArgs } from 'node:util';

const HELP = `usage: node capture.mjs --project <dir> --out <dir> [options]

Renders scene.html?shot=...&track=... from <dir> frame by frame into PNG files.

options:
  --project DIR       folder served as the web root (scene.html, scene.mjs, node_modules/three, assets/)
  --out DIR           where the PNG frames and capture.json go (created; old frame-*.png removed)
  --page FILE         page inside the project (default scene.html)
  --shot FILE         shot file, relative to the project (default shot.json)
  --track FILE        baked track, relative to the project (default track.json)
  --from N            first frame, 0-based (default 0)
  --to N              stop before this frame (default: all frames)
  --verify N          frames rendered again in a shuffled order and compared (default 6; 0 = off)
  --gpu               use the machine's GPU instead of the software renderer (faster, may differ per machine)
  --browser PATH      Chromium or headless-shell binary (default: Playwright's own)
  --playwright SPEC   module to import: a package name or a path to its index.mjs
                      (default: "playwright-core", then "playwright", resolved from the project)
  --timeout S         seconds to wait for the scene to load (default 120)
  -h, --help          this text`;

let a;
try {
  a = parseArgs({
    options: {
      project: { type: 'string' }, out: { type: 'string' }, page: { type: 'string' }, shot: { type: 'string' },
      track: { type: 'string' }, from: { type: 'string' }, to: { type: 'string' }, verify: { type: 'string' },
      gpu: { type: 'boolean' }, browser: { type: 'string' }, playwright: { type: 'string' },
      timeout: { type: 'string' }, help: { type: 'boolean', short: 'h' },
    },
  }).values;
} catch (e) {
  console.error(String(e.message || e)); console.error(HELP); process.exit(2);
}
if (a.help) { console.log(HELP); process.exit(0); }
if (!a.project || !a.out) { console.error(HELP); process.exit(2); }

const ROOT = path.resolve(a.project);
const OUT = path.resolve(a.out);
const PAGE = a.page || 'scene.html';
const SHOT = a.shot || 'shot.json';
const TRACK = a.track || 'track.json';
const VERIFY = Number(a.verify ?? 6);
const TIMEOUT = Number(a.timeout || 120) * 1000;

async function loadPlaywright() {
  const { createRequire } = await import('node:module');
  const req = createRequire(path.join(ROOT, 'package.json'));
  const specs = a.playwright ? [a.playwright] : ['playwright-core', 'playwright'];
  for (const spec of specs) {
    try {
      const resolved = spec.includes('/') && fs.existsSync(spec) ? path.resolve(spec) : req.resolve(spec);
      const mod = await import(resolved.startsWith('/') ? 'file://' + resolved : resolved);
      return mod.chromium || mod.default?.chromium;
    } catch { /* try the next one */ }
  }
  console.error('error: Playwright not found. In the project folder: npm install playwright-core (ask the owner first)');
  process.exit(2);
}

const TYPES = {
  '.html': 'text/html', '.mjs': 'text/javascript', '.js': 'text/javascript', '.json': 'application/json',
  '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
  '.glb': 'model/gltf-binary', '.gltf': 'model/gltf+json', '.bin': 'application/octet-stream',
  '.hdr': 'application/octet-stream', '.exr': 'application/octet-stream', '.ktx2': 'image/ktx2',
  '.wasm': 'application/wasm', '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.otf': 'font/otf',
};

function serve() {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, LOCAL);
    const file = path.resolve(ROOT, '.' + decodeURIComponent(url.pathname));
    if (!file.startsWith(ROOT + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      res.writeHead(404); res.end('not found'); return;
    }
    res.writeHead(200, { 'content-type': TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream' });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

const LOCAL = ['http', '//127.0.0.1'].join(':'); // plain HTTP, loopback only: the project folder, nothing else
const sha = (buf) => crypto.createHash('sha256').update(buf).digest('hex');

async function main() {
  for (const f of [PAGE, SHOT, TRACK]) {
    if (!fs.existsSync(path.join(ROOT, f))) { console.error(`error: ${f} not found in ${ROOT}`); process.exit(2); }
  }
  const track = JSON.parse(fs.readFileSync(path.join(ROOT, TRACK), 'utf8'));
  const W = track.width; const H = track.height;
  const from = Number(a.from || 0);
  const to = Math.min(Number(a.to || track.frames), track.frames);
  if (!(from >= 0 && to > from)) { console.error('error: bad --from/--to'); process.exit(2); }

  const chromium = await loadPlaywright();
  const server = await serve();
  const origin = `${LOCAL}:${server.address().port}`;
  const args = a.gpu ? [] : ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--use-gl=angle'];
  const browser = await chromium.launch({ headless: true, executablePath: a.browser || undefined, args });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const blocked = [];
  const problems = [];
  await page.route('**/*', (route) => {
    const u = route.request().url();
    if (u.startsWith(origin + '/') || u.startsWith('data:') || u.startsWith('blob:')) return route.continue();
    blocked.push(u);
    return route.abort();
  });
  page.on('pageerror', (e) => problems.push(`page error: ${e.message}`));
  page.on('console', (m) => { if (m.type() === 'error') problems.push(`console: ${m.text()}`); });
  page.on('requestfailed', (r) => { if (r.url().startsWith(origin)) problems.push(`failed: ${r.url()}`); });

  const started = Date.now();
  await page.goto(`${origin}/${PAGE}?shot=${encodeURIComponent(SHOT)}&track=${encodeURIComponent(TRACK)}`);
  await page.waitForFunction(() => !!window.__sceneReady, null, { timeout: TIMEOUT });
  const ok = await page.evaluate(() => window.__sceneReady);
  if (!ok) {
    const why = await page.evaluate(() => window.__sceneError);
    console.error(`error: the scene did not load:\n${why}`);
    if (blocked.length) console.error(`blocked requests:\n  ${blocked.join('\n  ')}`);
    await browser.close(); server.close(); process.exit(1);
  }
  const info = await page.evaluate(() => window.__scene.info);

  fs.mkdirSync(OUT, { recursive: true });
  for (const f of fs.readdirSync(OUT)) if (/^frame-\d+\.png$/.test(f)) fs.unlinkSync(path.join(OUT, f));

  const grab = async (i) => {
    const url = await page.evaluate(async (n) => {
      await window.__scene.seek(n);
      return document.querySelector('canvas').toDataURL('image/png');
    }, i);
    return Buffer.from(url.slice(url.indexOf(',') + 1), 'base64');
  };

  const files = [];
  for (let i = from; i < to; i++) {
    const buf = await grab(i);
    const name = `frame-${String(i + 1).padStart(5, '0')}.png`;
    fs.writeFileSync(path.join(OUT, name), buf);
    files.push({ frame: i, file: name, sha256: sha(buf) });
    if ((i - from) % 30 === 0 || i === to - 1) process.stdout.write(`frame ${i + 1}/${track.frames}\n`);
  }

  // shuffled re-render: the same frame must give the same pixels whatever was drawn before it
  const verify = { checked: [], mismatches: [] };
  if (VERIFY > 0 && files.length > 1) {
    let seed = track.seed >>> 0;
    const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
    const pick = [...files].sort(() => rnd() - 0.5).slice(0, Math.min(VERIFY, files.length));
    for (const f of pick) {
      const again = sha(await grab(f.frame));
      verify.checked.push(f.frame);
      if (again !== f.sha256) verify.mismatches.push(f.frame);
    }
  }

  const version = browser.version();
  await browser.close();
  server.close();
  const report = {
    shot: track.shot, version: track.version, approved: track.approved === true, fps: track.fps, width: W, height: H, seed: track.seed,
    frames_total: track.frames, from, to, renderer: a.gpu ? 'gpu' : 'swiftshader', browser: version,
    three: info.three, seconds: Math.round((Date.now() - started) / 100) / 10,
    blocked, problems, verify, files,
  };
  fs.writeFileSync(path.join(OUT, 'capture.json'), JSON.stringify(report, null, 1));
  let bad = false;
  if (blocked.length) { bad = true; console.error(`error: ${blocked.length} request(s) left the project folder and were blocked:\n  ${blocked.join('\n  ')}`); }
  if (verify.mismatches.length) { bad = true; console.error(`error: frames ${verify.mismatches.join(', ')} differ when drawn again: something in the scene depends on time or order`); }
  for (const p of problems) console.error(`warning: ${p}`);
  if (!report.approved) console.log('DRAFT: the track has no owner\'s OK recorded; these frames are a draft, not the final render');
  console.log(`${bad ? 'FAILED' : 'ok'}: ${report.approved ? '' : 'DRAFT '}${files.length} frames ${W}x${H} at ${track.fps} fps -> ${OUT} ` +
    `(three r${info.three}, ${version}, ${report.renderer}, ${report.seconds} s; shuffled check ${verify.checked.length - verify.mismatches.length}/${verify.checked.length} equal)`);
  process.exit(bad ? 1 : 0);
}

main().catch((e) => { console.error(`error: ${e.stack || e}`); process.exit(1); });
