(function () {
  const CLUSTERS = [
    { id: 'oslo-core-1', zone: 'eu-north-1a', nodes: 14, cpu: 38, status: 'healthy' },
    { id: 'stockholm-edge-2', zone: 'eu-north-1b', nodes: 12, cpu: 44, status: 'healthy' },
    { id: 'helsinki-ml-3', zone: 'eu-north-1c', nodes: 8, cpu: 89, status: 'degraded' },
    { id: 'cph-ingest-4', zone: 'eu-north-1a', nodes: 8, cpu: 76, status: 'degraded' }
  ];

  let activeFilter = 'all';
  let searchQuery = '';

  function t(key, vars) {
    return window.DeepClonerI18n.t(key, vars);
  }

  function renderClusters() {
    const listEl = document.getElementById('cluster-list');
    const countEl = document.getElementById('visible-count');
    const query = searchQuery.trim().toLowerCase();

    const filtered = CLUSTERS.filter((c) => {
      const matchesFilter = activeFilter === 'all' || c.status === activeFilter;
      const matchesQuery = !query || c.id.toLowerCase().includes(query) || c.zone.toLowerCase().includes(query);
      return matchesFilter && matchesQuery;
    });

    countEl.textContent = filtered.length === 1
      ? t('panel.countSingular', { count: filtered.length })
      : t('panel.countPlural', { count: filtered.length });

    listEl.innerHTML = '';
    for (const c of filtered) {
      const row = document.createElement('div');
      row.className = 'cluster-row';

      const meta = document.createElement('div');
      meta.className = 'cluster-meta';

      const name = document.createElement('span');
      name.className = 'cluster-name';
      name.textContent = c.id;

      const zone = document.createElement('span');
      zone.className = 'cluster-zone';
      zone.textContent = t('cluster.zoneMeta', { zone: c.zone, nodes: c.nodes, cpu: c.cpu });

      meta.appendChild(name);
      meta.appendChild(zone);

      const actions = document.createElement('div');
      actions.className = 'cluster-actions';

      const pill = document.createElement('span');
      pill.className = `status-pill status-${c.status}`;
      pill.textContent = t(`status.${c.status}`);

      const btn = document.createElement('button');
      btn.className = 'inspect-btn';
      btn.setAttribute('data-cluster', c.id);
      btn.textContent = t('cluster.inspect');
      btn.addEventListener('click', () => openModal(c));

      actions.appendChild(pill);
      actions.appendChild(btn);

      row.appendChild(meta);
      row.appendChild(actions);
      listEl.appendChild(row);
    }
  }

  function openModal(cluster) {
    const modal = document.getElementById('detail-modal');
    const title = document.getElementById('modal-title');
    const body = document.getElementById('modal-body');
    title.textContent = cluster.id;
    body.textContent = t('modal.detailBody', {
      zone: cluster.zone,
      status: t(`status.${cluster.status}`),
      nodes: cluster.nodes,
      cpu: cluster.cpu
    });
    modal.classList.remove('hidden');
  }

  function closeModal() {
    document.getElementById('detail-modal').classList.add('hidden');
  }

  function initEvents() {
    document.querySelectorAll('.nav-item[data-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        activeFilter = btn.getAttribute('data-filter') || 'all';
        document.querySelectorAll('.nav-item[data-filter]').forEach((b) => b.classList.remove('is-active'));
        btn.classList.add('is-active');
        renderClusters();
      });
    });

    const searchInput = document.getElementById('node-search');
    searchInput.addEventListener('input', (e) => {
      searchQuery = e.target.value || '';
      renderClusters();
    });

    const menuToggle = document.getElementById('menu-toggle');
    const drawer = document.getElementById('nav-drawer');
    menuToggle.addEventListener('click', () => {
      const open = drawer.classList.toggle('is-open');
      menuToggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });

    document.getElementById('modal-close').addEventListener('click', closeModal);
  }

  async function boot() {
    await window.DeepClonerI18n.loadLocale('en');
    initEvents();
    renderClusters();
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
