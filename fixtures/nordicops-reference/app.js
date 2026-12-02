const CLUSTERS = [
  { id: "oslo-core-1", zone: "eu-north-1a", status: "healthy", nodes: 14, cpu: "38%" },
  { id: "stockholm-edge-2", zone: "eu-north-1b", status: "healthy", nodes: 12, cpu: "44%" },
  { id: "helsinki-ml-3", zone: "eu-north-1c", status: "degraded", nodes: 8, cpu: "89%" },
  { id: "cph-ingest-4", zone: "eu-north-1a", status: "degraded", nodes: 8, cpu: "76%" }
];

let activeFilter = "all";
let searchQuery = "";

const listEl = document.getElementById("cluster-list");
const countEl = document.getElementById("visible-count");
const drawerEl = document.getElementById("nav-drawer");
const menuBtn = document.getElementById("menu-toggle");
const modalEl = document.getElementById("detail-modal");
const modalTitle = document.getElementById("modal-title");
const modalBody = document.getElementById("modal-body");

function render() {
  const filtered = CLUSTERS.filter((c) => {
    const matchFilter = activeFilter === "all" || c.status === activeFilter;
    const matchSearch = !searchQuery || c.id.toLowerCase().includes(searchQuery) || c.zone.toLowerCase().includes(searchQuery);
    return matchFilter && matchSearch;
  });

  countEl.textContent = `${filtered.length} cluster${filtered.length === 1 ? "" : "s"}`;
  listEl.innerHTML = "";

  for (const c of filtered) {
    const row = document.createElement("div");
    row.className = "cluster-row";
    row.innerHTML = `
      <div class="cluster-meta">
        <span class="cluster-name">${c.id}</span>
        <span class="cluster-zone">${c.zone} · ${c.nodes} nodes · CPU ${c.cpu}</span>
      </div>
      <div class="cluster-actions">
        <span class="status-pill status-${c.status}">${c.status}</span>
        <button class="inspect-btn" data-cluster="${c.id}">Inspect</button>
      </div>
    `;
    listEl.appendChild(row);
  }
}

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("is-active"));
    btn.classList.add("is-active");
    activeFilter = btn.dataset.filter;
    drawerEl.classList.remove("is-open");
    menuBtn.setAttribute("aria-expanded", "false");
    render();
  });
});

document.getElementById("node-search").addEventListener("input", (e) => {
  searchQuery = e.target.value.trim().toLowerCase();
  render();
});

menuBtn.addEventListener("click", () => {
  const isOpen = drawerEl.classList.toggle("is-open");
  menuBtn.setAttribute("aria-expanded", String(isOpen));
});

listEl.addEventListener("click", (e) => {
  const btn = e.target.closest(".inspect-btn");
  if (!btn) return;
  const cluster = CLUSTERS.find((c) => c.id === btn.dataset.cluster);
  if (!cluster) return;
  modalTitle.textContent = cluster.id;
  modalBody.textContent = `Zone ${cluster.zone} • Status: ${cluster.status} • Nodes: ${cluster.nodes} • CPU Load: ${cluster.cpu}`;
  modalEl.classList.remove("hidden");
});

document.getElementById("modal-close").addEventListener("click", () => {
  modalEl.classList.add("hidden");
});

render();
