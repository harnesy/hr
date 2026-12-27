#!/usr/bin/env node
// Puts a brand book together: one HTML page that loads nothing, and one archive.
//   node build.mjs new <folder>          a new book folder from this skill's assets
//   node build.mjs <folder> [out]        builds <out>/brandbook.html and <out>/brandbook-archive.zip, then checks them
//   node build.mjs open <archive.zip> <new folder>   the book folder again out of an archive this script made
// The folder:
//   book.json        name, lang, labels, sections (with "file"), parts, way, variants
//   tokens.css       the variables, light and dark; also put into the archive
//   components.css   the styles of the elements; also put into the archive
//   book.css book.js the look of the page round them
//   sections/*.html  the inside of each section, elements marked with data-part
//   fonts/           font files and their licence texts
//   files/           everything others download: logo, patterns, templates, icons; its paths are the archive's paths
// In a section or a stylesheet: src="files/…" and url(fonts/…) become data: addresses; {{svg files/…svg}} puts the drawing
// itself into the page, its ids made unique. A symbolic link in the folder is refused: it would bring in a file from elsewhere.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { zipWrite, zipList, zipRead } from './page.mjs';
import { checkBook } from './check-book.mjs';

const ASSETS = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'assets');
const TYPES = { svg: 'image/svg+xml', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp', gif: 'image/gif',
  woff2: 'font/woff2', woff: 'font/woff', ttf: 'font/ttf', otf: 'font/otf', mp4: 'video/mp4', webm: 'video/webm' };
const die = (msg) => { console.error(msg); process.exit(2); };
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const isLink = (p) => fs.lstatSync(p, { throwIfNoEntry: false })?.isSymbolicLink() ?? false;

function mustBeEmpty(dir) {
  if (!fs.existsSync(dir)) return;
  if (!fs.statSync(dir).isDirectory()) die(`${dir} is a file; nothing written`);
  if (fs.readdirSync(dir).length) die(`${dir} is not empty; nothing written`);
}

function start(dir) {
  mustBeEmpty(dir);
  for (const d of ['sections', 'fonts', 'files']) fs.mkdirSync(path.join(dir, d), { recursive: true });
  for (const f of fs.readdirSync(ASSETS)) {
    const to = f.startsWith('section-') ? path.join('sections', f.slice(8)) : f;
    fs.copyFileSync(path.join(ASSETS, f), path.join(dir, to));
  }
  console.log(`${dir}: replace every [[…]] and every drawing, then: node build.mjs ${dir}`);
}

// The way back: source/… to the top, tokens.css, components.css and fonts/ stay, all the rest is files/. Everything is read
// and proven before the first file is written.
function open(archive, dir) {
  mustBeEmpty(dir);
  const buf = fs.readFileSync(archive), MB = 1024 * 1024;
  const list = zipList(buf);
  if (!list.has('source/book.json')) die(`${archive}: no source/book.json in it, so it is not an archive of this script; nothing written`);
  if (list.size > 1000 || [...list.values()].reduce((n, f) => n + f.size, 0) > 100 * MB) die(`${archive}: over 1000 files or 100 MB unpacked; nothing written`);
  const files = new Map(), lost = [];
  for (const [name, f] of list) {
    if (/^\/|^[a-z]:|\\|[\0-\x1f]/i.test(name) || name.split('/').some((s) => s === '' || s === '.' || s === '..')) die(`${JSON.stringify(name)}: a name that leaves the folder; nothing written`);
    if ((f.mode & 0o170000) === 0o120000) die(`${name}: a symbolic link; nothing written`);
    const own = name.startsWith('source/');
    const to = own ? name.slice(7) : /^(tokens\.css|components\.css|fonts\/.+)$/.test(name) ? name : `files/${name}`;
    if (own && !/^(book\.(json|css|js)|sections\/.+)$/.test(to)) lost.push(name);
    if (files.has(to)) die(`${name}: two files for ${to}; nothing written`);
    files.set(to, zipRead(buf, name, f));
  }
  for (const d of ['sections', 'fonts', 'files']) fs.mkdirSync(path.join(dir, d), { recursive: true });
  for (const [to, data] of files) {
    const p = path.join(dir, to);
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, data, { flag: 'wx' });
  }
  if (lost.length) console.log(`warning: not of this script, the next build leaves them out: ${lost.join(', ')}`);
  console.log(`${dir}: ${files.size} files, the book folder again; then: node build.mjs ${dir}`);
}

function walk(dir, base = dir) {
  if (isLink(dir)) die(`${dir}: a symbolic link; put the file itself there`);
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : 1)).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.name.startsWith('.')) return [];
    if (e.isSymbolicLink()) die(`${p}: a symbolic link; put the file itself there`);
    return e.isDirectory() ? walk(p, base) : [path.relative(base, p).split(path.sep).join('/')];
  });
}

function build(dir, out) {
  const at = (p) => {
    const f = path.resolve(dir, p);
    if (!f.startsWith(path.resolve(dir) + path.sep)) die(`${p}: outside the book's folder`);
    for (let q = f; q !== path.resolve(dir); q = path.dirname(q)) if (isLink(q)) die(`${q}: a symbolic link; put the file itself there`);
    if (!fs.existsSync(f)) die(`${p}: not in ${dir}`);
    return f;
  };
  const text = (p) => fs.readFileSync(at(p), 'utf8');
  const book = JSON.parse(text('book.json'));
  const data = (p) => {
    const type = TYPES[path.extname(p).slice(1).toLowerCase()];
    if (!type) die(`${p}: a file type the page cannot hold`);
    return `data:${type};base64,${fs.readFileSync(at(p)).toString('base64')}`;
  };
  const inCss = (css) => css.replace(/url\(\s*["']?((?:files|fonts)\/[^"')]+)["']?\s*\)/g, (_, p) => `url(${data(p)})`);
  let n = 0;
  const svg = (p) => {
    const pre = `s${++n}-`;
    return text(p).replace(/<\?xml[\s\S]*?\?>|<!doctype[^>]*>|<!--[\s\S]*?-->/gi, '')
      .replace(/\bid="([^"]+)"/g, `id="${pre}$1"`)
      .replace(/url\(#([^)]+)\)/g, `url(#${pre}$1)`)
      .replace(/((?:xlink:)?href)="#([^"]+)"/g, `$1="#${pre}$2"`).trim();
  };
  const inHtml = (h) => inCss(h.replace(/<!--[\s\S]*?-->/g, '').replace(/\{\{svg\s+([^}\s]+)\s*\}\}/g, (_, p) => svg(p))
    .replace(/\b(src|poster|href)="((?:files|fonts)\/[^"]+)"/g, (_, a, p) => `${a}="${data(p)}"`));

  const L = { contents: 'Contents', theme: 'Light or dark', copied: 'Copied', ...book.labels };
  const sections = book.sections.map((s) => {
    const inner = inHtml(text(`sections/${s.file ?? `${s.id}.html`}`));
    return `<section data-section="${esc(s.id)}" id="${esc(s.id)}" class="bb-section">\n<h2>${esc(s.title)}</h2>\n${inner}\n</section>`;
  });
  const block = {
    v: 1,
    sections: book.sections.map(({ id, title }) => ({ id, title })),
    parts: book.parts ?? [],
    ...(book.way?.length ? { way: book.way } : {}),
    ...(book.variants?.length ? { variants: book.variants } : {}),
  };
  const css = ['tokens.css', 'components.css', 'book.css'].map((f) => inCss(text(f))).join('\n');
  const page = `<!doctype html>
<html lang="${esc(book.lang ?? 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(book.name)}</title>
<style>
${css}
</style>
</head>
<body>
<nav class="bb-nav" aria-label="${esc(L.contents)}">
<strong>${esc(book.name)}</strong>
<ol>${book.sections.map((s) => `<li><a href="#${esc(s.id)}">${esc(s.title)}</a></li>`).join('')}</ol>
<button type="button" class="bb-theme" data-bb-theme>${esc(L.theme)}</button>
</nav>
<main class="bb-main">
${fs.existsSync(path.join(dir, 'sections', 'cover.html')) ? `<header class="bb-cover">\n${inHtml(text('sections/cover.html'))}\n</header>` : ''}
${sections.join('\n')}
</main>
<p class="bb-said" role="status" aria-live="polite" data-bb-copied="${esc(L.copied)}"></p>
<script type="application/json" id="brandbook">
${JSON.stringify(block, null, 1).replace(/</g, '\\u003c')}
</script>
<script>
${text('book.js').replace(/<\/script/gi, '<\\/script')}
</script>
</body>
</html>
`;
  const files = [
    ...walk(path.join(dir, 'files')).map((f) => ({ name: f, data: fs.readFileSync(path.join(dir, 'files', f)) })),
    ...['tokens.css', 'components.css'].map((f) => ({ name: f, data: fs.readFileSync(at(f)) })),
    ...walk(path.join(dir, 'fonts')).map((f) => ({ name: `fonts/${f}`, data: fs.readFileSync(path.join(dir, 'fonts', f)) })),
    ...['book.json', 'book.css', 'book.js', ...walk(path.join(dir, 'sections')).map((f) => `sections/${f}`)]
      .map((f) => ({ name: `source/${f}`, data: fs.readFileSync(at(f)) })),
  ];
  const twice = files.map((f) => f.name).filter((f, i, all) => all.indexOf(f) !== i);
  for (const d of ['fonts', 'source']) if (fs.existsSync(path.join(dir, 'files', d))) twice.push(`files/${d}`);
  if (twice.length) die(`twice in the archive: ${twice.join(', ')}; tokens.css, components.css, fonts/ and source/ are put in by this script`);
  const zip = zipWrite(files);
  fs.mkdirSync(out, { recursive: true });
  fs.writeFileSync(path.join(out, 'brandbook.html'), page);
  fs.writeFileSync(path.join(out, 'brandbook-archive.zip'), zip);

  const r = checkBook(page, zip);
  const left = [...page.matchAll(/\[\[[^\]]{0,80}\]\]/g)].length;
  for (const f of r.faults) console.log(`fault ${f.code}: ${f.text}`);
  for (const w of r.warnings) console.log(`warning: ${w}`);
  if (left) console.log(`warning: ${left} places still say [[…]]: write them before anyone sees the book`);
  console.log(`${out}/brandbook.html ${(page.length / 1024).toFixed(0)} KB, brandbook-archive.zip ${(zip.length / 1024).toFixed(0)} KB (${files.length} files); `
    + `${r.sections} sections, ${r.parts} elements, ${r.faults.length} faults, ${r.warnings.length} warnings`);
  process.exit(r.faults.length ? 1 : 0);
}

const [a, b, c] = process.argv.slice(2);
if (a === 'new' && b) start(b);
else if (a === 'open' && b && c) { try { open(b, c); } catch (e) { die(`${b}: ${e.message}`); } }
else if (a && a !== 'new' && a !== 'open') build(a, b ?? path.join(a, '..', 'out'));
else die('usage: node build.mjs new <folder> | node build.mjs open <archive.zip> <new folder> | node build.mjs <folder> [out]');
