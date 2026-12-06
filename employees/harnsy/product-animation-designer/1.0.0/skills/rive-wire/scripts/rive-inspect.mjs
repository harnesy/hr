#!/usr/bin/env node
// Copyright (c) 2026 Pavel Buchnev (harnsy)
// SPDX-License-Identifier: MIT
//
// rive-inspect.mjs: open a supplied .riv file in the Rive web runtime (@rive-app/canvas) in headless
// Chromium and list what the app can drive: artboards, timelines, state machines with their inputs,
// view models with their properties (data binding). With --step it changes inputs or properties one by
// one, takes a picture after each step and measures how much the picture changed.
//
// This script reads .riv files; it does not create or edit them (that is the Rive editor's job).
// Nothing leaves the machine: the runtime and its WASM load from local files, and every request to
// another host (a .riv may carry scripts or assets that fetch from the network) is blocked and listed.
//
// Run with --help for the options.

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const HELP = `usage: node rive-inspect.mjs --riv <file.riv> --out <dir> [options]

options:
  --riv FILE           the .riv file the owner supplied, required
  --out DIR            a new or empty folder for contents.json, pictures and report.json, required
  --artboard NAME      artboard to open (default: the file's default artboard)
  --state-machine NAME state machine to run (default: the first one of the artboard)
  --step SPEC          a change to make, in order; repeat the option for several steps:
                         input:<name>=<number|true|false|fire>     state machine input (older files)
                         vm:<path>=<number|true|false|fire|text>   view model property (data binding)
                         wait:<ms>                                 let the state machine run
  --size WxH           canvas size in CSS pixels (default 400x400)
  --settle-ms N        time to let the file run after load and after each step (default 600)
  --tools DIR          folder whose node_modules has playwright-core and @rive-app/canvas
                       (default: $ANIM_TOOLS or ~/anim-tools)
  --chromium PATH      Chromium or Chrome binary (default: playwright-core's own Chromium)
  -h, --help           this text

Exit codes: 0 done, 3 a step failed or the file did not load, 2 bad arguments.`;

let args;
try {
  args = parseArgs({
    options: {
      riv: { type: 'string' }, out: { type: 'string' }, artboard: { type: 'string' },
      'state-machine': { type: 'string' }, step: { type: 'string', multiple: true }, size: { type: 'string' },
      'settle-ms': { type: 'string' }, tools: { type: 'string' }, chromium: { type: 'string' },
      help: { type: 'boolean', short: 'h' },
    },
  }).values;
} catch (e) { console.error(String(e.message || e)); console.error(HELP); process.exit(2); }
if (args.help) { console.log(HELP); process.exit(0); }
if (!args.riv || !args.out) { console.error(HELP); process.exit(2); }

const ORIGIN = 'https://rive.invalid';
const TOOLS = path.resolve(args.tools || process.env.ANIM_TOOLS || path.join(os.homedir(), 'anim-tools'));
const NM = path.join(TOOLS, 'node_modules');
const RIV = path.resolve(args.riv);
const OUT = path.resolve(args.out);
const [CW, CH] = (args.size || '400x400').split('x').map(Number);
const SETTLE = Number(args['settle-ms'] || 600);
if (!fs.existsSync(RIV)) { console.error(`no such file: ${RIV}`); process.exit(2); }
if (RIV.startsWith(OUT + path.sep)) { console.error('refused: --out holds the input .riv; use a new folder'); process.exit(2); }
if (fs.existsSync(OUT) && fs.readdirSync(OUT).length) { console.error(`refused: ${OUT} is not empty; use a new folder`); process.exit(2); }
const need = (p, what) => { if (!fs.existsSync(p)) { console.error(`missing ${what}: ${p}\nInstall the tools (SKILL.md «Tools»).`); process.exit(2); } return p; };
const RIVE_DIR = path.join(NM, '@rive-app/canvas');
need(path.join(RIVE_DIR, 'rive.js'), '@rive-app/canvas');
const PW = need(path.join(NM, 'playwright-core/index.mjs'), 'playwright-core');
const head = fs.readFileSync(RIV).subarray(0, 4).toString('latin1');
if (head !== 'RIVE') { console.error(`not a .riv file (starts with ${JSON.stringify(head)}); a Git LFS pointer is text, fetch the real file`); process.exit(2); }
fs.mkdirSync(OUT, { recursive: true });

const steps = (args.step || []).map((s) => {
  const m = /^(input|vm):([^=]+)=(.*)$/.exec(s) || /^(wait):(\d+)$/.exec(s);
  if (!m) { console.error(`bad --step ${s}`); process.exit(2); }
  return m[1] === 'wait' ? { kind: 'wait', ms: Number(m[2]) } : { kind: m[1], name: m[2], value: m[3] };
});

const files = {
  '/rive.js': [path.join(RIVE_DIR, 'rive.js'), 'text/javascript'],
  '/rive.wasm': [path.join(RIVE_DIR, 'rive.wasm'), 'application/wasm'],
  '/rive_fallback.wasm': [path.join(RIVE_DIR, 'rive_fallback.wasm'), 'application/wasm'],
  '/file.riv': [RIV, 'application/octet-stream'],
};
const html = `<!doctype html><meta charset="utf-8"><style>html,body{margin:0;background:#fff}</style>
<canvas id="c" width="${CW}" height="${CH}" style="width:${CW}px;height:${CH}px"></canvas><script src="/rive.js"></script>`;
const blocked = [];

const { chromium } = await import(pathToFileURL(PW).href);
const browser = await chromium.launch({ executablePath: args.chromium || undefined });
const report = { file: RIV, bytes: fs.statSync(RIV).size, steps: [] };
let status = 0;
try {
  const context = await browser.newContext({ viewport: { width: CW, height: CH }, deviceScaleFactor: 1 });
  await context.route('**/*', async (route) => {
    const u = new URL(route.request().url());
    if (u.origin !== ORIGIN) { blocked.push(u.href.slice(0, 200)); return route.abort('blockedbyclient'); }
    if (u.pathname === '/') return route.fulfill({ status: 200, contentType: 'text/html', body: html });
    const f = files[u.pathname];
    if (!f || !fs.existsSync(f[0])) return route.fulfill({ status: 404, body: 'not found' });
    return route.fulfill({ status: 200, contentType: f[1], body: fs.readFileSync(f[0]) });
  });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e.message || e)));
  // The runtime logs this when a file simply has no view model; it is not a fault.
  page.on('console', (m) => { if (m.type() === 'error' && !/Could not find a View Model linked/.test(m.text())) errors.push(m.text()); });
  await page.goto(`${ORIGIN}/`);

  const loaded = await page.evaluate(async ({ artboard, sm }) => {
    rive.RuntimeLoader.setWasmUrl('/rive.wasm');
    const canvas = document.getElementById('c');
    const first = await new Promise((res, rej) => {
      const r = new rive.Rive({ src: '/file.riv', canvas, autoplay: false, artboard: artboard || undefined,
        onLoad: () => res(r), onLoadError: (e) => rej(new Error('load error: ' + (e?.data || e))) });
      setTimeout(() => rej(new Error('no onLoad in 20 s')), 20000);
    });
    const contents = first.contents;
    const ab = artboard || first.activeArtboard;
    const abContents = (contents.artboards || []).find((a) => a.name === ab) || (contents.artboards || [])[0];
    const smName = sm || abContents?.stateMachines?.[0]?.name || null;
    const vms = [];
    for (let i = 0; i < first.viewModelCount; i++) {
      const vm = first.viewModelByIndex(i);
      if (vm) vms.push({ name: vm.name, properties: vm.properties.map((p) => ({ name: p.name, type: String(p.type) })), instances: vm.instanceNames });
    }
    const def = first.defaultViewModel();
    const defName = def ? def.name : null;
    first.cleanup();
    // Run it: the chosen state machine, auto-bound to the default view model instance when there is one.
    const r = await new Promise((res, rej) => {
      const x = new rive.Rive({ src: '/file.riv', canvas, autoplay: true, artboard: ab || undefined,
        stateMachines: smName || undefined, autoBind: !!defName,
        onLoad: () => { x.resizeDrawingSurfaceToCanvas(); res(x); }, onLoadError: (e) => rej(new Error('load error: ' + (e?.data || e))) });
      setTimeout(() => rej(new Error('no onLoad in 20 s')), 20000);
    });
    window.r = r; window.smName = smName;
    return { contents, artboard: ab, stateMachine: smName, viewModels: vms, defaultViewModel: defName,
      boundInstance: r.viewModelInstance ? r.viewModelInstance.name || '(default)' : null,
      inputs: smName ? (r.stateMachineInputs(smName) || []).map((i) => ({ name: i.name, type: { 56: 'number', 58: 'trigger', 59: 'boolean' }[i.type] || String(i.type), value: i.value })) : [] };
  }, { artboard: args.artboard || null, sm: args['state-machine'] || null });
  Object.assign(report, loaded);
  fs.writeFileSync(path.join(OUT, 'contents.json'), JSON.stringify(loaded, null, 1));
  const abList = (loaded.contents.artboards || []).map((a) => `${a.name} (${a.animations.length} timelines, ${a.stateMachines.length} state machines)`);
  console.log(`ok loaded ${path.basename(RIV)} (${report.bytes} B): artboards ${abList.join('; ')}`);
  console.log(`ok running artboard ${loaded.artboard}, state machine ${loaded.stateMachine || 'none'}, bound view model ${loaded.defaultViewModel || 'none'}`);
  for (const i of loaded.inputs) console.log(`   input ${i.name}: ${i.type}${i.type === 'trigger' ? '' : ` = ${i.value}`}`);
  for (const vm of loaded.viewModels) console.log(`   view model ${vm.name}: ${vm.properties.map((p) => `${p.name}:${p.type}`).join(', ') || 'no properties'}; instances ${vm.instances.join(', ') || 'none'}`);
  if (loaded.inputs.length && loaded.viewModels.length) console.log('   note: this file has both inputs and view models; the runtime marks inputs as deprecated, prefer view model properties');
  const rm = [...loaded.inputs.map((i) => i.name), ...loaded.viewModels.flatMap((v) => v.properties.map((p) => p.name))].filter((n) => /reduc|motion|static/i.test(n));
  report.reduced_motion_hook = rm;
  console.log(rm.length ? `ok a reduced-motion hook may exist: ${rm.join(', ')}` : 'WARN no input or property for reduced motion: the app must not autoplay it under prefers-reduced-motion (handoff skill)');

  const snap = async (label) => {
    await page.waitForTimeout(SETTLE);
    const file = path.join(OUT, `${String(report.steps.length).padStart(2, '0')}-${label.replace(/[^a-z0-9]+/gi, '-').slice(0, 40)}.png`);
    const buf = await page.locator('#c').screenshot({ path: file });
    return { file, buf };
  };
  const diffPct = async (a, b) => page.evaluate(async ([x, y]) => {
    const load = (b64) => new Promise((res) => { const i = new Image(); i.onload = () => res(i); i.src = 'data:image/png;base64,' + b64; });
    const [ia, ib] = await Promise.all([load(x), load(y)]);
    const c = new OffscreenCanvas(ia.width, ia.height); const g = c.getContext('2d');
    g.drawImage(ia, 0, 0); const da = g.getImageData(0, 0, ia.width, ia.height).data;
    g.clearRect(0, 0, ia.width, ia.height); g.drawImage(ib, 0, 0); const db = g.getImageData(0, 0, ia.width, ia.height).data;
    let s = 0; for (let i = 0; i < da.length; i++) s += Math.abs(da[i] - db[i]); return s / da.length / 255 * 100;
  }, [a.toString('base64'), b.toString('base64')]);

  let prev = await snap('loaded');
  report.steps.push({ step: 'loaded', file: prev.file });
  for (const st of steps) {
    const label = st.kind === 'wait' ? `wait-${st.ms}` : `${st.kind}-${st.name}-${st.value}`;
    const before = await snap(`before-${label}`);
    const idle = await diffPct(prev.buf, before.buf);
    fs.rmSync(before.file);
    prev = before;
    const res = await page.evaluate(({ st }) => {
      const parse = (v) => (v === 'true' ? true : v === 'false' ? false : v !== '' && !isNaN(Number(v)) ? Number(v) : v);
      if (st.kind === 'wait') return { ok: true };
      if (st.kind === 'input') {
        const inp = (window.r.stateMachineInputs(window.smName) || []).find((i) => i.name === st.name);
        if (!inp) return { ok: false, why: `no input ${st.name} in ${window.smName}` };
        if (st.value === 'fire') inp.fire(); else inp.value = parse(st.value);
        return { ok: true };
      }
      const vmi = window.r.viewModelInstance;
      if (!vmi) return { ok: false, why: 'no view model instance is bound' };
      const v = parse(st.value);
      const prop = st.value === 'fire' ? vmi.trigger(st.name) : typeof v === 'boolean' ? vmi.boolean(st.name) : typeof v === 'number' ? vmi.number(st.name) : (vmi.enum(st.name) || vmi.string(st.name));
      if (!prop) return { ok: false, why: `no ${st.value === 'fire' ? 'trigger' : typeof v} property ${st.name}` };
      if (st.value === 'fire') prop.trigger(); else prop.value = v;
      return { ok: true };
    }, { st });
    if (st.kind === 'wait') await page.waitForTimeout(st.ms);
    if (!res.ok) { console.log(`FAIL step ${label}: ${res.why}`); status = 3; report.steps.push({ step: label, ok: false, why: res.why }); continue; }
    const cur = await snap(label);
    const d = await diffPct(prev.buf, cur.buf);
    // Compare with how much the picture moves on its own over the same time (idle drift).
    const seen = st.kind === 'wait' || d > Math.max(0.05, 2 * idle);
    console.log(`${seen ? 'ok' : 'WARN'} step ${label}: picture changed ${d.toFixed(2)} % (on its own ${idle.toFixed(2)} %)${seen ? '' : ': no clear effect of this step'}`);
    report.steps.push({ step: label, ok: true, changed_pct: +d.toFixed(2), idle_pct: +idle.toFixed(2), file: cur.file });
    prev = cur;
  }
  if (errors.length) { console.log(`FAIL browser errors: ${errors.slice(0, 3).join(' | ')}`); status = 3; }
} catch (e) {
  console.log(`FAIL ${String(e.message || e).split('\n')[0]}`); status = 3;
} finally {
  await browser.close();
}
report.blocked_requests = [...new Set(blocked)];
console.log(blocked.length ? `WARN blocked ${blocked.length} request(s) to other hosts: ${report.blocked_requests.slice(0, 3).join(', ')}` : 'ok no request left the machine');
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(report, null, 1));
console.log(`report: ${path.join(OUT, 'report.json')}`);
process.exit(status);
