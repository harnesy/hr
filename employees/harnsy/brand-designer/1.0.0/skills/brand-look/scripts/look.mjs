#!/usr/bin/env node
// Opens a page in a Chromium-family browser at several widths, light and dark, and says what is wrong before a person sees it:
// sideways scroll, words cut off, text with too little contrast, words that run over a drawing, errors, anything it loads from outside. Saves pictures.
//   node look.mjs <file.html | address> <out folder> [--widths 390,1024,1280,1440,1920] [--themes light,dark]
//        [--part <data-part key> …] [--full] [--vision deuteranopia] [--max 800] [--sheet 5] [--allow-net]
// Default: one picture of the first screen per width and theme. --part: that element alone, in the page. --full: the whole
// page in pieces. --max: the longest side of a saved picture in pixels, 0 for its real size. --sheet 5: beside them one
// sheet.png with all pictures small, 5 in a row, to look at first.
// --inventory: no pictures; what the page really uses, counted: colours, fonts, sizes, corners, kinds of elements. For a study
// of a site; one width and theme are enough. A public address is opened with --allow-net, a page or two at a time.
// Examples of what is wrong on purpose ("never like this") carry the attribute data-wrong and are left out.
// Needs node 22 or newer (WebSocket built in) and Chrome, Chromium, Edge or Brave on this machine; CHROME=<path> names one.
// The browser starts with an empty profile of its own, without your sign-ins, and is closed at the end. One at a time.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const opt = { widths: '390,1024,1280,1440,1920', themes: 'light,dark', max: '800', sheet: '0', vision: 'none', part: [] };
const flags = new Set(), rest = [];
for (let i = 0; i < argv.length; i++) {
  const k = argv[i].slice(2);
  if (!argv[i].startsWith('--')) rest.push(argv[i]);
  else if (k === 'part') opt.part.push(argv[++i]);
  else if (k in opt) opt[k] = argv[++i];
  else flags.add(k);
}
const die = (m) => { console.error(m); process.exit(2); };
const [target, out] = rest;
if (!target || !out) die('usage: node look.mjs <file.html | address> <out folder> [options]');
if (typeof WebSocket === 'undefined') die('node 22 or newer is needed (it has WebSocket built in)');
const url = /^https?:/.test(target) ? target : pathToFileURL(path.resolve(target)).href;
if (!/^https?:/.test(target) && !fs.existsSync(target)) die(`${target}: no such file`);

const found = [process.env.CHROME, ...['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge', 'brave-browser']
  .flatMap((n) => (process.env.PATH ?? '').split(path.delimiter).map((d) => path.join(d, n))),
'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium',
'/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge', '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
...['PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'].filter((v) => process.env[v])
  .flatMap((v) => ['Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'].map((p) => path.join(process.env[v], p))),
].find((p) => p && fs.existsSync(p));
if (!found) die('no Chromium-family browser found: set CHROME=<path>, or open the page with the browser tool you have');

fs.mkdirSync(out, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'brand-look-'));
const args = ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check',
  '--hide-scrollbars', '--mute-audio', '--disable-extensions', '--force-color-profile=srgb', 'about:blank'];
if (process.getuid?.() === 0) args.unshift('--no-sandbox'); // a container run as root cannot start it otherwise
const chrome = spawn(found, args, { stdio: ['ignore', 'ignore', 'pipe'] });
const end = (code) => {
  chrome.once('exit', () => { try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); } catch { /* the system clears its temporary folder */ } process.exit(code); });
  chrome.kill();
  setTimeout(() => { chrome.kill('SIGKILL'); }, 3000).unref();
};
process.on('SIGINT', () => end(130));
const ws = new WebSocket(await new Promise((ok, no) => {
  let log = '';
  const t = setTimeout(() => { chrome.kill(); no(new Error(`the browser did not start:\n${log.slice(-600)}`)); }, 30000);
  chrome.stderr.on('data', (d) => { log += d; const m = /ws:\/\/\S+/.exec(log); if (m) { clearTimeout(t); ok(m[0]); } });
}));
await new Promise((ok) => { ws.onopen = ok; });
let id = 0;
const wait = new Map(), hear = new Set();
ws.onmessage = ({ data }) => {
  const m = JSON.parse(data);
  if (m.id) { const w = wait.get(m.id); wait.delete(m.id); m.error ? w.no(new Error(`${w.method}: ${m.error.message}`)) : w.ok(m.result); } else hear.forEach((f) => f(m));
};
let sessionId;
const send = (method, params = {}) => new Promise((ok, no) => { wait.set(++id, { ok, no, method }); ws.send(JSON.stringify({ id, method, params, sessionId })); });
const heard = (method) => new Promise((ok) => { const f = (m) => { if (m.method === method) { hear.delete(f); ok(m.params); } }; hear.add(f); });

// Runs in the page. Contrast on a plain ground is counted here; words on a picture are listed, and looked at in its pixels below.
const inspect = () => {
  const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  cv.canvas.width = cv.canvas.height = 1;
  const parse = (c) => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = '#000'; cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const lum = (c) => { const [r, g, b] = c.map((x) => { x /= 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const vw = document.documentElement.clientWidth;
  const name = (e) => { const p = e.closest('[data-part]')?.dataset.part ?? e.closest('[data-section]')?.dataset.section ?? 'page'; return `${p}: "${e.textContent.trim().replace(/\s+/g, ' ').slice(0, 40)}"`; };
  const low = new Map(), cut = new Set(), wide = new Set();
  let least = 99;
  const pictured = [];
  const onPicture = (e, ink, big) => {
    const rects = [];
    for (const n of e.childNodes) if (n.nodeType === 3 && n.data.trim()) { const g = document.createRange(); g.selectNodeContents(n); for (const q of g.getClientRects()) if (q.width > 2 && q.height > 2) rects.push([q.x + scrollX, q.y + scrollY, q.width, q.height].map(Math.round)); }
    if (rects.length) pictured.push({ n: name(e), ink, want: big ? 3 : 4.5, rects });
  };
  for (const e of document.body.querySelectorAll('*')) {
    if (e.closest('script,style,noscript,title,defs,[data-wrong]') || !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const words = [...e.childNodes].some((n) => n.nodeType === 3 && n.data.trim());
    if (r.right > vw + 1 && s.position !== 'fixed') {
      let p = e.parentElement, held = false;
      for (; p; p = p.parentElement) if (getComputedStyle(p).overflowX !== 'visible' || p.tagName.toLowerCase() === 'svg') { held = true; break; }
      if (!held) wide.add(name(e));
    }
    if (!words) continue;
    if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth && /hidden|clip/.test(s.overflowX)) cut.add(name(e));
    const svg = e instanceof SVGElement;
    const ink = parse(svg ? s.fill : s.color);
    let ground = null, p = svg ? e.ownerSVGElement : e;
    if (svg) { const m = e.getScreenCTM?.(), px = parseFloat(s.fontSize) * (m ? Math.hypot(m.a, m.b) : 1); onPicture(e, ink, px >= 24 || (px >= 18.66 && +s.fontWeight >= 700)); continue; }
    const layers = [];
    for (; p; p = p.parentElement) {
      const q = getComputedStyle(p);
      if (q.backgroundImage !== 'none') break;
      const c = parse(q.backgroundColor);
      if (c[3]) layers.push(c);
      if (c[3] === 1) { ground = true; break; }
      if (p === document.documentElement) { layers.push([255, 255, 255, 1]); ground = true; }
    }
    const size = parseFloat(s.fontSize), big = size >= 24 || (size >= 18.66 && +s.fontWeight >= 700);
    if (!ground) { onPicture(e, ink, big); continue; }
    const bg = layers.reverse().reduce((a, c) => a ? over(c, a) : c, null);
    if (e.closest(':disabled,[aria-disabled="true"]')) continue;
    const c = ratio(over(ink, bg), bg);
    if (c < least) least = c;
    if (c < (big ? 3 : 4.5)) low.set(name(e), `${c.toFixed(2)}:1`);
  }
  return { sideways: document.documentElement.scrollWidth - vw, height: document.documentElement.scrollHeight, wide: [...wide].slice(0, 8), cut: [...cut].slice(0, 8), low: [...low].slice(0, 12), least, pictured };
};

// Words on a picture: the page without its words is photographed, and the pixels under each line are compared with its colour.
// A line fails when over 3 % of the pixels under it are too near its colour: a drawing runs through the words.
const HIDE = '*{-webkit-text-fill-color:transparent!important}svg text,svg tspan{fill:transparent!important;stroke:none!important}';
const under = async (data, y0, texts) => {
  const img = new Image();
  img.src = `data:image/png;base64,${data}`;
  await img.decode();
  const cv = document.createElement('canvas');
  cv.width = img.width; cv.height = img.height;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const lum = (r, gr, b) => { const [x, y, z] = [r, gr, b].map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * x + 0.7152 * y + 0.0722 * z; };
  const out = [];
  for (const t of texts) {
    const a = lum(...t.ink);
    let worst = 0, least = 99;
    for (const [x, y, w, h] of t.rects) {
      const top = Math.round(y - y0 + h * 0.15), tall = Math.round(h * 0.7), left = Math.max(0, x);
      if (top < 0 || top + tall > cv.height || left >= cv.width || tall < 1) continue;
      const d = g.getImageData(left, top, Math.max(1, Math.min(w, cv.width - left)), tall).data;
      let near = 0, all = 0;
      for (let i = 0; i < d.length; i += 8) {
        const b = lum(d[i], d[i + 1], d[i + 2]), c = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        all++;
        if (c < t.want) near++;
        if (c < least) least = c;
      }
      worst = Math.max(worst, near / all);
    }
    if (worst > 0.03) out.push(`${t.n}: ${Math.round(worst * 100)} % of a line stands on too near a colour, down to ${least.toFixed(2)}:1`);
  }
  return out;
};

const inventory = () => {
  const n = { colours: {}, grounds: {}, fonts: {}, sizes: {}, corners: {}, elements: {} };
  const add = (k, v) => { n[k][v] = (n[k][v] ?? 0) + 1; };
  for (const e of document.body.querySelectorAll('*')) {
    const s = getComputedStyle(e), t = e.tagName.toLowerCase();
    if (!e.checkVisibility()) continue;
    if ([...e.childNodes].some((c) => c.nodeType === 3 && c.data.trim())) { add('colours', s.color); add('fonts', `${s.fontFamily.split(',')[0]} ${s.fontWeight}`); add('sizes', s.fontSize); }
    if (!/^rgba\(.*, 0\)$|transparent/.test(s.backgroundColor)) add('grounds', s.backgroundColor);
    if (s.borderTopLeftRadius !== '0px') add('corners', s.borderTopLeftRadius);
    if (/^(button|a|input|select|textarea|table|nav|header|footer|form|details|dialog|pre|blockquote|img|svg|video|ul|ol|h1|h2|h3)$/.test(t)) add('elements', t === 'input' ? `input ${e.type}` : t);
  }
  return Object.fromEntries(Object.entries(n).map(([k, v]) => [k, Object.entries(v).sort((a, b) => b[1] - a[1]).slice(0, 14).map(([x, c]) => `${x} ×${c}`)]));
};

let bad = 0;
const shots = [];
const say = (s) => { bad++; console.log(`  ${s}`); };
try {
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  ({ sessionId } = await send('Target.attachToTarget', { targetId, flatten: true }));
  await Promise.all(['Page', 'Runtime', 'Network', 'Log'].map((d) => send(`${d}.enable`)));
  const seen = new Set();
  const note = (s) => { if (!seen.has(s)) { seen.add(s); say(s); } };
  const own = new URL(url);
  hear.add((m) => {
    if (m.method === 'Runtime.exceptionThrown') note(`error on the page: ${(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text).split('\n')[0]}`);
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') note(`error on the page: ${m.params.entry.text.slice(0, 160)}`);
    if (m.method === 'Network.requestWillBeSent' && !flags.has('allow-net')) {
      const u = m.params.request.url;
      if (!/^(data|blob|about|chrome):/.test(u) && u.split('#')[0] !== url.split('#')[0] && !(own.protocol !== 'file:' && new URL(u).host === own.host)) note(`loads from outside: ${u.slice(0, 120)}`);
    }
  });
  const shot = async (file, clip) => {
    const max = Number(opt.max);
    const scale = max ? Math.min(1, max / Math.max(clip.width, clip.height)) : 1;
    const { data } = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { ...clip, scale } });
    fs.writeFileSync(path.join(out, file), Buffer.from(data, 'base64'));
    shots.push([file, data]);
    console.log(`  ${path.join(out, file)}`);
  };
  const run = async (fn, ...a) => {
    const r = await send('Runtime.evaluate', { expression: `(${fn})(${a.map((x) => JSON.stringify(x)).join(',')})`, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value;
  };
  if (opt.vision !== 'none') await send('Emulation.setEmulatedVisionDeficiency', { type: opt.vision });
  for (const width of opt.widths.split(',').map(Number)) {
    const height = width < 700 ? 844 : Math.round(width * 0.625);
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 700 });
    for (const theme of opt.themes.split(',')) {
      await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: theme }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
      const loaded = heard('Page.loadEventFired');
      await send('Page.navigate', { url });
      await loaded;
      await run(async (t) => { document.documentElement.dataset.theme = t; await document.fonts.ready; await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); }, theme);
      console.log(`${width} px, ${theme}`);
      if (flags.has('inventory')) { for (const [k, v] of Object.entries(await run(inventory))) console.log(`  ${k}: ${v.join('; ') || 'none'}`); continue; }
      const r = await run(inspect);
      if (r.sideways > 0) say(`scrolls sideways by ${r.sideways} px: ${r.wide.join(' | ')}`);
      for (const c of r.cut) say(`words cut off: ${c}`);
      for (const [n, c] of r.low) say(`contrast ${c}: ${n}`);
      console.log(`  least contrast on plain grounds ${r.least === 99 ? 'none measured' : `${r.least.toFixed(2)}:1`}; ${r.pictured.length} texts on a picture or in a drawing, looked at in its pixels`);
      if (r.pictured.length) {
        await run((css) => { const e = document.createElement('style'); e.id = 'brand-look'; e.textContent = css; document.head.append(e); }, HIDE);
        const tops = r.pictured.flatMap((t) => t.rects.map((q) => q[1])), first = Math.max(0, Math.min(...tops) - 4), last = Math.max(...r.pictured.flatMap((t) => t.rects.map((q) => q[1] + q[3]))) + 4;
        const lines = new Set();
        for (let y = first; y < last; y += 2800) { // pieces overlap by 200 px, so that no line is cut in two
          const here = r.pictured.map((t) => ({ ...t, rects: t.rects.filter((q) => q[1] >= y && q[1] + q[3] <= y + 3000) })).filter((t) => t.rects.length);
          if (!here.length) continue;
          const { data } = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y, width, height: Math.min(3000, r.height - y), scale: 1 } });
          for (const l of await run(under, data, y, here)) lines.add(l);
        }
        for (const l of [...lines].slice(0, 12)) say(`words on a drawing: ${l}`);
        await run(() => document.getElementById('brand-look').remove());
      }
      const tag = `${width}-${theme}${opt.vision === 'none' ? '' : `-${opt.vision}`}`;
      if (opt.part.length) {
        for (const key of opt.part) {
          const box = await run((k) => { const e = document.querySelector(`[data-part="${CSS.escape(k)}"],[data-section="${CSS.escape(k)}"]`); if (!e) return null; const b = e.getBoundingClientRect(); return { x: b.x + scrollX, y: b.y + scrollY, width: b.width, height: b.height }; }, key);
          if (box && box.width && box.height) await shot(`${key}-${tag}.png`, box); else say(`no element or section "${key}"`);
        }
      } else if (flags.has('full')) {
        const step = Math.round(width * (width < 700 ? 2 : 1));
        for (let y = 0, n = 1; y < r.height; y += step, n++) await shot(`page-${tag}-${String(n).padStart(2, '0')}.png`, { x: 0, y, width, height: Math.min(step, r.height - y) });
      } else await shot(`first-${tag}.png`, { x: 0, y: 0, width, height });
    }
  }
  if (Number(opt.sheet) && shots.length) {
    const { frameTree } = await send('Page.getFrameTree');
    await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
    await send('Page.setDocumentContent', { frameId: frameTree.frame.id, html: `<!doctype html><body style="margin:0;padding:10px;background:#888;columns:${Number(opt.sheet)};column-gap:10px;font:13px sans-serif">${shots.map(([f, d]) => `<figure style="margin:0 0 10px;break-inside:avoid"><img src="data:image/png;base64,${d}" style="width:100%;display:block"><figcaption style="background:#fff;padding:2px 4px">${f}</figcaption></figure>`).join('')}</body>` });
    await run(() => Promise.all([...document.images].map((i) => i.decode())).then(() => 0));
    const height = await run(() => Math.ceil(document.body.getBoundingClientRect().height));
    await shot('sheet.png', { x: 0, y: 0, width: 1600, height });
  }
  console.log(bad ? `${bad} to fix` : 'nothing found by the machine; now look at the pictures');
} catch (e) { console.error(e.message); end(2); await new Promise(() => {}); }
end(bad ? 1 : 0);
