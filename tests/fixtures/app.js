(function () {
  const root = document.documentElement;
  const themeBtn = document.getElementById('theme-toggle');
  if (themeBtn) {
    themeBtn.addEventListener('click', () => {
      const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
    });
  }

  const nav = document.getElementById('primary-nav');
  for (const id of ['mobile-nav-toggle', 'tablet-nav-toggle']) {
    const btn = document.getElementById(id);
    if (btn && nav) {
      btn.addEventListener('click', () => {
        const open = nav.classList.toggle('open');
        btn.setAttribute('aria-expanded', String(open));
      });
    }
  }

  const dialog = document.getElementById('auth-dialog');
  const openBtn = document.getElementById('open-auth-dialog');
  const cancelBtn = document.getElementById('auth-cancel');
  if (dialog && openBtn) {
    openBtn.addEventListener('click', () => dialog.showModal());
  }
  if (dialog && cancelBtn) {
    cancelBtn.addEventListener('click', () => dialog.close());
  }

  const loadBtn = document.getElementById('load-dynamic');
  const region = document.getElementById('dynamic-region');
  if (loadBtn && region) {
    loadBtn.addEventListener('click', () => {
      const ul = document.createElement('ul');
      for (const label of ['Project Alpha', 'Project Beta']) {
        const li = document.createElement('li');
        li.textContent = label;
        ul.appendChild(li);
      }
      region.replaceChildren(ul);
    });
  }

  const lazy = document.getElementById('lazy-section');
  if (lazy) {
    lazy.setAttribute('data-lazy', 'hydrated');
  }
})();
