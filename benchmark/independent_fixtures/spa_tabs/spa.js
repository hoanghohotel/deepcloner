export function mountSpaWorkspace() {
  const status = document.getElementById('view-status');
  const tabBtn = document.getElementById('tab-metrics');
  const filterBtn = document.getElementById('filter-active');
  if (tabBtn && status) {
    tabBtn.addEventListener('click', () => {
      status.textContent = 'Viewing live latency metrics.';
      status.setAttribute('data-state', 'metrics');
    });
  }
  if (filterBtn && status) {
    filterBtn.addEventListener('click', () => {
      status.textContent = 'Filtered to active workers only.';
      status.setAttribute('data-state', 'filtered');
    });
  }
}
if (typeof window !== 'undefined') {
  window.addEventListener('DOMContentLoaded', mountSpaWorkspace);
}
