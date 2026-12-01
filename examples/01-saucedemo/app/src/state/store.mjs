const STATE_STORAGE_KEY = 'deepcloner_saucedemo_state';

export const ACCEPTED_USERS = [
  'standard_user',
  'locked_out_user',
  'problem_user',
  'performance_glitch_user',
  'error_user',
  'visual_user',
];

const DEFAULT_STATE = {
  user: null,
  cart: [],
  sort: 'az',
  checkout: {
    firstName: '',
    lastName: '',
    postalCode: '',
  },
  loginErrorKey: null,
  loginErrorParams: {},
  menuOpen: false,
};

let state = loadInitialState();

function loadInitialState() {
  if (typeof localStorage === 'undefined') {
    return structuredClone(DEFAULT_STATE);
  }
  try {
    const raw = localStorage.getItem(STATE_STORAGE_KEY);
    if (!raw) return structuredClone(DEFAULT_STATE);
    const parsed = JSON.parse(raw);
    return {
      ...structuredClone(DEFAULT_STATE),
      user: typeof parsed.user === 'string' ? parsed.user : null,
      cart: Array.isArray(parsed.cart) ? parsed.cart.map(Number).filter(Number.isFinite) : [],
      sort: ['az', 'za', 'lohi', 'hilo'].includes(parsed.sort) ? parsed.sort : 'az',
      checkout: {
        firstName: String(parsed.checkout?.firstName || ''),
        lastName: String(parsed.checkout?.lastName || ''),
        postalCode: String(parsed.checkout?.postalCode || ''),
      },
    };
  } catch {
    return structuredClone(DEFAULT_STATE);
  }
}

function persist() {
  if (typeof localStorage === 'undefined') return;
  localStorage.setItem(STATE_STORAGE_KEY, JSON.stringify({
    user: state.user,
    cart: state.cart,
    sort: state.sort,
    checkout: state.checkout,
  }));
}

export function getState() {
  return state;
}

export function authenticate(username, password) {
  const cleanUser = String(username || '').trim();
  const cleanPass = String(password || '');

  if (!cleanUser) {
    state.loginErrorKey = 'login.error.usernameRequired';
    state.loginErrorParams = {};
    return false;
  }
  if (!cleanPass) {
    state.loginErrorKey = 'login.error.passwordRequired';
    state.loginErrorParams = {};
    return false;
  }
  if (cleanPass !== 'secret_sauce' || !ACCEPTED_USERS.includes(cleanUser)) {
    state.loginErrorKey = 'login.error.invalidCredentials';
    state.loginErrorParams = {};
    return false;
  }
  if (cleanUser === 'locked_out_user') {
    state.loginErrorKey = 'login.error.lockedOut';
    state.loginErrorParams = {};
    return false;
  }

  state.user = cleanUser;
  state.loginErrorKey = null;
  state.loginErrorParams = {};
  state.menuOpen = false;
  persist();
  return true;
}

export function setAuthRequiredError(routePath) {
  state.loginErrorKey = 'login.error.authRequired';
  state.loginErrorParams = { route: routePath };
}

export function clearLoginError() {
  state.loginErrorKey = null;
  state.loginErrorParams = {};
}

export function logout() {
  state.user = null;
  state.menuOpen = false;
  state.loginErrorKey = null;
  state.loginErrorParams = {};
  persist();
}

export function addToCart(productId) {
  const id = Number(productId);
  if (!state.cart.includes(id)) {
    state.cart.push(id);
    persist();
  }
}

export function removeFromCart(productId) {
  const id = Number(productId);
  state.cart = state.cart.filter((item) => item !== id);
  persist();
}

export function clearCart() {
  state.cart = [];
  persist();
}

export function resetAppState() {
  state.cart = [];
  state.sort = 'az';
  state.checkout = { firstName: '', lastName: '', postalCode: '' };
  persist();
}

export function setSort(sortMode) {
  if (['az', 'za', 'lohi', 'hilo'].includes(sortMode)) {
    state.sort = sortMode;
    persist();
  }
}

export function setCheckoutInfo(info) {
  state.checkout = {
    firstName: String(info.firstName || '').trim(),
    lastName: String(info.lastName || '').trim(),
    postalCode: String(info.postalCode || '').trim(),
  };
  persist();
}

export function setMenuOpen(open) {
  state.menuOpen = Boolean(open);
}
