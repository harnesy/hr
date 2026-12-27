#!/usr/bin/env node
// Puts a brand book together: one zip of data and elements. harnsy draws the book from it.
//   node build.mjs new <folder> [--look <tokens.css>]   a new book folder from this skill's start; the variables and fonts of the material go in
//   node build.mjs <folder> [out]                       checks it, then <out>/book.zip, <out>/preview.html, <out>/views/*.html
//   node build.mjs open <book.zip> <new folder>         a book folder again out of a zip: ours, or the one harnsy gives with download
// The folder is the zip, unpacked:
//   brandbook.json   the look, the groups, one entry per element (references/contract.md)
//   elements/<id>/   html, css, js of the components
//   files/           logo, fonts and their licences, patterns, templates, pictures
//   sources/         your own things for the next designer: packed into files/sources.zip, never shown
// Only files that something names go into the zip. A symbolic link is refused: it would bring in a file from elsewhere.
// Exit 0: built, no fault. Exit 1: faults, nothing written. Exit 2: cannot be read.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { JSON_NAME, readFolder, readZip, walk, named, lookOf, isPath, zipWrite, zipList, zipRead } from './book.mjs';
import { checkBook, report } from './check-book.mjs';
import { preview, pages } from './preview.mjs';

const ASSETS = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'assets');
const SOURCES = 'files/sources.zip';
const die = (msg) => { console.error(msg); process.exit(2); };

function mustBeEmpty(dir) {
  if (!fs.existsSync(dir)) return;
  if (!fs.statSync(dir).isDirectory()) die(`${dir} is a file; nothing written`);
  if (fs.readdirSync(dir).length) die(`${dir} is not empty; nothing written`);
}
const write = (dir, p, data) => { const to = path.join(dir, p); fs.mkdirSync(path.dirname(to), { recursive: true }); fs.writeFileSync(to, data, { flag: 'wx' }); };
const text = (doc) => `${JSON.stringify(doc, null, 1)}\n`;

function start(dir, tokens) {
  mustBeEmpty(dir);
  const doc = JSON.parse(fs.readFileSync(path.join(ASSETS, 'start.json'), 'utf8')), files = new Map();
  // start.txt holds the starting elements: a line «@@ path», then the file.
  for (const part of fs.readFileSync(path.join(ASSETS, 'start.txt'), 'utf8').split(/^@@ /m).slice(1)) files.set(part.slice(0, part.indexOf('\n')).trim(), part.slice(part.indexOf('\n') + 1));
  if (tokens) {
    const look = lookOf(fs.readFileSync(tokens, 'utf8')), home = path.dirname(path.resolve(tokens));
    Object.assign(doc.look.vars, look.vars);
    for (const k of Object.keys(look.vars)) delete doc.look.vars_dark[k];
    Object.assign(doc.look.vars_dark, look.vars_dark);
    for (const f of look.fonts) {
      const from = path.resolve(home, f.file), to = `files/fonts/${path.basename(f.file)}`;
      if (!from.startsWith(home + path.sep) || !isPath(to)) die(`${f.file}: a font lies beside ${tokens}, its name of letters, digits, ".", "_" and "-"; nothing written`);
      files.set(to, fs.readFileSync(from));
      doc.look.fonts = [...(doc.look.fonts ?? []), { ...f, file: to }];
      for (const l of walk(path.dirname(from))) if (/(ofl|licen[cs]e)/i.test(l) && isPath(`files/fonts/${l}`)) files.set(`files/fonts/${l}`, fs.readFileSync(path.join(path.dirname(from), l)));
    }
    const legal = [...files.keys()].filter((p) => p.startsWith('files/fonts/') && /(ofl|licen[cs]e)/i.test(p));
    if (legal.length) doc.elements.find((e) => e.id === 'fonts').files = legal;
  }
  write(dir, JSON_NAME, text(doc));
  for (const [p, data] of files) write(dir, p, data);
  for (const d of ['files', 'sources']) fs.mkdirSync(path.join(dir, d), { recursive: true });
  console.log(`${dir}: ${doc.elements.length} elements to begin with. Replace every [[…]] and every drawing, take out what the brand does not need, then: node build.mjs ${dir}`);
}

/** Everything is read and proven before the first file is written. */
function open(zip, dir) {
  mustBeEmpty(dir);
  const book = readZip(fs.readFileSync(zip)), files = new Map([[JSON_NAME, book.raw]]);
  for (const p of book.names) { if (!isPath(p)) die(`${p}: not a path of a book; nothing written`); files.set(p, book.read(p)); }
  if (files.has(SOURCES)) {
    const list = zipList(files.get(SOURCES));
    for (const [p, f] of list) {
      if (/^\/|^[a-z]:|\\|[\0-\x1f]/i.test(p) || p.split('/').some((s) => ['', '.', '..'].includes(s)) || (f.mode & 0o170000) === 0o120000) die(`${SOURCES}: ${JSON.stringify(p)} leaves the folder or is a link; nothing written`);
    }
    if ([...list.values()].reduce((n, f) => n + f.size, 0) > 100 * 1024 * 1024) die(`${SOURCES}: over 100 MB unpacked; nothing written`);
    const own = zipRead.bind(null, files.get(SOURCES));
    for (const [p, f] of list) files.set(`sources/${p}`, own(p, f));
    files.delete(SOURCES);
  }
  for (const [p, data] of files) write(dir, p, data);
  console.log(`${dir}: ${files.size} files, the book folder again; then: node build.mjs ${dir}`);
}

function build(dir, out) {
  let book = readFolder(dir);
  const mine = walk(path.join(dir, 'sources'));
  if (mine.length) {
    if (book.has(SOURCES)) die(`${SOURCES} is there already: this script makes it out of sources/; take it away or empty sources/`);
    const zip = zipWrite(mine.map((p) => ({ name: p, data: fs.readFileSync(path.join(dir, 'sources', p)) }))), from = book;
    let doc;
    try { doc = JSON.parse(book.raw); } catch { doc = null; } // the check says where it breaks
    if (doc) doc.sources = [...new Set([...(doc.sources ?? []), SOURCES])];
    book = { ...from, raw: doc ? Buffer.from(JSON.stringify(doc)) : from.raw, names: [...from.names, SOURCES], has: (p) => p === SOURCES || from.has(p),
      size: (p) => (p === SOURCES ? zip.length : from.size(p)), read: (p) => (p === SOURCES ? zip : from.read(p)) };
  }
  const r = checkBook(book), doc = r.faults.length ? null : JSON.parse(book.raw);
  if (!doc) { console.log(`NOT BUILT: ${report(r)}`); process.exit(1); }
  if (doc.only) die('"only": true: a book folder holds the whole book; compare.mjs makes the change of some elements');
  const files = [...named(book, doc)].sort();
  const zip = zipWrite([{ name: JSON_NAME, data: Buffer.from(text(doc)) }, ...files.map((p) => ({ name: p, data: book.read(p) }))]);
  if (zip.length > 50 * 1024 * 1024) die(`the zip is ${Math.ceil(zip.length / 1048576)} MB, at most 50`);
  fs.mkdirSync(out, { recursive: true });
  fs.writeFileSync(path.join(out, 'book.zip'), zip);
  fs.writeFileSync(path.join(out, 'preview.html'), preview(book, r.doc, 'book.zip'));
  fs.rmSync(path.join(out, 'views'), { recursive: true, force: true });
  const list = pages(book, r.doc);
  for (const p of list) write(path.join(out, 'views'), p.name, p.html);
  console.log(`${out}/book.zip ${(zip.length / 1024).toFixed(0)} KB, ${files.length} files: ${report(r)}\n`
    + `to look at, not to hand in: ${out}/preview.html, ${out}/views/ (${list.length} views)`);
}

const args = process.argv.slice(2), at = args.indexOf('--look');
const tokens = at >= 0 ? args.splice(at, 2)[1] : null;
const [a, b, c] = args;
try {
  if (a === 'new' && b) start(b, tokens);
  else if (a === 'open' && b && c) open(b, c);
  else if (a && a !== 'new' && a !== 'open') build(a, b ?? path.join(a, '..', 'out'));
  else die('usage: node build.mjs new <folder> [--look tokens.css] | node build.mjs open <book.zip> <new folder> | node build.mjs <folder> [out]');
} catch (e) { die(e.message); }
