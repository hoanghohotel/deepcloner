export const PRODUCTS = [
  {
    id: 4,
    key: 'backpack',
    slug: 'sauce-labs-backpack',
    price: 29.99,
    svg: `<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">
      <rect width="240" height="240" rx="12" fill="#eef4f2"/>
      <path d="M92 64c0-18 12-30 28-30s28 12 28 30" fill="none" stroke="#132322" stroke-width="10" stroke-linecap="round"/>
      <rect x="64" y="62" width="112" height="132" rx="28" fill="#1e2a29"/>
      <rect x="78" y="114" width="84" height="58" rx="14" fill="#2c3e3c"/>
      <line x1="84" y1="128" x2="156" y2="128" stroke="#3ddc91" stroke-width="4" stroke-linecap="round"/>
      <rect x="108" y="84" width="24" height="10" rx="5" fill="#3ddc91"/>
    </svg>`,
  },
  {
    id: 0,
    key: 'bikeLight',
    slug: 'sauce-labs-bike-light',
    price: 9.99,
    svg: `<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">
      <rect width="240" height="240" rx="12" fill="#eef4f2"/>
      <rect x="52" y="96" width="88" height="48" rx="16" fill="#1e2a29"/>
      <ellipse cx="144" cy="120" rx="14" ry="24" fill="#3ddc91"/>
      <path d="M162 100l42-16v72l-42-16z" fill="#3ddc91" opacity="0.28"/>
      <rect x="76" y="144" width="24" height="24" rx="4" fill="#2c3e3c"/>
      <circle cx="88" cy="112" r="6" fill="#e74c3c"/>
    </svg>`,
  },
  {
    id: 1,
    key: 'boltTshirt',
    slug: 'sauce-labs-bolt-t-shirt',
    price: 15.99,
    svg: `<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">
      <rect width="240" height="240" rx="12" fill="#eef4f2"/>
      <path d="M84 52l36 14 36-14 36 28-18 28-18-10v94H84V98l-18 10-18-28 36-28z" fill="#263332"/>
      <polygon points="124,90 104,124 120,124 114,154 138,116 122,116" fill="#e74c3c"/>
    </svg>`,
  },
  {
    id: 5,
    key: 'fleeceJacket',
    slug: 'sauce-labs-fleece-jacket',
    price: 49.99,
    svg: `<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">
      <rect width="240" height="240" rx="12" fill="#eef4f2"/>
      <path d="M82 48h76l34 36-14 82-20-4v34H82v-34l-20 4-14-82 34-36z" fill="#6b8085"/>
      <path d="M82 48h76l16 34H66l16-34z" fill="#1e2a29"/>
      <line x1="120" y1="48" x2="120" y2="112" stroke="#3ddc91" stroke-width="4"/>
    </svg>`,
  },
  {
    id: 2,
    key: 'onesie',
    slug: 'sauce-labs-onesie',
    price: 7.99,
    svg: `<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">
      <rect width="240" height="240" rx="12" fill="#eef4f2"/>
      <path d="M88 54c12 12 52 12 64 0l30 22-14 26-16-8v58c0 18-14 34-32 34s-32-16-32-34V94l-16 8-14-26 30-22z" fill="#ffffff" stroke="#1e2a29" stroke-width="5"/>
      <circle cx="110" cy="170" r="3.5" fill="#1e2a29"/>
      <circle cx="120" cy="173" r="3.5" fill="#1e2a29"/>
      <circle cx="130" cy="170" r="3.5" fill="#1e2a29"/>
    </svg>`,
  },
  {
    id: 3,
    key: 'redTshirt',
    slug: 'test.allthethings()-t-shirt-(red)',
    price: 15.99,
    svg: `<svg viewBox="0 0 240 240" xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true">
      <rect width="240" height="240" rx="12" fill="#eef4f2"/>
      <path d="M84 52l36 14 36-14 36 28-18 28-18-10v94H84V98l-18 10-18-28 36-28z" fill="#d9482b"/>
      <rect x="98" y="106" width="44" height="28" rx="4" fill="#ffffff" opacity="0.9"/>
      <line x1="106" y1="116" x2="134" y2="116" stroke="#132322" stroke-width="3" stroke-linecap="round"/>
      <line x1="106" y1="124" x2="128" y2="124" stroke="#132322" stroke-width="3" stroke-linecap="round"/>
    </svg>`,
  },
];

export function getProductById(id) {
  const num = Number(id);
  return PRODUCTS.find((item) => item.id === num) || null;
}

export function sortProducts(items, sortMode, translateName) {
  const copy = [...items];
  switch (sortMode) {
    case 'za':
      return copy.sort((a, b) => translateName(b).localeCompare(translateName(a)));
    case 'lohi':
      return copy.sort((a, b) => a.price - b.price);
    case 'hilo':
      return copy.sort((a, b) => b.price - a.price);
    case 'az':
    default:
      return copy.sort((a, b) => translateName(a).localeCompare(translateName(b)));
  }
}
