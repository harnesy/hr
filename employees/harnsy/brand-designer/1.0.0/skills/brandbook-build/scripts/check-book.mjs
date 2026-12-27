#!/usr/bin/env node
// Checks a brand book before hand-in: its marks and entries, its files, that it loads nothing, its shared variables.
//   node check-book.mjs brandbook.html [archive.zip]
// Exit 0: may be handed in (warnings are printed). Exit 1: faults, all of them at once. Exit 2: cannot be read.
// The rules are those of references/contract.md; when harnsy answers otherwise, harnsy is right.
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
import { scan, ancestors, cssRules, variables, resolve, rgb, contrast, zipList } from './page.mjs';

export const SHARED = {
  colors: ['bg', 'bg-soft', 'surface', 'text', 'text-2', 'text-3', 'link', 'line', 'line-strong', 'focus', 'accent', 'on-accent',
    'ok', 'warn', 'error', 'info', 'chart-1', 'chart-2', 'chart-3', 'chart-4', 'chart-5', 'chart-6'].map((n) => `--brand-${n}`),
  rest: ['font', 'font-head', 'font-mono', 'radius', 'radius-card', 'gap'].map((n) => `--brand-${n}`),
};
const KEY = /^[a-z0-9][a-z0-9-]{0,63}$/;
const MB = 1024 * 1024;
const LIMIT = { page: 5 * MB, archive: 50 * MB, parts: 200, block: 512 * 1024, files: 1000, file: 20 * MB, files_total: 100 * MB };

/** → {faults: [{code, id, text}], warnings: [text], sections, parts, marked} */
export function checkBook(html, archive) {
  const faults = [], warnings = [];
  const fault = (code, id, text) => faults.push({ code, id, text });
  const els = scan(html);
  const names = archive ? zipList(archive) : null;
  if (Buffer.byteLength(html) > LIMIT.page) fault('too_large', 'page', `the page is over ${LIMIT.page / MB} MB`);
  if (archive && archive.length > LIMIT.archive) fault('too_large', 'archive', `the archive is over ${LIMIT.archive / MB} MB`);

  // Marks
  const marks = { section: new Map(), part: new Map() };
  for (const el of els) {
    for (const kind of ['section', 'part']) {
      const key = el.attrs[`data-${kind}`];
      if (key === undefined) continue;
      const name = `data-${kind}="${key}"`;
      if (!KEY.test(key)) { fault('bad_key', key, `${name}: a key is a-z, 0-9 and -, 1 to 64, not beginning with -`); continue; }
      if (marks.section.has(key) || marks.part.has(key)) fault('twice', key, `${name} stands twice, or a section and an element share it`);
      if (!el.closed) fault('not_closed', key, `the <${el.tag}> of ${name} is not closed`);
      const above = ancestors(el);
      const outer = above.find((a) => a.attrs[`data-${kind}`] !== undefined);
      if (outer) fault('nested', key, `${name} lies inside data-${kind}="${outer.attrs[`data-${kind}`]}"`);
      if (kind === 'section' && above.some((a) => a.attrs['data-part'] !== undefined)) fault('nested', key, `${name} lies inside an element`);
      marks[kind].set(key, el);
    }
  }
  const marked = marks.section.size + marks.part.size > 0;

  // The block
  const blocks = els.filter((e) => e.tag === 'script' && e.attrs.id === 'brandbook');
  let doc = null;
  if (blocks.length > 1) fault('bad_block', '', 'the block <script id="brandbook"> stands twice');
  if (!blocks.length && marked) fault('no_block', '', 'the page has marks but no <script type="application/json" id="brandbook">');
  if (blocks.length) {
    if (Buffer.byteLength(blocks[0].text) > LIMIT.block) fault('too_large', 'block', 'the block is over 512 KB');
    if ((blocks[0].attrs.type ?? '') !== 'application/json') fault('bad_block', '', 'the block\'s type is not application/json');
    try { doc = JSON.parse(blocks[0].text); } catch (e) { fault('bad_block', '', `the block is not JSON: ${e.message}`); }
  }
  if (doc) {
    const list = (k) => Array.isArray(doc[k]) ? doc[k] : (doc[k] === undefined ? [] : (fault('bad_block', k, `${k} is not a list`), []));
    if (doc.v !== 1) fault('bad_block', 'v', 'v is not 1');
    const text = (id, field, v, max, need) => {
      if (v === undefined || v === '') { if (need) fault('bad_field', id, `${id}: ${field} is missing`); return; }
      if (typeof v !== 'string' || [...v].length > max) fault('bad_field', id, `${id}: ${field} is not a text of at most ${max} characters`);
    };
    const wayOf = (id, way) => (Array.isArray(way) ? way : []).forEach((w, i) => {
      if (![w.words, w.item, w.ask, w.attachment].some(Boolean)) fault('bad_field', id, `${id}: way[${i}] needs words, item, ask or attachment`);
      text(id, `way[${i}].words`, w.words, 2000);
    });
    const files = new Set();
    const file = (id, path) => {
      files.add(path);
      if (!names) fault('no_file', id, `${id}: names ${path}, but no archive was given`);
      else if (!names.has(path)) fault('no_file', id, `${id}: ${path} is not in the archive`);
      else if (names.get(path).size > LIMIT.file) fault('too_large', id, `${path} is over ${LIMIT.file / MB} MB`);
    };
    const seen = new Set();
    const entry = (e, kind) => {
      const id = String(e.id ?? '');
      if (!KEY.test(id)) fault('bad_key', id, `${kind} "${id}": not a key`);
      if (seen.has(id)) fault('twice', id, `"${id}" has two entries in the block`);
      seen.add(id);
      return id;
    };
    for (const s of list('sections')) {
      const id = entry(s, 'section');
      text(id, 'title', s.title, 80, true);
      if (!marks.section.has(id)) fault('no_mark', id, `section "${id}" has an entry but no data-section`);
    }
    for (const p of list('parts')) {
      const id = entry(p, 'element');
      text(id, 'title', p.title, 80, true);
      text(id, 'use', p.use, 1000); text(id, 'avoid', p.avoid, 1000); text(id, 'copy', p.copy, 200);
      if (!marks.part.has(id)) fault('no_mark', id, `element "${id}" has an entry but no data-part`);
      if (!p.use) warnings.push(`${id}: no "use": an agent will not know where to take it`);
      if (!p.avoid) warnings.push(`${id}: no "avoid"`);
      for (const f of p.files ?? []) file(id, f);
      wayOf(id, p.way);
    }
    wayOf('book', doc.way);
    for (const v of list('variants')) {
      const id = entry(v, 'variant');
      text(id, 'title', v.title, 80, true); text(id, 'why', v.why, 1000);
      if (v.part && !marks.part.has(v.part)) warnings.push(`${id}: a variant of "${v.part}", which the page does not have`);
      if (v.picture) {
        if (!/\.(png|jpe?g|webp)$/i.test(v.picture)) fault('bad_field', id, `${id}: picture is not a PNG, JPEG or WebP`);
        file(id, v.picture);
      }
    }
    for (const kind of ['section', 'part']) {
      const have = new Set(list(`${kind}s`).map((e) => e.id));
      for (const key of marks[kind].keys()) if (!have.has(key)) fault('no_entry', key, `data-${kind}="${key}" has no entry in the block`);
    }
    if (files.size > LIMIT.files) fault('too_large', 'files', `the entries name ${files.size} files, at most ${LIMIT.files}`);
    const total = [...files].reduce((n, f) => n + (names?.get(f)?.size ?? 0), 0);
    if (total > LIMIT.files_total) fault('too_large', 'files', `the files the entries name are over ${LIMIT.files_total / MB} MB`);
  }
  if (marks.part.size > LIMIT.parts) fault('too_large', 'parts', `${marks.part.size} elements, at most ${LIMIT.parts}`);

  // Nothing is loaded. A link a reader presses (<a href>) is no load.
  const local = (u) => /^(data:|#|$)/i.test(u.trim());
  const load = (where, u) => { if (!local(u)) fault('network', '', `${where} loads ${u.trim().slice(0, 90)}`); };
  const inCss = (where, css) => {
    css = css.replace(/\/\*[\s\S]*?\*\//g, '');
    for (const m of css.matchAll(/url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)/gi)) load(where, m[1] ?? m[2] ?? m[3]);
    for (const m of css.matchAll(/@import\s+["']([^"']+)/gi)) load(where, m[1]);
  };
  let css = '';
  for (const el of els) {
    const a = el.attrs;
    if (el.tag !== 'a' && el.tag !== 'area' && a.href !== undefined) load(`<${el.tag}>`, a.href);
    if (a['xlink:href'] !== undefined && el.tag !== 'a') load(`<${el.tag}>`, a['xlink:href']);
    for (const k of ['src', 'poster', 'data']) if (a[k] !== undefined && !(k === 'data' && el.tag !== 'object')) load(`<${el.tag}>`, a[k]);
    if (a.srcset) for (const c of a.srcset.split(/,\s+/)) load(`<${el.tag}>`, c.trim().split(/\s+/)[0]);
    if (a.style) inCss('a style attribute', a.style);
    if (el.tag === 'style') { inCss('a <style>', el.text); css += `\n${el.text}`; }
    if (el.tag === 'script' && el.attrs.id !== 'brandbook' && /\b(fetch|XMLHttpRequest|WebSocket|EventSource|importScripts)\b|\bimport\s*\(/.test(el.text ?? '')) {
      warnings.push('a script of the page asks the network; it gets no answer in harnsy');
    }
  }

  // An element must be drawn already, not by the page's script.
  for (const [key, el] of marks.part) {
    const inside = els.filter((e) => e.start >= el.start && e.end <= el.end);
    if (inside.some((e) => e.tag === 'canvas' || e.tag === 'script')) warnings.push(`${key}: a canvas or script inside; hand the element in drawn, or take its mark off`);
    if (!html.slice(el.open, el.end).replace(/<[^>]*>/g, '').trim() && !inside.some((e) => ['svg', 'img', 'input'].includes(e.tag))) warnings.push(`${key}: nothing in it`);
    const outside = ancestors(el).some((p) => p.attrs['data-section'] !== undefined);
    if (!outside) warnings.push(`${key}: lies in no section`);
  }

  // Shared variables and their contrast
  if (marked) {
    const vars = variables(cssRules(css));
    for (const n of [...SHARED.colors, ...SHARED.rest]) if (vars.light[n] === undefined) warnings.push(`${n} is not set in :root`);
    for (const n of SHARED.colors) if (vars.light[n] !== undefined && vars.darkOnly[n] === undefined) warnings.push(`${n} has no value for the dark theme`);
    const pairs = [];
    for (const bg of ['bg', 'bg-soft', 'surface']) {
      for (const t of ['text', 'text-2', 'text-3', 'link', 'ok', 'warn', 'error', 'info']) pairs.push([t, bg, 4.5]);
      for (const t of ['focus', 'chart-1', 'chart-2', 'chart-3', 'chart-4', 'chart-5', 'chart-6']) pairs.push([t, bg, 3]);
    }
    pairs.push(['on-accent', 'accent', 4.5]);
    for (const theme of ['light', 'dark']) {
      for (const [t, bg, min] of pairs) {
        const [a, b] = [t, bg].map((n) => rgb(resolve(`--brand-${n}`, vars[theme])));
        if (!a || !b) continue;
        const c = contrast(a, b);
        if (c < min) warnings.push(`${theme}: --brand-${t} on --brand-${bg} is ${c.toFixed(2)}:1, wants ${min}:1`);
      }
    }
  }
  return { faults, warnings, marked, sections: marks.section.size, parts: marks.part.size };
}

if (process.argv[1] && import.meta.url === pathToFileURL(fs.realpathSync(process.argv[1])).href) {
  const [page, zip] = process.argv.slice(2);
  if (!page) { console.error('usage: node check-book.mjs brandbook.html [archive.zip]'); process.exit(2); }
  let r;
  try { r = checkBook(fs.readFileSync(page, 'utf8'), zip ? fs.readFileSync(zip) : null); } catch (e) { console.error(`cannot be read: ${e.message}`); process.exit(2); }
  for (const f of r.faults) console.log(`fault ${f.code}: ${f.text}`);
  for (const w of r.warnings) console.log(`warning: ${w}`);
  console.log(`${r.faults.length ? 'NOT READY' : 'ok'}: ${r.sections} sections, ${r.parts} elements, ${r.faults.length} faults, ${r.warnings.length} warnings${r.marked ? '' : '; no marks: the book reads whole and has no elements'}`);
  process.exit(r.faults.length ? 1 : 0);
}
