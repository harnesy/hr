// Shared by build.mjs, check-book.mjs and compare.mjs: a small HTML scanner, a CSS rule reader, zip reading and writing.
// Node only, no packages, no network.
import zlib from 'node:zlib';

const VOID = new Set('area base br col embed hr img input link meta param source track wbr'.split(' '));
const RAW = new Set(['script', 'style', 'textarea', 'title']);
// Tags whose end tag HTML lets you leave out: an open one is closed by its parent.
const LOOSE = new Set('li p dt dd tr td th thead tbody tfoot option optgroup colgroup rt rp'.split(' '));

const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" };
const unesc = (s) => s.replace(/&(#x[0-9a-f]+|#\d+|\w+);/gi, (m, e) => e[0] !== '#' ? ENT[e] ?? m
  : String.fromCodePoint(/^#x/i.test(e) ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10)));

/** All elements in document order: {tag, attrs, start, open, end, parent, closed, text?}; end is after the end tag. */
export function scan(html) {
  const els = [];
  const stack = [];
  const tagRe = /<!--[\s\S]*?(?:-->|$)|<!doctype[^>]*>|<(\/?)([a-zA-Z][a-zA-Z0-9:-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>/gi;
  let m;
  while ((m = tagRe.exec(html))) {
    if (!m[2]) continue;
    const tag = m[2].toLowerCase();
    if (m[1]) {
      let i = stack.length - 1;
      while (i >= 0 && stack[i].tag !== tag) i--;
      if (i < 0) continue;
      // What still stands open inside is closed by this tag; a loose tag may be, any other was forgotten.
      for (let k = stack.length - 1; k > i; k--) { stack[k].end = m.index; stack[k].closed = LOOSE.has(stack[k].tag); }
      stack[i].end = tagRe.lastIndex;
      stack[i].closed = true;
      stack.length = i;
      continue;
    }
    const attrs = {};
    for (const a of m[3].matchAll(/([^\s=/"'>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>]+)))?/g)) {
      attrs[a[1].toLowerCase()] ??= unesc(a[2] ?? a[3] ?? a[4] ?? '');
    }
    const el = { tag, attrs, start: m.index, open: tagRe.lastIndex, end: tagRe.lastIndex, parent: stack.at(-1) ?? null, closed: true };
    els.push(el);
    if (VOID.has(tag) || /\/\s*$/.test(m[3])) continue;
    if (RAW.has(tag)) {
      const close = new RegExp(`</${tag}\\s*>`, 'gi');
      close.lastIndex = tagRe.lastIndex;
      const c = close.exec(html);
      el.text = html.slice(el.open, c ? c.index : html.length);
      el.end = c ? close.lastIndex : html.length;
      el.closed = !!c;
      tagRe.lastIndex = el.end;
      continue;
    }
    el.closed = false;
    stack.push(el);
  }
  for (const el of stack) { el.end = html.length; el.closed = LOOSE.has(el.tag); }
  return els;
}

export function ancestors(el) {
  const out = [];
  for (let p = el.parent; p; p = p.parent) out.push(p);
  return out;
}

/** CSS as flat rules: {selector, body, media}. Comments out, @media and @supports opened, other @-rules kept whole. */
export function cssRules(css, media = '') {
  css = css.replace(/\/\*[\s\S]*?\*\//g, '');
  const out = [];
  let i = 0;
  while (i < css.length) {
    const b = css.indexOf('{', i);
    if (b < 0) break;
    const semi = css.indexOf(';', i);
    if (semi >= 0 && semi < b) { i = semi + 1; continue; } // @import, @charset
    const selector = css.slice(i, b).trim();
    let d = 1, j = b + 1;
    for (; j < css.length && d; j++) { if (css[j] === '{') d++; else if (css[j] === '}') d--; }
    const body = css.slice(b + 1, j - 1).trim();
    if (/^@(media|supports|layer|container)/i.test(selector)) out.push(...cssRules(body, `${media} ${selector}`.trim()));
    else out.push({ selector, body, media });
    i = j;
  }
  return out;
}

/** Variables of a theme: {light: {name: value}, dark: {…}}; dark starts from light. */
export function variables(rules) {
  const light = {}, dark = {};
  for (const r of rules) {
    const isDark = /dark/.test(r.selector) || /prefers-color-scheme:\s*dark/.test(r.media);
    if (!isDark && !/(^|,)\s*(:root|html|body)\b/.test(r.selector)) continue;
    for (const m of r.body.matchAll(/(--[\w-]+)\s*:\s*([^;]+)/g)) (isDark ? dark : light)[m[1]] = m[2].trim();
  }
  return { light, dark: { ...light, ...dark }, darkOnly: dark };
}

/** A variable's value with var() followed; '' when it leads nowhere. */
export function resolve(name, vars, depth = 0) {
  const v = vars[name];
  if (v === undefined || depth > 8) return '';
  return v.replace(/var\(\s*(--[\w-]+)\s*(?:,([^()]*))?\)/g, (_, n, f) => resolve(n, vars, depth + 1) || (f ?? '').trim());
}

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
