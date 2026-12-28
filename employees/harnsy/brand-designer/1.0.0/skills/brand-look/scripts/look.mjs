#!/usr/bin/env node
// Opens a page in a Chromium-family browser at several widths, light and dark, and says what is wrong before a person sees it:
// sideways scroll, words cut off, text with too little contrast, words that run over a drawing, errors, anything it loads from outside. Saves pictures.
// Contrast is read from the picture itself: what is painted under each line of text, whatever put it there.
//   node look.mjs <file.html | folder | address> <out folder> [--widths 390,1024,1280,1440,1920] [--themes light,dark]
//        [--piece <data-piece name> …] [--full] [--vision deuteranopia] [--max 800] [--sheet 5] [--allow-net]
// A folder: every .html in it, each whole. A page that says data-width on its <html> is looked at in that window alone: so the
// views build.mjs of the skill brandbook-build makes are seen as harnsy draws them.
// --share 1/3, 2/3, 3/3: a large folder in parts, each a run of its own, side by side.
// Default: one picture of the first screen per width and theme. --piece: what carries that data-piece alone, in the page. --full: the whole
// page in pieces. --max: the longest side of a saved picture in pixels, 0 for its real size. --sheet 5: beside them one
// sheet.png with all pictures small, 5 in a row, to look at first.
//   node look.mjs --export <file.svg | folder> <out.png | out folder> [--book <book folder>]
// --export: a drawing as PNG at its own size, a folder with all its drawings. Fonts are those of the book: look.fonts
// of its brandbook.json, before there is a book the @font-face rules of tokens.css; found above the drawing, or named with --book.
// --inventory: no pictures; what the page really uses, counted: colours, fonts, sizes, corners, kinds of elements. For a study
// of a site; one width and theme are enough. A public address is opened with --allow-net, a page or two at a time.
// Network: a file is opened without any; an address you name may load from its own host only. The rest is stopped and named,
// --allow-net lets it through. An address that does not answer, or answers with an error, ends the run with exit 2.
// Examples of what is wrong on purpose ("never like this") carry the attribute data-wrong and are left out.
// Needs node 22 or newer (WebSocket built in) and Chrome, Chromium, Edge or Brave on this machine; CHROME=<path> names one.
// The browser starts with an empty profile of its own, without your sign-ins, and is closed at the end. One at a time.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const opt = { widths: '390,1024,1280,1440,1920', themes: 'light,dark', max: '800', sheet: '0', share: '1/1', vision: 'none', book: '', piece: [] };
const flags = new Set(), rest = [];
for (let i = 0; i < argv.length; i++) {
  const k = argv[i].slice(2);
  if (!argv[i].startsWith('--')) rest.push(argv[i]);
  else if (k === 'piece') opt.piece.push(argv[++i]);
  else if (k in opt) opt[k] = argv[++i];
  else flags.add(k);
}
const die = (m) => { console.error(m); process.exit(2); };
const [target, out] = rest;
if (!target || !out) die('usage: node look.mjs <file.html | folder | address> <out folder> [options]');
if (typeof WebSocket === 'undefined') die('node 22 or newer is needed (it has WebSocket built in)');
const address = /^https?:/i.test(target);
if (!address && !fs.existsSync(target)) die(`${target}: no such file`);
const folder = !address && !flags.has('export') && fs.statSync(target).isDirectory();
const [part, shares] = opt.share.split('/').map(Number);
if (!(part >= 1 && part <= shares)) die('--share 2/3: the second of three parts of a folder');
const list = folder ? fs.readdirSync(target).filter((f) => /\.html$/i.test(f)).sort().filter((_, i) => i % shares === part - 1).map((f) => path.join(target, f)) : [target];
if (!list.length) die(`${target}: no .html in it`);
let url = address ? target : pathToFileURL(path.resolve(list[0])).href;
if (flags.has('export') && address) die('--export takes a file or a folder, not an address');
if (!flags.has('export') && /\.svg$/i.test(target)) die(`${target} is a drawing: --export makes a PNG of it; to have it checked, put it into a page`);
const root = process.getuid?.() === 0;
if (root && (address || flags.has('allow-net'))) die('as root the browser runs without its sandbox: that is for files without network only. Run this as an ordinary user to open an address');

const found = [process.env.CHROME, ...['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge', 'brave-browser']
  .flatMap((n) => (process.env.PATH ?? '').split(path.delimiter).map((d) => path.join(d, n))),
'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium',
'/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge', '/Applications/Brave Browser.app/Contents/MacOS/Brave Browser',
...['PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'].filter((v) => process.env[v])
  .flatMap((v) => ['Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'].map((p) => path.join(process.env[v], p))),
].find((p) => p && fs.existsSync(p));
if (!found) die('no Chromium-family browser found: set CHROME=<path>, or open the page with the browser tool you have');

if (!flags.has('export')) fs.mkdirSync(out, { recursive: true });
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'brand-look-'));
const args = ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check',
  '--hide-scrollbars', '--mute-audio', '--disable-extensions', '--force-color-profile=srgb', '--disable-background-networking', '--disable-component-update',
  '--disable-sync', '--disable-default-apps', '--disable-domain-reliability', '--no-pings',
  '--disable-gpu', '--disable-dev-shm-usage', 'about:blank']; // the last two: a container has no graphics card and a small /dev/shm
// Requests are stopped one by one below; this closes the ways that do not pass there (sockets, workers, early connections).
if (!flags.has('allow-net')) args.unshift(`--host-resolver-rules=MAP * ~NOTFOUND${address ? `, EXCLUDE ${new URL(url).hostname}` : ''}`, ...(address ? [] : ['--no-proxy-server']), '--webrtc-ip-handling-policy=disable_non_proxied_udp', '--force-webrtc-ip-handling-policy=disable_non_proxied_udp');
if (root) args.unshift('--no-sandbox'); // a container run as root cannot start it otherwise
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

// Runs in the page. Lists every line of text with its colour; what is painted under it is looked at in the pixels below. Only
// words that cannot be seen now (scrolled away inside a box) are counted here, from the colours of the boxes round them.
const inspect = () => {
  const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  cv.canvas.width = cv.canvas.height = 1;
  const parse = (c) => { cv.clearRect(0, 0, 1, 1); cv.fillStyle = '#000'; cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); const d = cv.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const lum = (c) => { const [r, g, b] = c.map((x) => { x /= 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const vw = document.documentElement.clientWidth;
  const name = (e) => { const p = e.closest('[data-piece]')?.dataset.piece ?? 'page'; return `${p}: "${e.textContent.trim().replace(/\s+/g, ' ').slice(0, 40)}"`; };
  const low = new Map(), cut = new Set(), wide = new Set();
  let least = 99;
  const pictured = [];
  const seenPart = (e, q) => { // the part of a line that no box round it cuts away
    let [l, t, r, b] = [q.left, q.top, q.right, q.bottom];
    for (let p = e; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
      const s = getComputedStyle(p), c = p.getBoundingClientRect();
      if (s.display === 'inline') continue;
      if (s.overflowX !== 'visible') { l = Math.max(l, c.left); r = Math.min(r, c.right); }
      if (s.overflowY !== 'visible') { t = Math.max(t, c.top); b = Math.min(b, c.bottom); }
    }
    return [l, t, r - l, b - t];
  };
  const onPicture = (e, ink, big) => {
    const rects = [];
    for (const n of e.childNodes) if (n.nodeType === 3 && n.data.trim()) { const g = document.createRange(); g.selectNodeContents(n); for (const q of g.getClientRects()) { const [x, y, w, h] = seenPart(e, q); if (w > 2 && h > 2 && h > q.height * 0.6) rects.push([x + scrollX, y + scrollY, w, h].map(Math.round)); } }
    if (rects.length) pictured.push({ n: name(e), ink, want: big ? 3 : 4.5, rects });
    return rects.length > 0;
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
    if (e.closest(':disabled,[aria-disabled="true"]')) continue;
    const ink = parse(svg ? s.fill : s.color);
    let ground = null, p = svg ? e.ownerSVGElement : e;
    if (svg) { const m = e.getScreenCTM?.(), px = parseFloat(s.fontSize) * (m ? Math.hypot(m.a, m.b) : 1); onPicture(e, ink, px >= 24 || (px >= 18.66 && +s.fontWeight >= 700)); continue; }
    const size = parseFloat(s.fontSize), big = size >= 24 || (size >= 18.66 && +s.fontWeight >= 700);
    if (onPicture(e, ink, big)) continue;
    const layers = [];
    for (; p; p = p.parentElement) {
      const q = getComputedStyle(p);
      if (q.backgroundImage !== 'none') break;
      const c = parse(q.backgroundColor);
      if (c[3]) layers.push(c);
      if (c[3] === 1) { ground = true; break; }
      if (p === document.documentElement) { layers.push([255, 255, 255, 1]); ground = true; }
    }
    if (!ground) continue;
    const bg = layers.reverse().reduce((a, c) => a ? over(c, a) : c, null);
    const c = ratio(over(ink, bg), bg);
    if (c < least) least = c;
    if (c < (big ? 3 : 4.5)) low.set(name(e), `${c.toFixed(2)}:1`);
  }
  const blank = [...document.images].filter((i) => i.checkVisibility() && i.complete && !i.naturalWidth).map((i) => (i.alt || i.getAttribute('src') || '').slice(0, 60));
  return { blank, sideways: document.documentElement.scrollWidth - vw, height: document.documentElement.scrollHeight, wide: [...wide].slice(0, 8), cut: [...cut].slice(0, 8), low: [...low].slice(0, 12), least, pictured };
};

// The page without its words is photographed, and the pixels under each line are compared with its colour. A line fails when
// over 3 % of the pixels under it are too near its colour: on an even ground that is its contrast, else a drawing runs through it.
const HIDE = '*,*::before,*::after{transition:none!important;text-decoration-color:transparent!important}*{-webkit-text-fill-color:transparent!important}svg text,svg tspan{fill:transparent!important;stroke:none!important}';
const under = async (data, y0, texts) => {
  const img = new Image();
  img.src = `data:image/png;base64,${data}`;
  await img.decode();
  const cv = document.createElement('canvas');
  cv.width = img.width; cv.height = img.height;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const lum = (r, gr, b) => { const [x, y, z] = [r, gr, b].map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * x + 0.7152 * y + 0.0722 * z; };
  const out = { drawn: [], plain: [], least: 99 };
  for (const t of texts) {
    const [r, gr, b0, alpha] = t.ink, solid = alpha === 1 ? lum(r, gr, b0) : 0;
    const inkOn = (d, i) => alpha === 1 ? solid : lum(...[r, gr, b0].map((v, k) => v * alpha + d[i + k] * (1 - alpha)));
    let worst = 0, least = 99, most = 0;
    for (const [x, y, w, h] of t.rects) {
      const top = Math.round(y - y0 + h * 0.15), tall = Math.round(h * 0.7), left = Math.max(0, x);
      if (top < 0 || top + tall > cv.height || left >= cv.width || tall < 1) continue;
      const d = g.getImageData(left, top, Math.max(1, Math.min(w, cv.width - left)), tall).data;
      let near = 0, all = 0;
      for (let i = 0; i < d.length; i += 8) {
        const a = inkOn(d, i), b = lum(d[i], d[i + 1], d[i + 2]), c = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        all++;
        if (c < t.want) near++;
        if (c < least) least = c;
        if (c > most) most = c;
      }
      worst = Math.max(worst, near / all);
    }
    const even = most - least < 0.1;
    if (even && least < out.least) out.least = least;
    if (worst > 0.03) even ? out.plain.push([t.n, `${least.toFixed(2)}:1`]) : out.drawn.push(`${t.n}: ${Math.round(worst * 100)} % of a line stands on too near a colour, down to ${least.toFixed(2)}:1`);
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
  const inside = (u) => /^(data|blob|about|chrome):/.test(u) || u.split('#')[0] === url.split('#')[0]
    || (address && ['http:', 'https:', 'ws:', 'wss:'].includes(new URL(u).protocol) && new URL(u).hostname === own.hostname);
  const status = new Map();
  hear.add((m) => {
    if (m.method === 'Fetch.requestPaused') {
      const { requestId, request } = m.params;
      const go = inside(request.url) || (!address && request.url.startsWith('file:'));
      send(go ? 'Fetch.continueRequest' : 'Fetch.failRequest', go ? { requestId } : { requestId, errorReason: 'BlockedByClient' }).catch(() => {});
    }
    if (m.method === 'Network.responseReceived' && m.params.type === 'Document') status.set(m.params.loaderId, m.params.response.status);
    if (m.method === 'Network.webSocketCreated' && !flags.has('allow-net') && !inside(m.params.url)) note(`loads from outside, stopped: ${m.params.url.slice(0, 120)}`);
    if (m.method === 'Runtime.exceptionThrown') note(`error on the page: ${(m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text).split('\n')[0]}`);
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error' && !/ERR_BLOCKED_BY_CLIENT|ERR_NAME_NOT_RESOLVED/.test(m.params.entry.text)) note(`error on the page: ${m.params.entry.text.slice(0, 160)}`);
    if (m.method === 'Network.requestWillBeSent' && !flags.has('allow-net')) {
      const u = m.params.request.url;
      if (!inside(u)) note(u.startsWith('file:') ? `takes a file beside the page: ${u.slice(0, 160)}` : `loads from outside, stopped: ${u.slice(0, 120)}`);
    }
  });
  if (!flags.has('allow-net')) await send('Fetch.enable', { patterns: [{ urlPattern: '*' }] });
  const visit = async () => {
    const late = new Promise((_, no) => { setTimeout(() => no(new Error(`${url}: not loaded after 60 seconds; nothing was looked at`)), 60000).unref(); });
    late.catch(() => {});
    const loaded = heard('Page.loadEventFired');
    const { errorText, loaderId } = await Promise.race([send('Page.navigate', { url }), late]);
    if (errorText) throw new Error(`${url}: does not open (${errorText}); nothing was looked at${/BLOCKED_BY_CLIENT/.test(errorText) ? '. It sends on to another host: name that address, or give --allow-net' : ''}`);
    await Promise.race([loaded, late]);
    if (address && status.get(loaderId) >= 400) throw new Error(`${url}: answers with the error ${status.get(loaderId)}; nothing was looked at`);
  };
  const shot = async (file, clip, max = Number(opt.max)) => {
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
  const content = async (html) => { const { frameTree } = await send('Page.getFrameTree'); await send('Page.setDocumentContent', { frameId: frameTree.frame.id, html }); };
  async function exportAll() {
    const whole = fs.statSync(target).isDirectory();
    const drawings = whole ? fs.readdirSync(target).filter((f) => /\.svg$/i.test(f)).sort().map((f) => [path.join(target, f), path.join(out, f.replace(/\.svg$/i, '.png'))]) : [[target, out]];
    if (!drawings.length) throw new Error(`${target}: no .svg in it`);
    let book = opt.book;
    for (let d = path.resolve(whole ? target : path.dirname(target)); !book; d = path.dirname(d)) {
      if (['brandbook.json', 'tokens.css'].some((f) => fs.existsSync(path.join(d, f)))) book = d;
      if (d === path.dirname(d)) break;
    }
    const within = (dir, p) => { // a file of that folder as a data: address; nothing from elsewhere
      const f = path.resolve(dir, p), home = book || path.dirname(path.resolve(target));
      if (!fs.existsSync(f)) throw new Error(`${p}: not in ${dir}`);
      if (!fs.realpathSync(f).startsWith(fs.realpathSync(home) + path.sep)) throw new Error(`${p}: outside ${home}`);
      const type = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', gif: 'image/gif', svg: 'image/svg+xml', woff2: 'font/woff2', woff: 'font/woff', ttf: 'font/ttf', otf: 'font/otf' }[path.extname(f).slice(1).toLowerCase()];
      if (!type) throw new Error(`${p}: neither a picture nor a font`);
      return `data:${type};base64,${fs.readFileSync(f).toString('base64')}`;
    };
    const has = (f) => book && fs.existsSync(path.join(book, f)), look = has('brandbook.json') ? 'brandbook.json' : has('tokens.css') ? 'tokens.css' : '';
    if (book && !look) throw new Error(`${book}: neither brandbook.json nor tokens.css in it, so not a book folder`);
    const css = (f) => fs.readFileSync(path.join(book, f), 'utf8');
    const faces = !look ? [] : look === 'tokens.css'
      ? (css(look).replace(/\/\*[\s\S]*?\*\//g, '').match(/@font-face\s*\{[^}]*\}/g) ?? []).map((r) => r.replace(/url\(\s*["']?(?!data:)([^"')]+)["']?\s*\)/g, (_, p) => `url(${within(book, p)})`))
      : (JSON.parse(css(look)).look?.fonts ?? []).map((f) => `@font-face{font-family:"${f.family}";src:url(${within(book, f.file)});font-weight:${f.weight || 'normal'};font-style:${f.style || 'normal'}${f.range ? `;unicode-range:${f.range}` : ''}}`);
    console.log(book ? `fonts: ${faces.length} of ${path.join(book, look)}` : 'fonts: no book folder above the drawing (brandbook.json or tokens.css); name it with --book');
    await send('Emulation.setDefaultBackgroundColorOverride', { color: { r: 0, g: 0, b: 0, a: 0 } });
    await Promise.all(['DOM', 'CSS'].map((d) => send(`${d}.enable`)));
    for (const [from, to] of drawings) {
      const drawing = fs.readFileSync(from, 'utf8').replace(/<\?xml[\s\S]*?\?>|<!doctype[^>[]*(\[[\s\S]*?\])?\s*>|<!--[\s\S]*?-->/gi, '')
        .replace(/(<image\b[^>]*?\bhref=)(["'])(?!data:|#|[a-z][a-z0-9+.-]*:|\/\/)([^"']+)\2/gi, (_, a, q, p) => `${a}${q}${within(path.dirname(path.resolve(from)), decodeURIComponent(p))}${q}`);
      await content(`<!doctype html><meta charset="utf-8"><style>${faces.join('\n')}\nhtml,body{margin:0;background:none}body>svg{display:block}</style><body>${drawing}</body>`);
      const size = await run(async () => {
        const e = document.querySelector('body > svg');
        if (!e) return null;
        const v = e.viewBox.baseVal;
        if (v?.width && !(e.hasAttribute('width') && e.hasAttribute('height'))) { e.setAttribute('width', v.width); e.setAttribute('height', v.height); }
        await Promise.all([...document.fonts].map((f) => f.load().catch(() => 0)));
        await Promise.all([...e.querySelectorAll('image')].map((i) => { const p = new Image(); p.src = i.href.baseVal; return p.decode().catch(() => 0); }));
        await document.fonts.ready;
        const b = e.getBoundingClientRect();
        return { width: Math.round(b.width), height: Math.round(b.height) };
      });
      if (!size?.width || !size.height) throw new Error(`${from}: no drawing with a size in it`);
      if (Math.max(size.width, size.height) > 16000) throw new Error(`${from}: ${size.width}×${size.height}, over 16000 pixels on a side`);
      await send('Emulation.setDeviceMetricsOverride', { ...size, deviceScaleFactor: 1, mobile: false });
      await run(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
      const { root: doc } = await send('DOM.getDocument');
      const { nodeIds } = await send('DOM.querySelectorAll', { nodeId: doc.nodeId, selector: 'text, foreignObject *' });
      const strange = new Map();
      for (const nodeId of nodeIds) for (const f of (await send('CSS.getPlatformFontsForNode', { nodeId })).fonts) if (!f.isCustomFont) strange.set(f.familyName, (strange.get(f.familyName) ?? 0) + f.glyphCount);
      const { data } = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, ...size, scale: 1 } });
      fs.mkdirSync(path.dirname(path.resolve(to)), { recursive: true });
      fs.writeFileSync(to, Buffer.from(data, 'base64'));
      console.log(`  ${to} ${size.width}×${size.height}`);
      // A brand that lives on the fonts of the system has no @font-face: then this is said, and is no fault.
      for (const [name, n] of strange) { const line = `${path.basename(from)}: ${n} letters in ${name}, a font of this machine and not of the book`; if (book && !faces.length) console.log(`  ${line}`); else say(line); }
    }
  }
  if (opt.vision !== 'none') await send('Emulation.setEmulatedVisionDeficiency', { type: opt.vision });
  if (flags.has('export')) await exportAll();
  else for (const one of list) {
  const name = folder ? `${path.basename(one, path.extname(one))}-` : '', [, only] = address ? [] : /^[^>]*>?\s*<html\b[^>]*\bdata-width="(\d+)"/i.exec(fs.readFileSync(one, 'utf8').slice(0, 2000)) ?? [];
  const [, tall] = address ? [] : /^[^>]*>?\s*<html\b[^>]*\bdata-height="(\d+)"/i.exec(fs.readFileSync(one, 'utf8').slice(0, 2000)) ?? [];
  if (!address) url = pathToFileURL(path.resolve(one)).href;
  if (folder) seen.clear();
  for (const width of only ? [Number(only)] : opt.widths.split(',').map(Number)) {
    const height = Number(tall) || (width < 700 ? 844 : Math.round(width * 0.625));
    await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: width < 700 });
    for (const theme of opt.themes.split(',')) {
      await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: theme }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
      if (!folder || theme === opt.themes.split(',')[0]) await visit(); // a view changes its theme where it stands, as in harnsy
      await run(async (t) => { document.documentElement.dataset.theme = t; await document.fonts.ready; await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); }, theme);
      console.log(`${folder ? `${path.basename(one)}, ` : ''}${width} px, ${theme}`);
      if (flags.has('inventory')) { for (const [k, v] of Object.entries(await run(inventory))) console.log(`  ${k}: ${v.join('; ') || 'none'}`); continue; }
      const r = await run(inspect);
      if (r.sideways > 0) say(`scrolls sideways by ${r.sideways} px: ${r.wide.join(' | ')}`);
      for (const b of r.blank) say(`a picture that does not show: "${b}"`);
      for (const c of r.cut) say(`words cut off: ${c}`);
      const low = new Map(r.low), lines = new Set();
      let least = r.least;
      if (r.pictured.length) {
        await run((css) => { const e = document.createElement('style'); e.id = 'brand-look'; e.textContent = css; document.head.append(e); }, HIDE);
        const tops = r.pictured.flatMap((t) => t.rects.map((q) => q[1])), first = Math.max(0, Math.min(...tops) - 4), last = Math.max(...r.pictured.flatMap((t) => t.rects.map((q) => q[1] + q[3]))) + 4;
        const lap = Math.min(2000, Math.max(200, ...r.pictured.flatMap((t) => t.rects.map((q) => q[3] + 4))));
        for (let y = first; y < last; y += 3000 - lap) { // pieces overlap by the tallest line, so that none is cut in two
          const here = r.pictured.map((t) => ({ ...t, rects: t.rects.filter((q) => q[1] >= y && q[1] + q[3] <= y + 3000) })).filter((t) => t.rects.length);
          if (!here.length) continue;
          const { data } = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y, width, height: Math.min(3000, r.height - y), scale: 1 } });
          const u = await run(under, data, y, here);
          for (const l of u.drawn) lines.add(l);
          for (const [n, c] of u.plain) low.set(n, c);
          least = Math.min(least, u.least);
        }
        await run(() => document.getElementById('brand-look').remove());
      }
      for (const [n, c] of [...low].slice(0, 12)) say(`contrast ${c}: ${n}`);
      for (const l of [...lines].slice(0, 12)) say(`words on a drawing: ${l}`);
      console.log(`  ${r.pictured.length} texts looked at in the pixels under them; least contrast on an even ground ${least === 99 ? 'none measured' : `${least.toFixed(2)}:1`}`);
      const tag = `${name}${width}-${theme}${opt.vision === 'none' ? '' : `-${opt.vision}`}`;
      if (opt.piece.length) {
        for (const key of opt.piece) {
          const box = await run((k) => { const e = document.querySelector(`[data-piece="${CSS.escape(k)}"]`); if (!e) return null; const b = e.getBoundingClientRect(); return { x: b.x + scrollX, y: b.y + scrollY, width: b.width, height: b.height }; }, key);
          if (box && box.width && box.height) await shot(`${key}-${tag}.png`, box); else say(`nothing carries data-piece="${key}"`);
        }
      } else if (flags.has('full')) {
        const step = Math.round(width * (width < 700 ? 2 : 1));
        for (let y = 0, n = 1; y < r.height; y += step, n++) await shot(`page-${tag}-${String(n).padStart(2, '0')}.png`, { x: 0, y, width, height: Math.min(step, r.height - y) });
      } else if (folder) await shot(`${tag}.png`, { x: 0, y: 0, width, height: Math.max(1, Math.min(4000, await run(() => Math.ceil(document.documentElement.getBoundingClientRect().height)))) });
      else await shot(`first-${tag}.png`, { x: 0, y: 0, width, height });
    }
  }
  }
  if (Number(opt.sheet) && shots.length) {
    const all = shots.splice(0), most = Number(opt.sheet) * 8;
    for (let i = 0, n = 1; i < all.length; i += most, n++) {
    const some = all.slice(i, i + most);
    await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false });
    await content(`<!doctype html><body style="margin:0;padding:10px;background:#888;columns:${Number(opt.sheet)};column-gap:10px;font:13px sans-serif">${some.map(([f, d]) => `<figure style="margin:0 0 10px;break-inside:avoid"><img src="data:image/png;base64,${d}" style="width:100%;display:block"><figcaption style="background:#fff;padding:2px 4px">${f}</figcaption></figure>`).join('')}</body>`);
    await run(() => Promise.all([...document.images].map((i) => i.decode())).then(() => 0));
    const height = await run(() => Math.ceil(document.body.getBoundingClientRect().height));
    await shot(all.length > most ? `sheet-${shares > 1 ? `of-${part}-` : ''}${n}.png` : `sheet${shares > 1 ? `-of-${part}` : ''}.png`, { x: 0, y: 0, width: 1600, height }, 0);
    }
  }
  console.log(bad ? `${bad} to fix` : `nothing found by the machine; now look at the ${flags.has('export') ? 'PNG' : 'pictures'}`);
} catch (e) { console.error(e.message); end(2); await new Promise(() => {}); }
end(bad ? 1 : 0);
