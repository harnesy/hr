#!/usr/bin/env node
// What changed between two books, element by element, and the hand-in of that change alone.
//   node compare.mjs <old zip or folder> <new zip or folder> [--only <change.zip>]
// An element is changed when its entry or the bytes of a file it names differ: that raises its version. Where it stands, its way
// and its variants raise none. «seen in» lists what uses a changed element: its version stays, its look does not.
// --only: a zip with "only": true: the elements, groups and files that differ, nothing else. It is put into the old book and
// compared with the new one before it is written. The old book must be the newest hand-in.
import fs from 'node:fs';
import { isDeepStrictEqual as same } from 'node:util';
import { JSON_NAME, readBook, over, filesOf, named, zipWrite } from './book.mjs';
import { checkBook, report } from './check-book.mjs';

const args = process.argv.slice(2), at = args.indexOf('--only');
const to = at >= 0 ? args.splice(at, 2)[1] : null;
if (args.length !== 2 || to === undefined) { console.error('usage: node compare.mjs <old zip or folder> <new zip or folder> [--only <change.zip>]'); process.exit(2); }
try {
  const [was, now] = args.map((p) => { const book = readBook(p); return { book, doc: JSON.parse(book.raw) }; });
  if (was.doc.v !== 2 || now.doc.v !== 2) throw new Error('not two books of the form 2');
  if (now.doc.only || was.doc.only) throw new Error('compare whole books, not a change of some elements');
  const bytes = (p) => was.book.has(p) === now.book.has(p) && (!was.book.has(p) || was.book.read(p).equals(now.book.read(p)));
  const shown = ({ in: _, way, variants, ...e }) => e;
  const old = new Map((was.doc.elements ?? []).map((e) => [e.id, e])), next = now.doc.elements ?? [];
  const out = { v: 2, only: true }, send = [], changed = new Set();
  let still = 0;
  for (const e of next) {
    const o = old.get(e.id);
    if (!o) { send.push(e); changed.add(e.id); console.log(`new      ${e.id} (${e.title})`); continue; }
    const files = [...new Set([...filesOf(was.book, o), ...filesOf(now.book, e)])].filter((p) => !bytes(p)), entry = !same(shown(o), shown(e));
    if (entry || files.length) { changed.add(e.id); console.log(`changed  ${e.id} (${e.title}): ${[entry && 'its entry', ...files].filter(Boolean).join(', ')}`); }
    else if (o.in !== e.in) console.log(`moved    ${e.id} (${e.title}): ${o.in} → ${e.in}`);
    else if (!same(o, e)) console.log(`way      ${e.id} (${e.title}): its history or variants`);
    else still++;
    if (!same(o, e) || files.length || (e.variants ?? []).some((v) => v.picture && !bytes(v.picture))) send.push(e);
  }
  const gone = [...old.keys()].filter((id) => !next.some((e) => e.id === id));
  for (const id of gone) console.log(`gone     ${id} (${old.get(id).title})`);
  const uses = next.filter((e) => !changed.has(e.id) && e.component?.uses?.some((u) => changed.has(u))).map((e) => e.id);
  if (uses.length) console.log(`seen in  ${uses.join(', ')}: look at them too`);
  const [groupsWas, groupsNow] = [was.doc.groups ?? [], now.doc.groups ?? []];
  const groups = groupsNow.filter((g) => !same(g, groupsWas.find((x) => x.id === g.id)));
  gone.push(...groupsWas.filter((g) => !groupsNow.some((x) => x.id === g.id)).map((g) => g.id));
  const look = !same(was.doc.look, now.doc.look) || (now.doc.look?.fonts ?? []).some((f) => !bytes(f.file));
  if (look) console.log('look     variables or fonts: every element wears them');
  console.log(`${changed.size} changed or new, ${gone.length} gone, ${still} the same`);
  if (to) {
    if (look) out.look = now.doc.look ?? {};
    if (groups.length) out.groups = groups;
    if (send.length) out.elements = send;
    if (gone.length) out.remove = gone;
    for (const k of Object.keys({ ...was.doc, ...now.doc })) {
      if (['v', 'only', 'look', 'groups', 'elements', 'remove'].includes(k)) continue;
      if (!same(was.doc[k], now.doc[k]) || (k === 'sources' && (now.doc.sources ?? []).some((p) => !bytes(p)))) out[k] = now.doc[k] ?? (k === 'lang' ? '' : []);
    }
    if (Object.keys(out).length === 2) throw new Error('nothing differs; nothing written');
    const files = [...named(now.book, now.doc)].filter((p) => now.book.has(p) && !bytes(p));
    const raw = Buffer.from(`${JSON.stringify(out, null, 1)}\n`), made = over(out, was.doc).doc;
    const order = (d) => ['groups', 'elements'].map((k) => (d[k] ?? []).map((x) => x.id));
    if (!same(order(made), order(now.doc))) console.log('warning: a change of some elements cannot set their order: new ones go to the end of their place. Does the order matter, hand in the whole book');
    const r = checkBook({ raw, names: files, has: (p) => files.includes(p), size: (p) => now.book.size(p), read: (p) => now.book.read(p), text: (p) => now.book.text(p) }, was.book);
    if (r.faults.length) { console.log(`NOT WRITTEN: ${report(r)}`); process.exit(1); }
    const by = (d) => Object.fromEntries((d.elements ?? []).map((e) => [e.id, e]));
    if (!same(by(made), by(now.doc))) throw new Error('the change put into the old book does not give the new one; hand in the whole book');
    fs.writeFileSync(to, zipWrite([{ name: JSON_NAME, data: raw }, ...files.map((p) => ({ name: p, data: now.book.read(p) }))]));
    console.log(`${to}: ${send.length} elements, ${files.length} files`);
  }
} catch (e) { console.error(e.message); process.exit(2); }
