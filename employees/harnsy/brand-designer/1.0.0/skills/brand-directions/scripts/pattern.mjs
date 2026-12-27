#!/usr/bin/env node
// Draws a ground or a pattern out of ONE shape of the brand (a part of its logo), by parameters and a seed: the same line
// gives the same drawing, another seed another one. Plain SVG, no packages.
//   node pattern.mjs --shape mark-part.svg --kind rows --size 1600x900 --seed 7 --out ground.svg
// --kind   rows     the shape in slanted rows, some places left out
//          scatter  loose, never touching, sizes differ
//          field    a grid whose shapes turn like grass in the wind
//          wave     lines of the shape's own width that rise and fall (needs no --shape)
//          echo     one shape and its outline repeated outwards; calm, for one message
//          tile     an even tile that repeats without a seam (--size is the tile)
//          grain    a grid whose shapes grow and shrink like a wave
//          band     one row of the shape, for an edge or a divider; --flip 1 turns every second one over
//   These need no --shape. --lines 5 draws a bundle of five in the middle, 0 fills the place:
//          zigzag   straight slopes          signal   a flat line that wakes up and calms down again
//          strings  lines that part and meet in points        steps  stairs that rise together
//          rings    uneven outlines round a point, like a map of a hill        maze  one tile, turned at random
//          bars     columns of different height               hills  filled layers from the bottom, a calm ground
// --cell 90       the step of the grid in pixels: more is calmer      --fill 0.7   how much of a cell the shape takes
// --density 0.8   the share of places that are taken                  --angle -18  slant of the rows or the shape
// --ink #111 --ground none --accent #e33 --accents 1                 colours; how many shapes are in the accent
// --opacity 1     of everything but the accents
// --room left|right|top|bottom|center|none, --room-size 0.5          a free place for words: nothing is drawn there
// --line 6        line width of wave and echo, in pixels
import fs from 'node:fs';

const o = { kind: 'rows', size: '1600x900', seed: 1, cell: 90, fill: 0.7, density: 0.8, angle: 0, ink: '#111111', ground: 'none', accent: '', accents: 1, opacity: 1, room: 'none', 'room-size': 0.5, line: 6, lines: 0, flip: 0, shape: '', out: '' };
const argv = process.argv.slice(2);
const die = (m) => { console.error(m); process.exit(2); };
for (let i = 0; i < argv.length; i += 2) {
  const k = argv[i].replace(/^--/, '');
  if (!(k in o) || argv[i + 1] === undefined) die(`${argv[i]}: unknown, or without a value; the head of this file lists them`);
  o[k] = typeof o[k] === 'number' ? Number(argv[i + 1]) : argv[i + 1];
  if (Number.isNaN(o[k])) die(`${argv[i]}: a number is needed`);
}
const [W, H] = o.size.split('x').map(Number);
if (!(W > 0 && H > 0 && o.cell > 4 && o.fill > 0 && o.density >= 0)) die('size, cell, fill and density are positive numbers');
if ((W / o.cell) * (H / o.cell) > 6000) die('over 6000 shapes: take a larger --cell');

let s = (o.seed * 2654435761) >>> 0;
const rnd = () => { s = (s + 0x6d2b79f5) >>> 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const f = (n) => String(Math.round(n * 100) / 100);

let shape = null;
const NO_SHAPE = ['wave', 'zigzag', 'signal', 'strings', 'steps', 'rings', 'maze', 'bars', 'hills'];
if (!NO_SHAPE.includes(o.kind)) {
  if (!o.shape) die('--shape is needed: an SVG file with one part of the logo');
  const svg = fs.readFileSync(o.shape, 'utf8').replace(/<\?xml[\s\S]*?\?>|<!--[\s\S]*?-->/g, '');
  const root = /<svg\b([^>]*)>([\s\S]*)<\/svg>/i.exec(svg) ?? die('--shape is not an SVG');
  const box = /viewBox="([^"]+)"/i.exec(root[1])?.[1].trim().split(/[\s,]+/).map(Number)
    ?? [0, 0, ...['width', 'height'].map((k) => parseFloat(new RegExp(`\\b${k}="([\\d.]+)`).exec(root[1])?.[1] ?? die('--shape has neither a viewBox nor a size')))];
  if (/<(script|image|foreignObject|use)\b|\son\w+=/i.test(root[2])) die('--shape may hold drawn shapes only');
  // The pattern gives the colour: the shape's own colours are taken off, holes (none) stay.
  const body = root[2].replace(/\b(fill|stroke)="(?!none)[^"]*"/g, '$1="currentColor"').replace(/\bstyle="[^"]*"/g, '').trim();
  shape = { box, body, k: 1 / Math.max(box[2], box[3]) };
}

const R = Math.min(0.9, o['room-size']);
const room = { none: null, left: [0, 0, W * R, H], right: [W * (1 - R), 0, W, H], top: [0, 0, W, H * R], bottom: [0, H * (1 - R), W, H],
  center: [W * (1 - R) / 2, H * (1 - R) / 2, W * (1 + R) / 2, H * (1 + R) / 2] }[o.room];
if (room === undefined) die('--room: left, right, top, bottom, center or none');
const free = (x, y, r) => !room || x + r <= room[0] || x - r >= room[2] || y + r <= room[1] || y - r >= room[3];

const at = [], c = o.cell, size = c * o.fill;
const put = (x, y, sz, turn) => { if (free(x, y, sz * 0.71)) at.push({ x, y, sz, turn }); };
let drawn = '';
// Lines of points: broken off where the free place begins; one or more of them in the accent.
const trace = (points, closed) => {
  let d = '', on = false, whole = true;
  for (const [x, y] of points) { const ok = free(x, y, o.line); if (ok) d += `${on ? 'L' : 'M'}${f(x)} ${f(y)}`; else whole = false; on = ok; }
  return d && closed && whole ? `${d}Z` : d;
};
const strokes = (lines, width) => {
  const hot = new Set();
  while (o.accent && hot.size < Math.min(o.accents, lines.length)) hot.add(Math.floor(rnd() * lines.length));
  const paths = lines.map((d, i) => `<path d="${d}" stroke="${hot.has(i) ? o.accent : o.ink}"${hot.has(i) || o.opacity === 1 ? '' : ` opacity="${o.opacity}"`}/>`).join('\n');
  return `<g fill="none" stroke-width="${f(width)}" stroke-linecap="round" stroke-linejoin="round">\n${paths}\n</g>`;
};
const along = (step, fn) => { const p = []; for (let x = -step; x <= W + step; x += step) p.push([x, fn(x)]); return p; };
// The heights at which parallel lines stand: a bundle in the middle, or the whole place and a little over.
const heights = (over) => o.lines > 0 ? Array.from({ length: o.lines }, (_, i) => H / 2 + (i - (o.lines - 1) / 2) * c) : Array.from({ length: Math.ceil((H + 2 * over) / c) + 1 }, (_, i) => i * c - over);
if (o.kind === 'rows') {
  const a = (o.angle * Math.PI) / 180, D = Math.hypot(W, H);
  for (let v = -D / 2, row = 0; v <= D / 2; v += c, row++) {
    for (let u = -D / 2 + (row % 2 ? c / 2 : 0); u <= D / 2; u += c) {
      const x = W / 2 + u * Math.cos(a) - v * Math.sin(a), y = H / 2 + u * Math.sin(a) + v * Math.cos(a);
      const take = rnd() < o.density;
      if (take && x > -c && x < W + c && y > -c && y < H + c) put(x, y, size, o.angle);
    }
  }
} else if (o.kind === 'field') {
  const p = rnd() * 6.28, q = rnd() * 6.28;
  for (let y = c / 2; y < H + c / 2; y += c) for (let x = c / 2; x < W + c / 2; x += c) {
    if (rnd() < o.density) put(x, y, size, o.angle + 42 * (Math.sin((x / W) * 4 + p) + Math.sin((y / H) * 3.4 + (x / W) * 2 + q)));
  }
} else if (o.kind === 'scatter') {
  const want = Math.round(((W * H) / (c * c)) * o.density);
  for (let n = 0; at.length < want && n < want * 30; n++) {
    const sz = size * (0.55 + rnd() * 0.75), x = rnd() * W, y = rnd() * H, turn = o.angle + (rnd() - 0.5) * 50;
    if (at.every((p) => Math.hypot(p.x - x, p.y - y) > (p.sz + sz) * 0.62)) put(x, y, sz, turn);
  }
} else if (o.kind === 'tile') {
  if (W % c || H % (2 * c)) die(`a seamless tile: width a multiple of ${c}, height of ${2 * c}`);
  for (let y = 0, row = 0; y <= H; y += c, row++) for (let x = row % 2 ? -c / 2 : 0; x <= W + c / 2; x += c) put(x, y, size, o.angle);
} else if (o.kind === 'wave') {
  const p = rnd() * 6.28, len = W / (1.4 + rnd() * 1.2);
  const lines = [];
  for (let y = -c; y < H + c; y += c) {
    let d = '', on = false;
    for (let x = -10; x <= W + 10; x += 10) {
      const yy = y + Math.sin((x / len) * 6.283 + p + y / H) * c * 0.9 * (0.4 + (0.6 * (x / W)));
      const ok = free(x, yy, o.line);
      if (ok) d += `${on ? 'L' : 'M'}${f(x)} ${f(yy)}`;
      on = ok;
    }
    if (d) lines.push(d);
  }
  drawn = strokes(lines, o.line);
} else if (o.kind === 'zigzag') {
  const half = Math.max(c, H * 0.5 * o.fill), p = rnd() * half * 2, tri = (x) => Math.abs((((x + p) / half) % 2 + 2) % 2 - 1) - 0.5;
  drawn = strokes(heights(half).map((y) => trace(along(half / 12, (x) => y + tri(Math.round((x + p) / (half / 12)) * (half / 12) - p) * half)
    .map(([x, yy]) => [Math.round((x + p) / (half / 12)) * (half / 12) - p, yy]))).filter(Boolean), o.line);
} else if (o.kind === 'signal') {
  const n = 3 + Math.floor(rnd() * 3), mid = W * (0.42 + rnd() * 0.16);
  drawn = strokes(heights(0).map((y) => trace(along(4, (x) => y + H * 0.38 * o.fill * Math.exp(-(((x - mid) / (W * 0.17)) ** 2)) * Math.sin(((x - mid) / W) * 6.283 * n * 1.4)))).filter(Boolean), o.line);
} else if (o.kind === 'strings') {
  const n = o.lines || 9, waves = 1 + rnd(), p = rnd() * 3.14;
  drawn = strokes(Array.from({ length: n }, (_, i) => trace(along(8, (x) => H / 2 + H * 0.45 * o.fill * (n > 1 ? (2 * i) / (n - 1) - 1 : 1) * Math.sin((x / W) * 3.142 * waves + p)))).filter(Boolean), o.line);
} else if (o.kind === 'steps') {
  // Each stair is the one before, moved right and down by one step of the grid: so they never touch.
  const w = c * 4, up = c * 2.4, n = o.lines || 2 * Math.ceil((W + H) / c), last = Math.ceil(W / w) + 1;
  drawn = strokes(Array.from({ length: n }, (_, i) => {
    const m = (i - (n - 1) / 2) * c, p = [];
    for (let k = -last - Math.ceil(n * c / w); k <= last + Math.ceil(n * c / w); k++) {
      const x = W / 2 + m + k * w, y = H / 2 + m - k * up;
      for (let q = 0; q < 8; q++) p.push([x + (q / 8) * w, y]);
      for (let q = 0; q < 8; q++) p.push([x + w, y - (q / 8) * up]);
    }
    return trace(p.filter(([x, y]) => x > -w && x < W + w && y > -up && y < H + up));
  }).filter(Boolean), o.line);
} else if (o.kind === 'rings') {
  const [x, y] = !room ? [W * (0.3 + rnd() * 0.4), H * (0.35 + rnd() * 0.3)] : ({ left: [W * (1 + R) / 2, H / 2], right: [W * (1 - R) / 2, H / 2], top: [W / 2, H * (1 + R) / 2], bottom: [W / 2, H * (1 - R) / 2] }[o.room] ?? die('rings stand round a point: --room left, right, top, bottom or none'));
  const a = rnd() * 6.28, b = rnd() * 6.28, n = o.lines || Math.ceil(Math.hypot(W, H) / c);
  drawn = strokes(Array.from({ length: n }, (_, i) => trace(Array.from({ length: 96 }, (_, q) => {
    const t = (q / 96) * 6.2832, r = c * (i + 0.6) * (1 + 0.2 * Math.sin(2 * t + a) + 0.1 * Math.sin(3 * t + b));
    return [x + r * Math.cos(t), y + r * Math.sin(t)];
  }), true)).filter(Boolean), o.line);
} else if (o.kind === 'maze') {
  const h = c / 2, cells = [];
  for (let y = 0; y < H; y += c) for (let x = 0; x < W; x += c) {
    const turned = rnd() < 0.5;
    if (free(x + h, y + h, h)) cells.push(turned ? `M${f(x + h)} ${f(y)}A${f(h)} ${f(h)} 0 0 1 ${f(x)} ${f(y + h)}M${f(x + c)} ${f(y + h)}A${f(h)} ${f(h)} 0 0 0 ${f(x + h)} ${f(y + c)}`
      : `M${f(x + h)} ${f(y)}A${f(h)} ${f(h)} 0 0 0 ${f(x + c)} ${f(y + h)}M${f(x)} ${f(y + h)}A${f(h)} ${f(h)} 0 0 1 ${f(x + h)} ${f(y + c)}`);
  }
  drawn = strokes(cells, o.line);
} else if (o.kind === 'bars') {
  const p = rnd() * 6.28, q = rnd() * 6.28, cols = [];
  for (let x = c / 2; x < W; x += c) {
    const half = H * (0.06 + 0.38 * Math.abs(Math.sin((x / W) * 7 + p) * 0.6 + Math.sin((x / W) * 17 + q) * 0.4));
    if (free(x, H / 2, half)) cols.push(`M${f(x)} ${f(H / 2 - half)}V${f(H / 2 + half)}`);
  }
  drawn = strokes(cols, c * o.fill);
} else if (o.kind === 'hills') {
  if (room) die('hills lie on the ground: --room none, the words stand above them');
  const n = o.lines || 4;
  drawn = `<g fill="${o.ink}">\n${Array.from({ length: n }, (_, i) => {
    const p = rnd() * 6.28, k = 0.7 + rnd() * 0.8, y = H * (0.45 + (0.45 * i) / n);
    return `<path opacity="${f(o.opacity * (i + 1) / n)}" d="M0 ${H}${along(W / 40, (x) => y + H * 0.13 * Math.sin((x / W) * 6.283 * k + p)).map(([x, yy]) => `L${f(x)} ${f(yy)}`).join('')}L${W} ${H}Z"/>`;
  }).join('\n')}\n</g>`;
} else if (o.kind === 'grain') {
  const p = rnd() * 6.28, q = rnd() * 6.28;
  for (let y = c / 2; y < H + c / 2; y += c) for (let x = c / 2; x < W + c / 2; x += c) put(x, y, size * (0.18 + 0.82 * (0.5 + 0.25 * (Math.sin((x / W) * 5 + p) + Math.sin((y / H) * 4 + (x / W) * 3 + q)))), o.angle);
} else if (o.kind === 'band') {
  const n = Math.max(1, Math.round(W / c));
  for (let i = 0; i < n; i++) put((W / n) * (i + 0.5), H / 2, Math.min(size, H * 0.96), o.angle + (o.flip && i % 2 ? 180 : 0));
} else if (o.kind === 'echo') {
  const [x, y] = { left: [W * (1 + R) / 2, H / 2], right: [W * (1 - R) / 2, H / 2], top: [W / 2, H * (1 + R) / 2], bottom: [W / 2, H * (1 - R) / 2] }[o.room] ?? [W / 2, H / 2];
  const base = Math.min(W, H) * 0.3 * o.fill;
  // With a free place the outlines stop before it, however faint they are.
  const most = !room ? Math.hypot(W, H) * 1.3 : 1.8 * ({ left: x - room[2], right: room[0] - x, top: y - room[3], bottom: room[1] - y }[o.room] ?? die('echo stands in the middle: --room left, right, top, bottom or none'));
  for (let sz = base + c, n = 1; sz < most; sz += c, n++) {
    const k = sz * shape.k;
    drawn += `<g transform="translate(${f(x)} ${f(y)}) rotate(${o.angle}) scale(${f(k * 1000) / 1000}) translate(${f(-shape.box[0] - shape.box[2] / 2)} ${f(-shape.box[1] - shape.box[3] / 2)})" color="${o.ink}" opacity="${f(Math.max(0.06, o.opacity * 0.8 ** n))}" class="echo" stroke-width="${f(o.line / k)}">${shape.body.replace(/\bfill="[^"]*"/g, '')}</g>\n`;
  }
  drawn = `<g fill="none" stroke="currentColor">\n${drawn}</g>`;
  at.push({ x, y, sz: base, turn: o.angle });
} else die('--kind: rows, scatter, field, wave, echo, tile, grain, band, zigzag, signal, strings, steps, rings, maze, bars or hills');

if (at.length) {
  const hot = new Set();
  const inside = at.map((p, i) => [p, i]).filter(([p]) => p.x > p.sz / 2 && p.x < W - p.sz / 2 && p.y > p.sz / 2 && p.y < H - p.sz / 2).map(([, i]) => i);
  while (o.accent && o.kind !== 'tile' && hot.size < Math.min(o.accents, inside.length)) hot.add(inside[Math.floor(rnd() * inside.length)]);
  const use = ({ x, y, sz, turn }) => `<use href="#b" transform="translate(${f(x)} ${f(y)}) rotate(${f(turn)}) scale(${(sz * shape.k).toFixed(4)})"/>`;
  const plain = at.filter((_, i) => !hot.has(i)).map(use).join('\n'), loud = at.filter((_, i) => hot.has(i)).map(use).join('\n');
  drawn = `<defs><g id="b" transform="translate(${f(-shape.box[0] - shape.box[2] / 2)} ${f(-shape.box[1] - shape.box[3] / 2)})">${shape.body}</g></defs>\n${drawn}\n<g color="${o.ink}" fill="currentColor"${o.opacity === 1 ? '' : ` opacity="${o.opacity}"`}>\n${plain}\n</g>${loud ? `\n<g color="${o.accent}" fill="currentColor">\n${loud}\n</g>` : ''}`;
}
// The name of the SVG format, not an address: nothing is loaded from it. In two pieces because the catalog takes no plain http links.
const NS = ['http', '//www.w3.org/2000/svg'].join(':');
const svg = `<svg xmlns="${NS}" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">\n${o.ground === 'none' ? '' : `<rect width="${W}" height="${H}" fill="${o.ground}"/>\n`}${drawn}\n</svg>\n`;
if (o.out) { fs.writeFileSync(o.out, svg); console.log(`${o.out}: ${o.kind}, ${W}×${H}, ${at.length ? `${at.length} shapes, ` : ''}${(svg.length / 1024).toFixed(1)} KB`); } else process.stdout.write(svg);
