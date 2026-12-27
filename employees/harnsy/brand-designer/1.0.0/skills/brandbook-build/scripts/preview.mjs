// Used by build.mjs: a book drawn plainly, the same for every brand, to look at before a hand-in and where no harnsy draws it.
// preview(): one page that loads nothing, with every element, both themes. pages(): each view and each sample of type as a small
// page of its own, put together as harnsy does, for look.mjs. Neither is the book: that is the zip.
import { SECTIONS, typeOf, esc, chain, swap, varsCss, faces, worked, follow, theme } from './book.mjs';

const BASE = 'body{margin:0;background:var(--brand-bg);color:var(--brand-text);font-family:var(--brand-font)}';
const file = (book, p) => `data:${typeOf(p) || 'application/octet-stream'};base64,${book.read(p).toString('base64')}`;
const safe = (js) => js.replace(/<\/script/gi, '<\\/script');

/** The inside of a view: the css of what it uses, then its own, its html, its script. */
function parts(book, doc, e, v) {
  const css = chain(doc, e.id).list.filter((x) => x.component?.css).map((x) => book.text(x.component.css)).join('\n');
  return { css, html: book.text(v.html), js: e.component.js ? book.text(e.component.js) : '', width: v.width ?? 0, height: v.height ?? 0 };
}
const sample = (t) => ({ css: `p{margin:0;overflow-wrap:anywhere;font-family:${t.font.trim().startsWith('--') ? `var(${t.font.trim()})` : t.font};font-size:${t.size}${t.line ? `;line-height:${t.line}` : ''}${t.weight ? `;font-weight:${t.weight}` : ''}}`,
  html: `<p>${esc(t.sample)}</p>`, js: '', width: 0, height: 0 });
/** The families a view names, itself or by a variable: only their files go into its page. */
const wants = (look, text) => {
  const all = Object.keys(look?.vars ?? {}).filter((n) => text.includes(n)).map((n) => [false, true].map((d) => follow(theme(look, d), `var(${n})`)).join(' ')).join(' ');
  return { ...look, fonts: (look?.fonts ?? []).filter((f) => `${text} ${all}`.includes(f.family)) };
};
const page = (doc, p, url, head = '') => `<!doctype html>
<html lang="${esc(doc.lang ?? 'en')}" data-theme="light"${p.width ? ` data-width="${p.width}"` : ''}${p.height ? ` data-height="${p.height}"` : ''}><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>${varsCss(doc.look)}${BASE}\n${faces(wants(doc.look, BASE + p.css + p.html + p.js), url)}</style>
<style>${swap(p.css, false, url)}</style>${head}</head>
<body>${swap(p.html, true, url)}
<script>${safe(p.js)}</script></body></html>
`;

const views = (book, doc, e) => [
  ...(e.type ?? []).map((t, i) => ({ name: `${e.id}-t${i}`, title: t.title, note: [t.size, t.line, t.weight, t.use].filter(Boolean).join(' · '), ...sample(t) })),
  ...(e.component?.views ?? []).map((v, i) => ({ name: `${e.id}-v${i}`, title: v.title, ...parts(book, doc, e, v) })),
];

/** [{name, html}]: a page per view, whole. */
export function pages(book, doc) {
  const stub = '<script>function save(){}</script>';
  return doc.elements.flatMap((e) => views(book, doc, e).map((v) => ({ name: `${v.name}.html`, html: page(doc, v, (p) => file(book, p), stub) })));
}

/** Markdown as far as a book uses it: headings, lists, tables, code, pictures; HTML in it is shown as text. */
function markdown(text, url) {
  const inline = (s) => s.split(/(`[^`]+`)/).map((x, i) => (i % 2 ? `<code>${esc(x.slice(1, -1))}</code>` : esc(x)
    .replace(/!\[([^\]]*)\]\(\s*(?:&lt;)?(files\/[^)\s&]+)[^)]*\)/g, (_, a, p) => `<img alt="${a}" src="${url(p)}">`)
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/(^|[\s(])[*_]([^*_]+)[*_]/g, '$1<i>$2</i>'))).join('');
  const out = [], lines = text.replace(/\r/g, '').split('\n');
  const cells = (l) => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map((c) => inline(c.trim().replace(/\\\|/g, '|')));
  for (let i = 0; i < lines.length;) {
    const l = lines[i];
    if (/^```/.test(l)) { const b = []; for (i++; i < lines.length && !/^```/.test(lines[i]); i++) b.push(lines[i]); i++; out.push(`<pre>${esc(b.join('\n'))}</pre>`); continue; }
    if (/^\s*\|/.test(l) && /^\s*\|?[\s:|-]+$/.test(lines[i + 1] ?? '')) {
      const h = cells(l), rows = [];
      for (i += 2; /^\s*\|/.test(lines[i] ?? ''); i++) rows.push(cells(lines[i]));
      out.push(`<div class="wide"><table><tr>${h.map((c) => `<th>${c}</th>`).join('')}</tr>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</table></div>`); continue;
    }
    const item = /^\s*([-*]|\d+[.)])\s+/;
    if (item.test(l)) { const b = [], tag = /^\s*\d/.test(l) ? 'ol' : 'ul'; for (; item.test(lines[i] ?? ''); i++) b.push(`<li>${inline(lines[i].replace(item, ''))}</li>`); out.push(`<${tag}>${b.join('')}</${tag}>`); continue; }
    const h = /^(#{1,6})\s+(.*)/.exec(l);
    if (h) { out.push(`<h4>${inline(h[2])}</h4>`); i++; continue; }
    if (!l.trim()) { i++; continue; }
    const b = [];
    for (; lines[i]?.trim() && !/^(```|#{1,6}\s|\s*\|)/.test(lines[i]) && !item.test(lines[i]); i++) b.push(lines[i]);
    if (!b.length) b.push(lines[i++]);
    out.push(`<p>${inline(b.join(' '))}</p>`);
  }
  return out.join('\n');
}

const STYLE = `*{box-sizing:border-box}:root{--g:#fff;--t:#1b1b1b;--s:#5a5a5a;--l:#d9d9d9;--c:#f5f5f5}:root[data-theme=dark]{--g:#161616;--t:#ececec;--s:#a8a8a8;--l:#3a3a3a;--c:#202020}
body{margin:0;background:var(--g);color:var(--t);font:16px/1.5 system-ui,sans-serif}header,nav,main{padding:16px clamp(16px,4vw,48px)}header{display:flex;gap:16px;flex-wrap:wrap;align-items:center;justify-content:space-between;border-bottom:1px solid var(--l)}
header p{margin:0;max-width:70ch}button{min-height:40px;padding:0 14px;border:1px solid var(--s);border-radius:6px;background:none;color:inherit;font:inherit}nav{display:flex;flex-wrap:wrap;gap:4px 18px}nav a{color:inherit;padding:6px 0}
h2{margin:40px 0 0;font-size:28px}h3{margin:0;font-size:19px}h4{margin:14px 0 4px}.group{margin:24px 0 0;color:var(--s);font-weight:600}article{margin:16px 0;padding:18px;border:1px solid var(--l);border-radius:8px;min-width:0}article>p{max-width:75ch;margin:6px 0}
small,figcaption{color:var(--s);font-size:14px}.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));margin:14px 0}figure{margin:0;min-width:0}figure.big{grid-column:1/-1}
.pic{display:grid;place-items:center;min-height:120px;padding:16px;border:1px solid var(--l);border-radius:6px;overflow:hidden}.pic>*{max-width:100%;max-height:520px;display:block}.wrong{border:2px solid #c62828}
.sw{height:56px;border:1px solid var(--l);border-radius:6px}.frame{border:1px solid var(--l);border-radius:6px;overflow:hidden}iframe{display:block;border:0;width:100%;height:80px;transform-origin:0 0}.wide{overflow-x:auto}table{border-collapse:collapse}td,th{padding:8px 14px 8px 0;border-bottom:1px solid var(--l);text-align:left;vertical-align:top}pre{overflow-x:auto;padding:12px;background:var(--c)}img{max-width:100%}code,li small{overflow-wrap:anywhere}`;

// In the page: each view stands in a closed frame, drawn when it comes into sight; fonts and pictures lie once in FILES.
const SCRIPT = `(() => {
  const read = (id) => JSON.parse(document.getElementById(id).textContent), FILES = read('files'), VIEWS = read('views'), root = document.documentElement;
  const whole = (s) => s.replace(/\\u0001([^\\u0001]+)\\u0001/g, (_, p) => FILES[p]);
  const draw = (f) => { f.srcdoc = whole(VIEWS[f.dataset.view]).replace('data-theme="light"', 'data-theme="' + root.dataset.theme + '"'); f.dataset.on = root.dataset.theme; };
  const fit = (f, h) => { const w = +f.dataset.width; if (h) f.dataset.h = h; const tall = +f.dataset.height || +f.dataset.h || 80;
    if (w) { const k = Math.min(1, f.parentElement.clientWidth / w); f.style.width = w + 'px'; f.style.transform = 'scale(' + k + ')'; f.parentElement.style.height = Math.ceil(tall * k) + 'px'; } f.style.height = tall + 'px'; };
  const frames = [...document.querySelectorAll('iframe')];
  const sight = new IntersectionObserver((l) => l.forEach((x) => { x.target.dataset.seen = x.isIntersecting ? 1 : ''; if (x.isIntersecting && x.target.dataset.on !== root.dataset.theme) draw(x.target); }), { rootMargin: '600px' });
  frames.forEach((f) => { fit(f); sight.observe(f); });
  addEventListener('message', (e) => { const f = frames.find((x) => x.contentWindow === e.source), m = e.data; if (!f || !m) return;
    if (m.height > 0) fit(f, Math.min(4000, Math.ceil(+m.height)));
    if (m.blob instanceof Blob) { const a = document.createElement('a'); a.href = URL.createObjectURL(m.blob); a.download = String(m.save).replace(/[^\\w. -]/g, '_'); a.click(); } });
  addEventListener('resize', () => frames.forEach((f) => fit(f)));
  const theme = (t) => { root.dataset.theme = t; document.querySelectorAll('[data-dark]').forEach((e) => { e.style.background = t === 'dark' ? e.dataset.dark : e.dataset.light; }); frames.filter((f) => f.dataset.seen).forEach(draw); };
  document.getElementById('theme')?.addEventListener('click', () => theme(root.dataset.theme === 'dark' ? 'light' : 'dark'));
  document.querySelectorAll('[data-file]').forEach((e) => { e[e.dataset.as || 'src'] = FILES[e.dataset.file]; });
})()`;
const INSIDE = `<script>function save(n,b){parent.postMessage({save:n,blob:b},'*')}addEventListener('load',()=>{const s=()=>parent.postMessage({height:document.documentElement.getBoundingClientRect().height},'*');s();new ResizeObserver(s).observe(document.documentElement);document.fonts.ready.then(s)});addEventListener('click',(e)=>{if(e.target.closest?.('a'))e.preventDefault()},true)</script>`;

export function preview(book, doc, name) {
  const used = new Set(), mark = (p) => { used.add(p); return `\u0001${p}\u0001`; }, stored = {};
  const pic = (p) => { used.add(p); return typeOf(p).startsWith('video/') ? `<video controls data-file="${esc(p)}"></video>` : `<img alt="" data-file="${esc(p)}">`; };
  const both = (v, d) => { const [l, n] = [worked(doc.look, v, false), worked(doc.look, d || v, true)]; return `data-light="${esc(l)}" data-dark="${esc(n)}" style="background:${esc(l)}"`; };
  const ground = (g) => (!g ? '' : g === 'light' || g === 'dark' ? ` style="background:${esc(worked(doc.look, '--brand-bg', g === 'dark'))}"` : ` style="background:${esc(g)}"`);
  const card = (e) => {
    const list = views(book, doc, e).map((v) => { stored[v.name] = page(doc, v, mark, INSIDE);
      return `<figure${v.width >= 700 ? ' class="big"' : ''}><figcaption>${esc(v.title)}${v.note ? ` · ${esc(v.note)}` : ''}${v.width ? ` · ${v.width} px` : ''}</figcaption><div class="frame"><iframe title="${esc(v.title || e.title)}" sandbox="allow-scripts" data-view="${v.name}" data-width="${v.width}" data-height="${v.height}"></iframe></div></figure>`; });
    const n = (e.type ?? []).length, type = list.slice(0, n), component = list.slice(n);
    return `<article id="${esc(e.id)}"><h3>${esc(e.title)}</h3><p>${esc(e.use)}</p>${e.avoid ? `<p><b>Not:</b> ${esc(e.avoid)}</p>` : ''}<small>${esc(e.id)}${e.places?.length ? ` · ${e.places.join(', ')}` : ''}</small>
${e.text ? markdown(e.text, (p) => { used.add(p); return `" data-file="${esc(p)}`; }).replace(/src="" /g, '') : ''}
${e.media?.length ? `<div class="grid">${e.media.map((m) => `<figure><div class="pic${m.wrong ? ' wrong' : ''}"${ground(m.ground)}>${pic(m.file)}</div><figcaption>${m.wrong ? '✕ ' : ''}${esc(m.caption)}</figcaption></figure>`).join('')}</div>` : ''}
${e.colors?.length ? `<div class="grid">${e.colors.map((c) => `<figure><div class="sw" ${both(c.value, c.dark)}></div><figcaption>${esc(c.name)} · ${esc(c.value)}${c.use ? `<br>${esc(c.use)}` : ''}</figcaption></figure>`).join('')}</div>` : ''}
${type.length ? `<div class="grid">${type.join('')}</div>` : ''}${component.length ? `<div class="grid">${component.join('')}</div>` : ''}
${e.files?.length ? `<ul>${e.files.map((p) => `<li><small>${esc(p)}</small></li>`).join('')}</ul>` : ''}</article>`;
  };
  const inside = Object.entries(SECTIONS).map(([id, title]) => {
    const own = doc.elements.filter((e) => e.in === id), groups = (doc.groups ?? []).filter((g) => g.in === id).map((g) => [g, doc.elements.filter((e) => e.in === g.id)]).filter(([, l]) => l.length);
    return own.length + groups.length ? { id, title, html: `<section><h2 id="~${id}">${title}</h2>${own.map(card).join('')}${groups.map(([g, l]) => `<p class="group">${esc(g.title)}</p>${l.map(card).join('')}`).join('')}</section>` } : null;
  }).filter(Boolean);
  const json = (v) => JSON.stringify(v).replace(/</g, '\\u003c');
  return `<!doctype html>
<html lang="${esc(doc.lang ?? 'en')}" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(name)}, preview</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none';img-src data: blob:;media-src data: blob:;font-src data:;style-src 'unsafe-inline';script-src 'unsafe-inline'">
<style>${STYLE}</style></head><body>
<header><p><b>A plain preview of ${esc(name)}.</b> A script made it from the zip, to look at. The zip is the book; harnsy draws it itself.</p>${Object.keys(doc.look?.vars_dark ?? {}).length ? '<button type="button" id="theme">Light / dark</button>' : ''}</header>
<nav>${inside.map((s) => `<a href="#~${s.id}">${s.title}</a>`).join('')}</nav>
<main>${inside.map((s) => s.html).join('\n')}</main>
<script type="application/json" id="views">${json(stored)}</script>
<script type="application/json" id="files">${json(Object.fromEntries([...used].map((p) => [p, file(book, p)])))}</script>
<script>${SCRIPT}</script></body></html>
`;
}
