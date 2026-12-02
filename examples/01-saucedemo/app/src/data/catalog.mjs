export const PRODUCTS = [
  {
    id: 4,
    key: 'backpack',
    slug: 'sauce-labs-backpack',
    price: 29.99,
    image: '/assets/sauce-backpack-1200x1500-CjRW-Djj.jpg',
  },
  {
    id: 0,
    key: 'bikeLight',
    slug: 'sauce-labs-bike-light',
    price: 9.99,
    image: '/assets/bike-light-1200x1500-DxcZRFOA.jpg',
  },
  {
    id: 1,
    key: 'boltTshirt',
    slug: 'sauce-labs-bolt-t-shirt',
    price: 15.99,
    image: '/assets/bolt-shirt-1200x1500-mR0ldpVS.jpg',
  },
  {
    id: 5,
    key: 'fleeceJacket',
    slug: 'sauce-labs-fleece-jacket',
    price: 49.99,
    image: '/assets/sauce-pullover-1200x1500-BfbI-PSd.jpg',
  },
  {
    id: 2,
    key: 'onesie',
    slug: 'sauce-labs-onesie',
    price: 7.99,
    image: '/assets/red-onesie-1200x1500-BrSuq0ic.jpg',
  },
  {
    id: 3,
    key: 'redTshirt',
    slug: 'test.allthethings()-t-shirt-(red)',
    price: 15.99,
    image: '/assets/red-tatt-1200x1500-E-qp6aYf.jpg',
  },
];

export function sortProducts(items, sortKey, getName) {
  const list = [...items];
  if (sortKey === 'az') {
    list.sort((a, b) => getName(a).localeCompare(getName(b)));
  } else if (sortKey === 'za') {
    list.sort((a, b) => getName(b).localeCompare(getName(a)));
  } else if (sortKey === 'lohi') {
    list.sort((a, b) => a.price - b.price || a.id - b.id);
  } else if (sortKey === 'hilo') {
    list.sort((a, b) => b.price - a.price || a.id - b.id);
  }
  return list;
}

export function getProductById(id) {
  return PRODUCTS.find((p) => p.id === Number(id)) || null;
}
