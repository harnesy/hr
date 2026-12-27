// Fits the places to the window and lets the reader try the drawings on.
(() => {
  const fit = new ResizeObserver((list) => { for (const { target } of list) target.firstElementChild.style.zoom = target.clientWidth / target.dataset.w; });
  document.querySelectorAll('.m-frame').forEach((f) => fit.observe(f));
  const stage = document.querySelector('.m-stage'), on = {};
  const put = (slot) => stage.querySelectorAll('.m-frame').forEach((f) => {
    const t = on[slot] && document.querySelector(`template[data-item="${on[slot]}"][data-place="${f.dataset.place}"]`);
    const from = t ? [...t.content.cloneNode(true).children] : [];
    f.querySelectorAll(`[data-hole="${slot}"]`).forEach((h, i) => h.replaceChildren(...(from[i]?.childNodes ?? [])));
  });
  document.querySelectorAll('button[data-item]').forEach((b) => {
    if (b.getAttribute('aria-pressed') === 'true') on[b.dataset.slot] = b.dataset.item;
    b.addEventListener('click', () => {
      const s = b.dataset.slot;
      on[s] = on[s] === b.dataset.item ? null : b.dataset.item;
      document.querySelectorAll(`button[data-slot="${s}"]`).forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.item === on[s])));
      put(s);
    });
  });
  document.querySelectorAll('button[data-mode]').forEach((b) => b.addEventListener('click', () => {
    document.querySelectorAll('button[data-mode]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    stage.querySelectorAll('.m-place').forEach((p) => { p.dataset.theme = b.dataset.mode === 'dark' ? 'dark' : 'light'; p.classList.toggle('m-client', b.dataset.mode === 'client'); });
  }));
})();
