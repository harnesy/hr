#!/usr/bin/env node
// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Pavel Buchnev (harnsy)
//
// Open one page in a local headless Chromium, set a consent state, click what you name, and record every
// analytics request the page tries to send. Hits to the analytics tools the script knows, from the page and its
// frames, are answered inside the browser, so the check does not count as a visit. A new tab or popup is closed
// before it loads; any other outside request is listed in the record.
//
//   node page_check.mjs --url https://example.com/ --consent granted|denied|none --out work/pages/home-granted.json
//        [--accept "text:Accept all" | --accept "#cookie-accept"] [--reject "text:Reject"]
//        [--click "css selector" ...] [--block "/my/collect" ...] [--wait 4000] [--browser /path/to/chrome]
//
// --consent granted|denied clicks --accept or --reject on the page's banner (a CSS selector, or text:<exact
// button text>); none leaves the banner alone (a first visit before any choice). --click clicks an element after
// the consent step, one by one (never a submit button, a download link or a link to a file). Any navigation
// after the page loaded, every request that writes (POST, PUT, PATCH, DELETE) other than analytics hits, and every
// download is cancelled, so the check stays on the page and buys, sends or downloads nothing. --block adds URL parts to stop besides the known analytics endpoints (e.g. a site's own
// counter).
//
// Records: each request (method, host, path, resource type, what happened), the analytics hits with their
// parsed fields (event name, measurement ID, consent fields, the tag's hit counter; visitor and session IDs are
// dropped), each stopped hit answered in the browser with an empty 204 so the tag neither retries nor queues, cookie
// names set by the end (no values), the phase of each hit (load, consent, click N, leave). Fresh browser profile each
// run, deleted at the end. Needs Node 22+ (built-in WebSocket) and a Chromium-family browser; installs nothing.
// Exit codes: 0 recorded, 2 could not run.

import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, rmSync, existsSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import { tmpdir, homedir } from 'node:os';
import path from 'node:path';

const VENDORS = [
  // [vendor, kind, test(url)] kind: hit = stopped and recorded; loader = allowed and recorded
  ['ga4', 'hit', (u) => /\/g\/collect$/.test(u.pathname)],
  ['google-analytics-ua', 'hit', (u) => /google-analytics\.com$/.test(u.hostname) && /^\/(r\/|j\/)?collect$/.test(u.pathname)],
  ['google-ads', 'hit', (u) => /(^|\.)td\.doubleclick\.net$/.test(u.hostname) || /\/rmkt\/collect/.test(u.pathname) || (/(^|\.)doubleclick\.net$|googleadservices\.com$/.test(u.hostname) && /pagead|activity/.test(u.pathname)) || (/(^|\.)google\.[a-z.]+$/.test(u.hostname) && /^\/(pagead|ccm)\//.test(u.pathname))],
  ['meta-pixel', 'hit', (u) => /facebook\.com$/.test(u.hostname) && /^\/tr\/?$/.test(u.pathname)],
  ['yandex-metrica', 'hit', (u) => /^mc\.yandex\./.test(u.hostname) && /^\/(watch|webvisor|clmap)\//.test(u.pathname + '/')],
  ['linkedin', 'hit', (u) => /px\.ads\.linkedin\.com$/.test(u.hostname)],
  ['tiktok', 'hit', (u) => /analytics\.tiktok\.com$/.test(u.hostname) && /\/api\//.test(u.pathname)],
  ['microsoft-ads', 'hit', (u) => /bat\.bing\.com$/.test(u.hostname) && /\/action/.test(u.pathname)],
  ['cloudflare-web-analytics', 'hit', (u) => /\/cdn-cgi\/rum$/.test(u.pathname)],
  ['clarity', 'hit', (u) => /clarity\.ms$/.test(u.hostname) && /collect/.test(u.pathname)],
  ['plausible', 'hit', (u) => /\/api\/event$/.test(u.pathname)],
  ['umami', 'hit', (u) => /\/api\/send$/.test(u.pathname)],
  ['matomo', 'hit', (u) => /(matomo|piwik)\.php$/.test(u.pathname)],
  ['segment', 'hit', (u) => /api\.segment\.io$/.test(u.hostname)],
  ['mixpanel', 'hit', (u) => /mixpanel\.com$/.test(u.hostname) && /^\/(track|engage)/.test(u.pathname)],
  ['posthog', 'hit', (u) => /posthog\.com$/.test(u.hostname) && /^\/(e|i\/v0\/e|batch|capture)\/?/.test(u.pathname)],
  ['gtm-loader', 'loader', (u) => /googletagmanager\.com$/.test(u.hostname) && /^\/gtm\.js/.test(u.pathname)],
  ['gtag-loader', 'loader', (u) => /googletagmanager\.com$/.test(u.hostname) && /^\/gtag\/js/.test(u.pathname)],
  ['metrica-loader', 'loader', (u) => /^mc\.yandex\./.test(u.hostname) && /tag\.js$/.test(u.pathname)],
  ['meta-loader', 'loader', (u) => /connect\.facebook\.net$/.test(u.hostname)],
];
const DOWNLOAD_EXT = /\.(sh|ps1|exe|msi|dmg|pkg|deb|rpm|apk|zip|tar|gz|tgz|xz|bz2|7z|rar|iso|img|appimage|jar|bin)(\?|#|$)/i;
const DROP = new Set(['cid', 'uid', 'sid', '_p', 'ecid', '_fid', 'gtm_up', 'ul', 'sr', 'ur', 'frm', '_gaz', 'are', 'pscdl', '_eu', '_tu', 'tfd', 'sct', 'seg', '_et']);

function usage(msg) {
  if (msg) console.error(`error: ${msg}`);
  console.error('usage: node page_check.mjs --url <https url> --consent granted|denied|none --out <work/.../file.json> [--accept SEL] [--reject SEL] [--click SEL]... [--block PART]... [--wait MS] [--browser PATH]');
  process.exit(2);
}

function args(argv) {
  const o = { click: [], block: [], wait: 4000 };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i], v = argv[i + 1];
    if (['--url', '--consent', '--out', '--accept', '--reject', '--browser'].includes(a)) { if (v === undefined) usage(`${a} needs a value`); o[a.slice(2)] = v; i++; }
    else if (a === '--click') { o.click.push(v); i++; }
    else if (a === '--block') { o.block.push(v); i++; }
    else if (a === '--wait') { o.wait = Number(v); i++; if (!Number.isInteger(o.wait) || o.wait < 500 || o.wait > 60000) usage('--wait is 500..60000 ms'); }
    else usage(`unknown option ${a}`);
  }
  if (!o.url || !/^https?:\/\//.test(o.url)) usage('--url: the page address');
  if (!['granted', 'denied', 'none'].includes(o.consent)) usage('--consent granted|denied|none');
  if (o.consent === 'granted' && !o.accept) usage('--consent granted needs --accept (the banner button)');
  if (o.consent === 'denied' && !o.reject) usage('--consent denied needs --reject (the banner button)');
  if (!o.out) usage('--out: where to write the record (inside work/)');
  if (!path.resolve(o.out).split(path.sep).includes('work')) usage('--out must be inside a folder named work');
  if (existsSync(o.out)) usage(`${o.out} exists; never overwritten. Pick a new name.`);
  return o;
}

function findBrowser(given) {
  if (given) return given;
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  const pw = path.join(homedir(), '.cache', 'ms-playwright');
  if (existsSync(pw)) {
    const dirs = readdirSync(pw).filter((d) => /^chromium-\d+$/.test(d)).sort((a, b) => Number(b.split('-')[1]) - Number(a.split('-')[1]));
    for (const d of dirs) for (const sub of ['chrome-linux64/chrome', 'chrome-linux/chrome', 'chrome-mac/Chromium.app/Contents/MacOS/Chromium', 'chrome-win/chrome.exe']) {
      const p = path.join(pw, d, sub); if (existsSync(p)) return p;
    }
  }
  for (const dir of (process.env.PATH || '').split(path.delimiter)) for (const n of ['chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable']) {
    const p = path.join(dir, n); if (existsSync(p)) return p;
  }
  usage('no Chromium-family browser found: pass --browser <path> or set CHROME_PATH');
}

function parseHit(vendor, url, body) {
  const u = new URL(url);
  const base = Object.fromEntries(u.searchParams);
  const lines = vendor === 'ga4' && body ? body.split('\n').filter(Boolean) : [''];
  const out = [];
  for (const line of lines) {
    const p = { ...base, ...Object.fromEntries(new URLSearchParams(line)) };
    const ev = {};
    for (const [k, v] of Object.entries(p)) {
      if (DROP.has(k) || k.startsWith('up.')) continue;   // user properties may identify a person
      if (k === 'dl' || k === 'dr') { try { const x = new URL(v); ev[k] = x.origin + x.pathname; } catch { ev[k] = ''; } continue; }
      if (k === 'dt') continue;
      const keep = ['tid', 'en', '_s'].includes(k);   // IDs, event names and the hit counter are never personal data
      ev[k] = !keep && /@|%40|\d{7,}/.test(String(v)) ? '(hidden: looks like personal data)' : String(v).slice(0, 120);
    }
    if (vendor === 'yandex-metrica') ev.en = (u.searchParams.get('page-url') || '').startsWith('goal://') ? 'goal' : 'hit';
    out.push(ev);
  }
  return out;
}

class CDP {
  constructor(ws) { this.ws = ws; this.id = 0; this.wait = new Map(); this.handlers = []; ws.onmessage = (m) => this.msg(JSON.parse(m.data)); }
  msg(m) {
    if (m.id && this.wait.has(m.id)) { const [ok, ko] = this.wait.get(m.id); this.wait.delete(m.id); m.error ? ko(new Error(m.error.message)) : ok(m.result); return; }
    for (const h of this.handlers) h(m);
  }
  send(method, params = {}, sessionId) {
    const id = ++this.id;
    this.ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
    return new Promise((ok, ko) => { this.wait.set(id, [ok, ko]); setTimeout(() => { if (this.wait.has(id)) { this.wait.delete(id); ko(new Error(`${method}: no answer`)); } }, 30000); });
  }
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const o = args(process.argv.slice(2));
  if (typeof WebSocket === 'undefined') usage('Node 22 or newer is needed (built-in WebSocket)');
  const exe = findBrowser(o.browser);
  let profile, proc, sandbox = 'on';
  const cleanup = () => { try { proc && proc.kill('SIGKILL'); } catch { /* gone */ } try { profile && rmSync(profile, { recursive: true, force: true }); } catch { /* left */ } };
  process.on('exit', cleanup);
  const launch = (noSandbox) => {
    profile = mkdtempSync(path.join(tmpdir(), 'page-check-'));
    proc = spawn(exe, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run',
      '--no-default-browser-check', '--disable-extensions', '--mute-audio', '--disable-background-networking',
      '--disable-component-update', '--disable-sync', '--window-size=1366,900', ...(noSandbox ? ['--no-sandbox'] : []), 'about:blank'],
    { stdio: ['ignore', 'ignore', 'pipe'] });
    return new Promise((ok, ko) => {
      let buf = '';
      const t = setTimeout(() => ko(new Error('the browser did not start in 20 s')), 20000);
      proc.stderr.on('data', (d) => { buf += d; const m = buf.match(/DevTools listening on (ws:\/\/\S+)/); if (m) { clearTimeout(t); ok(m[1]); } });
      proc.on('exit', (c) => { clearTimeout(t); ko(Object.assign(new Error(`the browser exited (${c})`), { noSandbox: /No usable sandbox/.test(buf) })); });
    });
  };
  let wsUrl;
  try { wsUrl = await launch(false); }
  catch (e) {
    cleanup();
    // Some Linux systems block Chromium's sandbox for unprivileged users; then run without it (as Playwright does
    // by default on Linux) and say so in the record. The pages are the owner's own site, named by the owner.
    if (!e.noSandbox) { console.error(`error: ${e.message}`); process.exit(2); }
    sandbox = 'off: this system blocks the Chromium sandbox for this user';
    try { wsUrl = await launch(true); } catch (e2) { console.error(`error: ${e2.message}`); process.exit(2); }
  }
  const ws = new WebSocket(wsUrl);
  await new Promise((ok, ko) => { ws.onopen = ok; ws.onerror = () => ko(new Error('cannot reach the browser')); });
  const cdp = new CDP(ws);
  const version = (await cdp.send('Browser.getVersion')).product;
  await cdp.send('Browser.setDownloadBehavior', { behavior: 'deny' });
  const { targetId } = await cdp.send('Target.createTarget', { url: 'about:blank' });
  const { sessionId } = await cdp.send('Target.attachToTarget', { targetId, flatten: true });
  const S = (m, p) => cdp.send(m, p, sessionId);

  const rec = { tool: 'page_check', url: o.url, consent: o.consent, browser: version, sandbox, started_at: new Date().toISOString(),
    stopped_by: 'hits to the known analytics tools and --block matches, from the page and its frames, were answered inside the browser with an empty 204 (CDP Fetch.fulfillRequest); new tabs had their requests stopped and were closed; writing requests (POST, PUT, ...) other than those hits were stopped',
    block: o.block, phases: [], requests: [], hits: [], loaders: [], cancelled: [], cookies: [], problems: [] };
  let phase = 'load';
  let loaded = false;
  let mainFrame = null;
  // A stopped hit gets an empty 204 answer from inside the browser: the page's tag believes it was sent, so it does
  // not retry or queue (a failed hit would be sent again and look like a double count), and the hit never leaves.
  let hitRequests = 0;
  const answerLocally = async (send, requestId, request) => {
    const origin = (() => { try { return new URL(rec.final_url || o.url).origin; } catch { return '*'; } })();
    await send('Fetch.fulfillRequest', { requestId, responseCode: 204, body: '', responseHeaders: [
      { name: 'Access-Control-Allow-Origin', value: request.headers && request.headers.Origin ? request.headers.Origin : origin },
      { name: 'Access-Control-Allow-Credentials', value: 'true' }, { name: 'Content-Type', value: 'text/plain' }] }).catch(() => {});
  };
  const FETCH_ALL = { patterns: [{ urlPattern: '*', requestStage: 'Request' }] };
  const AUTO = { autoAttach: true, waitForDebuggerOnStart: true, flatten: true };
  const sessions = new Set([sessionId]);
  const popups = new Map();
  let navigated = false;
  // Frames in another process, workers and new tabs: attached before they run. A new tab's requests are stopped and the tab is closed;
  // a frame or worker gets the same interception as the page, then runs.
  const onAttached = async (m) => {
    const { sessionId: sid, targetInfo } = m.params;
    const send = (meth, p) => cdp.send(meth, p, sid);
    if (targetInfo.type === 'page' && targetInfo.targetId !== targetId && !navigated) {
      await send('Runtime.runIfWaitingForDebugger').catch(() => {});   // the tab the browser opened at start
      return;
    }
    if (targetInfo.type === 'page' && targetInfo.targetId !== targetId) {
      // A new tab or popup may share the opener's process, so it must run before the opener can go on: every
      // request it makes is stopped first (see onPaused), then it runs and is closed.
      const entry = { phase, to: targetInfo.url && targetInfo.url !== 'about:blank' ? targetInfo.url : '(not known yet)', kind: 'new tab' };
      popups.set(sid, entry);
      rec.cancelled.push(entry);
      await send('Fetch.enable', FETCH_ALL).catch(() => {});
      await send('Target.setAutoAttach', AUTO).catch(() => {});   // a frame written into the tab is stopped too
      await send('Runtime.runIfWaitingForDebugger').catch(() => {});
      setTimeout(() => cdp.send('Target.closeTarget', { targetId: targetInfo.targetId }).catch(() => {}), 300);
      return;
    }
    if (targetInfo.targetId === targetId) return;
    sessions.add(sid);
    await send('Fetch.enable', FETCH_ALL).catch(() => {});
    if (['iframe', 'page'].includes(targetInfo.type)) await send('Target.setAutoAttach', AUTO).catch(() => {});
    await send('Runtime.runIfWaitingForDebugger').catch(() => {});
  };
  const onPaused = async (m) => {
    const sid = m.sessionId;
    const send = (meth, p) => cdp.send(meth, p, sid);
    const { requestId, request, resourceType, frameId } = m.params;
    let u; try { u = new URL(request.url); } catch { await send('Fetch.continueRequest', { requestId }).catch(() => {}); return; }
    if (popups.has(sid)) {
      if (popups.get(sid).to === '(not known yet)') popups.get(sid).to = u.origin + u.pathname;
      rec.requests.push({ phase, method: request.method, host: u.host, path: u.pathname, type: resourceType, from: 'new tab', action: 'stopped-new-tab' });
      await send('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' }).catch(() => {});
      return;
    }
    const where = sid === sessionId ? 'page' : 'frame or worker';
    const entry = { phase, method: request.method, host: u.host, path: u.pathname, type: resourceType, from: where, action: 'sent' };
    const v = VENDORS.find(([, , test]) => test(u));
    if (v && v[1] === 'hit') {
      entry.action = 'stopped'; entry.vendor = v[0];
      const req = ++hitRequests;
      // one request = one signature; the same request sent again (a retry) has the same signature
      const sig = createHash('sha256').update(`${request.url}|${request.postData || ''}`).digest('hex').slice(0, 16);
      for (const ev of parseHit(v[0], request.url, request.postData || '')) rec.hits.push({ phase, vendor: v[0], host: u.host, req, sig, from: where, transport: `${request.method} ${resourceType}`, ...ev });
      await answerLocally(send, requestId, request);
    } else if (o.block.some((b) => request.url.includes(b))) {
      entry.action = 'stopped'; entry.vendor = 'blocked-by-option';
      rec.hits.push({ phase, vendor: 'blocked-by-option', host: u.host, path: u.pathname, from: where });
      await answerLocally(send, requestId, request);
    } else if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method)) {
      entry.action = 'stopped-write'; rec.cancelled.push({ phase, write: `${request.method} ${u.origin}${u.pathname}`, from: where });
      await send('Fetch.failRequest', { requestId, errorReason: 'BlockedByClient' }).catch(() => {});
    } else if (sid === sessionId && loaded && resourceType === 'Document' && (!mainFrame || frameId === mainFrame)) {
      entry.action = 'cancelled-navigation'; rec.cancelled.push({ phase, to: u.origin + u.pathname, kind: 'navigation' });
      await send('Fetch.failRequest', { requestId, errorReason: 'Aborted' }).catch(() => {});
    } else {
      if (v) { entry.vendor = v[0]; rec.loaders.push({ phase, vendor: v[0], host: u.host, path: u.pathname, id: u.searchParams.get('id') || '' }); }
      await send('Fetch.continueRequest', { requestId }).catch(() => {});
    }
    rec.requests.push(entry);
  };
  cdp.handlers.push(async (m) => {
    if (m.method === 'Target.attachedToTarget') { await onAttached(m); return; }
    if (m.method === 'Fetch.requestPaused' && (sessions.has(m.sessionId) || popups.has(m.sessionId))) { await onPaused(m); return; }
    if (m.sessionId !== sessionId) return;
    if (m.method === 'Page.loadEventFired') loaded = true;
    if (m.method === 'Page.frameNavigated' && !m.params.frame.parentId) mainFrame = m.params.frame.id;
  });
  await S('Fetch.enable', FETCH_ALL);
  await cdp.send('Target.setAutoAttach', AUTO);   // the browser: new tabs and popups
  await S('Target.setAutoAttach', AUTO);          // the page: frames in other processes, workers
  await S('Page.enable'); await S('Network.enable'); await S('Runtime.enable');

  const evaluate = async (expr) => (await S('Runtime.evaluate', { expression: expr, returnByValue: true, awaitPromise: true })).result.value;
  const locate = (sel) => `(() => {
    const s = ${JSON.stringify(sel)};
    let el = null;
    if (s.startsWith('text:')) { const t = s.slice(5).trim(); el = [...document.querySelectorAll('button, a, [role=button], input[type=button]')].find(e => (e.innerText || e.value || '').trim() === t && e.offsetParent !== null) || null; }
    else el = document.querySelector(s);
    if (!el) return { found: false };
    const a = el.closest('a');
    const href = a ? a.getAttribute('href') || '' : '';
    const submit = (el.matches('button, input') && (el.type === 'submit' || el.type === 'image') && !!el.closest('form')) || el.matches('input[type=submit]');
    if (submit) return { found: true, refused: 'a submit button: this check never sends a form' };
    if (a && (a.hasAttribute('download') || ${DOWNLOAD_EXT}.test(href))) return { found: true, refused: 'a download link: this check never downloads' };
    el.scrollIntoView({ block: 'center', behavior: 'instant' });
    const r = el.getBoundingClientRect();
    return { found: true, x: r.left + r.width / 2, y: r.top + r.height / 2, label: (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().slice(0, 60) };
  })()`;
  const click = async (sel, name) => {
    let at = await evaluate(locate(sel));
    if (!at || !at.found) { rec.problems.push(`${name}: nothing matches ${sel}`); return false; }
    if (at.refused) { rec.problems.push(`${name}: refused ${sel}: ${at.refused}`); return false; }
    await sleep(600);   // let a smooth scroll or a closing banner settle, then measure again
    at = await evaluate(locate(sel));
    if (!at || !at.found || at.refused) { rec.problems.push(`${name}: ${sel} moved away before the click`); return false; }
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await S('Input.dispatchMouseEvent', { type, x: at.x, y: at.y, button: 'left', clickCount: 1 });
    rec.phases.push({ phase: name, selector: sel, label: at.label, at: new Date().toISOString() });
    return true;
  };

  rec.phases.push({ phase: 'load', at: new Date().toISOString() });
  navigated = true;
  await S('Page.navigate', { url: o.url });
  for (let i = 0; i < 60 && !loaded; i++) await sleep(250);
  if (!loaded) rec.problems.push('the page did not finish loading in 15 s');
  await sleep(o.wait);
  rec.final_url = await evaluate('location.origin + location.pathname');
  if (o.consent !== 'none') {
    phase = 'consent';
    const ok = await click(o.consent === 'granted' ? o.accept : o.reject, 'consent');
    if (!ok) rec.problems.push(`consent ${o.consent} could not be set: the rest of this run shows the page without a choice`);
    await sleep(o.wait);
  }
  let n = 0;
  for (const sel of o.click) {
    n++; phase = `click ${n}`;
    await click(sel, phase);
    await sleep(o.wait);
  }
  rec.storage_keys = await evaluate('Object.keys(localStorage)').catch(() => []);
  // Leave the page the way a visitor does: tags send what they queued (and engagement time) on page hide.
  phase = 'leave';
  await S('Page.navigate', { url: 'about:blank' }).catch(() => {});
  await sleep(2000);
  phase = 'end';
  const { cookies } = await S('Network.getCookies', { urls: [rec.final_url || o.url] }).catch(() => ({ cookies: [] }));
  rec.cookies = (cookies || []).map((c) => ({ name: c.name, domain: c.domain }));
  rec.ended_at = new Date().toISOString();
  mkdirSync(path.dirname(path.resolve(o.out)), { recursive: true });
  writeFileSync(o.out, JSON.stringify(rec, null, 1));
  const by = {};
  for (const h of rec.hits) { const k = `${h.vendor}:${h.en || '-'}`; by[k] = (by[k] || 0) + 1; }
  console.log(`${o.url} consent=${o.consent}: ${rec.requests.length} requests, ${rec.hits.length} analytics hits stopped ${JSON.stringify(by)}, ${rec.cancelled.length} navigations, tabs or writes cancelled, cookies: ${rec.cookies.map((c) => c.name).join(',') || 'none'}`);
  for (const p of rec.problems) console.log(`problem: ${p}`);
  console.log(`wrote ${o.out}`);
  try { await cdp.send('Browser.close'); } catch { /* closing */ }
  ws.close();
  cleanup();
  process.exit(0);
}

main().catch((e) => { console.error(`error: ${e.message}`); process.exit(2); });
