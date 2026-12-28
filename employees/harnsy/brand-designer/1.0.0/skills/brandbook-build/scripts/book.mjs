// Shared by build.mjs, check-book.mjs, compare.mjs and preview.mjs: the form of a book as references/contract.md says it,
// a book read from a folder or a zip, the paths in its html and css, its variables, zip reading and writing.
// Node only, no packages, no network.
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';

const MB = 1024 * 1024;
export const JSON_NAME = 'brandbook.json';
export const SECTIONS = { idea: 'Idea', logo: 'Logo', colors: 'Colors', type: 'Type', patterns: 'Patterns and backgrounds', icons: 'Icons',
  components: 'Components', screens: 'Screens', templates: 'Templates', rules: 'Rules' };
export const PLACES = ['site', 'app', 'blog', 'posts', 'ads', 'slides', 'documents', 'mail', 'video', 'profiles', 'print', 'code'];
export const SHARED = {
  colors: ['bg', 'bg-soft', 'surface', 'text', 'text-2', 'text-3', 'link', 'line', 'line-strong', 'focus', 'accent', 'on-accent',
    'ok', 'warn', 'error', 'info', 'chart-1', 'chart-2', 'chart-3', 'chart-4', 'chart-5', 'chart-6'].map((n) => `--brand-${n}`),
  rest: ['font', 'font-head', 'font-mono', 'radius', 'radius-card', 'radius-button', 'gap'].map((n) => `--brand-${n}`),
};
export const LIMIT = { archive: 50 * MB, file: 20 * MB, total: 100 * MB, files: 2000, json: 2 * MB, elements: 400, groups: 100, rows: 200, views: 40, view: 5 * MB };
const TYPES = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', gif: 'image/gif', svg: 'image/svg+xml', avif: 'image/avif',
  mp4: 'video/mp4', webm: 'video/webm', woff2: 'font/woff2', woff: 'font/woff', ttf: 'font/ttf', otf: 'font/otf' };
export const typeOf = (p) => TYPES[path.posix.extname(p).slice(1).toLowerCase()] ?? '';
export const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/** files/… or elements/… from the root of the zip; no part begins or ends with a dot. */
export function isPath(p) {
  if (typeof p !== 'string' || p.length > 180) return false;
  const [top, ...rest] = p.split('/');
  return (top === 'files' || top === 'elements') && rest.length > 0 && rest.every((s) => /^[\p{L}\p{N}._-]+$/u.test(s) && !s.startsWith('.') && !s.endsWith('.'));
}

// ---- A book: {raw, names, has(p), size(p), read(p), text(p)}

const wrap = (raw, sizes, read) => {
  const kept = new Map();
  const get = (p) => { if (!kept.has(p)) kept.set(p, read(p)); return kept.get(p); };
  return { raw, names: [...sizes.keys()], has: (p) => sizes.has(p), size: (p) => sizes.get(p) ?? 0, read: get, text: (p) => get(p).toString('utf8') };
};

/** The files of a folder below top, by their paths from base. A symbolic link is refused: it would bring in a file from elsewhere. */
export function walk(top, base = top) {
  const st = fs.lstatSync(top, { throwIfNoEntry: false });
  if (!st) return [];
  if (st.isSymbolicLink()) throw new Error(`${top}: a symbolic link; put the file itself there`);
  return fs.readdirSync(top, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : 1)).flatMap((e) => {
    const p = path.join(top, e.name);
    if (e.name.startsWith('.')) return [];
    if (e.isSymbolicLink()) throw new Error(`${p}: a symbolic link; put the file itself there`);
    return e.isDirectory() ? walk(p, base) : [path.relative(base, p).split(path.sep).join('/')];
  });
}

export function readFolder(dir) {
  const json = path.join(dir, JSON_NAME), st = fs.lstatSync(json, { throwIfNoEntry: false });
  if (!st) throw new Error(`${dir}: no ${JSON_NAME} in it, so it is no book folder`);
  if (st.isSymbolicLink()) throw new Error(`${json}: a symbolic link; put the file itself there`);
  const sizes = new Map(['elements', 'files'].flatMap((d) => walk(path.join(dir, d), dir)).map((p) => [p, fs.statSync(path.join(dir, p)).size]));
  return wrap(fs.readFileSync(json), sizes, (p) => fs.readFileSync(path.join(dir, p)));
}

/** A zip of the form; every name is proven before anything is read. A folder round it, or no brandbook.json, is an error. */
export function readZip(buf) {
  const list = zipList(buf);
  if (!list.has(JSON_NAME)) throw new Error(`no ${JSON_NAME} at the root of the zip`);
  if (list.size > LIMIT.files * 2 || [...list.values()].reduce((n, f) => n + f.size, 0) > LIMIT.total * 2) throw new Error('far over the limits of a book when unpacked');
  for (const [name, f] of list) {
    if (/^\/|^[a-z]:|\\|[\0-\x1f]/i.test(name) || name.split('/').some((s) => s === '' || s === '.' || s === '..')) throw new Error(`${JSON.stringify(name)}: a name that leaves the folder`);
    if ((f.mode & 0o170000) === 0o120000) throw new Error(`${name}: a symbolic link`);
  }
  const sizes = new Map([...list].filter(([n]) => n !== JSON_NAME).map(([n, f]) => [n, f.size]));
  return wrap(zipRead(buf, JSON_NAME, list.get(JSON_NAME)), sizes, (p) => zipRead(buf, p, list.get(p)));
}

/** A folder, a zip or a bare brandbook.json. */
export function readBook(p) {
  if (fs.statSync(p).isDirectory()) return readFolder(p);
  const buf = fs.readFileSync(p);
  if (p.endsWith('.json')) return wrap(buf, new Map(), () => { throw new Error('a bare brandbook.json has no files'); });
  return { ...readZip(buf), packed: buf.length };
}

/** What a hand-in with "only" makes of the book before it: {doc, faults}. Order: replaced where it stands, else at the end. */
export function over(doc, old) {
  const faults = [], out = { ...old };
  for (const [k, v] of Object.entries(doc)) if (!['only', 'remove', 'elements', 'groups'].includes(k)) out[k] = v;
  for (const k of ['elements', 'groups']) {
    const rows = [...(old[k] ?? [])], seen = new Set();
    for (const r of doc[k] ?? []) {
      if (seen.has(r?.id)) faults.push({ code: 'twice', id: r.id, text: `the id "${r.id}" stands twice` });
      seen.add(r?.id);
      const at = rows.findIndex((x) => x?.id === r?.id);
      if (at < 0) rows.push(r); else rows[at] = r;
    }
    out[k] = rows;
  }
  for (const id of doc.remove ?? []) {
    if (![...(old.elements ?? []), ...(old.groups ?? [])].some((x) => x.id === id)) faults.push({ code: 'unknown', id, text: `remove: the book has no "${id}"` });
    for (const k of ['elements', 'groups']) if (!(doc[k] ?? []).some((x) => x.id === id)) out[k] = out[k].filter((x) => x.id !== id);
    const by = out.elements.filter((e) => e.component?.uses?.includes(id) || e.in === id).map((e) => e.id);
    if (by.length) faults.push({ code: 'used', id, text: `remove: "${id}" is still named by ${by.join(', ')}` });
  }
  return { doc: out, faults };
}

// ---- Paths in html and css

const inUrl = /(url\(\s*(?:["']|&(?:quot|apos|#0*3[49]|#x0*2[27]);)?)(files\/[^"'()\s&#<>]+)/gi;
const inAttr = /(\s(?:src|href|xlink:href|poster)\s*=\s*["']?)(files\/[^"'\s#<>]+)/gi;

/** Every files/… a browser would load, given to fn; what it answers stands in its place. A script's text and a link stay. */
export function swap(text, isHtml, fn) {
  const put = (re, s) => s.replace(re, (m, before, p) => before + (fn(p) ?? p));
  if (!isHtml) return put(inUrl, text);
  return text.split(/(<script\b[\s\S]*?<\/script\s*>)/i).map((s, i) => i % 2 ? s
    : put(inUrl, s).replace(/<[a-z][^>]*>/gi, (tag) => (/^<a\s/i.test(tag) ? tag : put(inAttr, tag)))).join('');
}
export function refs(text, isHtml) {
  const out = new Set();
  swap(text, isHtml, (p) => { out.add(p); return p; });
  return [...out];
}

/** What html or css would load that is not in the zip: the network, or a path of another form. */
export function outside(text, isHtml) {
  const out = new Set(), clean = swap(text, isHtml, () => 'data:,');
  const look = (u) => { u = u.trim(); if (u && !/^(data:|blob:|about:|#)/i.test(u)) out.add(u.slice(0, 90)); };
  const css = (s) => {
    s = s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/&(quot|apos|#0*3[49]|#x0*2[27]);/gi, '"');
    for (const m of s.matchAll(/url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)/gi)) look(m[1] ?? m[2] ?? m[3]);
    for (const m of s.matchAll(/@import\s+["']([^"']+)/gi)) look(m[1]);
    for (const m of s.matchAll(/image-set\(([^;{}]*)/gi)) for (const u of m[1].matchAll(/["']([^"']+)["']/g)) if (!/^(image|video)\//.test(u[1])) look(u[1]);
  };
  if (!isHtml) { css(clean); return [...out]; }
  const html = clean.replace(/<!--[\s\S]*?-->/g, '').replace(/(<script\b[^>]*>)[\s\S]*?<\/script\s*>/gi, '$1');
  for (const m of html.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style\s*>/gi)) css(m[1]);
  for (const m of html.replace(/(<style\b[^>]*>)[\s\S]*?<\/style\s*>/gi, '$1').matchAll(/<([a-z][\w:-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>/gi)) {
    const tag = m[1].toLowerCase();
    for (const a of m[2].matchAll(/([^\s=/"'>]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))/g)) {
      const k = a[1].toLowerCase(), v = a[2] ?? a[3] ?? a[4];
      if (k === 'src' || k === 'poster' || (k === 'data' && tag === 'object') || (/^(xlink:)?href$/.test(k) && !['a', 'area'].includes(tag))) look(v);
      if (k === 'srcset') for (const c of v.split(/,\s+/)) look(c.trim().split(/\s+/)[0]);
      if (k === 'style') css(v);
    }
  }
  return [...out];
}

export const mdPictures = (text) => [...String(text ?? '').matchAll(/!\[[^\]]*\]\(\s*<?(files\/[^)\s>]+)/g)].map((m) => m[1]);

/** The element with all it uses, what is used first, each once; circle: it leads back to itself. */
export function chain(doc, id) {
  const out = [];
  let circle = false;
  const go = (x, through) => {
    if (through.includes(x)) { circle ||= through[0] === x; return; }
    const e = (doc.elements ?? []).find((q) => q.id === x);
    if (!e || out.includes(e)) return;
    for (const u of e.component?.uses ?? []) go(u, [...through, x]);
    if (!out.includes(e)) out.push(e);
  };
  go(id, []);
  return { list: out, circle };
}

/** Every file an element names: in its blocks, its files, its html and css. Not the pictures of its variants. */
export function filesOf(book, e) {
  const out = new Set([...(e.media ?? []).flatMap((m) => [m.file, m.poster]), ...(e.files ?? []), ...mdPictures(e.text)]);
  const c = e.component;
  if (c) for (const p of [c.css, c.js, ...(c.views ?? []).map((v) => v.html)]) {
    if (!p) continue;
    out.add(p);
    if (!p.endsWith('.js') && book.has(p)) for (const r of refs(book.text(p), p.endsWith('.html'))) out.add(r);
  }
  return [...out].filter(Boolean);
}
/** Every file of the book: of its elements, its variants, its fonts, its sources. */
export function named(book, doc) {
  return new Set([...(doc.elements ?? []).flatMap((e) => [...filesOf(book, e), ...(e.variants ?? []).map((v) => v.picture)]),
    ...(doc.look?.fonts ?? []).map((f) => f.file), ...(doc.sources ?? [])].filter(Boolean));
}

// ---- The look

/** The variables of a theme: the dark ones laid over the light ones. */
export const theme = (look, dark) => ({ ...look?.vars, ...(dark ? look?.vars_dark : {}) });
/** var(…) followed; null when a variable leads to itself. */
export function follow(vars, value, through = []) {
  let out = '', at;
  while ((at = value.indexOf('var(')) >= 0) {
    let end = at + 3, depth = 0;
    do { if (value[end] === '(') depth++; if (value[end] === ')') depth--; end++; } while (depth && end < value.length);
    if (depth) break;
    const inside = value.slice(at + 4, end - 1), comma = inside.indexOf(',');
    const name = (comma < 0 ? inside : inside.slice(0, comma)).trim();
    if (through.includes(name)) return null;
    const next = vars[name] ?? (comma < 0 ? undefined : inside.slice(comma + 1).trim());
    const got = next === undefined ? value.slice(at, end) : follow(vars, String(next), [...through, name]);
    if (got === null) return null;
    out += value.slice(0, at) + got;
    value = value.slice(end);
  }
  return out + value;
}
/** A colour or a variable (--brand-accent) worked out in one theme. */
export const worked = (look, value, dark) => { const v = String(value ?? '').trim(); return (follow(theme(look, dark), v.startsWith('--') ? `var(${v})` : v) ?? '').trim(); };
export const isColor = (v) => /^#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$/i.test(v) || /^[a-z]{3,30}$/i.test(v) || /^(rgba?|hsla?|hwb|lab|lch|oklab|oklch)\([0-9a-z.,%/+\- ]{1,80}\)$/i.test(v);

/** #rgb, #rrggbb, rgb(r g b) to [r, g, b], or null for what this does not read. */
export function rgb(v) {
  let m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(v.trim());
  if (m) {
    const h = m[1].length === 3 ? [...m[1]].map((c) => c + c).join('') : m[1];
    return [0, 2, 4].map((k) => parseInt(h.slice(k, k + 2), 16));
  }
  m = /^rgb\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)\s*\)$/i.exec(v.trim());
  return m ? m.slice(1, 4).map(Number) : null;
}
/** WCAG 2.2 contrast ratio of two [r, g, b]. */
export function contrast(a, b) {
  const lum = (c) => {
    const [r, g, bl] = c.map((x) => { x /= 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

/** A stylesheet of variables, tokens.css of the material, as a look: {look, fonts: [path beside it, …]}. */
export function lookOf(css) {
  const look = { vars: {}, vars_dark: {}, fonts: [] };
  for (const [, selector, body] of css.replace(/\/\*[\s\S]*?\*\//g, '').matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const get = (k) => new RegExp(`(?:^|;)\\s*${k}\\s*:\\s*([^;]+)`, 'i').exec(body)?.[1].trim();
    if (/@font-face/.test(selector)) {
      const file = /url\(\s*["']?([^"')]+)/.exec(body)?.[1];
      const f = { family: (get('font-family') ?? '').replace(/["']/g, ''), file, weight: get('font-weight') ?? '400', style: get('font-style') ?? 'normal', range: get('unicode-range') };
      if (!f.range) delete f.range;
      if (file && !look.fonts.some((x) => JSON.stringify(x) === JSON.stringify(f))) look.fonts.push(f);
    } else if (/:root|html|body|data-theme/.test(selector)) {
      const to = /dark/.test(selector) ? look.vars_dark : look.vars;
      for (const m of body.matchAll(/(--[\w-]+)\s*:\s*([^;]+)/g)) to[m[1]] = m[2].trim();
    }
  }
  for (const [k, v] of Object.entries(look.vars_dark)) if (look.vars[k] === v) delete look.vars_dark[k];
  return look;
}
export const varsCss = (look) => {
  const rule = (vars) => Object.entries(vars ?? {}).map(([k, v]) => `${k}:${v};`).join('');
  return `:root{${rule(look?.vars)}}\n${Object.keys(look?.vars_dark ?? {}).length ? `[data-theme="dark"]{${rule(look.vars_dark)}}\n` : ''}`;
};
export const faces = (look, url) => (look?.fonts ?? []).map((f) => `@font-face{font-family:"${f.family}";src:url(${url(f.file)});font-weight:${f.weight || 'normal'};font-style:${f.style || 'normal'}${f.range ? `;unicode-range:${f.range}` : ''}}`).join('\n');

// ---- Zip

const CRC = zlib.crc32 ?? ((buf) => {
  let c = ~0;
  for (const b of buf) { c ^= b; for (let k = 0; k < 8; k++) c = (c >>> 1) ^ (0xedb88320 & -(c & 1)); }
  return ~c >>> 0;
});

/** A zip of [{name, data}], names with forward slashes. Fixed date, so equal content gives equal bytes. */
export function zipWrite(files) {
  const parts = [], central = [];
  let at = 0;
  for (const f of files) {
    const name = Buffer.from(f.name, 'utf8');
    const packed = zlib.deflateRawSync(f.data, { level: 9 });
    const store = packed.length >= f.data.length;
    const body = store ? f.data : packed;
    const h = Buffer.alloc(26);
    h.writeUInt16LE(20, 0); h.writeUInt16LE(0x0800, 2); h.writeUInt16LE(store ? 0 : 8, 4);
    h.writeUInt16LE(0, 6); h.writeUInt16LE(0x21, 8); // 1980-01-01
    h.writeUInt32LE(CRC(f.data), 10); h.writeUInt32LE(body.length, 14); h.writeUInt32LE(f.data.length, 18);
    h.writeUInt16LE(name.length, 22);
    const local = Buffer.concat([Buffer.from('PK\x03\x04', 'latin1'), h, name, body]);
    const tail = Buffer.alloc(14);
    tail.writeUInt32LE(at, 10);
    central.push(Buffer.concat([Buffer.from('PK\x01\x02\x14\x00', 'latin1'), h, tail, name]));
    parts.push(local);
    at += local.length;
  }
  const dir = Buffer.concat(central);
  const end = Buffer.alloc(22);
  end.write('PK\x05\x06', 0, 'latin1');
  end.writeUInt16LE(files.length, 8); end.writeUInt16LE(files.length, 10);
  end.writeUInt32LE(dir.length, 12); end.writeUInt32LE(at, 16);
  return Buffer.concat([...parts, dir, end]);
}

/** Map name → {size, crc, packed, method, flags, mode, at} of a zip's files (folders left out). Reads the directory only. */
export function zipList(buf) {
  const e = buf.lastIndexOf(Buffer.from('PK\x05\x06', 'latin1'));
  if (e < 0) throw new Error('not a zip file');
  const out = new Map();
  let p = buf.readUInt32LE(e + 16);
  for (let n = buf.readUInt16LE(e + 10); n > 0; n--) {
    const len = buf.readUInt16LE(p + 28);
    const name = buf.toString('utf8', p + 46, p + 46 + len);
    if (!name.endsWith('/')) {
      if (out.has(name)) throw new Error(`${name}: twice in the archive`);
      out.set(name, { size: buf.readUInt32LE(p + 24), crc: buf.readUInt32LE(p + 16), packed: buf.readUInt32LE(p + 20),
        method: buf.readUInt16LE(p + 10), flags: buf.readUInt16LE(p + 8), mode: buf.readUInt32LE(p + 38) >>> 16, at: buf.readUInt32LE(p + 42) });
    }
    p += 46 + len + buf.readUInt16LE(p + 30) + buf.readUInt16LE(p + 32);
  }
  return out;
}

/** The contents of one file of zipList; its size and checksum are proven. */
export function zipRead(buf, name, f) {
  if (f.flags & 1) throw new Error(`${name}: locked with a password`);
  if (buf.readUInt32LE(f.at) !== 0x04034b50) throw new Error(`${name}: the archive is damaged`);
  const from = f.at + 30 + buf.readUInt16LE(f.at + 26) + buf.readUInt16LE(f.at + 28);
  const body = buf.subarray(from, from + f.packed);
  if (f.method !== 0 && f.method !== 8) throw new Error(`${name}: packed in a way this does not read (${f.method})`);
  const data = f.method ? zlib.inflateRawSync(body, { maxOutputLength: f.size + 1 }) : Buffer.from(body);
  if (data.length !== f.size || CRC(data) !== f.crc) throw new Error(`${name}: the archive is damaged`);
  return data;
}
