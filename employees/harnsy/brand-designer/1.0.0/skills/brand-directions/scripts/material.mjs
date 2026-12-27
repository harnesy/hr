#!/usr/bin/env node
// The step between the directions and the book: backgrounds, patterns, ornaments and elements, each one on the same real
// places of the brand, in both themes, so that a person picks them by eye before any page is drawn.
//   node material.mjs new <folder>                 a new folder from this skill's assets
//   node material.mjs <folder> [out folder]        builds <out>/material.html (loads nothing) and <out>/ask.json, and checks them
//   node material.mjs take <folder> <out folder> <id> [<id> …]   the picked ones as plain SVG files in the brand's colours
// The folder:
//   material.json     what is shown: families, their items, the places, the study, what was thrown out, the words of the page
//   tokens.css        the variables of the picked direction; the book takes its look from here; its fonts lie in fonts/
//   place-*.html      the real places. In them {{logo}} is the logo, and the holes for the drawings are
//                     <i data-slot="ground|edge|mark" data-size="560x420" data-name="calendar"></i>
//   drawings/         drawings by hand and the shapes for the generator
// An item is one of:  "recipe": "--kind rows --cell 90 …"   pattern.mjs draws it anew for the size of every place
//                     "file": "drawings/x.svg"              one drawing by hand, cut to the place
//                     "files": {"calendar": "…", "phone": "…"}   by the name of the hole or by the place; "file" for the rest
//                     "repeat": "drawings/x.svg"            one piece, set side by side along an edge
// Drawings by hand use the colours var(--m-ink), var(--m-accent), var(--m-ground): so they follow the theme and the customer.
// Exit 0: may be shown. Exit 1: faults, all of them at once. Exit 2: cannot be read. Nothing is fetched, nothing is installed.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ASSETS = path.join(HERE, '..', 'assets');
const SLOTS = ['ground', 'edge', 'mark'];
const die = (m) => { console.error(m); process.exit(2); };
const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const [first, ...more] = process.argv.slice(2);
if (!first) die('usage: node material.mjs new <folder> | <folder> [out] | take <folder> <out> <id> …');

if (first === 'new') {
  const dir = more[0] ?? die('new: name a folder');
  if (fs.existsSync(dir) && fs.readdirSync(dir).length) die(`${dir} is not empty; nothing written`);
  fs.mkdirSync(path.join(dir, 'drawings'), { recursive: true });
  for (const f of fs.readdirSync(ASSETS)) if (/^(place-.+\.html|material\.json|tokens\.css)$/.test(f)) fs.copyFileSync(path.join(ASSETS, f), path.join(dir, f));
  console.log(`${dir}: put the picked direction's colours and fonts into tokens.css (font files in fonts/), the brand's own words into place-*.html, fill material.json, then: node material.mjs ${dir}`);
  process.exit(0);
}

const taking = first === 'take', dir = path.resolve(taking ? more[0] ?? die('take: name the folder') : first);
const at = (p) => {
  const full = path.resolve(dir, p), rel = path.relative(dir, full);
  if (rel.startsWith('..') || path.isAbsolute(rel)) die(`${p}: lies outside ${dir}`);
  const st = fs.lstatSync(full, { throwIfNoEntry: false });
  if (!st) die(`${p}: not in ${dir}`);
  if (st.isSymbolicLink()) die(`${p}: a symbolic link; put the file itself there`);
  return full;
};
const read = (p) => fs.readFileSync(at(p), 'utf8');
let doc;
try { doc = JSON.parse(read('material.json')); } catch (e) { die(`material.json: ${e.message}`); }
const faults = [], warnings = [];
const families = doc.families ?? [], places = doc.places ?? [];
const items = families.flatMap((family) => (family.items ?? []).map((item) => ({ ...item, family })));
items.forEach((it, i) => { it.n = i + 1; });
const of = (family) => items.filter((it) => it.family === family);

// Drawings
let count = 0;
const own = (svg) => { // ids of one drawing never meet those of another on the page
  const tag = `m${++count}-`;
  return svg.replace(/\bid="([^"]+)"/g, `id="${tag}$1"`).replace(/(href="#|url\(#)/g, `$1${tag}`);
};
const byHand = (p) => {
  const svg = read(p).replace(/<\?xml[\s\S]*?\?>|<!--[\s\S]*?-->|<!DOCTYPE[^>]*>/gi, '').trim();
  if (!/^<svg\b/i.test(svg)) die(`${p}: not an SVG`);
  if (/<(script|image|foreignObject|iframe)\b|\son\w+\s*=|href="(?!#)|url\((?!["']?#)/i.test(svg)) die(`${p}: may hold drawn shapes only, nothing that runs or loads`);
  return svg;
};
const box = (svg, p) => /viewBox="([^"]+)"/i.exec(svg)?.[1].trim().split(/[\s,]+/).map(Number) ?? die(`${p}: has no viewBox`);
const NS = ['http', '//www.w3.org/2000/svg'].join(':'); // the name of the format, not an address
const drawnBefore = new Map();
function draw(item, hole) {
  const [W, H] = hole.size;
  const named = item.files?.[`${hole.place}.${hole.name}`] ?? item.files?.[hole.name] ?? item.files?.[hole.place] ?? item.file;
  const key = JSON.stringify([item.id, item.recipe && !named ? [W, H] : named, item.repeat ? [W, H] : 0]);
  if (drawnBefore.has(key)) return drawnBefore.get(key);
  let svg;
  if (named) {
    svg = byHand(named);
    if (hole.slot !== 'mark') svg = svg.replace(/^<svg\b/, '<svg preserveAspectRatio="xMidYMid slice"');
  } else if (item.repeat) {
    const piece = byHand(item.repeat), [x, y, w, h] = box(piece, item.repeat), n = Math.max(1, Math.round(W / (w * H / h))), step = W / n;
    const inner = piece.replace(/^<svg\b[^>]*>/, '').replace(/<\/svg>\s*$/, '');
    svg = `<svg xmlns="${NS}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${Array.from({ length: n }, (_, i) => `<g transform="translate(${(i * step).toFixed(2)} 0) scale(${(step / w).toFixed(4)} ${(H / h).toFixed(4)}) translate(${-x} ${-y})">${inner}</g>`).join('')}</svg>`;
  } else if (item.recipe) {
    const args = item.recipe.trim().split(/\s+/);
    const i = args.indexOf('--shape');
    if (i >= 0) args[i + 1] = at(args[i + 1]);
    if (args.includes('--out')) die(`${item.id}: the recipe has --out; this script keeps the drawing itself`);
    for (const [k, v] of [['--size', `${W}x${H}`], ['--ink', 'var(--m-ink)'], ['--accent', 'var(--m-accent)']]) if (!args.includes(k)) args.push(k, v);
    try { svg = execFileSync(process.execPath, [path.join(HERE, 'pattern.mjs'), ...args], { encoding: 'utf8', maxBuffer: 1 << 26, stdio: ['ignore', 'pipe', 'pipe'] }); } catch (e) { die(`${item.id}, ${hole.place} ${W}x${H}: ${String(e.stderr || e.message).trim()}`); }
  } else die(`${item.id}: neither recipe, file, files nor repeat`);
  svg = svg.trim();
  drawnBefore.set(key, svg);
  return svg;
}

// Places and their holes
const HOLE = /<i\b([^>]*\bdata-slot="([^"]*)"[^>]*)><\/i>/g;
const attr = (s, n) => new RegExp(`\\b${n}="([^"]*)"`).exec(s)?.[1];
for (const p of places) {
  p.html = read(p.file).replace(/<!--[\s\S]*?-->/g, '');
  p.holes = [...p.html.matchAll(HOLE)].map((m) => {
    const size = (attr(m[1], 'data-size') ?? '').split('x').map(Number);
    if (!SLOTS.includes(m[2]) || size.length !== 2 || !size.every((v) => v > 0)) die(`${p.file}: a hole needs data-slot="${SLOTS.join('|')}" and data-size="560x420"`);
    return { slot: m[2], size, name: attr(m[1], 'data-name') ?? '', place: p.id };
  });
}

if (taking) {
  const out = more[1] ?? die('take: name the out folder'), ids = more.slice(2);
  if (!ids.length) die('take: name the ids that were picked');
  // The variables of tokens.css, the dark ones laid over the light ones.
  const css = read('tokens.css').replace(/\/\*[\s\S]*?\*\//g, ''), vars = { light: {}, dark: {} };
  for (const [, sel, body] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    if (sel.trim().startsWith('@')) continue;
    const dark = /dark/.test(sel);
    for (const [, k, v] of body.matchAll(/(--[\w-]+)\s*:\s*([^;]+)/g)) { vars.dark[k] = v.trim(); if (!dark) vars.light[k] = v.trim(); }
  }
  const colors = { ink: 'var(--brand-accent)', accent: 'var(--brand-chart-2)', ground: 'var(--brand-bg)', ...doc.colors };
  const solve = (text, theme, depth = 0) => text.replace(/var\((--[\w-]+)\)/g, (_, k) => {
    const v = k.startsWith('--m-') ? colors[k.slice(4)] : vars[theme][k];
    if (!v || depth > 8) die(`${k}: no such colour in tokens.css`);
    return solve(v, theme, depth + 1);
  });
  fs.mkdirSync(out, { recursive: true });
  // A file of its own needs its name of format and a size, or a page that shows it as a picture shows nothing.
  const alone = (svg, [w, h]) => svg.replace(/^<svg\b([^>]*)>/i, (_, a) => `<svg${/\sxmlns=/.test(a) ? '' : ` xmlns="${NS}"`}${a}${/\swidth=/.test(a) ? '' : ` width="${w}" height="${h}"`}>`);
  const list = [];
  for (const id of ids) {
    const it = items.find((x) => x.id === id) ?? die(`${id}: no such item; there are ${items.map((x) => x.id).join(', ')}`);
    const done = new Set();
    for (const p of places) for (const hole of p.holes.filter((h) => h.slot === it.family.slot)) {
      const name = `${id}-${hole.slot === 'mark' ? hole.name || p.id : hole.size.join('x')}`;
      if (done.has(name)) continue;
      done.add(name);
      const svg = draw(it, hole), whole = alone(svg, hole.slot === 'mark' ? box(svg, id).slice(2) : hole.size);
      for (const theme of ['light', 'dark']) fs.writeFileSync(path.join(out, `${name}-${theme}.svg`), `${solve(whole, theme)}\n`);
    }
    list.push(`${id}: ${it.recipe ? `pattern.mjs ${it.recipe}` : `by hand: ${it.repeat ?? [...new Set([...Object.values(it.files ?? {}), it.file].filter(Boolean))].join(', ')}`}`);
    console.log(`${id}: ${done.size * 2} files`);
  }
  fs.writeFileSync(path.join(out, 'recipes.txt'), `${list.join('\n')}\n`);
  process.exit(0);
}

// Checks
const KEY = /^[a-z0-9][a-z0-9-]{0,40}$/, ids = new Set();
if (families.length < 2 || families.length > 4) faults.push(`${families.length} families: two to four, a question each; one ask holds four`);
if (items.length > 16) faults.push(`${items.length} drawings: sixteen at most; throw out the weak ones yourself`);
if (items.length < 9) warnings.push(`${items.length} drawings: under nine is little to pick from`);
for (const fam of families) {
  const list = fam.items ?? [];
  if (!SLOTS.includes(fam.slot)) faults.push(`${fam.id}: slot is ${SLOTS.join(', ')}`);
  if (!fam.question) faults.push(`${fam.id}: no question`);
  if (list.length < 2 || list.length > 5) faults.push(`${fam.id}: ${list.length} drawings; two to five, a question holds no more`);
  if (list.filter((x) => x.recommended).length !== 1) faults.push(`${fam.id}: exactly one is recommended`);
  for (const p of places) if (!p.holes.some((h) => h.slot === fam.slot)) faults.push(`${p.file}: no hole for ${fam.slot}, so ${fam.id} cannot be seen there; every drawing is shown on the same places`);
}
for (const it of items) {
  if (!KEY.test(it.id ?? '') || ids.has(it.id)) faults.push(`"${it.id}": an id is a-z, 0-9 and -, once`);
  ids.add(it.id);
  for (const k of ['title', 'says', 'for', 'weak']) if (!it[k]) faults.push(`${it.id}: "${k}" is missing`);
  if (it.recommended && !it.why) faults.push(`${it.id}: recommended without a "why"`);
}
const cards = places.filter((p) => p.card);
if (cards.length < 2 || cards.length > 4) faults.push(`${cards.length} places with "card": two to four stand on each drawing's own picture`);
if (!cards.some((p) => p.card === 'light') || !cards.some((p) => p.card === 'dark')) faults.push('the cards need a light place and a dark one');
if (!(doc.whatWhere ?? []).length) faults.push('whatWhere: the table "what where" is empty; without it the drawings are a heap, not a family');
if ((doc.studied ?? []).length < 5) warnings.push('studied: under five examples of others');
if (!(doc.thrownOut ?? []).length) warnings.push('thrownOut: empty; what did you throw out yourself, and why?');
if (doc.client === undefined) warnings.push('client: not said. Does the product show the colour or the logo of its customers? If not, write "client": null');

// The page
const L = { light: 'Light', dark: 'Dark', client: "The customer's colour", good: 'Good for', weak: 'Weak place', pick: 'I would take it', stage: 'On the real places', stageHint: 'Press a drawing: it stands in every place below. One of each kind may stand there together; press it again to take it away.', set: 'The ones I would take, together', make: 'You make', take: 'Take', why: 'Why', where: 'What to take, and where', same: 'What is the same in all of them', rules: 'Rules for all', studied: 'What I studied', who: 'Who', how: 'How it works', took: 'What I took from it', out: 'What I threw out myself', ...doc.labels };
const logo = (which) => doc.logo?.[which] ? `<span class="m-on-${which}">${own(byHand(doc.logo[which]))}</span>` : '';
const client = doc.client || null;
const LOGO = () => `<span class="m-logo">${logo('light')}${logo('dark')}${client?.logo ? `<span class="m-on-client">${own(byHand(client.logo))}</span>` : ''}</span>`;
const fill = (p, chosen) => p.html.replace(/\{\{logo\}\}/g, LOGO).replace(HOLE, (() => { let i = 0; return () => {
  const hole = p.holes[i++], it = chosen[hole.slot];
  return `<i class="m-hole m-${hole.slot}" data-hole="${hole.slot}" style="--w:${hole.size[0]}px;--h:${hole.size[1]}px" aria-hidden="true">${it ? own(draw(it, hole)) : ''}</i>`;
}; })());
const frame = (p, theme, chosen, extra = '') => `<div class="m-frame" data-w="${p.width}" style="aspect-ratio:${p.width}/${p.height}"${extra}><div class="m-place m-${p.id}${theme === 'client' ? ' m-client' : ''}" data-theme="${theme === 'dark' ? 'dark' : 'light'}" style="width:${p.width}px;height:${p.height}px">${fill(p, chosen)}</div></div>`;
const table = (head, rows) => `<div class="m-wide"><table><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.join('')}</tr>`).join('')}</tbody></table></div>`;
const cell = (s) => `<td>${esc(s)}</td>`;
const link = (r) => `<td>${/^https:\/\//.test(r.url ?? '') ? `<a href="${esc(r.url)}" rel="noreferrer">${esc(r.who)}</a>` : esc(r.who)}</td>`;
const list = (rows) => `<ul>${rows.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>`;

let css = fs.readFileSync(path.join(ASSETS, 'material.css'), 'utf8');
const tokens = read('tokens.css').replace(/url\(\s*["']?(fonts\/[^"')]+)["']?\s*\)/g, (_, p) => `url(data:font/${path.extname(p).slice(1)};base64,${fs.readFileSync(at(p)).toString('base64')})`);
if (/url\((?!data:)/.test(tokens)) faults.push('tokens.css loads something that is not in fonts/');
const colors = { ink: 'var(--brand-accent)', accent: 'var(--brand-chart-2)', ground: 'var(--brand-bg)', ...doc.colors };
css = `${tokens}\n${css}\n.m-place{--m-ink:${colors.ink};--m-accent:${colors.accent};--m-ground:${colors.ground}}\n${client ? `.m-place.m-client{--brand-accent:${client.ink};--brand-link:${client.ink};--brand-focus:${client.ink};--brand-on-accent:${client.on ?? '#ffffff'};--m-ink:${client.ink};--m-accent:${client.accent ?? client.ink}}` : ''}`;

// The recommended ones side by side: each large drawing in turn, with the recommended edge and sign.
const liked = (slot) => items.filter((it) => it.recommended && it.family.slot === slot);
const sets = (liked('ground').length ? liked('ground') : [undefined]).map((ground) => ({ ground, edge: liked('edge')[0], mark: liked('mark')[0] }));
const start = items.find((x) => x.recommended) ?? items[0];
// Edges and signs are small in a place, so their card shows them near as well: light and dark, large and at 16 pixels.
const near = (it) => {
  const slot = it.family.slot, all = places.flatMap((p) => p.holes.filter((h) => h.slot === slot));
  if (slot === 'ground' || !all.length) return '';
  const signs = all.filter((h, i) => all.findIndex((x) => x.name === h.name) === i).slice(0, 4), edge = all.reduce((a, h) => Math.abs(h.size[0] - 560) < Math.abs(a.size[0] - 560) ? h : a);
  const one = (h, w, hh) => `<i class="m-hole" style="--w:${w};--h:${hh}" aria-hidden="true">${own(draw(it, h))}</i>`;
  const what = slot === 'edge' ? one(edge, '100%', 'auto') : signs.map((h) => one(h, '64px', '64px')).join('') + signs.map((h) => one(h, '16px', '16px')).join('');
  return `<div class="m-near">${['light', 'dark'].map((t) => `<div class="m-place" data-theme="${t}">${what}</div>`).join('')}</div>`;
};
const card = (it) => `<article class="m-card" data-piece="${esc(it.id)}"><header><b class="m-n">${it.n}</b><div><h3>${esc(it.title)}</h3><p>${esc(it.says)}</p></div>${it.recommended ? `<span class="m-chip">${esc(L.pick)}</span>` : ''}</header>
${near(it)}<div class="m-shots" data-n="${cards.length}">${cards.map((p) => frame(p, p.card, { [it.family.slot]: it })).join('')}</div>
<p><b>${esc(L.good)}:</b> ${esc(it.for)}</p><p><b>${esc(L.weak)}:</b> ${esc(it.weak)}</p>${it.recommended ? `<p><b>${esc(L.pick)}:</b> ${esc(it.why)}</p>` : ''}</article>`;
const shape = (p) => p.width > p.height * 1.3 ? 'm-fig-wide' : 'm-fig-tall';
const themes = ['light', 'dark', ...(client ? ['client'] : [])];
const body = `<header class="m-top"><h1>${esc(doc.title)}</h1><p>${esc(doc.intro)}</p></header>
${(doc.accepted ?? []).length ? `<section><h2>${esc(L.accepted ?? 'Already settled')}</h2>${list(doc.accepted)}</section>` : ''}
${families.map((fam) => `<section id="${esc(fam.id)}"><h2>${esc(fam.title)}</h2><p>${esc(fam.text)}</p><div class="m-cards">${of(fam).map(card).join('\n')}</div></section>`).join('\n')}
<section data-piece="stage" id="stage"><h2>${esc(L.stage)}</h2><p>${esc(L.stageHint)}</p>
<div class="m-bar">${families.map((fam) => `<div role="group" aria-label="${esc(fam.title)}">${of(fam).map((it) => `<button type="button" data-item="${esc(it.id)}" data-slot="${esc(fam.slot)}" aria-pressed="${it === start}">${it.n}. ${esc(it.title)}</button>`).join('')}</div>`).join('')}
<div role="group">${themes.map((t, i) => `<button type="button" data-mode="${t}" aria-pressed="${!i}">${esc(L[t])}</button>`).join('')}</div></div>
<div class="m-stage">${places.map((p) => `<figure class="${shape(p)}"><figcaption>${esc(p.title)}</figcaption>${frame(p, 'light', { [start.family.slot]: start }, ` data-place="${esc(p.id)}"`)}</figure>`).join('')}</div></section>
<section data-piece="together"><h2>${esc(L.set)}</h2><p>${esc(doc.together)}</p><div class="m-stage">${sets.map((set) => cards.map((p) => `<figure class="${shape(p)}">${frame(p, p.card, set)}</figure>`).join('')).join('')}</div></section>
<section data-piece="what-where"><h2>${esc(L.where)}</h2>${table([L.make, L.take, L.why], (doc.whatWhere ?? []).map((r) => r.map(cell)))}</section>
<section class="m-two"><div><h2>${esc(L.same)}</h2>${list(doc.same ?? [])}</div><div><h2>${esc(L.rules)}</h2>${list(doc.rules ?? [])}</div></section>
<section><h2>${esc(L.studied)}</h2>${table([L.who, L.how, L.took], (doc.studied ?? []).map((r) => [link(r), cell(r.how), cell(r.took)]))}</section>
<section><h2>${esc(L.out)}</h2>${list((doc.thrownOut ?? []).map((r) => `${r.title}: ${r.why}`))}</section>
${items.map((it) => places.map((p) => `<template data-item="${esc(it.id)}" data-place="${esc(p.id)}">${p.holes.filter((h) => h.slot === it.family.slot).map((h) => `<i>${own(draw(it, h))}</i>`).join('')}</template>`).join('')).join('\n')}`;
const html = `<!doctype html>\n<html lang="${esc(doc.lang ?? 'en')}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>${esc(doc.title)}</title>\n<style>\n${css}\n</style>\n</head>\n<body>\n<main>\n${body}\n</main>\n<script>\n${fs.readFileSync(path.join(ASSETS, 'material.js'), 'utf8')}</script>\n</body>\n</html>\n`;
const open = [...new Set((html.replace(/<style>[\s\S]*?<\/style>|<script>[\s\S]*?<\/script>/g, '').match(/\[\[[\s\S]*?\]\]/g) ?? []))];
if (open.length) faults.push(`${open.length} places are not filled in: ${open.slice(0, 4).join(', ')}`);

const out = more[0] ?? path.join(dir, '..', 'out');
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, 'material.html'), html);
// The one ask: a question per family. "image" is the name of the card's picture; put the number of its attachment there.
const cut = (s, n) => { const a = [...String(s ?? '')]; return a.length > n ? `${a.slice(0, n - 1).join('')}…` : a.join(''); };
const steps = families.map((fam) => ({ header: cut(fam.title, 40), question: cut(fam.question, 500), multiple: true, options: of(fam).map((it) => ({ label: `${it.n}. ${it.title}`, detail: cut(it.recommended ? it.why : it.says, 200), ...(it.recommended ? { recommended: true } : {}), image: `${it.id}.png` })) }));
fs.writeFileSync(path.join(out, 'ask.json'), `${JSON.stringify({ steps }, null, 1)}\n`);
for (const w of warnings) console.log(`warning: ${w}`);
for (const x of faults) console.log(`FAULT: ${x}`);
console.log(`${path.join(out, 'material.html')}: ${items.length} drawings in ${families.length} families on ${places.length} places, ${(html.length / 1024 / 1024).toFixed(1)} MB; ${faults.length} faults, ${warnings.length} warnings`);
process.exit(faults.length ? 1 : 0);
