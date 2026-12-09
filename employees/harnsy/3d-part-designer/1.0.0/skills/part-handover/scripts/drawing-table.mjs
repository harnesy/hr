#!/usr/bin/env node
// drawing-table.mjs - adds a title block and a table of the dimensions that matter
// (hole sizes and positions, fits, thicknesses) under a three-view SVG drawing.
// The drawing Sculta writes shows overall sizes only; this makes it a sheet the
// owner can approve. Writes a NEW file; never changes the input. Node 18+, no
// dependencies, no network.
//
// node drawing-table.mjs <drawing.svg> <dims.json> --out <drawing-dims.svg>
//
// dims.json:
// { "part": "Shelf bracket", "rev": "A", "unit": "mm", "material": "PETG",
//   "notes": ["Wall holes are teardrops: print with the shelf on the bed"],
//   "rows": [ {"ref": "H1", "feature": "Wall holes, 2x", "value": "dia 4.5 at X +-12, Z 38", "tol": "+0.2/0", "check": "features(): d=4.500"} ] }
//
// Exit 0: written. Exit 2: bad arguments, unreadable input, or the output exists.
//
// Copyright (c) 2026 Pavel Buchnev (harnsy). MIT licence, see ../LICENSE.

import fs from 'node:fs';
import path from 'node:path';

function fail(msg) {
  console.error(`error: ${msg}`);
  console.error('usage: node drawing-table.mjs <drawing.svg> <dims.json> --out <new.svg>');
  process.exit(2);
}

const argv = process.argv.slice(2);
const pos = [];
let out = null;
for (let i = 0; i < argv.length; i++) {
  if (argv[i] === '--out') { if (i + 1 >= argv.length) fail('--out needs a file'); out = argv[++i]; }
  else if (argv[i].startsWith('--')) fail(`unknown option ${argv[i]}`);
  else pos.push(argv[i]);
}
if (pos.length !== 2 || !out) fail('two inputs and --out are required');
const [svgPath, dimsPath] = pos;
if (path.resolve(out) === path.resolve(svgPath)) fail('--out must be a new file, not the input drawing');
if (fs.existsSync(out)) fail(`${out} exists; choose a new name (each revision gets its own file)`);

let svg; let dims;
try { svg = fs.readFileSync(svgPath, 'utf8'); } catch (e) { fail(`cannot read ${svgPath}: ${e.code || e.message}`); }
try { dims = JSON.parse(fs.readFileSync(dimsPath, 'utf8')); } catch (e) { fail(`cannot read ${dimsPath}: ${e.message}`); }
if (!Array.isArray(dims.rows) || dims.rows.length === 0) fail('dims.json needs a non-empty "rows" list');

const vb = svg.match(/viewBox="\s*([-\d.]+)\s+([-\d.]+)\s+([\d.]+)\s+([\d.]+)\s*"/);
if (!vb || !/<\/svg>\s*$/.test(svg)) fail(`${svgPath} is not a drawing with a viewBox`);
const [x0, y0, w, h] = vb.slice(1).map(Number);

const esc = (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const ROW = 24;
const PAD = 20;
const notes = Array.isArray(dims.notes) ? dims.notes : [];
const extra = PAD + 34 + ROW * (dims.rows.length + 1) + (notes.length ? 10 + ROW * notes.length : 0) + PAD;
const top = y0 + h;
const cols = [PAD, PAD + 60, PAD + 330, PAD + 700, PAD + 860];
const font = 'font-family="ui-monospace, Menlo, monospace"';

let g = `<g id="dimension-table"><rect x="${x0}" y="${top}" width="${w}" height="${extra}" fill="#f8fafc"/>`;
g += `<rect x="${x0 + 20}" y="${top}" width="${w - 40}" height="${extra - 20}" fill="none" stroke="#1e293b" stroke-width="2"/>`;
const title = [dims.part || 'Part', dims.rev ? `rev ${dims.rev}` : '', dims.unit ? `unit ${dims.unit}` : '', dims.material ? `material ${dims.material}` : ''].filter(Boolean).join('   ');
g += `<text x="${x0 + 36}" y="${top + 30}" ${font} font-size="15" font-weight="700" fill="#0f172a">${esc(title)}</text>`;
const head = ['REF', 'FEATURE', 'VALUE', 'TOL', 'CHECKED BY'];
let y = top + 30 + ROW;
g += head.map((t, i) => `<text x="${x0 + 16 + cols[i]}" y="${y}" ${font} font-size="12" font-weight="700" fill="#475569">${t}</text>`).join('');
for (const r of dims.rows) {
  y += ROW;
  const cells = [r.ref, r.feature, r.value, r.tol, r.check];
  g += `<line x1="${x0 + 30}" y1="${y - 17}" x2="${x0 + w - 30}" y2="${y - 17}" stroke="#cbd5e1" stroke-width="1"/>`;
  g += cells.map((t, i) => `<text x="${x0 + 16 + cols[i]}" y="${y}" ${font} font-size="13" fill="#0f172a">${esc(t)}</text>`).join('');
}
if (notes.length) {
  y += 10;
  for (const n of notes) { y += ROW; g += `<text x="${x0 + 36}" y="${y}" ${font} font-size="12" fill="#334155">NOTE: ${esc(n)}</text>`; }
}
g += '</g>';

const newH = h + extra;
let res = svg.replace(vb[0], `viewBox="${x0} ${y0} ${w} ${newH}"`);
res = res.replace(/(<svg[^>]*?\sheight=")([\d.]+)(")/, (m, a, v, b) => `${a}${Number(v) * newH / h}${b}`);
res = res.replace(/<\/svg>\s*$/, `${g}</svg>\n`);
try { fs.writeFileSync(out, res, { flag: 'wx' }); } catch (e) { fail(`cannot write ${out}: ${e.code || e.message}`); }
console.log(`OK wrote ${out}: ${dims.rows.length} rows, ${notes.length} notes, sheet ${w} x ${newH}`);
