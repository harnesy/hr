// The page works without this. It may open in a closed frame: no storage, perhaps no clipboard, never the network.
(() => {
  const root = document.documentElement;
  const said = document.querySelector('[data-bb-copied]');
  const asked = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  root.dataset.theme ||= asked;
  document.querySelector('[data-bb-theme]')?.addEventListener('click', () => { root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark'; });
  const old = (text) => {
    const t = Object.assign(document.createElement('textarea'), { value: text });
    document.body.append(t); t.select();
    const ok = document.execCommand('copy'); t.remove(); return ok;
  };
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-copy]');
    if (!b) return;
    let ok = false;
    try { await navigator.clipboard.writeText(b.dataset.copy); ok = true; } catch { ok = old(b.dataset.copy); }
    said.textContent = ok ? `${said.dataset.bbCopied}: ${b.dataset.copy.slice(0, 60)}` : b.dataset.copy;
    said.classList.add('is-on');
    clearTimeout(said.timer); said.timer = setTimeout(() => said.classList.remove('is-on'), 1800);
  });
  const links = new Map([...document.querySelectorAll('.bb-nav a')].map((a) => [a.hash.slice(1), a]));
  const seen = new IntersectionObserver((list) => {
    for (const x of list) if (x.isIntersecting) { links.forEach((a) => a.removeAttribute('aria-current')); links.get(x.target.id)?.setAttribute('aria-current', 'true'); }
  }, { rootMargin: '-20% 0px -70% 0px' });
  document.querySelectorAll('[data-section]').forEach((s) => seen.observe(s));
})();
