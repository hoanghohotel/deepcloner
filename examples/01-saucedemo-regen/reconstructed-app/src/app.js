import { initI18n, t } from "./i18n/index.js";
import { PRODUCTS } from "./data/products.js";
import {
  OPEN_MENU_SRCSET,
  OPEN_MENU_SRC,
  CLOSE_MENU_SRCSET,
  CLOSE_MENU_SRC,
  BACK_IMAGE_SRC,
  ERROR_XMARK_SVG,
  ERROR_CLOSE_SVG
} from "./data/observed_icons.js";

const VALID_USERS = new Set([
  "standard_user",
  "problem_user",
  "performance_glitch_user",
  "error_user",
  "visual_user"
]);

const state = {
  user: sessionStorage.getItem("dc_user") || "",
  cart: JSON.parse(sessionStorage.getItem("dc_cart") || "[]"),
  sort: sessionStorage.getItem("dc_sort") || "az",
  menuOpen: false,
  loginError: "",
  checkoutError: "",
  checkoutInfo: {
    firstName: "",
    lastName: "",
    postalCode: ""
  }
};

function saveSession() {
  if (state.user) {
    sessionStorage.setItem("dc_user", state.user);
  } else {
    sessionStorage.removeItem("dc_user");
  }
  sessionStorage.setItem("dc_cart", JSON.stringify(state.cart));
  sessionStorage.setItem("dc_sort", state.sort);
}

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function navigate(path) {
  window.history.pushState({}, "", path);
  render();
}

function getSortedProducts() {
  const list = [...PRODUCTS];
  if (state.sort === "az") {
    list.sort((a, b) => t(a.nameKey).localeCompare(t(b.nameKey)));
  } else if (state.sort === "za") {
    list.sort((a, b) => t(b.nameKey).localeCompare(t(a.nameKey)));
  } else if (state.sort === "lohi") {
    list.sort((a, b) => a.price - b.price);
  } else if (state.sort === "hilo") {
    list.sort((a, b) => b.price - a.price);
  }
  return list;
}

function toggleCart(productId) {
  const idx = state.cart.indexOf(productId);
  if (idx >= 0) {
    state.cart.splice(idx, 1);
  } else {
    state.cart.push(productId);
  }
  saveSession();
  render();
}

function renderHeader({ titleText = "", showSort = false, showBack = false } = {}) {
  const cartCount = state.cart.length;
  const badgeHtml = cartCount > 0 ? `<span class="shopping_cart_badge" data-test="shopping-cart-badge">${cartCount}</span>` : "";

  const menuWrapStyle = state.menuOpen
    ? "position: fixed; right: inherit; z-index: 1100; width: 300px; height: 100%; transition: 0.5s;"
    : "position: fixed; right: inherit; z-index: 1100; width: 300px; height: 100%; transform: translate3d(-100%, 0px, 0px); transition: 0.5s;";

  let secondaryRight = "";
  if (showSort) {
    const sortLabels = {
      az: t("inventory.sort.az"),
      za: t("inventory.sort.za"),
      lohi: t("inventory.sort.lohi"),
      hilo: t("inventory.sort.hilo")
    };
    secondaryRight = `
      <div class="right_component">
        <span class="select_container">
          <span class="active_option" data-test="active-option">${escapeHtml(sortLabels[state.sort] || sortLabels.az)}</span>
          <select class="product_sort_container" aria-label="${escapeHtml(t("inventory.sortAriaLabel"))}" data-test="product-sort-container">
            <option value="az" ${state.sort === "az" ? "selected" : ""}>${escapeHtml(t("inventory.sort.az"))}</option>
            <option value="za" ${state.sort === "za" ? "selected" : ""}>${escapeHtml(t("inventory.sort.za"))}</option>
            <option value="lohi" ${state.sort === "lohi" ? "selected" : ""}>${escapeHtml(t("inventory.sort.lohi"))}</option>
            <option value="hilo" ${state.sort === "hilo" ? "selected" : ""}>${escapeHtml(t("inventory.sort.hilo"))}</option>
          </select>
        </span>
      </div>`;
  }

  const secondaryLeft = showBack
    ? `<div class="left_component"><button class="btn btn_secondary back btn_large inventory_details_back_button" data-test="back-to-products" id="back-to-products" name="back-to-products"><img class="back-image" alt="" src="${BACK_IMAGE_SRC}">${escapeHtml(t("inventory.backToProducts"))}</button></div>`
    : `<span class="title" data-test="title">${escapeHtml(titleText)}</span>`;

  return `
    <header id="header_container" class="header_container" data-test="header-container">
      <div class="primary_header" data-test="primary-header">
        <div id="menu_button_container">
          <div>
            <div>
              <div>
                <div class="bm-burger-button" style="z-index: 1000;">
                  <button type="button" id="react-burger-menu-btn" style="position: absolute; left: 0px; top: 0px; z-index: 1; width: 100%; height: 100%; margin: 0px; padding: 0px; border: none; font-size: 0px; background: none; cursor: pointer;">${escapeHtml(t("header.openMenu"))}</button>
                  <img class="bm-icon" alt="${escapeHtml(t("header.openMenu"))}" data-test="open-menu" srcset="${OPEN_MENU_SRCSET}" src="${OPEN_MENU_SRC}" style="width: 100%; height: 100%;">
                </div>
              </div>
              <div id="" class="bm-menu-wrap" aria-hidden="${state.menuOpen ? "false" : "true"}" style="${menuWrapStyle}">
                <div class="bm-menu" style="height: 100%; box-sizing: border-box; overflow: auto;">
                  <nav class="bm-item-list" style="height: 100%;">
                    <a id="inventory_sidebar_link" class="bm-item menu-item" href="#" data-test="inventory-sidebar-link" role="button" style="display: block;">${escapeHtml(t("menu.allItems"))}</a>
                    <a id="dynamic_catalog_sidebar_link" class="bm-item menu-item" href="#" data-test="dynamic-catalog-sidebar-link" role="button" aria-expanded="false" aria-controls="dynamic_catalog_submenu" style="display: block;">${escapeHtml(t("menu.dynamicCatalog"))}<span class="submenu-chevron" aria-hidden="true"></span></a>
                    <a id="about_sidebar_link" class="bm-item menu-item" href="https://saucelabs.com/" data-test="about-sidebar-link" style="display: block;">${escapeHtml(t("menu.about"))}</a>
                    <a id="logout_sidebar_link" class="bm-item menu-item" href="#" data-test="logout-sidebar-link" role="button" style="display: block;">${escapeHtml(t("menu.logout"))}</a>
                    <a id="reset_sidebar_link" class="bm-item menu-item" href="#" data-test="reset-sidebar-link" role="button" style="display: block;">${escapeHtml(t("menu.reset"))}</a>
                  </nav>
                </div>
                <div>
                  <div class="bm-cross-button" style="position: absolute; width: 24px; height: 24px; right: 8px; top: 8px;">
                    <button type="button" id="react-burger-cross-btn" style="position: absolute; left: 0px; top: 0px; z-index: 1; width: 100%; height: 100%; margin: 0px; padding: 0px; border: none; font-size: 0px; background: none; cursor: pointer;">${escapeHtml(t("header.closeMenu"))}</button>
                    <img class="bm-cross" alt="${escapeHtml(t("header.closeMenu"))}" data-test="close-menu" srcset="${CLOSE_MENU_SRCSET}" src="${CLOSE_MENU_SRC}" style="width: 100%; height: 100%;">
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="header_label">
          <div class="app_logo">${escapeHtml(t("header.brand"))}</div>
        </div>
        <div id="shopping_cart_container" class="shopping_cart_container">
          <a class="shopping_cart_link" data-test="shopping-cart-link">${badgeHtml}</a>
        </div>
      </div>
      <div class="header_secondary_container" data-test="secondary-header">
        ${secondaryLeft}
        ${secondaryRight}
      </div>
    </header>
  `;
}

function renderFooter() {
  return `
    <footer class="footer" data-test="footer">
      <ul class="social">
        <li class="social_x"><a href="https://x.com/saucelabs" target="_blank" rel="noreferrer" data-test="social-x">${escapeHtml(t("footer.socialX"))}</a></li>
        <li class="social_facebook"><a href="https://www.facebook.com/saucelabs" target="_blank" rel="noreferrer" data-test="social-facebook">${escapeHtml(t("footer.socialFacebook"))}</a></li>
        <li class="social_linkedin"><a href="https://www.linkedin.com/company/sauce-labs/" target="_blank" rel="noreferrer" data-test="social-linkedin">${escapeHtml(t("footer.socialLinkedin"))}</a></li>
      </ul>
      <div class="footer_copy" data-test="footer-copy">${escapeHtml(t("footer.copy"))}</div>
    </footer>
  `;
}

function renderLogin() {
  const errClass = state.loginError ? "error" : "";
  const errBox = state.loginError
    ? `<div class="error-message-container error"><h3 data-test="error" role="alert"><button type="button" class="error-button" data-test="error-button">${ERROR_CLOSE_SVG}</button>${escapeHtml(state.loginError)}</h3></div>`
    : `<div class="error-message-container"></div>`;

  return `
    <div class="login_container">
      <div class="login_logo" role="banner"><h1 style="margin:0;font:inherit">${escapeHtml(t("login.logo"))}</h1></div>
      <div class="login_wrapper" data-test="login-container" role="main">
        <div class="login_wrapper-inner">
          <div id="login_button_container" class="form_column">
            <div class="login-box">
              <form id="login-form" aria-label="Login">
                <div class="form_group">
                  <input class="input_error form_input ${errClass}" placeholder="${escapeHtml(t("login.usernamePlaceholder"))}" aria-label="${escapeHtml(t("login.usernamePlaceholder"))}" data-test="username" id="user-name" autocorrect="off" autocapitalize="none" type="text" value="" name="user-name">
                  ${state.loginError ? ERROR_XMARK_SVG : ""}
                </div>
                <div class="form_group">
                  <input class="input_error form_input ${errClass}" placeholder="${escapeHtml(t("login.passwordPlaceholder"))}" aria-label="${escapeHtml(t("login.passwordPlaceholder"))}" data-test="password" id="password" autocorrect="off" autocapitalize="none" type="password" value="" name="password">
                  ${state.loginError ? ERROR_XMARK_SVG : ""}
                </div>
                ${errBox}
                <input class="submit-button btn_action" data-test="login-button" id="login-button" type="submit" value="${escapeHtml(t("login.submit"))}" name="login-button">
              </form>
            </div>
          </div>
        </div>
        <div class="login_credentials_wrap" data-test="login-credentials-container">
          <div class="login_credentials_wrap-inner">
            <div id="login_credentials" class="login_credentials" data-test="login-credentials">
              <h2 style="font-size:16px;line-height:20px;margin:1.33em 0;font-weight:700">${escapeHtml(t("login.acceptedUsernamesHeading"))}</h2>standard_user<br>locked_out_user<br>problem_user<br>performance_glitch_user<br>error_user<br>visual_user<br>
            </div>
            <div class="login_password" data-test="login-password">
              <h2 style="font-size:16px;line-height:20px;margin:1.33em 0;font-weight:700">${escapeHtml(t("login.passwordHeading"))}</h2>${escapeHtml(t("login.passwordValue"))}
            </div>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderInventory() {
  const itemsHtml = getSortedProducts()
    .map((p) => {
      const inCart = state.cart.includes(p.id);
      const btnClass = inCart ? "btn btn_secondary btn_small btn_inventory" : "btn btn_primary btn_small btn_inventory";
      const btnTest = inCart ? `remove-${p.slug}` : `add-to-cart-${p.slug}`;
      const btnText = inCart ? t("inventory.remove") : t("inventory.addToCart");
      return `
        <div class="inventory_item" data-test="inventory-item">
          <div class="inventory_item_img">
            <a href="#" id="item_${p.id}_img_link" data-test="item-${p.id}-img-link" data-item-id="${p.id}">
              <img alt="${escapeHtml(t(p.nameKey))}" class="inventory_item_img" data-test="inventory-item-${p.slug}-img" src="${p.image}">
            </a>
          </div>
          <div class="inventory_item_description" data-test="inventory-item-description">
            <div class="inventory_item_label">
              <a href="#" id="item_${p.id}_title_link" data-test="item-${p.id}-title-link" data-item-id="${p.id}">
                <div class="inventory_item_name" data-test="inventory-item-name">${escapeHtml(t(p.nameKey))}</div>
              </a>
              <div class="inventory_item_desc" data-test="inventory-item-desc">${escapeHtml(t(p.descKey))}</div>
            </div>
            <div class="pricebar">
              <div class="inventory_item_price" data-test="inventory-item-price">$${p.price.toFixed(2)}</div>
              <button class="${btnClass}" data-test="${btnTest}" id="${btnTest}" name="${btnTest}" data-product-id="${p.id}">${escapeHtml(btnText)}</button>
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  return `
    <div id="page_wrapper" class="page_wrapper">
      <div id="contents_wrapper">
        ${renderHeader({ titleText: t("inventory.title"), showSort: true })}
        <div id="inventory_container" data-test="inventory-container" role="main">
          <div>
            <div id="inventory_container" class="inventory_container">
              <div class="inventory_list" data-test="inventory-list">
                ${itemsHtml}
              </div>
            </div>
          </div>
        </div>
      </div>
      ${renderFooter()}
    </div>
  `;
}

function renderItemDetail(itemId) {
  const p = PRODUCTS.find((x) => x.id === itemId) || PRODUCTS[0];
  const inCart = state.cart.includes(p.id);
  const btnClass = inCart ? "btn btn_secondary btn_small btn_inventory" : "btn btn_primary btn_small btn_inventory";
  const btnTest = inCart ? "remove" : "add-to-cart";
  const btnText = inCart ? t("inventory.remove") : t("inventory.addToCart");

  return `
    <div id="page_wrapper">
      <div id="contents_wrapper">
        ${renderHeader({ showBack: true })}
        <div id="inventory_item_container" class="inventory_item_container" data-test="inventory-item-container" role="main">
          <div class="inventory_details">
            <div class="inventory_details_container">
              <div class="inventory_details_img_container">
                <img alt="${escapeHtml(t(p.nameKey))}" class="inventory_details_img" data-test="item-${p.slug}-img" src="${p.image}">
              </div>
              <div class="inventory_details_desc_container">
                <div class="inventory_details_name large_size" data-test="inventory-item-name">${escapeHtml(t(p.nameKey))}</div>
                <div class="inventory_details_desc large_size" data-test="inventory-item-desc">${escapeHtml(t(p.descKey))}</div>
                <div class="inventory_details_price" data-test="inventory-item-price">$${p.price.toFixed(2)}</div>
                <button class="${btnClass}" data-test="${btnTest}" id="${btnTest}" name="${btnTest}" data-product-id="${p.id}">${escapeHtml(btnText)}</button>
              </div>
            </div>
          </div>
        </div>
      </div>
      ${renderFooter()}
    </div>
  `;
}

function renderCart() {
  const cartItemsHtml = state.cart
    .map((id) => PRODUCTS.find((p) => p.id === id))
    .filter(Boolean)
    .map((p) => {
      const btnTest = `remove-${p.slug}`;
      return `
        <div class="cart_item" data-test="inventory-item">
          <div class="cart_quantity" data-test="item-quantity">1</div>
          <div class="cart_item_label">
            <a href="#" id="item_${p.id}_title_link" data-test="item-${p.id}-title-link" data-item-id="${p.id}">
              <div class="inventory_item_name" data-test="inventory-item-name">${escapeHtml(t(p.nameKey))}</div>
            </a>
            <div class="inventory_item_desc" data-test="inventory-item-desc">${escapeHtml(t(p.descKey))}</div>
            <div class="item_pricebar">
              <div class="inventory_item_price" data-test="inventory-item-price">$${p.price.toFixed(2)}</div>
              <button class="btn btn_secondary btn_small cart_button" data-test="${btnTest}" id="${btnTest}" name="${btnTest}" data-product-id="${p.id}">${escapeHtml(t("inventory.remove"))}</button>
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  return `
    <div id="page_wrapper" class="page_wrapper">
      <div id="contents_wrapper">
        ${renderHeader({ titleText: t("cart.title") })}
        <div id="cart_contents_container" class="cart_contents_container" data-test="cart-contents-container" role="main">
          <div>
            <div class="cart_list" data-test="cart-list">
              <div class="cart_quantity_label" data-test="cart-quantity-label">${escapeHtml(t("cart.qtyLabel"))}</div>
              <div class="cart_desc_label" data-test="cart-desc-label">${escapeHtml(t("cart.descLabel"))}</div>
              ${cartItemsHtml}
            </div>
            <div class="cart_footer">
              <button class="btn btn_secondary back btn_medium" data-test="continue-shopping" id="continue-shopping" name="continue-shopping"><img class="back-image" alt="" src="${BACK_IMAGE_SRC}">${escapeHtml(t("cart.continueShopping"))}</button>
              <button class="btn btn_action btn_medium checkout_button" data-test="checkout" id="checkout" name="checkout">${escapeHtml(t("cart.checkout"))}</button>
            </div>
          </div>
        </div>
      </div>
      ${renderFooter()}
    </div>
  `;
}

function renderCheckoutOne() {
  const errClass = state.checkoutError ? "error" : "";
  const errBox = state.checkoutError
    ? `<div class="error-message-container error"><h3 data-test="error" role="alert"><button type="button" class="error-button" data-test="error-button">${ERROR_CLOSE_SVG}</button>${escapeHtml(state.checkoutError)}</h3></div>`
    : `<div class="error-message-container"></div>`;

  return `
    <div id="page_wrapper" class="page_wrapper">
      <div id="contents_wrapper">
        ${renderHeader({ titleText: t("checkout1.title") })}
        <div id="checkout_info_container" class="checkout_info_container" data-test="checkout-info-container" role="main">
          <div class="checkout_info_wrapper">
            <form id="checkout-one-form" aria-label="Checkout information">
              <div class="checkout_info">
                <div class="form_group">
                  <input class="input_error form_input ${errClass}" placeholder="${escapeHtml(t("checkout1.firstName"))}" aria-label="${escapeHtml(t("checkout1.firstName"))}" data-test="firstName" id="first-name" autocorrect="off" autocapitalize="none" type="text" value="${escapeHtml(state.checkoutInfo.firstName)}" name="firstName">
                </div>
                <div class="form_group">
                  <input class="input_error form_input ${errClass}" placeholder="${escapeHtml(t("checkout1.lastName"))}" aria-label="${escapeHtml(t("checkout1.lastName"))}" data-test="lastName" id="last-name" autocorrect="off" autocapitalize="none" type="text" value="${escapeHtml(state.checkoutInfo.lastName)}" name="lastName">
                </div>
                <div class="form_group">
                  <input class="input_error form_input ${errClass}" placeholder="${escapeHtml(t("checkout1.postalCode"))}" aria-label="${escapeHtml(t("checkout1.postalCode"))}" data-test="postalCode" id="postal-code" autocorrect="off" autocapitalize="none" type="text" value="${escapeHtml(state.checkoutInfo.postalCode)}" name="postalCode">
                </div>
                ${errBox}
              </div>
              <div class="checkout_buttons">
                <button type="button" class="btn btn_secondary back btn_medium cart_cancel_link" data-test="cancel" id="cancel" name="cancel"><img class="back-image" alt="" src="${BACK_IMAGE_SRC}">${escapeHtml(t("checkout1.cancel"))}</button>
                <input class="submit-button btn btn_primary cart_button btn_action" data-test="continue" id="continue" type="submit" value="${escapeHtml(t("checkout1.continue"))}" name="continue">
              </div>
            </form>
          </div>
        </div>
      </div>
      ${renderFooter()}
    </div>
  `;
}

function renderCheckoutTwo() {
  const items = state.cart.map((id) => PRODUCTS.find((p) => p.id === id)).filter(Boolean);
  const subtotal = items.reduce((sum, p) => sum + p.price, 0);
  const tax = Math.round(subtotal * 0.08 * 100) / 100;
  const total = subtotal + tax;

  const itemsHtml = items
    .map((p) => `
      <div class="cart_item" data-test="inventory-item">
        <div class="cart_quantity" data-test="item-quantity">1</div>
        <div class="cart_item_label">
          <a href="#" id="item_${p.id}_title_link" data-test="item-${p.id}-title-link" data-item-id="${p.id}">
            <div class="inventory_item_name" data-test="inventory-item-name">${escapeHtml(t(p.nameKey))}</div>
          </a>
          <div class="inventory_item_desc" data-test="inventory-item-desc">${escapeHtml(t(p.descKey))}</div>
          <div class="item_pricebar">
            <div class="inventory_item_price" data-test="inventory-item-price">$${p.price.toFixed(2)}</div>
          </div>
        </div>
      </div>
    `)
    .join("");

  return `
    <div id="page_wrapper" class="page_wrapper">
      <div id="contents_wrapper">
        ${renderHeader({ titleText: t("checkout2.title") })}
        <div id="checkout_summary_container" class="checkout_summary_container" data-test="checkout-summary-container" role="main">
          <div>
            <div class="cart_list" data-test="cart-list">
              <div class="cart_quantity_label" data-test="cart-quantity-label">${escapeHtml(t("cart.qtyLabel"))}</div>
              <div class="cart_desc_label" data-test="cart-desc-label">${escapeHtml(t("cart.descLabel"))}</div>
              ${itemsHtml}
            </div>
            <div class="summary_info">
              <div class="summary_info_label" data-test="payment-info-label">${escapeHtml(t("checkout2.paymentInfoLabel"))}</div>
              <div class="summary_value_label" data-test="payment-info-value">${escapeHtml(t("checkout2.paymentInfoValue"))}</div>
              <div class="summary_info_label" data-test="shipping-info-label">${escapeHtml(t("checkout2.shippingInfoLabel"))}</div>
              <div class="summary_value_label" data-test="shipping-info-value">${escapeHtml(t("checkout2.shippingInfoValue"))}</div>
              <div class="summary_info_label" data-test="total-info-label">${escapeHtml(t("checkout2.totalInfoLabel"))}</div>
              <div class="summary_subtotal_label" data-test="subtotal-label">${escapeHtml(t("checkout2.itemTotal", { amount: subtotal.toFixed(2) }))}</div>
              <div class="summary_tax_label" data-test="tax-label">${escapeHtml(t("checkout2.tax", { amount: tax.toFixed(2) }))}</div>
              <div class="summary_total_label" data-test="total-label">${escapeHtml(t("checkout2.total", { amount: total.toFixed(2) }))}</div>
              <div class="cart_footer">
                <button class="btn btn_secondary back btn_medium cart_cancel_link" data-test="cancel" id="cancel" name="cancel"><img class="back-image" alt="" src="${BACK_IMAGE_SRC}">${escapeHtml(t("checkout1.cancel"))}</button>
                <button class="btn btn_action btn_medium cart_button" data-test="finish" id="finish" name="finish">${escapeHtml(t("checkout2.finish"))}</button>
              </div>
            </div>
          </div>
        </div>
      </div>
      ${renderFooter()}
    </div>
  `;
}

function renderCheckoutComplete() {
  return `
    <div id="page_wrapper" class="page_wrapper">
      <div id="contents_wrapper">
        ${renderHeader({ titleText: t("checkoutComplete.title") })}
        <div id="checkout_complete_container" class="checkout_complete_container" data-test="checkout-complete-container" role="main">
          <h2 class="complete-header" data-test="complete-header">${escapeHtml(t("checkoutComplete.header"))}</h2>
          <div class="complete-text" data-test="complete-text">${escapeHtml(t("checkoutComplete.text"))}</div>
          <button class="btn btn_primary btn_small" data-test="back-to-products" id="back-to-products" name="back-to-products">${escapeHtml(t("checkoutComplete.backHome"))}</button>
        </div>
      </div>
      ${renderFooter()}
    </div>
  `;
}

function bindEvents(path) {
  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    loginForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const username = document.getElementById("user-name").value.trim();
      const password = document.getElementById("password").value;
      if (!username) {
        state.loginError = t("login.error.usernameRequired");
        render();
        return;
      }
      if (!password) {
        state.loginError = t("login.error.passwordRequired");
        render();
        return;
      }
      if (username === "locked_out_user" && password === "secret_sauce") {
        state.loginError = t("login.error.lockedOut");
        render();
        return;
      }
      if (VALID_USERS.has(username) && password === "secret_sauce") {
        state.user = username;
        state.loginError = "";
        saveSession();
        navigate("/inventory.html");
        return;
      }
      state.loginError = t("login.error.invalid");
      render();
    });
  }

  document.querySelector('[data-test="error-button"]')?.addEventListener("click", () => {
    state.loginError = "";
    state.checkoutError = "";
    render();
  });

  document.getElementById("react-burger-menu-btn")?.addEventListener("click", () => {
    state.menuOpen = true;
    render();
  });

  document.getElementById("react-burger-cross-btn")?.addEventListener("click", () => {
    state.menuOpen = false;
    render();
  });

  document.getElementById("inventory_sidebar_link")?.addEventListener("click", (e) => {
    e.preventDefault();
    state.menuOpen = false;
    navigate("/inventory.html");
  });

  document.getElementById("logout_sidebar_link")?.addEventListener("click", (e) => {
    e.preventDefault();
    state.user = "";
    state.menuOpen = false;
    state.loginError = "";
    saveSession();
    navigate("/");
  });

  document.getElementById("reset_sidebar_link")?.addEventListener("click", (e) => {
    e.preventDefault();
    state.cart = [];
    saveSession();
    render();
  });

  document.querySelector('[data-test="shopping-cart-link"]')?.addEventListener("click", (e) => {
    e.preventDefault();
    navigate("/cart.html");
  });

  document.querySelector('[data-test="product-sort-container"]')?.addEventListener("change", (e) => {
    state.sort = e.target.value;
    saveSession();
    render();
  });

  document.querySelectorAll("[data-product-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      toggleCart(Number(btn.getAttribute("data-product-id")));
    });
  });

  document.querySelectorAll("[data-item-id]").forEach((link) => {
    link.addEventListener("click", (e) => {
      e.preventDefault();
      navigate(`/inventory-item.html?id=${link.getAttribute("data-item-id")}`);
    });
  });

  document.getElementById("back-to-products")?.addEventListener("click", () => {
    navigate("/inventory.html");
  });

  document.getElementById("continue-shopping")?.addEventListener("click", () => {
    navigate("/inventory.html");
  });

  document.getElementById("checkout")?.addEventListener("click", () => {
    state.checkoutError = "";
    navigate("/checkout-step-one.html");
  });

  const checkoutForm = document.getElementById("checkout-one-form");
  if (checkoutForm) {
    checkoutForm.addEventListener("submit", (e) => {
      e.preventDefault();
      const firstName = document.getElementById("first-name").value.trim();
      const lastName = document.getElementById("last-name").value.trim();
      const postalCode = document.getElementById("postal-code").value.trim();
      state.checkoutInfo = { firstName, lastName, postalCode };
      if (!firstName) {
        state.checkoutError = t("checkout1.error.firstName");
        render();
        return;
      }
      if (!lastName) {
        state.checkoutError = t("checkout1.error.lastName");
        render();
        return;
      }
      if (!postalCode) {
        state.checkoutError = t("checkout1.error.postalCode");
        render();
        return;
      }
      state.checkoutError = "";
      navigate("/checkout-step-two.html");
    });
  }

  document.getElementById("cancel")?.addEventListener("click", () => {
    if (path === "/checkout-step-one.html") {
      navigate("/cart.html");
    } else {
      navigate("/inventory.html");
    }
  });

  document.getElementById("finish")?.addEventListener("click", () => {
    state.cart = [];
    saveSession();
    navigate("/checkout-complete.html");
  });
}

function render() {
  const root = document.getElementById("root");
  const path = window.location.pathname || "/";
  document.title = t("app.title");

  if (!state.user && path !== "/" && path !== "/index.html") {
    window.history.replaceState({}, "", "/");
  }

  const activePath = window.location.pathname || "/";
  if (!state.user || activePath === "/" || activePath === "/index.html") {
    root.innerHTML = renderLogin();
  } else if (activePath === "/inventory.html") {
    root.innerHTML = renderInventory();
  } else if (activePath === "/inventory-item.html") {
    const params = new URLSearchParams(window.location.search);
    root.innerHTML = renderItemDetail(Number(params.get("id") || "4"));
  } else if (activePath === "/cart.html") {
    root.innerHTML = renderCart();
  } else if (activePath === "/checkout-step-one.html") {
    root.innerHTML = renderCheckoutOne();
  } else if (activePath === "/checkout-step-two.html") {
    root.innerHTML = renderCheckoutTwo();
  } else if (activePath === "/checkout-complete.html") {
    root.innerHTML = renderCheckoutComplete();
  } else {
    root.innerHTML = renderInventory();
  }

  bindEvents(activePath);
}

window.addEventListener("popstate", render);

initI18n().then(() => {
  render();
});
