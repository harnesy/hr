#!/usr/bin/env node
// part-facts.mjs - an independent second look at an exported STL: is it one closed
// solid, how big is it, how much material does it take. Reads the file only; no
// network, no writes. Node 18+, no dependencies.
//
// node part-facts.mjs <part.stl> [--unit mm|cm|m|in] [--density <g/cm3>]
//                     [--expect-size X,Y,Z] [--tol <same unit>] [--json]
//
// Exit 0: closed, consistently wound, positive volume, size within tolerance (if asked).
// Exit 1: a check failed (each failure is printed). Exit 2: bad arguments or unreadable file.
//
// Copyright (c) 2026 Pavel Buchnev (harnsy). MIT licence, see ../LICENSE.

import fs from 'node:fs';

const UNIT_MM = { mm: 1, cm: 10, m: 1000, in: 25.4 };

function usage(msg) {
  if (msg) console.error(`error: ${msg}`);
  console.error('usage: node part-facts.mjs <part.stl> [--unit mm|cm|m|in] [--density g/cm3] [--expect-size X,Y,Z] [--tol T] [--json]');
  process.exit(2);
}

function parseArgs(argv) {
  const a = { unit: 'mm', density: null, expect: null, tol: 0.05, json: false, file: null };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    const next = () => { if (i + 1 >= argv.length) usage(`${k} needs a value`); return argv[++i]; };
    if (k === '--unit') a.unit = next();
    else if (k === '--density') a.density = Number(next());
    else if (k === '--expect-size') a.expect = next().split(',').map(Number);
    else if (k === '--tol') a.tol = Number(next());
    else if (k === '--json') a.json = true;
    else if (k.startsWith('--')) usage(`unknown option ${k}`);
    else if (a.file) usage('one file only');
    else a.file = k;
  }
  if (!a.file) usage('no STL file given');
  if (!(a.unit in UNIT_MM)) usage(`unit must be one of ${Object.keys(UNIT_MM).join(', ')}`);
  if (a.density !== null && !(a.density > 0)) usage('--density must be a positive number (g/cm3)');
  if (a.expect && (a.expect.length !== 3 || a.expect.some((v) => !(v > 0)))) usage('--expect-size wants three positive numbers X,Y,Z');
  if (!(a.tol >= 0)) usage('--tol must be zero or more');
  return a;
}

function readTriangles(buf) {
  // Binary STL: 80-byte header, uint32 count, 50 bytes per triangle. An ASCII file
  // starts with "solid" and its size does not match the binary formula.
  if (buf.length >= 84) {
    const n = buf.readUInt32LE(80);
    if (84 + n * 50 === buf.length) {
      const tris = new Array(n);
      for (let t = 0; t < n; t++) {
        const o = 84 + t * 50 + 12;
        const v = [];
        for (let j = 0; j < 3; j++) {
          v.push([buf.readFloatLE(o + j * 12), buf.readFloatLE(o + j * 12 + 4), buf.readFloatLE(o + j * 12 + 8)]);
        }
        tris[t] = v;
      }
      return tris;
    }
  }
  const text = buf.toString('utf8');
  if (!/^\s*solid/.test(text)) throw new Error('not a binary or ASCII STL');
  const nums = [...text.matchAll(/vertex\s+(\S+)\s+(\S+)\s+(\S+)/g)].map((m) => [Number(m[1]), Number(m[2]), Number(m[3])]);
  if (nums.length === 0 || nums.length % 3 !== 0) throw new Error('ASCII STL without whole triangles');
  const tris = [];
  for (let i = 0; i < nums.length; i += 3) tris.push([nums[i], nums[i + 1], nums[i + 2]]);
  return tris;
}

function facts(tris) {
  const key = (p) => p.map((c) => Math.round(c * 1e5)).join(',');
  const ids = new Map();
  const id = (p) => { const k = key(p); if (!ids.has(k)) ids.set(k, ids.size); return ids.get(k); };
  const directed = new Map();
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  let vol6 = 0;
  let area2 = 0;
  let degenerate = 0;
  let nonFinite = 0;
  for (const [a, b, c] of tris) {
    for (const p of [a, b, c]) {
      for (let i = 0; i < 3; i++) {
        if (!Number.isFinite(p[i])) nonFinite++;
        lo[i] = Math.min(lo[i], p[i]);
        hi[i] = Math.max(hi[i], p[i]);
      }
    }
    vol6 += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0]);
    const u = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
    const w = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
    const cr = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    const ar = Math.hypot(...cr);
    area2 += ar;
    const ia = id(a); const ib = id(b); const ic = id(c);
    if (ar < 1e-12 || ia === ib || ib === ic || ia === ic) { degenerate++; continue; }
    for (const [p, q] of [[ia, ib], [ib, ic], [ic, ia]]) {
      const k = `${p}>${q}`;
      directed.set(k, (directed.get(k) || 0) + 1);
    }
  }
  let open = 0;      // an edge with no partner going the other way
  let flipped = 0;   // the same directed edge used twice: inconsistent winding or non-manifold
  for (const [k, n] of directed) {
    const [p, q] = k.split('>');
    const back = directed.get(`${q}>${p}`) || 0;
    if (n > 1) flipped += n - 1;
    if (back === 0) open++;
  }
  return {
    triangles: tris.length,
    vertices: ids.size,
    bbox_min: lo, bbox_max: hi,
    size: [hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]],
    volume: vol6 / 6,
    area: area2 / 2,
    open_edges: open,
    repeated_edges: flipped,
    degenerate,
    non_finite: nonFinite,
  };
}

const args = parseArgs(process.argv.slice(2));
let buf;
try { buf = fs.readFileSync(args.file); } catch (e) { usage(`cannot read ${args.file}: ${e.code || e.message}`); }
let tris;
try { tris = readTriangles(buf); } catch (e) { usage(`${args.file}: ${e.message}`); }

const f = facts(tris);
const mm = UNIT_MM[args.unit];
const cm3 = Math.abs(f.volume) * (mm ** 3) / 1000;
const out = { file: args.file, unit: args.unit, ...f, volume_cm3: cm3 };
if (args.density !== null) out.mass_g = cm3 * args.density;

const fails = [];
if (f.triangles === 0) fails.push('no triangles');
if (f.non_finite) fails.push(`${f.non_finite} non-finite coordinates`);
if (f.open_edges) fails.push(`${f.open_edges} open edges: the surface is not closed`);
if (f.repeated_edges) fails.push(`${f.repeated_edges} repeated directed edges: flipped faces or more than two faces on an edge`);
if (f.degenerate) fails.push(`${f.degenerate} degenerate triangles`);
if (!(f.volume > 0)) fails.push(`signed volume ${f.volume.toFixed(3)} is not positive: normals point inwards or the part is empty`);
if (args.expect) {
  const sorted = (v) => [...v].sort((x, y) => x - y);
  const got = f.size;
  const same = got.every((v, i) => Math.abs(v - args.expect[i]) <= args.tol);
  const rotated = sorted(got).every((v, i) => Math.abs(v - sorted(args.expect)[i]) <= args.tol);
  out.size_check = same ? 'pass' : rotated ? 'pass_rotated' : 'fail';
  if (!same && !rotated) fails.push(`size ${got.map((v) => v.toFixed(3)).join(' x ')} is not ${args.expect.join(' x ')} within ${args.tol} ${args.unit}`);
}
out.ok = fails.length === 0;
out.failures = fails;

if (args.json) {
  console.log(JSON.stringify(out, null, 2));
} else {
  const r = (v, d = 3) => Number(v).toFixed(d);
  console.log(`${out.ok ? 'OK' : 'FAIL'} ${args.file}: ${f.triangles} triangles, ${f.vertices} vertices`);
  console.log(`  size ${f.size.map((v) => r(v)).join(' x ')} ${args.unit}  min [${f.bbox_min.map((v) => r(v)).join(', ')}]  max [${f.bbox_max.map((v) => r(v)).join(', ')}]`);
  console.log(`  volume ${r(f.volume)} ${args.unit}^3 = ${r(cm3)} cm3   area ${r(f.area)} ${args.unit}^2`);
  if (out.mass_g !== undefined) console.log(`  mass ${r(out.mass_g, 1)} g at ${args.density} g/cm3 (solid; infill not counted)`);
  console.log(`  closed: open edges ${f.open_edges}, repeated edges ${f.repeated_edges}, degenerate ${f.degenerate}`);
  if (out.size_check) console.log(`  size check: ${out.size_check}`);
  for (const m of fails) console.log(`  fail: ${m}`);
}
process.exit(out.ok ? 0 : 1);
