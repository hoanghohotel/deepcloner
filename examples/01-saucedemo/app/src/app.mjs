import { PRODUCTS, getProductById, sortProducts } from './data/catalog.mjs';
import {
  initI18n,
  setLocale,
  getLocale,
  getSupportedLocales,
  t,
  formatCurrency,
} from './i18n/translator.mjs';
import {
  ACCEPTED_USERS,
  getState,
  authenticate,
  setAuthRequiredError,
  clearLoginError,
  logout,
  addToCart,
  removeFromCart,
  clearCart,
  resetAppState,
  setSort,
  setCheckoutInfo,
  setMenuOpen,
} from './state/store.mjs';

const PROTECTED_ROUTES = new Set([
  '/inventory.html',
  '/inventory-item.html',
  '/cart.html',
  '/checkout-step-one.html',
  '/checkout-step-two.html',
  '/checkout-complete.html',
]);

let checkoutErrorKey = null;

function esc(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function navigate(path) {
  const targetUrl = new URL(path, window.location.origin);
  window.history.pushState({}, '', targetUrl.pathname + targetUrl.search);
  checkoutErrorKey = null;
  render();
  window.scrollTo(0, 0);
}

function isExtendedMode() {
  return new URLSearchParams(window.location.search).get('mode') === 'extended';
}

function renderLocaleSwitcher() {
  if (!isExtendedMode()) return '';
  const current = getLocale();
  const options = getSupportedLocales()
    .map((loc) => `<option value="${esc(loc)}"${loc === current ? ' selected' : ''}>${esc(t(`locale.${loc}`))}</option>`)
    .join('');

  return `
    <div class="locale-switcher-wrap">
      <label class="sr-only" for="locale-switcher">${esc(t('locale.label'))}</label>
      <select id="locale-switcher" class="locale-select" aria-label="${esc(t('locale.label'))}">
        ${options}
      </select>
    </div>
  `;
}

function renderHeader(secondaryHtml = '') {
  const state = getState();
  const cartCount = state.cart.length;
  const badgeHtml = cartCount > 0
    ? `<span class="shopping_cart_badge" data-test="shopping-cart-badge">${cartCount}</span>`
    : '';

  return `
    <header class="header_container">
      <div class="primary_header">
        <div class="header_left">
          <button
            type="button"
            id="react-burger-menu-btn"
            class="bm-burger-button"
            aria-label="${esc(t('nav.openMenu'))}"
            aria-expanded="${state.menuOpen ? 'true' : 'false'}"
            aria-controls="sidebar-menu"
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
              <line x1="3" y1="6" x2="21" y2="6"/>
              <line x1="3" y1="12" x2="21" y2="12"/>
              <line x1="3" y1="18" x2="21" y2="18"/>
            </svg>
          </button>
        </div>
        <div class="header_label">
          <div class="app_logo">${esc(t('app.brand'))}</div>
        </div>
        <div class="header_right">
          ${renderLocaleSwitcher()}
          <a
            href="/cart.html"
            class="shopping_cart_link"
            data-test="shopping-cart-link"
            data-nav="/cart.html"
            aria-label="${esc(t('nav.cartLabel', { count: cartCount }))}"
          >
            <svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M7 18c-1.1 0-1.99.9-1.99 2S5.9 22 7 22s2-.9 2-2-.9-2-2-2zM1 2v2h2l3.6 7.59-1.35 2.45c-.16.28-.25.61-.25.96 0 1.1.9 2 2 2h12v-2H7.42c-.14 0-.25-.11-.25-.25l.03-.12.9-1.63h7.45c.75 0 1.41-.41 1.75-1.03l3.58-6.49A1 1 0 0 0 20 4H5.21l-.94-2H1zm16 16c-1.1 0-1.99.9-1.99 2s.89 2 1.99 2 2-.9 2-2-.9-2-2-2z"/>
            </svg>
            ${badgeHtml}
          </a>
        </div>
      </div>
      ${secondaryHtml}
    </header>
    <div class="bm-overlay${state.menuOpen ? ' is-open' : ''}" data-action="close-menu"></div>
    <nav
      id="sidebar-menu"
      class="bm-menu-wrap${state.menuOpen ? ' is-open' : ''}"
      aria-label="${esc(t('nav.sidebarLabel'))}"
      aria-hidden="${state.menuOpen ? 'false' : 'true'}"${state.menuOpen ? '' : ' inert'}
    >
      <div class="bm-menu-header">
        <button
          type="button"
          id="react-burger-cross-btn"
          class="bm-cross-button"
          aria-label="${esc(t('nav.closeMenu'))}"
        >
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
            <line x1="18" y1="6" x2="6" y2="18"/>
            <line x1="6" y1="6" x2="18" y2="18"/>
          </svg>
        </button>
      </div>
      <ul class="bm-item-list">
        <li><a id="inventory_sidebar_link" class="bm-item" href="/inventory.html" data-nav="/inventory.html">${esc(t('nav.allItems'))}</a></li>
        <li><a id="about_sidebar_link" class="bm-item" href="https://saucelabs.com/" target="_blank" rel="noopener noreferrer">${esc(t('nav.about'))}</a></li>
        <li><a id="logout_sidebar_link" class="bm-item" href="/" data-action="logout">${esc(t('nav.logout'))}</a></li>
        <li><a id="reset_sidebar_link" class="bm-item" href="#reset" data-action="reset-state">${esc(t('nav.resetAppState'))}</a></li>
      </ul>
    </nav>
  `;
}

function renderFooter() {
  return `
    <footer class="footer">
      <div class="footer_inner">
        <ul class="social" aria-label="Social links">
          <li class="social_item"><a href="https://twitter.com/saucelabs" target="_blank" rel="noopener noreferrer" aria-label="${esc(t('footer.social.twitter'))}">X</a></li>
          <li class="social_item"><a href="https://www.facebook.com/saucelabs" target="_blank" rel="noopener noreferrer" aria-label="${esc(t('footer.social.facebook'))}">f</a></li>
          <li class="social_item"><a href="https://www.linkedin.com/company/sauce-labs/" target="_blank" rel="noopener noreferrer" aria-label="${esc(t('footer.social.linkedin'))}">in</a></li>
        </ul>
        <div class="footer_copy" data-test="footer-copy">${esc(t('footer.copyright'))}</div>
      </div>
    </footer>
  `;
}

function renderLoginPage() {
  const state = getState();
  const errorMessage = state.loginErrorKey
    ? t(state.loginErrorKey, state.loginErrorParams)
    : '';

  return `
    <div class="login_container">
      <header class="login_logo">
        <h1 class="login_logo_text">${esc(t('login.title'))}</h1>
      </header>
      <main id="main-content" class="login_wrapper">
        <div class="login_wrapper-inner">
          <div class="form_column">
            <div class="login-box">
              <form id="login-form" novalidate>
                <div class="form_group">
                  <label class="sr-only" for="user-name">${esc(t('login.usernameLabel'))}</label>
                  <input
                    id="user-name"
                    name="user-name"
                    type="text"
                    class="input_error form_input${errorMessage ? ' error' : ''}"
                    placeholder="${esc(t('login.usernamePlaceholder'))}"
                    data-test="username"
                    autocomplete="username"
                    autocapitalize="none"
                    autocorrect="off"
                  >
                </div>
                <div class="form_group">
                  <label class="sr-only" for="password">${esc(t('login.passwordLabel'))}</label>
                  <input
                    id="password"
                    name="password"
                    type="password"
                    class="input_error form_input${errorMessage ? ' error' : ''}"
                    placeholder="${esc(t('login.passwordPlaceholder'))}"
                    data-test="password"
                    autocomplete="current-password"
                  >
                </div>
                <div class="error-message-container${errorMessage ? ' error' : ''}"${errorMessage ? ' role="alert" aria-live="polite"' : ''}>
                  ${errorMessage ? `
                    <h2 data-test="error">${esc(errorMessage)}</h2>
                    <button type="button" class="error-button" data-test="error-button" data-action="dismiss-login-error" aria-label="${esc(t('login.dismissError'))}">×</button>
                  ` : ''}
                </div>
                <button type="submit" id="login-button" name="login-button" class="submit-button btn_action" data-test="login-button">
                  ${esc(t('login.submit'))}
                </button>
              </form>
            </div>
          </div>
        </div>
        <section class="login_credentials_wrap" aria-label="${esc(t('login.acceptedUsernames'))}">
          <div class="login_credentials_wrap-inner">
            <div class="login_credentials">
              <h2>${esc(t('login.acceptedUsernames'))}</h2>
              <ul class="credentials_list">
                ${ACCEPTED_USERS.map((u) => `<li>${esc(u)}</li>`).join('')}
              </ul>
            </div>
            <div class="login_password">
              <h2>${esc(t('login.passwordHintTitle'))}</h2>
              <div>secret_sauce</div>
            </div>
          </div>
        </section>
      </main>
    </div>
  `;
}

function renderInventoryPage() {
  const state = getState();
  const sorted = sortProducts(PRODUCTS, state.sort, (p) => t(`product.${p.key}.name`));

  const secondaryHeader = `
    <div class="header_secondary_container">
      <h1 class="title" data-test="title">${esc(t('inventory.title'))}</h1>
      <div class="right_component">
        <label class="sr-only" for="product-sort">${esc(t('inventory.sortLabel'))}</label>
        <select id="product-sort" class="product_sort_container" data-test="product-sort-container" aria-label="${esc(t('inventory.sortLabel'))}">
          <option value="az"${state.sort === 'az' ? ' selected' : ''}>${esc(t('inventory.sort.az'))}</option>
          <option value="za"${state.sort === 'za' ? ' selected' : ''}>${esc(t('inventory.sort.za'))}</option>
          <option value="lohi"${state.sort === 'lohi' ? ' selected' : ''}>${esc(t('inventory.sort.lohi'))}</option>
          <option value="hilo"${state.sort === 'hilo' ? ' selected' : ''}>${esc(t('inventory.sort.hilo'))}</option>
        </select>
      </div>
    </div>
  `;

  const cardsHtml = sorted.map((product) => {
    const inCart = state.cart.includes(product.id);
    const name = t(`product.${product.key}.name`);
    const desc = t(`product.${product.key}.desc`);
    const btnTest = inCart ? `remove-${product.slug}` : `add-to-cart-${product.slug}`;
    const btnClass = inCart ? 'btn btn_secondary btn_small btn_inventory' : 'btn btn_primary btn_small btn_inventory';
    const btnText = inCart ? t('inventory.remove') : t('inventory.addToCart');

    return `
      <article class="inventory_item" data-test="inventory-item">
        <div class="inventory_item_img">
          <a href="/inventory-item.html?id=${product.id}" data-nav="/inventory-item.html?id=${product.id}" aria-label="${esc(name)}">
            <img class="inventory_item_img_el" src="${esc(product.image)}" alt="${esc(name)}">
          </a>
        </div>
        <div class="inventory_item_description">
          <div class="inventory_item_label">
            <a href="/inventory-item.html?id=${product.id}" class="inventory_item_name_link" data-nav="/inventory-item.html?id=${product.id}">
              <div class="inventory_item_name" data-test="inventory-item-name">${esc(name)}</div>
            </a>
            <div class="inventory_item_desc" data-test="inventory-item-desc">${esc(desc)}</div>
          </div>
          <div class="pricebar">
            <div class="inventory_item_price" data-test="inventory-item-price">${esc(formatCurrency(product.price))}</div>
            <button
              type="button"
              class="${btnClass}"
              data-test="${esc(btnTest)}"
              data-action="toggle-cart"
              data-product-id="${product.id}"
            >${esc(btnText)}</button>
          </div>
        </div>
      </article>
    `;
  }).join('');

  return `
    <div class="page_wrapper">
      ${renderHeader(secondaryHeader)}
      <main id="main-content" class="inventory_container">
        <div class="inventory_list" data-test="inventory-list">
          ${cardsHtml}
        </div>
      </main>
      ${renderFooter()}
    </div>
  `;
}

function renderProductDetailPage(search) {
  const params = new URLSearchParams(search);
  const product = getProductById(params.get('id'));
  const state = getState();

  const secondaryHeader = `
    <div class="header_secondary_container">
      <button
        type="button"
        id="back-to-products"
        class="btn btn_secondary back btn_large"
        data-test="back-to-products"
        data-nav="/inventory.html"
      >← ${esc(t('detail.backToProducts'))}</button>
    </div>
  `;

  if (!product) {
    return `
      <div class="page_wrapper">
        ${renderHeader(secondaryHeader)}
        <main id="main-content" class="inventory_details_container">
          <h1 class="inventory_details_name">${esc(t('detail.notFound'))}</h1>
        </main>
        ${renderFooter()}
      </div>
    `;
  }

  const inCart = state.cart.includes(product.id);
  const name = t(`product.${product.key}.name`);
  const desc = t(`product.${product.key}.desc`);

  return `
    <div class="page_wrapper">
      ${renderHeader(secondaryHeader)}
      <main id="main-content" class="inventory_details_container">
        <div class="inventory_details_card">
          <div class="inventory_details_img_container">
            <img class="inventory_details_img" src="${esc(product.image)}" alt="${esc(name)}">
          </div>
          <div class="inventory_details_desc_container">
            <h1 class="inventory_details_name" data-test="inventory-item-name">${esc(name)}</h1>
            <p class="inventory_details_desc" data-test="inventory-item-desc">${esc(desc)}</p>
            <div class="inventory_details_price" data-test="inventory-item-price">${esc(formatCurrency(product.price))}</div>
            <button
              type="button"
              class="btn ${inCart ? 'btn_secondary' : 'btn_primary'} btn_small btn_inventory"
              data-test="${inCart ? 'remove' : 'add-to-cart'}"
              data-action="toggle-cart"
              data-product-id="${product.id}"
            >${esc(inCart ? t('inventory.remove') : t('inventory.addToCart'))}</button>
          </div>
        </div>
      </main>
      ${renderFooter()}
    </div>
  `;
}

function renderCartPage() {
  const state = getState();
  const cartItems = state.cart.map(getProductById).filter(Boolean);

  const secondaryHeader = `
    <div class="header_secondary_container">
      <h1 class="title" data-test="title">${esc(t('cart.title'))}</h1>
    </div>
  `;

  const itemsHtml = cartItems.length === 0
    ? `<div class="cart_empty">${esc(t('cart.empty'))}</div>`
    : cartItems.map((product) => {
      const name = t(`product.${product.key}.name`);
      const desc = t(`product.${product.key}.desc`);
      return `
        <div class="cart_item" data-test="inventory-item">
          <div class="cart_quantity" data-test="item-quantity">1</div>
          <div class="cart_item_label">
            <a href="/inventory-item.html?id=${product.id}" class="inventory_item_name_link" data-nav="/inventory-item.html?id=${product.id}">
              <div class="inventory_item_name" data-test="inventory-item-name">${esc(name)}</div>
            </a>
            <div class="inventory_item_desc" data-test="inventory-item-desc">${esc(desc)}</div>
            <div class="item_pricebar">
              <div class="inventory_item_price" data-test="inventory-item-price">${esc(formatCurrency(product.price))}</div>
              <button
                type="button"
                class="btn btn_secondary btn_small cart_button"
                data-test="remove-${esc(product.slug)}"
                data-action="remove-from-cart"
                data-product-id="${product.id}"
              >${esc(t('inventory.remove'))}</button>
            </div>
          </div>
        </div>
      `;
    }).join('');

  return `
    <div class="page_wrapper">
      ${renderHeader(secondaryHeader)}
      <main id="main-content" class="cart_contents_container">
        <div class="cart_list" data-test="cart-list">
          <div class="cart_list_header">
            <div class="cart_quantity_label">${esc(t('cart.qtyHeader'))}</div>
            <div class="cart_desc_label">${esc(t('cart.descHeader'))}</div>
          </div>
          ${itemsHtml}
        </div>
        <div class="cart_footer">
          <button
            type="button"
            id="continue-shopping"
            class="btn btn_secondary back btn_medium"
            data-test="continue-shopping"
            data-nav="/inventory.html"
          >← ${esc(t('cart.continueShopping'))}</button>
          <button
            type="button"
            id="checkout"
            class="btn btn_action btn_medium checkout_button"
            data-test="checkout"
            data-nav="/checkout-step-one.html"
          >${esc(t('cart.checkout'))}</button>
        </div>
      </main>
      ${renderFooter()}
    </div>
  `;
}

function renderCheckoutStepOnePage() {
  const state = getState();
  const secondaryHeader = `
    <div class="header_secondary_container">
      <h1 class="title" data-test="title">${esc(t('checkout.stepOneTitle'))}</h1>
    </div>
  `;

  const errorMessage = checkoutErrorKey ? t(checkoutErrorKey) : '';

  return `
    <div class="page_wrapper">
      ${renderHeader(secondaryHeader)}
      <main id="main-content" class="checkout_info_container">
        <form id="checkout-step-one-form" novalidate>
          <div class="checkout_info">
            <div class="form_group">
              <label class="sr-only" for="first-name">${esc(t('checkout.firstNameLabel'))}</label>
              <input
                id="first-name"
                name="firstName"
                type="text"
                class="input_error form_input${checkoutErrorKey === 'checkout.error.firstNameRequired' ? ' error' : ''}"
                placeholder="${esc(t('checkout.firstNamePlaceholder'))}"
                value="${esc(state.checkout.firstName)}"
                data-test="firstName"
              >
            </div>
            <div class="form_group">
              <label class="sr-only" for="last-name">${esc(t('checkout.lastNameLabel'))}</label>
              <input
                id="last-name"
                name="lastName"
                type="text"
                class="input_error form_input${checkoutErrorKey === 'checkout.error.lastNameRequired' ? ' error' : ''}"
                placeholder="${esc(t('checkout.lastNamePlaceholder'))}"
                value="${esc(state.checkout.lastName)}"
                data-test="lastName"
              >
            </div>
            <div class="form_group">
              <label class="sr-only" for="postal-code">${esc(t('checkout.postalCodeLabel'))}</label>
              <input
                id="postal-code"
                name="postalCode"
                type="text"
                class="input_error form_input${checkoutErrorKey === 'checkout.error.postalCodeRequired' ? ' error' : ''}"
                placeholder="${esc(t('checkout.postalCodePlaceholder'))}"
                value="${esc(state.checkout.postalCode)}"
                data-test="postalCode"
              >
            </div>
            ${errorMessage ? `
              <div class="error-message-container error" role="alert" aria-live="polite">
                <h2 data-test="error">${esc(errorMessage)}</h2>
                <button type="button" class="error-button" data-test="error-button" data-action="dismiss-checkout-error" aria-label="${esc(t('login.dismissError'))}">×</button>
              </div>
            ` : ''}
          </div>
          <div class="checkout_buttons">
            <button
              type="button"
              id="cancel"
              class="btn btn_secondary back btn_medium cart_cancel_link"
              data-test="cancel"
              data-nav="/cart.html"
            >← ${esc(t('checkout.cancel'))}</button>
            <button
              type="submit"
              id="continue"
              class="submit-button btn btn_primary cart_button btn_action"
              data-test="continue"
            >${esc(t('checkout.continue'))}</button>
          </div>
        </form>
      </main>
      ${renderFooter()}
    </div>
  `;
}

function renderCheckoutStepTwoPage() {
  const state = getState();
  const cartItems = state.cart.map(getProductById).filter(Boolean);
  const itemSubtotal = cartItems.reduce((sum, item) => sum + item.price, 0);
  const tax = Math.round(itemSubtotal * 0.08 * 100) / 100;
  const total = Math.round((itemSubtotal + tax) * 100) / 100;

  const secondaryHeader = `
    <div class="header_secondary_container">
      <h1 class="title" data-test="title">${esc(t('checkout.stepTwoTitle'))}</h1>
    </div>
  `;

  const itemsHtml = cartItems.map((product) => {
    const name = t(`product.${product.key}.name`);
    const desc = t(`product.${product.key}.desc`);
    return `
      <div class="cart_item" data-test="inventory-item">
        <div class="cart_quantity" data-test="item-quantity">1</div>
        <div class="cart_item_label">
          <div class="inventory_item_name" data-test="inventory-item-name">${esc(name)}</div>
          <div class="inventory_item_desc" data-test="inventory-item-desc">${esc(desc)}</div>
          <div class="item_pricebar">
            <div class="inventory_item_price" data-test="inventory-item-price">${esc(formatCurrency(product.price))}</div>
          </div>
        </div>
      </div>
    `;
  }).join('');

  return `
    <div class="page_wrapper">
      ${renderHeader(secondaryHeader)}
      <main id="main-content" class="checkout_summary_container">
        <div class="cart_list" data-test="cart-list">
          <div class="cart_list_header">
            <div class="cart_quantity_label">${esc(t('cart.qtyHeader'))}</div>
            <div class="cart_desc_label">${esc(t('cart.descHeader'))}</div>
          </div>
          ${itemsHtml}
        </div>
        <div class="summary_info">
          <div class="summary_info_label">${esc(t('checkout.paymentInfoLabel'))}</div>
          <div class="summary_value_label" data-test="payment-info-value">${esc(t('checkout.paymentInfoValue'))}</div>
          <div class="summary_info_label">${esc(t('checkout.shippingInfoLabel'))}</div>
          <div class="summary_value_label" data-test="shipping-info-value">${esc(t('checkout.shippingInfoValue'))}</div>
          <div class="summary_info_label">${esc(t('checkout.priceTotalLabel'))}</div>
          <div class="summary_subtotal_label" data-test="subtotal-label">${esc(t('checkout.itemTotal', { amount: formatCurrency(itemSubtotal) }))}</div>
          <div class="summary_tax_label" data-test="tax-label">${esc(t('checkout.tax', { amount: formatCurrency(tax) }))}</div>
          <div class="summary_total_label" data-test="total-label">${esc(t('checkout.total', { amount: formatCurrency(total) }))}</div>
        </div>
        <div class="cart_footer">
          <button
            type="button"
            id="cancel"
            class="btn btn_secondary back btn_medium cart_cancel_link"
            data-test="cancel"
            data-nav="/inventory.html"
          >← ${esc(t('checkout.cancel'))}</button>
          <button
            type="button"
            id="finish"
            class="btn btn_action btn_medium cart_button"
            data-test="finish"
            data-action="finish-checkout"
          >${esc(t('checkout.finish'))}</button>
        </div>
      </main>
      ${renderFooter()}
    </div>
  `;
}

function renderCheckoutCompletePage() {
  const secondaryHeader = `
    <div class="header_secondary_container">
      <h1 class="title" data-test="title">${esc(t('checkout.completeTitle'))}</h1>
    </div>
  `;

  return `
    <div class="page_wrapper">
      ${renderHeader(secondaryHeader)}
      <main id="main-content" class="checkout_complete_container">
        <div class="pony_express_badge" aria-hidden="true">
          <svg width="72" height="72" viewBox="0 0 72 72" xmlns="http://www.w3.org/2000/svg">
            <circle cx="36" cy="36" r="34" fill="#3ddc91"/>
            <path d="M22 37l9 9 19-19" fill="none" stroke="#132322" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
        </div>
        <h2 class="complete-header" data-test="complete-header">${esc(t('checkout.completeHeader'))}</h2>
        <p class="complete-text" data-test="complete-text">${esc(t('checkout.completeText'))}</p>
        <button
          type="button"
          id="back-to-products"
          class="btn btn_primary btn_small"
          data-test="back-to-products"
          data-nav="/inventory.html"
        >${esc(t('checkout.backHome'))}</button>
      </main>
      ${renderFooter()}
    </div>
  `;
}

function render() {
  const root = document.getElementById('app');
  if (!root) return;

  const pathname = window.location.pathname || '/';
  const search = window.location.search || '';
  const state = getState();

  if (PROTECTED_ROUTES.has(pathname) && !state.user) {
    setAuthRequiredError(pathname);
    window.history.replaceState({}, '', '/');
    root.innerHTML = renderLoginPage();
    return;
  }

  let html = '';
  switch (pathname) {
    case '/':
    case '/index.html':
      html = renderLoginPage();
      break;
    case '/inventory.html':
      html = renderInventoryPage();
      break;
    case '/inventory-item.html':
      html = renderProductDetailPage(search);
      break;
    case '/cart.html':
      html = renderCartPage();
      break;
    case '/checkout-step-one.html':
      html = renderCheckoutStepOnePage();
      break;
    case '/checkout-step-two.html':
      html = renderCheckoutStepTwoPage();
      break;
    case '/checkout-complete.html':
      html = renderCheckoutCompletePage();
      break;
    default:
      html = state.user ? renderInventoryPage() : renderLoginPage();
      break;
  }

  root.innerHTML = html;
}

function attachGlobalListeners() {
  const root = document.getElementById('app');
  if (!root) return;

  root.addEventListener('submit', (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    event.preventDefault();

    if (form.id === 'login-form') {
      const username = form.elements.namedItem('user-name')?.value || '';
      const password = form.elements.namedItem('password')?.value || '';
      if (authenticate(username, password)) {
        navigate('/inventory.html');
      } else {
        render();
      }
      return;
    }

    if (form.id === 'checkout-step-one-form') {
      const firstName = form.elements.namedItem('firstName')?.value || '';
      const lastName = form.elements.namedItem('lastName')?.value || '';
      const postalCode = form.elements.namedItem('postalCode')?.value || '';
      if (!firstName.trim()) {
        checkoutErrorKey = 'checkout.error.firstNameRequired';
        render();
        return;
      }
      if (!lastName.trim()) {
        checkoutErrorKey = 'checkout.error.lastNameRequired';
        render();
        return;
      }
      if (!postalCode.trim()) {
        checkoutErrorKey = 'checkout.error.postalCodeRequired';
        render();
        return;
      }
      checkoutErrorKey = null;
      setCheckoutInfo({ firstName, lastName, postalCode });
      navigate('/checkout-step-two.html');
    }
  });

  root.addEventListener('change', async (event) => {
    const target = event.target;
    if (!(target instanceof HTMLSelectElement)) return;

    if (target.id === 'locale-switcher') {
      await setLocale(target.value);
      render();
      return;
    }

    if (target.id === 'product-sort') {
      setSort(target.value);
      render();
    }
  });

  root.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target.closest('[data-action], [data-nav], #react-burger-menu-btn, #react-burger-cross-btn') : null;
    if (!target) return;

    if (target.id === 'react-burger-menu-btn') {
      setMenuOpen(true);
      render();
      return;
    }

    if (target.id === 'react-burger-cross-btn' || target.dataset.action === 'close-menu') {
      setMenuOpen(false);
      render();
      return;
    }

    const action = target.dataset.action;
    if (action === 'dismiss-login-error') {
      clearLoginError();
      render();
      return;
    }
    if (action === 'dismiss-checkout-error') {
      checkoutErrorKey = null;
      render();
      return;
    }
    if (action === 'toggle-cart') {
      const id = Number(target.dataset.productId);
      if (getState().cart.includes(id)) {
        removeFromCart(id);
      } else {
        addToCart(id);
      }
      render();
      return;
    }
    if (action === 'remove-from-cart') {
      removeFromCart(Number(target.dataset.productId));
      render();
      return;
    }
    if (action === 'logout') {
      event.preventDefault();
      logout();
      navigate('/');
      return;
    }
    if (action === 'reset-state') {
      event.preventDefault();
      resetAppState();
      setMenuOpen(false);
      render();
      return;
    }
    if (action === 'finish-checkout') {
      clearCart();
      navigate('/checkout-complete.html');
      return;
    }

    const navTarget = target.dataset.nav;
    if (navTarget) {
      event.preventDefault();
      setMenuOpen(false);
      navigate(navTarget);
    }
  });

  window.addEventListener('popstate', () => {
    checkoutErrorKey = null;
    render();
  });
}

async function bootstrap() {
  await initI18n();
  attachGlobalListeners();
  render();
}

bootstrap();
