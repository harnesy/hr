#!/usr/bin/env node
// Checks a brand book before hand-in: its form, its files, that it loads nothing, its colours and variables.
//   node check-book.mjs <book folder | book.zip | brandbook.json> [--before <newest book.zip>]
// --before: the newest hand-in. A change of some elements ("only": true) is put into it and checked as a whole book, and files
// that are not in yours are taken from it, as harnsy does.
// Exit 0: may be handed in (warnings are printed). Exit 1: faults, all of them at once. Exit 2: cannot be read.
// The codes are those harnsy answers with (references/contract.md); when harnsy says otherwise, harnsy is right.
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import { JSON_NAME, SECTIONS, PLACES, SHARED, LIMIT, typeOf, isPath, readBook, over, refs, outside, mdPictures, chain, filesOf, named, theme, follow, worked, isColor, rgb, contrast } from './book.mjs';

// What type each field is; a list as [type], free names as {'*': type}.
const STEP = { words: 'text', item: 'number', ask: 'number', attachment: 'number' };
const FORM = {
  lang: 'text', sources: ['text'], way: [STEP],
  look: { vars: { '*': 'text' }, vars_dark: { '*': 'text' }, fonts: [{ family: 'text', file: 'text', weight: 'text', style: 'text', range: 'text' }] },
  groups: [{ id: 'text', in: 'text', title: 'text' }],
  elements: [{
    id: 'text', in: 'text', title: 'text', use: 'text', avoid: 'text', places: ['text'], text: 'text', files: ['text'], way: [STEP],
    media: [{ file: 'text', caption: 'text', ground: 'text', wrong: 'yes or no', poster: 'text' }],
    colors: [{ name: 'text', value: 'text', dark: 'text', use: 'text' }],
    type: [{ title: 'text', font: 'text', size: 'text', line: 'text', weight: 'text', sample: 'text', use: 'text' }],
    component: { css: 'text', js: 'text', uses: ['text'], views: [{ title: 'text', html: 'text', width: 'number', height: 'number' }] },
    variants: [{ id: 'text', title: 'text', why: 'text', picture: 'text', item: 'number', attachment: 'number' }],
  }],
};
/** The value without what is of a wrong type; each of those is told to wrong(place, what is wanted). */
function typed(v, t, at, wrong) {
  if (v === null || v === undefined) return undefined;
  if (Array.isArray(t)) return Array.isArray(v) ? v.map((x, i) => typed(x, t[0], `${at}[${i}]`, wrong)).filter((x) => x !== undefined) : wrong(at, 'a list […]');
  if (typeof t === 'object') {
    if (typeof v !== 'object' || Array.isArray(v)) return wrong(at, 'an object {…}');
    return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, (t['*'] ?? t[k]) ? typed(x, t['*'] ?? t[k], at ? `${at}.${k}` : k, wrong) : x]).filter(([, x]) => x !== undefined));
  }
  if (t === 'text') return typeof v === 'string' ? v : wrong(at, `a text in quotes${typeof v === 'number' ? `: "${v}"` : ''}`);
  if (t === 'number') return Number.isInteger(v) ? v : wrong(at, 'a whole number without quotes');
  return typeof v === 'boolean' ? v : wrong(at, 'true or false');
}

const ID = /^[a-z0-9][a-z0-9-]{0,63}$/, VAR = /^--[\w-]{1,60}$/;
const picture = (p) => typeOf(p).startsWith('image/'), video = (p) => typeOf(p).startsWith('video/'), font = (p) => typeOf(p).startsWith('font/');
const raster = (p) => /\.(png|jpe?g|webp)$/i.test(p), ends = (x) => (p) => p.endsWith(x);

/** → {faults: [{code, id, text}], warnings: [text], doc: the whole book} */
export function checkBook(book, before = null) {
  const faults = [], warnings = [];
  const fault = (code, id, text) => { faults.push({ code, id, text }); };
  const done = (doc = {}) => ({ faults, warnings, doc });
  const parse = (b, whose) => {
    try {
      const doc = JSON.parse(b.raw.toString('utf8').replace(/^\ufeff/, ''));
      if (doc?.v !== 2) { fault('bad_json', '', `${whose}: "v" is not 2`); return null; }
      for (const k of ['elements', 'groups']) if (doc[k] !== undefined && !Array.isArray(doc[k])) { fault('bad_json', '', `${whose}: ${k} is not a list`); return null; }
      return doc;
    } catch (e) { fault('bad_json', '', `${whose}: ${e.message}`); return null; }
  };
  let doc = parse(book, JSON_NAME);
  if (!doc) return done();
  if (book.packed > LIMIT.archive) fault('too_large', '', 'the zip is over 50 MB');
  if (doc.only) {
    if (!before) { fault('bad_json', '', '"only": true needs the book before it: --before <newest book.zip>'); return done(); }
    const old = parse(before, 'the book before');
    if (!old) return done();
    const r = over(doc, old);
    doc = r.doc;
    faults.push(...r.faults);
  }
  if (before) {
    const own = book;
    book = { ...own, has: (p) => own.has(p) || before.has(p), size: (p) => (own.has(p) ? own : before).size(p), read: (p) => (own.has(p) ? own : before).read(p), text: (p) => (own.has(p) ? own : before).text(p) };
  }
  if (Buffer.byteLength(JSON.stringify(doc)) > LIMIT.json) fault('too_large', '', `${JSON_NAME} is over 2 MB`);

  const owner = (k, i) => (typeof doc[k]?.[i]?.id === 'string' ? doc[k][i].id : '');
  doc = { ...doc, ...typed(doc, FORM, '', (at, want) => {
    const m = /^(elements|groups)\[(\d+)\]\.?(.*)$/.exec(at);
    fault('bad_field', m ? owner(m[1], m[2]) : '', `${m ? `${owner(m[1], m[2]) || `${m[1]}[${m[2]}]`}: ${m[3] || 'the entry'}` : at}: ${want}`);
  }) };
  const elements = doc.elements ?? [], groups = doc.groups ?? [], look = doc.look ?? {};

  const line = (id, field, v, max, may) => {
    if (!v?.trim()) { if (!may) fault('bad_field', id, `${id}: ${field} is missing`); } else if ([...v].length > max) fault('bad_field', id, `${id}: ${field} has ${[...v].length} characters, at most ${max}`);
  };
  const file = (id, field, p, is) => {
    const at = id ? `${id}: ${field}` : field;
    if (!isPath(p)) fault('bad_path', id, `${at}: "${p}" is no path: files/… or elements/… from the root of the zip`);
    else if (!book.has(p)) fault('no_file', id, `${at} names ${p}, which is not there`);
    else if (is && !is(p)) fault('no_file', id, `${at}: ${p} is of a type this place does not take`);
    else return true;
    return false;
  };
  const way = (id, rows) => (rows ?? []).forEach((w, i) => { if (![w.words, w.item, w.ask, w.attachment].some(Boolean) || [...(w.words ?? '')].length > 2000) fault('bad_field', id, `${id}: way[${i}] needs words (up to 2000 characters), item, ask or attachment`); });

  // The look
  for (const k of ['vars', 'vars_dark']) for (const [n, v] of Object.entries(look[k] ?? {})) {
    if (!VAR.test(n)) fault('bad_var', '', `look.${k}: "${n}" is no name of a variable`);
    else if (!v.trim() || v.length > 300 || /[;{}<]|url\(/i.test(v)) fault('bad_var', '', `look.${k}.${n}: 1 to 300 characters without ; { } < and url(`);
  }
  (look.fonts ?? []).forEach((f, i) => {
    const at = `fonts[${i}]`;
    if (!f.family || f.family.length > 80 || /["'\\;{}<]/.test(f.family)) fault('bad_field', '', `look.${at}.family: 1 to 80 characters without quotes`);
    if (!/^(|normal|bold|\d{1,4}( \d{1,4})?)$/.test(f.weight ?? '') || !['', 'normal', 'italic', 'oblique'].includes(f.style ?? '') || !/^[U+0-9a-f?, -]*$/i.test(f.range ?? '')) fault('bad_field', '', `look.${at}: weight "400" or "100 900", style normal or italic, range "U+0400-04FF"`);
    file('', `look.${at}`, f.file, font);
  });
  for (const dark of [false, true]) {
    const vars = theme(look, dark), round = Object.keys(vars).filter((n) => follow(vars, vars[n], [n]) === null);
    if (round.length) { fault('circle', '', `look: variables that lead to themselves: ${round.join(', ')}`); break; }
  }

  // Names and places
  const seen = new Set(), of = new Set(groups.map((g) => g.id)), variants = new Set();
  const key = (kind, id) => {
    if (!ID.test(id ?? '')) fault('bad_id', id ?? '', `${kind} "${id}": an id is 1 to 64 of a-z, 0-9 and -, a letter or a digit first`);
    else if (seen.has(id)) fault('twice', id, `the id "${id}" stands twice`);
    seen.add(id);
  };
  for (const g of groups) {
    key('group', g.id);
    if (g.id in SECTIONS) fault('bad_id', g.id, `the group "${g.id}" is named as a section`);
    line(g.id, 'title', g.title, 80);
    if (!(g.in in SECTIONS)) fault('unknown', g.id, `${g.id}: in: "${g.in}" is none of the ten sections`);
  }
  if (elements.length > LIMIT.elements || groups.length > LIMIT.groups) fault('too_large', '', `at most ${LIMIT.elements} elements and ${LIMIT.groups} groups`);
  if (!elements.length) fault('empty', '', 'a book with no element');

  for (const e of elements) {
    const id = e.id;
    key('element', id);
    if (!(e.in in SECTIONS) && !of.has(e.in)) fault('unknown', id, `${id}: in: there is no section and no group "${e.in}"`);
    line(id, 'title', e.title, 80); line(id, 'use', e.use, 1000); line(id, 'avoid', e.avoid, 1000, true); line(id, 'text', e.text, 40000, true);
    way(id, e.way);
    for (const p of e.places ?? []) if (!PLACES.includes(p)) fault('unknown', id, `${id}: places: "${p}" is none of ${PLACES.join(', ')}`);
    if (!e.text && !e.component && !['media', 'colors', 'type', 'files'].some((k) => e[k]?.length)) fault('bad_field', id, `${id}: nothing in it: text, media, colors, type, component or files`);
    for (const k of ['media', 'colors', 'type', 'files']) if (e[k]?.length > LIMIT.rows) fault('bad_field', id, `${id}: ${k} has ${e[k].length} rows, at most ${LIMIT.rows}`);
    for (const p of mdPictures(e.text)) file(id, 'text', p, picture);
    (e.media ?? []).forEach((m, i) => {
      file(id, `media[${i}]`, m.file, (p) => picture(p) || video(p));
      if (m.poster) file(id, `media[${i}].poster`, m.poster, picture);
      line(id, `media[${i}].caption`, m.caption, 1000, true);
      if (m.ground && m.ground !== 'light' && m.ground !== 'dark' && !isColor(m.ground)) fault('bad_color', id, `${id}: media[${i}].ground: "${m.ground}": light, dark or a colour, not a variable`);
    });
    (e.colors ?? []).forEach((c, i) => {
      line(id, `colors[${i}].name`, c.name, 80); line(id, `colors[${i}].use`, c.use, 1000, true);
      if (![worked(look, c.value, false), worked(look, c.dark || c.value, true)].every(isColor)) fault('bad_color', id, `${id}: colors[${i}]: "${[c.value, c.dark].filter(Boolean).join(' ')}" is no colour and no variable that is one`);
    });
    (e.type ?? []).forEach((t, i) => {
      for (const [k, max] of [['title', 80], ['sample', 1000], ['font', 300], ['size', 80]]) line(id, `type[${i}].${k}`, t[k], max);
      line(id, `type[${i}].use`, t.use, 1000, true);
      if (/[;{}<]/.test([t.font, t.size, t.line, t.weight].join('')) || `${t.line ?? ''}${t.weight ?? ''}`.length > 80) fault('bad_field', id, `${id}: type[${i}]: font, size, line and weight are css values without ; { } <`);
      if (t.font?.trim().startsWith('--') && !look.vars?.[t.font.trim()]) fault('bad_var', id, `${id}: type[${i}].font: the book has no variable ${t.font}`);
    });
    (e.files ?? []).forEach((p) => file(id, 'files', p));
    for (const v of e.variants ?? []) {
      if (!ID.test(v.id ?? '')) fault('bad_id', id, `${id}: the variant "${v.id}": an id is 1 to 64 of a-z, 0-9 and -`);
      else if (variants.has(v.id)) fault('twice', id, `the variant "${v.id}" stands twice`);
      variants.add(v.id);
      line(id, `variant ${v.id}: title`, v.title, 80); line(id, `variant ${v.id}: why`, v.why, 1000, true);
      if (v.picture) file(id, `variant ${v.id}`, v.picture, raster);
    }
    const c = e.component;
    if (!c) continue;
    const code = (field, p, end) => {
      if (!file(id, field, p, ends(end))) return;
      const s = book.text(p);
      if (end === '.js') { if (/<\/script/i.test(s)) fault('breaks_out', id, `${p}: </script ends the script: write <\\/script`); return; }
      if (end === '.css' && /<\/style/i.test(s)) fault('breaks_out', id, `${p}: </style ends the styles`);
      for (const r of refs(s, end === '.html')) file(id, p, r);
      const others = outside(s, end === '.html');
      if (others.length) fault('network', id, `${p} loads from the network or by a path that is not files/…: ${others.slice(0, 5).join(', ')}`);
    };
    if (c.css) code('component.css', c.css, '.css');
    if (c.js) code('component.js', c.js, '.js');
    if (!c.views?.length || c.views.length > LIMIT.views) fault('bad_field', id, `${id}: component.views: 1 to ${LIMIT.views}`);
    (c.views ?? []).forEach((v, i) => {
      line(id, `views[${i}].title`, v.title, 80, c.views.length === 1);
      code(`views[${i}].html`, v.html, '.html');
      if ([v.width, v.height].some((n) => n < 0 || n > 4000)) fault('bad_field', id, `${id}: views[${i}]: width and height up to 4000`);
    });
    for (const u of c.uses ?? []) if (!elements.some((x) => x.id === u && x.component)) fault('unknown', id, `${id}: uses: the book has no component "${u}"`);
    if (chain(doc, id).circle) fault('circle', id, `${id}: uses leads back to it`);
  }
  way('the book', doc.way);
  for (const p of doc.sources ?? []) file('', 'sources', p);

  const files = named(book, doc);
  let total = 0;
  for (const p of files) { total += book.size(p); if (book.size(p) > LIMIT.file) fault('too_large', '', `${p} is over 20 MB`); }
  if (total > LIMIT.total) fault('too_large', '', 'the files are over 100 MB together');
  if (files.size > LIMIT.files) fault('too_large', '', `${files.size} files, at most ${LIMIT.files}`);
  if (faults.length) return done(doc);

  // Each view as a whole, once the book holds together
  for (const e of elements) (e.component?.views ?? []).forEach((v, i) => {
    const css = chain(doc, e.id).list.map((x) => (x.component?.css ? book.text(x.component.css) : '')).join('\n'), html = book.text(v.html), js = e.component.js ? book.text(e.component.js) : '';
    if (!v.height && /[\d.](?:[dsl]?vh|vmin|vmax|[dsl]?vb)\b/i.test(css + html)) fault('vh', e.id, `${e.id}: views[${i}] uses vh and has no height`);
    const heavy = Buffer.byteLength(css + html + js) + [...new Set([...refs(css, false), ...refs(html, true)])].reduce((n, p) => n + book.size(p) * 4 / 3, 0);
    if (heavy > LIMIT.view) fault('heavy', e.id, `${e.id}: views[${i}] is ${Math.round(heavy / 1024)} KB with its files, at most 5120: a video goes into media`);
    if (!html.replace(/<!--[\s\S]*?-->|<style\b[\s\S]*?<\/style\s*>|<[^>]*>/gi, '').trim() && !/<(img|svg|input|textarea|video|i|span|div)\b/i.test(html)) warnings.push(`${e.id}: views[${i}] is empty until its script runs: an agent takes an empty box`);
  });

  // What harnsy takes and a person would send back
  const unread = [...doc.elements.map((e) => [e.id, JSON.stringify({ ...e, way: 0 })]), ...[...files].filter((p) => /\.(html|css)$/.test(p)).map((p) => [p, book.text(p)])].filter(([, s]) => /\[\[[^\]]{0,600}\]\]/.test(s)).map(([n]) => n);
  if (unread.length) warnings.push(`still says [[…]]: ${unread.join(', ')}`);
  const extra = book.names.filter((p) => !files.has(p));
  if (extra.length) warnings.push(`no element names ${extra.join(', ')}: left out of the book`);
  if (elements.length < 10) warnings.push(`${elements.length} elements: about 10 for a small brand, 20 to 60 for a full book`);
  if (elements.length > 100) warnings.push(`${elements.length} elements: over 100 these are pieces, not decisions`);
  const head = elements.filter((e) => e.in === 'logo').concat(elements.filter((e) => groups.some((g) => g.id === e.in && g.in === 'logo')))[0];
  const mark = head && filesOf({ ...book, has: () => false }, { files: [...(head.media ?? []).map((m) => m.file), ...(head.files ?? [])] }).find(raster);
  if (!head) warnings.push('no element in the section logo: the book has no head');
  else if (!mark) warnings.push(`${head.id}: the head of the book names no PNG: give a square one of 512 px or more, first in files`);
  else if (/\.png$/i.test(mark)) { const b = book.read(mark), [w, h] = [b.readUInt32BE(16), b.readUInt32BE(20)]; if (w !== h || w < 512) warnings.push(`${mark} is ${w}×${h}: the head of the book wants a square of 512 px or more`); }
  if (look.fonts?.length && ![...files].some((p) => /(ofl|licen[cs]e)/i.test(p))) warnings.push('fonts, but no file with their licence is named by an element');
  const drawn = new Map();
  for (const e of elements) {
    for (const p of [...(e.media ?? []).map((m) => m.file), ...mdPictures(e.text), ...(e.component?.views ?? []).flatMap((v) => refs(book.text(v.html), true))]) drawn.set(p, e.id);
    const c = e.component;
    if (!c) continue;
    if (!e.places?.length && e.in in SECTIONS === false || (!e.places?.length && ['components', 'screens', 'templates'].includes(e.in))) warnings.push(`${e.id}: no "places": it is offered for everything`);
    // Printed things and letters have colours of their own; a shadow is no colour of the brand.
    if (e.places?.every((p) => ['mail', 'print'].includes(p))) continue;
    const own = [c.css, ...c.views.map((v) => v.html)].filter(Boolean).flatMap((p) => [...book.text(p).replace(/\/\*[\s\S]*?\*\/|&#[\dx]\w*;/g, '').matchAll(/([\w-]+)\s*[:=]\s*["']?([^;{}"'>]*)/g)]
      .filter(([, k, v]) => !/shadow|^(id|href|src|xlink|class|mask.*)$/.test(k) && !k.startsWith('--') && /#[0-9a-f]{3,8}\b|\b(rgb|hsl)a?\(/i.test(v)).map(([, , v]) => v.trim()));
    if (own.length) warnings.push(`${e.id}: colours that no variable gives, they stay the same in both themes: ${[...new Set(own)].slice(0, 4).join(', ')}`);
  }
  for (const p of [...files].filter((x) => x.endsWith('.svg'))) if (!/<svg\b[^>]*\sxmlns=/i.test(book.text(p))) warnings.push(`${p}: no xmlns on its <svg>: as a picture it stays empty`);
  for (const [p, id] of drawn) if (p.endsWith('.svg') && /<text\b/.test(book.text(p)) && !/@font-face/.test(book.text(p))) warnings.push(`${id}: ${p} has letters and no font inside: shown as a picture it takes a font of the reader's machine. Outlines, or show its PNG and give the SVG in files`);

  // Shared variables and their contrast
  const light = theme(look, false), night = Object.keys(look.vars_dark ?? {}).length > 0;
  const missing = [...SHARED.colors, ...SHARED.rest].filter((n) => light[n] === undefined);
  if (missing.length) warnings.push(`look.vars has no ${missing.join(', ')}`);
  if (!night) warnings.push('no vars_dark: the book has no dark theme');
  const own = new Set(Object.keys(light)), used = [...files].filter((p) => /^elements\/.*\.(css|html)$/.test(p)).flatMap((p) => [...book.text(p).matchAll(/var\(\s*(--[\w-]+)\s*\)/g)].map((m) => [m[1], p]));
  const local = new Set([...files].filter((p) => /^elements\/.*\.(css|html)$/.test(p)).flatMap((p) => [...book.text(p).matchAll(/(--[\w-]+)\s*:/g)].map((m) => m[1])));
  const none = [...new Set(used.filter(([n]) => !own.has(n) && !local.has(n)).map(([n, p]) => `${n} (${p})`))];
  if (none.length) warnings.push(`variables that are nowhere: ${none.join(', ')}`);
  const pairs = [['on-accent', 'accent', 4.5]];
  for (const bg of ['bg', 'bg-soft', 'surface']) {
    for (const t of ['text', 'text-2', 'text-3', 'link', 'ok', 'warn', 'error', 'info']) pairs.push([t, bg, 4.5]);
    for (const t of ['focus', 'chart-1', 'chart-2', 'chart-3', 'chart-4', 'chart-5', 'chart-6']) pairs.push([t, bg, 3]);
  }
  for (const dark of night ? [false, true] : [false]) for (const [t, bg, min] of pairs) {
    const [a, b] = [t, bg].map((n) => rgb(worked(look, `--brand-${n}`, dark)));
    if (a && b && contrast(a, b) < min) warnings.push(`${dark ? 'dark' : 'light'}: --brand-${t} on --brand-${bg} is ${contrast(a, b).toFixed(2)}:1, wants ${min}:1`);
  }
  return done(doc);
}

export const report = (r) => {
  for (const f of r.faults) console.log(`fault ${f.code}: ${f.text}`);
  for (const w of r.warnings) console.log(`warning: ${w}`);
  return `${r.doc.elements?.length ?? 0} elements, ${r.faults.length} faults, ${r.warnings.length} warnings`;
};

if (process.argv[1] && import.meta.url === pathToFileURL(fs.realpathSync(process.argv[1])).href) {
  const args = process.argv.slice(2), at = args.indexOf('--before');
  const before = at >= 0 ? args.splice(at, 2)[1] : null;
  if (args.length !== 1 || before === undefined) { console.error('usage: node check-book.mjs <book folder | book.zip | brandbook.json> [--before <newest book.zip>]'); process.exit(2); }
  let r;
  try { r = checkBook(readBook(args[0]), before && readBook(before)); } catch (e) { console.error(`cannot be read: ${e.message}`); process.exit(2); }
  console.log(`${r.faults.length ? 'NOT READY' : 'ok'}: ${report(r)}`);
  process.exit(r.faults.length ? 1 : 0);
}
