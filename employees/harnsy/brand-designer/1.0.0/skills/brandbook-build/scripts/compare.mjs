#!/usr/bin/env node
// What changed between two versions of a book, element by element. Write the note on a new version from it.
//   node compare.mjs old.html new.html [old.zip new.zip]
// An element counts as changed when its HTML, its entry, a style rule that touches it, a variable those rules use, or one
// of its files differs. A change only in the page's script is not seen. An estimate by names of classes, not a browser.
import fs from 'node:fs';
import { scan, ancestors, cssRules, variables, resolve, zipList } from './page.mjs';

function read(html, zip) {
  const els = scan(html);
  const block = els.find((e) => e.tag === 'script' && e.attrs.id === 'brandbook');
  const doc = block ? JSON.parse(block.text) : {};
  const rules = cssRules(els.filter((e) => e.tag === 'style').map((e) => e.text).join('\n'));
  const vars = variables(rules);
  const names = zip ? zipList(zip) : new Map();
  const parts = new Map();
  for (const el of els.filter((e) => e.attrs['data-part'] !== undefined)) {
    const id = el.attrs['data-part'];
    const inside = els.filter((e) => e.start >= el.start && e.end <= el.end).concat(ancestors(el));
    const have = new Set();
    for (const e of inside) {
      have.add(e.tag);
      for (const c of (e.attrs.class ?? '').split(/\s+/)) if (c) have.add(`.${c}`);
      if (e.attrs.id) have.add(`#${e.attrs.id}`);
    }
    // A rule touches the element when every tag, class and id of one of its selectors is there. Theme switches always are.
    const touches = (sel) => sel.split(',').some((s) => {
      const bare = s.replace(/\[[^\]]*\]/g, ' ').replace(/::?[\w-]+(\([^)]*\))?/g, ' ');
      const want = [...bare.matchAll(/([.#]?)([a-zA-Z][\w-]*)/g)].map((m) => m[1] ? m[0] : m[0].toLowerCase());
      return want.length > 0 && want.every((w) => have.has(w));
    });
    const mine = rules.filter((r) => touches(r.selector) && !/^(:root|html|body)$/.test(r.selector));
    const body = html.slice(el.start, el.end);
    const text = mine.map((r) => `${r.media}|${r.selector}{${r.body}}`).join('\n');
    const used = [...new Set([...(body + text).matchAll(/var\(\s*(--[\w-]+)/g)].map((m) => m[1]))].sort();
    const entry = (doc.parts ?? []).find((p) => p.id === id) ?? {};
    const { way, ...shown } = entry;
    parts.set(id, {
      title: entry.title ?? id,
      look: body.replace(/\s+/g, ' '),
      style: text.replace(/\s+/g, ' '),
      color: used.map((n) => `${n}:${resolve(n, vars.light)}/${resolve(n, vars.dark)}`).join(';'),
      entry: JSON.stringify(shown),
      files: (entry.files ?? []).map((f) => `${f}:${names.get(f)?.crc ?? '?'}`).join(';'),
    });
  }
  return parts;
}

const [a, b, za, zb] = process.argv.slice(2);
if (!b) { console.error('usage: node compare.mjs old.html new.html [old.zip new.zip]'); process.exit(2); }
const load = (f) => f ? fs.readFileSync(f) : null;
const was = read(load(a).toString('utf8'), load(za)), now = read(load(b).toString('utf8'), load(zb));
const WHAT = { look: 'its drawing', style: 'its styles', color: 'its variables', entry: 'its rules', files: 'its files' };
let same = 0, changed = 0, fresh = 0, gone = 0;
for (const [id, n] of now) {
  const w = was.get(id);
  if (!w) { fresh++; console.log(`new      ${id} (${n.title})`); continue; }
  const diff = Object.keys(WHAT).filter((k) => w[k] !== n[k]);
  if (diff.length) { changed++; console.log(`changed  ${id} (${n.title}): ${diff.map((k) => WHAT[k]).join(', ')}`); } else same++;
}
for (const [id, w] of was) if (!now.has(id)) { gone++; console.log(`gone     ${id} (${w.title})`); }
console.log(`${changed} changed, ${fresh} new, ${gone} gone, ${same} the same`);
