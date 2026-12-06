#!/usr/bin/env node
// Copyright (c) 2026 Pavel Buchnev (harnsy)
// SPDX-License-Identifier: MIT
//
// preview.mjs: render a Lottie animation frame by frame in headless Chromium through lottie-web,
// for review: frames, a contact sheet (JPEG), checks, and an MP4 preview (needs ffmpeg).
// Optionally opens the .lottie file in the dotLottie web player with every theme, and checks the
// handoff player module (prefers-reduced-motion, live switch) in the same browser.
//
// Nothing leaves the machine: pages load from a made-up origin served from local files, and every
// request to any other host is blocked and listed in the report.
//
// Run with --help for the options.

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const HELP = `usage: node preview.mjs --json <anim.json> --out <dir> [options]

Renders every frame through lottie-web in headless Chromium and checks the animation.

options:
  --json FILE         the Lottie JSON to render, required
  --out DIR           a new or empty folder for frames, sheet, report (and preview.mp4), required
  --spec FILE         the motion spec: loop, reduced motion, budgets and frame rate are checked against it
  --lottie FILE       the .lottie file: also open it in the dotLottie web player, every theme
  --themes FILE       <name>.themes.json from lottie-build: render every theme through lottie-web slots
  --player-js FILE    the handoff player module (lottie-player.js): check reduced motion and a live switch
  --dotlottie-js FILE the handoff dotLottie module (dotlottie-player.js): the same checks (needs --lottie)
  --tools DIR         folder whose node_modules has playwright-core, lottie-web and
                      @lottiefiles/dotlottie-web (default: $ANIM_TOOLS or ~/anim-tools)
  --chromium PATH     Chromium or Chrome binary (default: playwright-core's own Chromium)
  --renderer R        svg | canvas (default svg; the checks also use a canvas copy)
  --scale N           pixels per animation unit in frames and video (default: fits about 512 px)
  --bg COLOR          background of frames and video (default #ffffff)
  --dark-bg COLOR     background for themes whose id contains "dark" (default #1A1D21)
  --sheet N           frames on the contact sheet (default 12)
  --mp4               also write preview.mp4 (H.264, for review only; needs ffmpeg on PATH)
  --loops N           plays in the MP4 (default 4); themes alternate when --themes is given
  --gap-ms N          hold of the last frame between plays in the MP4 (default 700)
  -h, --help          this text

Exit codes: 0 no FAIL, 3 a FAIL line, 2 bad arguments or the animation did not load.`;

let args;
try {
  args = parseArgs({
    options: {
      json: { type: 'string' }, out: { type: 'string' }, spec: { type: 'string' }, lottie: { type: 'string' },
      themes: { type: 'string' }, 'player-js': { type: 'string' }, 'dotlottie-js': { type: 'string' }, tools: { type: 'string' },
      chromium: { type: 'string' }, renderer: { type: 'string' }, scale: { type: 'string' },
      bg: { type: 'string' }, 'dark-bg': { type: 'string' }, sheet: { type: 'string' },
      mp4: { type: 'boolean' }, loops: { type: 'string' }, 'gap-ms': { type: 'string' },
      help: { type: 'boolean', short: 'h' },
    },
  }).values;
} catch (e) {
  console.error(String(e.message || e)); console.error(HELP); process.exit(2);
}
if (args.help) { console.log(HELP); process.exit(0); }
if (!args.json || !args.out) { console.error(HELP); process.exit(2); }

const ORIGIN = 'https://preview.invalid';
const TOOLS = path.resolve(args.tools || process.env.ANIM_TOOLS || path.join(os.homedir(), 'anim-tools'));
const NM = path.join(TOOLS, 'node_modules');
const OUT = path.resolve(args.out);
const BG = args.bg || '#ffffff';
const DARK_BG = args['dark-bg'] || '#1A1D21';
const RENDERER = args.renderer || 'svg';
const SHEET_N = Math.max(2, Number(args.sheet || 12));
const LOOPS = Math.max(1, Number(args.loops || 4));
const GAP_MS = Math.max(0, Number(args['gap-ms'] || 700));

const lines = [];
let fails = 0;
const say = (level, msg) => { lines.push(`${level} ${msg}`); if (level === 'FAIL') fails++; console.log(`${level} ${msg}`); };

// ---- inputs and the output folder ------------------------------------------------------------------------------
const inputs = [args.json, args.spec, args.lottie, args.themes, args['player-js'], args['dotlottie-js']].filter(Boolean).map((p) => path.resolve(p));
for (const p of inputs) if (!fs.existsSync(p)) { console.error(`no such file: ${p}`); process.exit(2); }
if (inputs.some((p) => p === OUT || p.startsWith(OUT + path.sep))) {
  console.error(`refused: --out ${OUT} holds an input file; use a new folder of your own`); process.exit(2);
}
if (fs.existsSync(OUT) && fs.readdirSync(OUT).length) {
  console.error(`refused: ${OUT} is not empty; use a new folder (nothing is overwritten)`); process.exit(2);
}
fs.mkdirSync(path.join(OUT, 'frames'), { recursive: true });

const need = (p, what) => { if (!fs.existsSync(p)) { console.error(`missing ${what}: ${p}\nInstall the tools (SKILL.md «Tools»).`); process.exit(2); } return p; };
const LOTTIE_JS = need(path.join(NM, 'lottie-web/build/player/lottie.min.js'), 'lottie-web');
const PW = need(path.join(NM, 'playwright-core/index.mjs'), 'playwright-core');

const animText = fs.readFileSync(args.json, 'utf8');
let anim;
try { anim = JSON.parse(animText); } catch (e) { console.error(`not JSON: ${e.message}`); process.exit(2); }
const spec = args.spec ? JSON.parse(fs.readFileSync(args.spec, 'utf8')) : null;
const themes = args.themes ? JSON.parse(fs.readFileSync(args.themes, 'utf8')) : null;
const W = anim.w, H = anim.h;
if (!(W > 0 && H > 0 && anim.fr > 0)) { console.error('the JSON has no w, h or fr: not a Lottie animation'); process.exit(2); }
const SCALE = Number(args.scale || Math.max(1, Math.min(8, Math.floor(512 / Math.max(W, H)))));

// ---- the local site: every file the page may ask for ------------------------------------------------------------
const files = {
  '/lottie.js': [LOTTIE_JS, 'text/javascript'],
  '/anim.json': [path.resolve(args.json), 'application/json'],
};
if (args.lottie) {
  files['/anim.lottie'] = [path.resolve(args.lottie), 'application/zip'];
  const dl = path.join(NM, '@lottiefiles/dotlottie-web/dist');
  files['/dl/index.js'] = [need(path.join(dl, 'index.js'), '@lottiefiles/dotlottie-web'), 'text/javascript'];
  files['/dl/dotlottie-player.wasm'] = [path.join(dl, 'dotlottie-player.wasm'), 'application/wasm'];
}
if (args['player-js']) files['/player.js'] = [path.resolve(args['player-js']), 'text/javascript'];
if (args['dotlottie-js']) {
  if (!args.lottie) { console.error('--dotlottie-js needs --lottie'); process.exit(2); }
  files['/dlplayer.js'] = [path.resolve(args['dotlottie-js']), 'text/javascript'];
}
const page0 = (body) => `<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:transparent}
#stage,#cv{width:${W}px;height:${H}px;overflow:hidden}#cv{position:absolute;left:-10000px}</style>${body}`;
const pages = {
  '/index.html': page0('<div id="stage"></div><div id="cv"></div><script src="/lottie.js"></script>'),
  '/dl.html': page0(`<canvas id="dl" width="${W * SCALE}" height="${H * SCALE}" style="width:${W}px;height:${H}px"></canvas>`),
  '/player.html': page0('<div id="stage"></div><script src="/lottie.js"></script>'),
  '/dlplayer.html': page0(`<script type="importmap">{"imports":{"@lottiefiles/dotlottie-web":"/dl/index.js"}}</script>
<canvas id="stage" width="${W * 2}" height="${H * 2}" style="width:${W}px;height:${H}px"></canvas>`),
};

const blocked = [];
async function serve(context) {
  await context.route('**/*', async (route) => {
    const u = new URL(route.request().url());
    if (u.origin !== ORIGIN) { blocked.push(u.href.slice(0, 200)); return route.abort('blockedbyclient'); }
    if (pages[u.pathname]) return route.fulfill({ status: 200, contentType: 'text/html', body: pages[u.pathname] });
    const f = files[u.pathname];
    if (!f) return route.fulfill({ status: 404, body: 'not found' });
    return route.fulfill({ status: 200, contentType: f[1], body: fs.readFileSync(f[0]) });
  });
}

// ---- browser ----------------------------------------------------------------------------------------------------
const { chromium } = await import(pathToFileURL(PW).href);
const browser = await chromium.launch({ executablePath: args.chromium || undefined });
const report = { file: path.resolve(args.json), w: W, h: H, fr: anim.fr, ip: anim.ip, op: anim.op, scale: SCALE, checks: {} };

async function newPage(reducedMotion = 'no-preference') {
  const context = await browser.newContext({ viewport: { width: Math.max(W, 64), height: Math.max(H, 64) }, deviceScaleFactor: SCALE, reducedMotion });
  await serve(context);
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e.message || e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  return { context, page, errors };
}

const LOAD = `async ({ renderer, slots, el, bg }) => {
  const data = await (await fetch('/anim.json')).json();
  if (slots && data.slots) for (const [k, v] of Object.entries(slots)) if (data.slots[k]) data.slots[k].p.k = v;
  const box = document.getElementById(el); box.innerHTML = ''; box.style.background = bg || 'transparent';
  const a = lottie.loadAnimation({ container: box, renderer, loop: false, autoplay: false, animationData: data });
  await new Promise((res, rej) => {
    a.addEventListener('DOMLoaded', res); a.addEventListener('data_failed', () => rej(new Error('data_failed')));
    setTimeout(() => rej(new Error('DOMLoaded did not fire in 10 s')), 10000);
  });
  window['anim_' + el] = a;
  return { total: a.totalFrames, fr: a.frameRate };
}`;

let status = 0;
try {
  const { page, errors } = await newPage();
  await page.goto(`${ORIGIN}/index.html`);
  let info;
  try {
    info = await page.evaluate(`(${LOAD})(${JSON.stringify({ renderer: RENDERER, slots: null, el: 'stage', bg: BG })})`);
  } catch (e) {
    say('FAIL', `lottie-web could not load the animation: ${e.message.split('\n')[0]}`);
    throw Object.assign(new Error('load'), { code: 2 });
  }
  const total = info.total;
  report.total_frames = total;
  report.duration_s = +(total / anim.fr).toFixed(3);
  say('ok', `loaded in lottie-web (${RENDERER}): ${W}x${H}, ${anim.fr} fps, ${total} frames, ${report.duration_s} s`);

  // Spec checks: frame rate, length, budgets.
  if (spec) {
    if (spec.fps && spec.fps !== anim.fr) say('FAIL', `frame rate ${anim.fr} fps, the spec says ${spec.fps}`);
    if (spec.duration_ms && Math.abs(spec.duration_ms - report.duration_s * 1000) > 1000 / anim.fr)
      say('FAIL', `length ${report.duration_s * 1000} ms, the spec says ${spec.duration_ms} ms`);
    const kb = (n) => +(n / 1024).toFixed(1);
    const jsonKb = kb(Buffer.byteLength(animText));
    report.json_kb = jsonKb;
    if (spec.budget?.json_kb) say(jsonKb > spec.budget.json_kb ? 'FAIL' : 'ok', `JSON ${jsonKb} KB, budget ${spec.budget.json_kb} KB`);
    if (args.lottie) {
      const lkb = kb(fs.statSync(args.lottie).size); report.lottie_kb = lkb;
      if (spec.budget?.lottie_kb) say(lkb > spec.budget.lottie_kb ? 'FAIL' : 'ok', `.lottie ${lkb} KB, budget ${spec.budget.lottie_kb} KB`);
    }
  }

  // Frames through the chosen renderer, per theme.
  const themeIds = themes ? Object.keys(themes) : ['default'];
  const framesOf = {};
  for (const tid of themeIds) {
    const bg = /dark/.test(tid) ? DARK_BG : BG;
    if (themes) await page.evaluate(`(${LOAD})(${JSON.stringify({ renderer: RENDERER, slots: themes[tid], el: 'stage', bg })})`);
    const dir = path.join(OUT, 'frames', tid);
    fs.mkdirSync(dir, { recursive: true });
    framesOf[tid] = [];
    for (let f = 0; f < total; f++) {
      await page.evaluate((fr) => window.anim_stage.goToAndStop(fr, true), f);
      const file = path.join(dir, `f${String(f).padStart(4, '0')}.png`);
      await page.locator('#stage').screenshot({ path: file });
      framesOf[tid].push(file);
    }
  }
  say('ok', `rendered ${total} frames x ${themeIds.length} theme(s) at ${SCALE}x: frames/`);

  // Pixel checks on a canvas copy (default colours, transparent background).
  await page.evaluate(`(${LOAD})(${JSON.stringify({ renderer: 'canvas', slots: null, el: 'cv', bg: null })})`);
  const px = await page.evaluate((total) => {
    const a = window.anim_cv; const cv = document.querySelector('#cv canvas');
    const ctx = cv.getContext('2d');
    const grab = (f) => { a.goToAndStop(f, true); return ctx.getImageData(0, 0, cv.width, cv.height).data; };
    const ink = (d) => { let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 8) n++; return n; };
    // Mean relative luminance of the frame over a white page (0 black .. 1 white).
    const lin = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    const lum = (d) => { let s = 0; for (let i = 0; i < d.length; i += 4) { const a = d[i + 3] / 255; s += a * (0.2126 * lin(d[i]) + 0.7152 * lin(d[i + 1]) + 0.0722 * lin(d[i + 2])) + (1 - a); } return s / (d.length / 4); };
    const diff = (x, y) => { let s = 0; for (let i = 0; i < x.length; i++) s += Math.abs(x[i] - y[i]); return s / x.length / 255 * 100; };
    const inks = []; const lums = []; let prev = null; const steps = []; const all = [];
    for (let f = 0; f < total; f++) { const d = grab(f).slice(); inks.push(ink(d)); lums.push(lum(d)); if (prev) steps.push(diff(prev, d)); prev = d; all.push(d); }
    const last = all[total - 1]; let settle = 0;
    for (let f = total - 1; f >= 0; f--) if (diff(all[f], last) > 0.05) { settle = f + 1; break; }
    const sorted = [...steps].sort((x, y) => x - y);
    return { inks, lums, seam: diff(all[0], last), maxStep: Math.max(0, ...steps), medianStep: sorted[Math.floor(sorted.length / 2)] || 0, settle, pixels: cv.width * cv.height };
  }, total);
  const firstVisible = px.inks.findIndex((n) => n > 0);
  const blankAfter = px.inks.map((n, f) => (n === 0 && f > firstVisible ? f : -1)).filter((f) => f >= 0);
  report.checks.pixels = { first_visible_frame: firstVisible, blank_frames_after_first: blankAfter, loop_seam_pct: +px.seam.toFixed(2), median_frame_step_pct: +px.medianStep.toFixed(2), max_frame_step_pct: +px.maxStep.toFixed(2), settles_at_frame: px.settle };
  if (firstVisible < 0) say('FAIL', 'every frame is empty');
  else say('ok', `first visible frame ${firstVisible}`);
  // Flashes: mean-luminance changes of at least 10 % (our working default) that reverse direction;
  // two opposing changes are one flash; more than three flashes in any one second is a FAIL (WCAG 2.3.1).
  const moves = []; { let ext = px.lums[0], dir = 0;
    for (let f = 1; f < px.lums.length; f++) {
      const v = px.lums[f];
      if (dir !== 0 && (v - ext) * dir > 0) { ext = v; continue; }
      if (Math.abs(v - ext) >= 0.1) { moves.push(f); dir = Math.sign(v - ext); ext = v; }
    } }
  let worstFlashes = 0;
  for (const f of moves) worstFlashes = Math.max(worstFlashes, Math.floor(moves.filter((g) => g >= f && g < f + anim.fr).length / 2));
  report.checks.pixels.flashes_per_second_max = worstFlashes;
  say(worstFlashes > 3 ? 'FAIL' : 'ok', `flashes: at most ${worstFlashes} in any one second (luminance changes of 10 % or more, our working default; limit three)`);
  if (blankAfter.length) say('WARN', `empty frames after the first visible one: ${blankAfter.slice(0, 10).join(', ')}${blankAfter.length > 10 ? '…' : ''}`);
  const loop = spec ? !!spec.loop : null;
  if (loop === true) {
    // Our working default: the step from the last frame back to the first may be at most twice the
    // usual frame-to-frame step (or 1 % average pixel difference); more is a visible jump at the loop point.
    const limit = Math.max(1, 2 * px.medianStep);
    say(px.seam > limit ? 'WARN' : 'ok', `loop seam: last to first frame changes ${px.seam.toFixed(2)} %, a usual frame step ${px.medianStep.toFixed(2)} % (working limit ${limit.toFixed(2)} %)`);
  } else if (loop === false) {
    if (px.inks[total - 1] === 0 && !/hide|empty/i.test(spec.end_state || '')) say('FAIL', 'one-shot animation ends on an empty frame');
    else say('ok', `one-shot: settles at frame ${px.settle} of ${total - 1}, the last frame holds the end state`);
  } else {
    say('ok', `first vs last frame differ by ${px.seam.toFixed(2)} %; settles at frame ${px.settle} (no spec: loop not checked)`);
  }
  if (errors.length) say('FAIL', `browser errors: ${errors.slice(0, 3).join(' | ')}`);

  // dotLottie player.
  const dlShots = [];
  if (args.lottie) {
    const { page: p2, errors: e2 } = await newPage();
    await p2.goto(`${ORIGIN}/dl.html`);
    try {
      const r = await p2.evaluate(async () => {
        const { DotLottie } = await import('/dl/index.js');
        DotLottie.setWasmUrl('/dl/dotlottie-player.wasm');
        const d = new DotLottie({ canvas: document.getElementById('dl'), src: '/anim.lottie', autoplay: false, loop: false });
        await new Promise((res, rej) => {
          d.addEventListener('load', res); d.addEventListener('loadError', (ev) => rej(new Error(String(ev.error || 'loadError'))));
          setTimeout(() => rej(new Error('no load event in 15 s')), 15000);
        });
        window.dl = d;
        return { total: d.totalFrames, duration: d.duration, themes: (d.manifest?.themes || []).map((t) => t.id), animations: (d.manifest?.animations || []).map((a) => a.id) };
      });
      report.checks.dotlottie = r;
      say('ok', `dotLottie player loaded the .lottie: ${r.total} frames, animations ${r.animations.join(', ')}, themes ${r.themes.join(', ') || 'none'}`);
      for (const tid of ['', ...r.themes]) {
        const ok = await p2.evaluate(async ({ tid, f }) => {
          const res = tid ? window.dl.setTheme(tid) : window.dl.resetTheme();
          window.dl.setFrame(f);
          await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
          return res;
        }, { tid, f: r.total - 1 });
        if (tid && !ok) say('FAIL', `dotLottie setTheme(${tid}) returned false`);
        const file = path.join(OUT, `dotlottie-${tid || 'default'}-last.png`);
        await p2.locator('#dl').screenshot({ path: file, omitBackground: true });
        dlShots.push([`dotLottie ${tid || 'default'}`, file, /dark/.test(tid) ? DARK_BG : BG]);
      }
      if (r.themes.length) say('ok', `dotLottie themes applied: ${r.themes.join(', ')}`);
    } catch (e) {
      say('FAIL', `dotLottie player: ${e.message.split('\n')[0]}`);
    }
    if (e2.length) say('FAIL', `dotLottie browser errors: ${e2.slice(0, 3).join(' | ')}`);
  }

  // Handoff players: reduced motion, no preference, then a live switch while playing.
  const players = [];
  if (args['player-js']) players.push({ label: 'lottie-player.js', page: '/player.html', mount: `async (o) => {
      const { mountAnimation } = await import('/player.js');
      const data = await (await fetch('/anim.json')).json();
      window.ctl = mountAnimation(document.getElementById('stage'), { lottie, animationData: data, autoplay: true, ...o });
      window.state = () => ({ paused: window.ctl.anim.isPaused, frame: Math.round(window.ctl.anim.currentFrame) });
    }` });
  if (args['dotlottie-js']) players.push({ label: 'dotlottie-player.js', page: '/dlplayer.html', mount: `async (o) => {
      const { mountDotLottie } = await import('/dlplayer.js');
      window.ctl = mountDotLottie(document.getElementById('stage'), { src: '/anim.lottie', wasmUrl: '/dl/dotlottie-player.wasm', autoplay: true, ...o });
      await new Promise((res, rej) => { if (window.ctl.player.isLoaded) res(); window.ctl.player.addEventListener('load', () => setTimeout(res, 50)); setTimeout(() => rej(new Error('no load in 15 s')), 15000); });
      window.state = () => ({ paused: !window.ctl.player.isPlaying, frame: Math.round(window.ctl.player.currentFrame) });
    }` });
  report.checks.reduced_motion = {};
  for (const pl of players) {
    const rm = spec?.reduced_motion || { mode: 'final-frame' };
    const want = rm.mode === 'first-frame' ? 0 : rm.mode === 'frame' ? Math.round((rm.frame_ms || 0) * anim.fr / 1000) : total - 1;
    const opts = JSON.stringify({ loop: !!spec?.loop, reducedMotion: rm });
    const read = () => `(() => ({ ...window.state(), hidden: document.getElementById('stage').style.visibility === 'hidden' }))()`;
    const okStill = (r) => (rm.mode === 'hide' ? r.hidden : (r.paused && Math.abs(r.frame - want) <= 1));
    const { page: p3, context: c3, errors: e3 } = await newPage('reduce');
    await p3.goto(`${ORIGIN}${pl.page}`);
    await p3.evaluate(`(${pl.mount})(${opts})`);
    await p3.waitForTimeout(400);
    const r1 = await p3.evaluate(read());
    await p3.waitForTimeout(400);
    const r1b = await p3.evaluate(read());
    say(okStill(r1) && okStill(r1b) ? 'ok' : 'FAIL', `${pl.label}, reduced motion (${rm.mode}): paused=${r1.paused}, frame ${r1.frame} then ${r1b.frame}, expected ${rm.mode === 'hide' ? 'hidden' : want}`);
    await c3.close();
    const { page: p4, context: c4, errors: e4 } = await newPage('no-preference');
    await p4.goto(`${ORIGIN}${pl.page}`);
    await p4.evaluate(`(${pl.mount})(${opts})`);
    await p4.waitForTimeout(300);
    const r2 = await p4.evaluate(read());
    const plays = !r2.paused && r2.frame > 0;
    say(plays ? 'ok' : 'FAIL', `${pl.label}, no preference: plays (paused=${r2.paused}, frame ${r2.frame} after 0.3 s)`);
    await p4.emulateMedia({ reducedMotion: 'reduce' });
    await p4.waitForTimeout(300);
    const r3 = await p4.evaluate(read());
    say(okStill(r3) ? 'ok' : 'FAIL', `${pl.label}, live switch to reduced motion while playing: paused=${r3.paused}, frame ${r3.frame}`);
    await c4.close();
    report.checks.reduced_motion[pl.label] = { mode: rm.mode, expected_frame: want, reduce: [r1, r1b], no_preference: r2, live_switch: r3 };
    const pe = [...e3, ...e4];
    if (pe.length) say('FAIL', `${pl.label} browser errors: ${pe.slice(0, 3).join(' | ')}`);
  }

  if (blocked.length) say('WARN', `blocked ${blocked.length} request(s) to other hosts: ${[...new Set(blocked)].slice(0, 3).join(', ')}`);
  else say('ok', 'no request left the local preview');

  // Contact sheet: evenly spaced frames, then the last frame per theme and per dotLottie theme.
  const pick = []; for (let i = 0; i < SHEET_N; i++) pick.push(Math.round(i * (total - 1) / (SHEET_N - 1)));
  const cells = [...new Set(pick)].map((f) => [`f${f} · ${Math.round(f * 1000 / anim.fr)} ms`, framesOf[themeIds[0]][f], null]);
  if (themes) for (const tid of themeIds) cells.push([`${tid} · last`, framesOf[tid][total - 1], null]);
  for (const c of dlShots) cells.push(c);
  const cols = 6, cell = Math.floor((800 - 16 - (cols - 1) * 8) / cols);
  const html = `<!doctype html><meta charset="utf-8"><style>body{margin:0;padding:8px;background:#e9ebee;font:11px sans-serif;color:#2b2b2b;width:${800 - 16}px}
  h1{font-size:12px;margin:0 0 6px}.g{display:grid;grid-template-columns:repeat(${cols},${cell}px);gap:8px}
  figure{margin:0}img{width:${cell}px;height:${Math.round(cell * H / W)}px;object-fit:contain;display:block;border:1px solid #c9ccd1}
  figcaption{padding-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}</style>
  <h1>${(anim.nm || 'animation').replace(/[<&]/g, '')} · ${W}x${H} · ${anim.fr} fps · ${total} frames · ${report.duration_s} s</h1><div class="g">${
    cells.map(([label, file, bg]) => `<figure><img style="background:${bg || 'transparent'}" src="data:image/png;base64,${fs.readFileSync(file).toString('base64')}"><figcaption>${label}</figcaption></figure>`).join('')}</div>`;
  const sheetCtx = await browser.newContext({ viewport: { width: 800, height: 200 }, deviceScaleFactor: 1 });
  await sheetCtx.route('**/*', (r) => r.request().url().startsWith('data:') ? r.continue() : r.abort());
  const sp = await sheetCtx.newPage();
  await sp.setContent(html);
  await sp.screenshot({ path: path.join(OUT, 'sheet.jpg'), type: 'jpeg', quality: 70, fullPage: true });
  say('ok', `contact sheet: ${path.join(OUT, 'sheet.jpg')} (800 px wide, JPEG quality 70)`);

  // MP4 preview (review only; the product ships the JSON or .lottie, never this video).
  if (args.mp4) {
    let ff = true;
    try { execFileSync('ffmpeg', ['-version'], { stdio: 'ignore' }); } catch { ff = false; }
    if (!ff) say('WARN', 'ffmpeg not found: no MP4; the sheet and frames are the review');
    else {
      const list = [];
      const dt = (1 / anim.fr).toFixed(6);
      for (let i = 0; i < LOOPS; i++) {
        const fr = framesOf[themeIds[i % themeIds.length]];
        for (let f = 0; f < fr.length; f++) list.push(`file '${fr[f]}'\nduration ${f === fr.length - 1 ? (GAP_MS / 1000 + 1 / anim.fr).toFixed(6) : dt}`);
      }
      const last = framesOf[themeIds[(LOOPS - 1) % themeIds.length]].at(-1);
      list.push(`file '${last}'`);
      const listFile = path.join(OUT, 'frames', 'concat.txt');
      fs.writeFileSync(listFile, list.join('\n') + '\n');
      const mp4 = path.join(OUT, 'preview.mp4');
      execFileSync('ffmpeg', ['-hide_banner', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', listFile,
        '-vf', `fps=${anim.fr},scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p`, '-c:v', 'libx264', '-crf', '20',
        '-preset', 'medium', '-movflags', '+faststart', '-an', mp4], { stdio: 'inherit' });
      const mb = fs.statSync(mp4).size / 1048576;
      report.mp4 = { file: mp4, mb: +mb.toFixed(2) };
      say(mb > 5 ? 'WARN' : 'ok', `preview.mp4 ${mb.toFixed(2)} MB, ${LOOPS} plays (review only, not for the product)`);
    }
  }
} catch (e) {
  if (e.code === 2) status = 2; else { console.error(e); status = 2; }
} finally {
  await browser.close();
}
report.blocked_requests = [...new Set(blocked)];
report.lines = lines;
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 1));
console.log(`report: ${path.join(OUT, 'report.json')}`);
process.exit(status || (fails ? 3 : 0));
