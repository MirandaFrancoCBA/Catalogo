"use strict";

const core = window.CatalogCore;
const byId = id => document.getElementById(id);
let products = [];
let cart = [];
let catalogMode = "retail";
const modeCarts = { retail: null, wholesale: null };
let catalogReady = false;
let activeProduct = null;
let imageIndex = 0;
let toastTimer;
let previousFocus;

function stored(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}

function cartKey(mode) {
  return mode === "wholesale" ? "carrito-mayorista" : "carrito";
}

function persistCart() {
  modeCarts[catalogMode] = cart;
  try { localStorage.setItem(cartKey(catalogMode), JSON.stringify(cart)); }
  catch { /* The current session still works if storage is unavailable. */ }
}

function switchMode(mode) {
  if (!["retail", "wholesale"].includes(mode)) return;
  if (catalogReady && mode !== catalogMode) persistCart();
  catalogMode = mode;
  try { localStorage.setItem("catalog_mode", JSON.stringify(mode)); } catch {}
  const wholesale = mode === "wholesale";
  document.querySelectorAll("[data-mode-choice]").forEach(control => {
    control.setAttribute("aria-pressed", String(control.dataset.modeChoice === mode));
  });
  byId("mode-note").textContent = wholesale
    ? "Precios mayoristas por unidad cuando estén definidos. Consultá cantidades y condiciones."
    : "Precios minoristas por unidad.";
  byId("cart-title").textContent = wholesale ? "Mi consulta mayorista" : "Mi consulta minorista";
  byId("carrito-lateral").setAttribute("aria-label", byId("cart-title").textContent);
  if (catalogReady) {
    cart = core.restoreCart(modeCarts[mode] ?? stored(cartKey(mode), []), products, mode);
    persistCart();
    // A price range entered in one mode should not hide products in the other.
    byId("filtro-min").value = "";
    byId("filtro-max").value = "";
    renderCart();
    applyFilters();
  }
}

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function button(text, action, className, label) {
  const element = node("button", text, className);
  element.type = "button";
  if (label) element.setAttribute("aria-label", label);
  element.addEventListener("click", action);
  return element;
}

function titleCase(value) {
  return String(value).replaceAll("_", " ").replace(/^./, char => char.toUpperCase());
}

function showToast(message) {
  const toast = byId("toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2000);
}

function quantityInput(value, label) {
  const input = node("input", null, "quantity-input");
  input.type = "number";
  input.min = "1";
  input.max = String(core.MAX_QUANTITY);
  input.step = "1";
  input.required = true;
  input.inputMode = "numeric";
  input.value = String(value);
  input.setAttribute("aria-label", label);
  return input;
}

function validQuantity(input) {
  return input.checkValidity() && Number.isSafeInteger(input.valueAsNumber);
}

function renderCart() {
  const container = byId("carrito-items");
  container.replaceChildren();
  if (!cart.length) container.append(node("p", "Tu lista de consulta está vacía.", "empty"));
  cart.forEach(item => {
    const row = node("div", null, "carrito-item");
    const top = node("div", null, "carrito-top");
    const remove = () => updateCart(cart.filter(p => !(p.id === item.id && p.key === item.key)));
    top.append(node("strong", item.name), button("×", remove, "cart-remove", `Quitar ${item.name}, ${item.variant}`));
    const bottom = node("div", null, "carrito-bottom");
    const quantity = node("div", null, "cantidad-control");
    const input = quantityInput(item.quantity, `Cantidad de ${item.name}, ${item.variant}`);
    const lineTotal = node("strong", core.formatPrice(item.price == null ? null : item.price * item.quantity));
    input.addEventListener("change", () => {
      const current = cart.find(p => p.id === item.id && p.key === item.key);
      if (!current) return;
      if (!validQuantity(input)) {
        input.value = String(current.quantity);
        showToast(`Ingresá una cantidad entre 1 y ${core.MAX_QUANTITY}`);
        return;
      }
      cart = core.setQuantity(cart, item.id, item.key, input.valueAsNumber);
      persistCart();
      lineTotal.textContent = core.formatPrice(item.price == null ? null : item.price * input.valueAsNumber);
      renderCartSummary();
    });
    input.addEventListener("keydown", event => {
      if (event.key === "Enter") { event.preventDefault(); input.blur(); }
    });
    quantity.append(
      button("−", () => updateCart(core.changeQuantity(cart, item.id, item.key, -1)), "", "Restar una unidad"),
      input,
      button("+", () => updateCart(core.changeQuantity(cart, item.id, item.key, 1)), "", "Sumar una unidad")
    );
    bottom.append(quantity, lineTotal);
    row.append(top, node("small", item.variant), bottom);
    container.append(row);
  });
  renderCartSummary();
}

function renderCartSummary() {
  const total = core.subtotal(cart);
  byId("total-label").textContent = total == null ? "Total pendiente" : "Total estimado";
  byId("total").textContent = core.formatPrice(total);
  const count = cart.reduce((n, item) => n + item.quantity, 0);
  byId("cart-count").textContent = count;
  byId("btn-cotizar").disabled = !catalogReady || !cart.length;
}

function updateCart(next) {
  cart = next;
  persistCart();
  renderCart();
}

function addToCart(product, key, quantity = 1) {
  const previous = cart.find(item => item.id === product.id && item.key === key)?.quantity || 0;
  const added = Math.min(quantity, core.MAX_QUANTITY - previous);
  if (added <= 0) {
    showToast(`Máximo ${core.MAX_QUANTITY} unidades por variante`);
    return false;
  }
  updateCart(core.add(cart, products, product.id, key, added, catalogMode));
  showToast(added < quantity ? `Se agregaron ${added} unidades (máximo ${core.MAX_QUANTITY})` :
    added === 1 ? "Producto agregado a tu consulta" : `${added} unidades agregadas a tu consulta`);
  return true;
}

function updateOverlay() {
  const open = Boolean(activeProduct) || byId("carrito-lateral").classList.contains("open");
  document.body.classList.toggle("overlay-open", open);
  document.querySelectorAll(".site-header, #main-content, .site-footer").forEach(element => { element.inert = open; });
}

function toggleCart(open) {
  if (open && activeProduct) closeProduct();
  const panel = byId("carrito-lateral");
  panel.classList.toggle("open", open);
  panel.inert = !open;
  panel.setAttribute("aria-hidden", String(!open));
  byId("cart-backdrop").hidden = !open;
  updateOverlay();
  byId("btn-carrito-toggle").setAttribute("aria-expanded", String(open));
  if (open) byId("btn-carrito-cerrar").focus();
  else byId("btn-carrito-toggle").focus();
}

function submitQuote(event) {
  event.preventDefault();
  if (!catalogReady || !cart.length) return;
  const url = core.quoteUrl(cart, {
    name: byId("nombre").value,
    note: byId("nota").value,
    payment: byId("metodo-pago").value,
    mode: catalogMode
  }, document.querySelector('meta[name="site-whatsapp"]')?.content);
  window.open(url, "_blank", "noopener,noreferrer");
  showToast("Revisá y enviá tu consulta en WhatsApp");
}

function readFilters() {
  return {
    query: byId("buscador").value, category: byId("filtro-categoria").value,
    type: byId("filtro-tipo").value, finish: byId("filtro-estado").value,
    collection: byId("filtro-coleccion").value, featured: byId("filtro-destacados").value === "featured",
    mode: catalogMode, min: byId("filtro-min").value, max: byId("filtro-max").value, sort: byId("filtro-orden").value
  };
}

function productDetails(product) {
  const sizes = core.options(product).map(option => option.size_cm).filter(Number.isFinite);
  const finishes = new Set(core.options(product).map(o => o.finish).filter(Boolean));
  const parts = [];
  if (sizes.length) {
    const min = Math.min(...sizes), max = Math.max(...sizes);
    parts.push(min === max ? `${min} cm` : `${min}–${max} cm`);
  }
  if (finishes.has("Crudo") && finishes.has("Pintado")) parts.push("Crudo o pintado");
  else if (finishes.size === 1) parts.push([...finishes][0]);
  if (!parts.length) parts.push(`${core.options(product).length} opciones`);
  return parts.join(" · ");
}

function photoUrl(value) {
  return value.startsWith("/") ? value : `img/${value}`;
}

function photoAlt(product, index) {
  return product.fotos?.[index]?.alt || product.nombre;
}

function setPreview(img, product, index) {
  const full = photoUrl(product.imagenes[index]);
  const preview = product.fotos?.[index]?.preview_url;
  if (typeof preview === "string" && preview.startsWith("/fotos/")) {
    img.addEventListener("error", () => { img.src = full; }, {once:true});
    img.src = preview;
  } else {
    img.src = full;
  }
}

function productDetailUrl(product) {
  return typeof product.url === "string" && /^\/productos\/\d+\/[a-zA-Z0-9_-]+\/$/.test(product.url) ? product.url : null;
}

function renderProducts(list, filters) {
  const container = byId("catalogo");
  container.replaceChildren();
  byId("catalog-status").textContent = `${list.length} producto${list.length === 1 ? "" : "s"}`;
  if (!list.length) {
    const empty = node("div", null, "empty");
    empty.append(node("p", "No encontramos productos con esos filtros."), button("Ver todos los productos", () => resetFilters(), "btn-agregar"));
    container.append(empty);
    return;
  }
  list.forEach(product => {
    const card = node("article", null, "card show");
    const image = node("img");
    image.loading = "lazy";
    image.decoding = "async";
    const imageChoice = Array.isArray(product.opciones) || filters.finish === "Crudo" ? 0 : product.categoria === "macetas" && product.imagenes.length > 1 ? 1 : 0;
    setPreview(image, product, imageChoice);
    image.alt = photoAlt(product, imageChoice);
    image.className = "card-img";
    const imageButton = button("", () => openProduct(product, imageChoice), "card-img-button", `Ver fotos de ${product.nombre} (${product.imagenes.length})`);
    imageButton.append(image);
    if (product.imagenes.length > 1) imageButton.append(node("span", `${product.imagenes.length} fotos`, "card-photo-count"));
    const body = node("div", null, "card-body");
    const prices = core.matchingOptions(product, filters).map(o => o.price);
    const knownPrices = prices.filter(Number.isFinite);
    const price = node("p", null, "card-price");
    const label = !knownPrices.length ? "Precio mayorista" : prices.length > knownPrices.length
      ? "Desde · otras opciones a consultar" : knownPrices.length > 1 ? "Desde" : "Precio de la opción";
    price.append(node("small", label), node("span", core.formatPrice(knownPrices.length ? Math.min(...knownPrices) : null)));
    if (product.destacado === true) body.append(node("p", "Destacado", "featured-label"));
    const heading = node("h3");
    const detailUrl = productDetailUrl(product);
    if (detailUrl) {
      const link = node("a", product.nombre);
      link.href = detailUrl;
      heading.append(link);
    } else {
      heading.textContent = product.nombre;
    }
    body.append(heading, node("p", productDetails(product), "card-meta"));
    if (product.colecciones?.length) body.append(node("p", product.colecciones.map(c => c.nombre).join(" · "), "card-collection"));
    body.append(price,
      button("Ver medidas y precios", () => openProduct(product, imageChoice), "btn-agregar"));
    card.append(imageButton, body);
    container.append(card);
  });
}

function applyFilters() {
  if (!catalogReady) return;
  const filters = readFilters();
  renderProducts(core.filterProducts(products, filters), filters);
}

function populateSelect(select, values, emptyLabel) {
  select.replaceChildren(new Option(emptyLabel, ""));
  [...new Set(values)].sort().forEach(value => select.add(new Option(titleCase(value), value)));
}

function refreshTypes() {
  const category = byId("filtro-categoria").value;
  populateSelect(byId("filtro-tipo"), products.filter(p => !category || p.categoria === category).map(p => p.tipo), "Todos");
}

function resetFilters(category = "") {
  ["buscador", "filtro-tipo", "filtro-estado", "filtro-min", "filtro-max", "filtro-orden", "filtro-coleccion", "filtro-destacados"]
    .forEach(id => byId(id).value = "");
  byId("filtro-categoria").value = category;
  refreshTypes();
  applyFilters();
}

function initFilters() {
  populateSelect(byId("filtro-categoria"), products.map(p => p.categoria), "Todas");
  refreshTypes();
  const collections = new Map(products.flatMap(p => p.colecciones || []).map(c => [c.slug, c.nombre]));
  const select = byId("filtro-coleccion");
  select.replaceChildren(new Option("Todas", ""));
  [...collections].sort((a, b) => a[1].localeCompare(b[1], "es")).forEach(([slug, name]) => select.add(new Option(name, slug)));
  byId("collection-field").hidden = !collections.size;
  byId("featured-field").hidden = !products.some(p => p.destacado === true);
  byId("commercial-filters").hidden = byId("collection-field").hidden && byId("featured-field").hidden;
  ["buscador", "filtro-tipo", "filtro-estado", "filtro-min", "filtro-max", "filtro-orden", "filtro-coleccion", "filtro-destacados"]
    .forEach(id => byId(id).addEventListener("input", applyFilters));
  byId("filtro-categoria").addEventListener("input", () => { refreshTypes(); applyFilters(); });
  byId("btn-limpiar-filtros").addEventListener("click", () => resetFilters());
  document.querySelectorAll("[data-category]").forEach(link => link.addEventListener("click", () => resetFilters(link.dataset.category)));
}

function updateImage() {
  if (!activeProduct) return;
  const images = activeProduct.imagenes;
  byId("modal-img").src = photoUrl(images[imageIndex]);
  byId("modal-img").alt = photoAlt(activeProduct, imageIndex);
  byId("gallery-count").textContent = `${imageIndex + 1} de ${images.length}`;
  byId("gallery-count").hidden = images.length <= 1;
  [...byId("modal-thumbs").children].forEach((thumb, i) => {
    thumb.classList.toggle("active", i === imageIndex);
    thumb.setAttribute("aria-pressed", String(i === imageIndex));
  });
}

function openProduct(product, initialImage = 0) {
  previousFocus = document.activeElement;
  activeProduct = product;
  imageIndex = initialImage;
  byId("modal-nombre").textContent = product.nombre;
  byId("modal-descripcion").textContent = product.descripcion || "";
  const detailLink = byId("modal-detail-link");
  const detailUrl = productDetailUrl(product);
  detailLink.hidden = !detailUrl;
  if (detailUrl) detailLink.href = detailUrl;
  else detailLink.removeAttribute("href");
  const details = [product.material, ...(product.colecciones || []).map(c => c.nombre)].filter(Boolean);
  byId("modal-meta").textContent = details.join(" · ");
  byId("modal-meta").hidden = !details.length;
  const thumbs = byId("modal-thumbs");
  thumbs.replaceChildren();
  product.imagenes.forEach((image, index) => {
    const thumb = button("", () => { imageIndex = index; updateImage(); }, "", `Ver foto ${index + 1}`);
    const img = node("img");
    img.loading = "lazy";
    img.decoding = "async";
    setPreview(img, product, index);
    img.alt = "";
    thumb.append(img);
    thumbs.append(thumb);
  });
  byId("prev-img").hidden = product.imagenes.length <= 1;
  byId("next-img").hidden = product.imagenes.length <= 1;
  updateImage();
  const variants = byId("modal-precio");
  variants.replaceChildren();
  core.options(product, catalogMode).forEach(option => {
    const row = node("div", null, "modal-variante");
    const description = node("div");
    description.append(node("strong", option.label), node("span", core.formatPrice(option.price)));
    const actions = node("div", null, "variant-add");
    const input = quantityInput(1, `Cantidad de ${option.label}`);
    const add = () => {
      if (!validQuantity(input)) { input.reportValidity(); return; }
      if (addToCart(product, option.key, input.valueAsNumber)) input.value = "1";
    };
    input.addEventListener("keydown", event => {
      if (event.key === "Enter") { event.preventDefault(); add(); }
    });
    actions.append(input, button("Agregar", add, "btn-agregar", `Agregar ${option.label}`));
    row.append(description, actions);
    variants.append(row);
  });
  byId("modal").classList.remove("hidden");
  updateOverlay();
  byId("modal-close").focus();
}

function closeProduct() {
  byId("modal").classList.add("hidden");
  activeProduct = null;
  updateOverlay();
  if (previousFocus instanceof HTMLElement) previousFocus.focus();
}

function moveImage(delta) {
  if (!activeProduct) return;
  imageIndex = (imageIndex + delta + activeProduct.imagenes.length) % activeProduct.imagenes.length;
  updateImage();
}

function initTheme() {
  const btn = byId("btn-tema");
  const set = dark => {
    document.body.classList.toggle("dark", dark);
    btn.textContent = dark ? "Modo claro" : "Modo oscuro";
    btn.setAttribute("aria-pressed", String(dark));
  };
  try { set(localStorage.getItem("tema") === "dark"); } catch { set(false); }
  btn.addEventListener("click", () => {
    const dark = !document.body.classList.contains("dark");
    set(dark);
    try { localStorage.setItem("tema", dark ? "dark" : "light"); } catch {}
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  switchMode(stored("catalog_mode", "retail"));
  document.querySelectorAll("[data-mode-choice], [data-catalog-mode]").forEach(control => {
    control.addEventListener("click", () => switchMode(control.dataset.modeChoice || control.dataset.catalogMode));
  });
  byId("btn-carrito-toggle").addEventListener("click", () => toggleCart(!byId("carrito-lateral").classList.contains("open")));
  byId("cart-backdrop").addEventListener("click", () => toggleCart(false));
  byId("modal-ir-carrito").addEventListener("click", () => toggleCart(true));
  byId("btn-subir").addEventListener("click", () => byId("inicio").scrollIntoView());
  byId("btn-carrito-cerrar").addEventListener("click", () => toggleCart(false));
  byId("quote-form").addEventListener("submit", submitQuote);
  byId("modal-close").addEventListener("click", closeProduct);
  byId("modal").addEventListener("click", event => { if (event.target === byId("modal")) closeProduct(); });
  byId("prev-img").addEventListener("click", () => moveImage(-1));
  byId("next-img").addEventListener("click", () => moveImage(1));
  document.addEventListener("keydown", event => {
    const dialog = activeProduct ? byId("modal") : byId("carrito-lateral").classList.contains("open") ? byId("carrito-lateral") : null;
    if (dialog && event.key === "Tab") {
      const controls = [...dialog.querySelectorAll("button:not([disabled]), a[href], input, select, textarea")]
        .filter(element => !element.hidden && element.getClientRects().length);
      const first = controls[0], last = controls[controls.length - 1];
      if (first && event.shiftKey && (document.activeElement === first || !dialog.contains(document.activeElement))) {
        event.preventDefault(); last.focus();
      } else if (last && !event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
        event.preventDefault(); first.focus();
      }
    }
    if (event.key === "Escape") {
      if (activeProduct) closeProduct();
      else if (byId("carrito-lateral").classList.contains("open")) toggleCart(false);
    }
    // Arrow keys must remain available to number fields, selects and other inputs.
    if (activeProduct && event.target instanceof Element && !event.target.matches("input, select, textarea, [contenteditable]")) {
      if (event.key === "ArrowLeft") moveImage(-1);
      if (event.key === "ArrowRight") moveImage(1);
    }
  });
  renderCart();

  try {
    const initial = document.getElementById("catalog-initial-data");
    if (initial) {
      products = JSON.parse(initial.textContent);
    } else {
      const endpoint = document.querySelector('meta[name="catalog-api"]')?.content || "data/productos.json";
      const response = await fetch(endpoint);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      products = await response.json();
    }
    if (!Array.isArray(products)) throw new Error("Catálogo inválido");
    cart = core.restoreCart(stored(cartKey(catalogMode), []), products, catalogMode);
    catalogReady = true;
    persistCart();
    initFilters();
    renderCart();
    applyFilters();
    const selected = new URLSearchParams(window.location.search).get("producto");
    if (selected && /^\d+$/.test(selected)) {
      const product = products.find(p => String(p.id) === selected);
      if (product) {
        // Return from a permanent detail page into the existing consultation flow.
        const opener = [...byId("catalogo").querySelectorAll("article")].find(card => card.querySelector("h3")?.textContent === product.nombre)?.querySelector(".btn-agregar");
        opener?.focus({preventScroll:true});
        openProduct(product);
      }
    }
  } catch (error) {
    console.error(error);
    byId("catalog-status").textContent = byId("catalogo").querySelector("article") ? "No pudimos activar los filtros. Podés abrir las fichas de cada producto." : "No pudimos cargar el catálogo. Volvé a intentar más tarde o consultanos por WhatsApp.";
  }
});
