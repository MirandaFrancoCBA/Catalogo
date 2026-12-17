"use strict";

const core = window.CatalogCore;
const byId = id => document.getElementById(id);
let products = [];
let cart = [];
let catalogReady = false;
let activeProduct = null;
let imageIndex = 0;
let toastTimer;
let previousFocus;

function stored(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}

function persistCart() {
  try { localStorage.setItem("carrito", JSON.stringify(cart)); }
  catch { /* The current session still works if storage is unavailable. */ }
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
    quantity.append(
      button("−", () => updateCart(core.changeQuantity(cart, item.id, item.key, -1)), "", "Restar una unidad"),
      node("span", item.quantity),
      button("+", () => updateCart(core.changeQuantity(cart, item.id, item.key, 1)), "", "Sumar una unidad")
    );
    bottom.append(quantity, node("strong", core.formatPrice(item.price * item.quantity)));
    row.append(top, node("small", item.variant), bottom);
    container.append(row);
  });
  byId("total").textContent = core.formatPrice(core.subtotal(cart));
  const count = cart.reduce((n, item) => n + item.quantity, 0);
  byId("cart-count").textContent = count;
  byId("btn-cotizar").disabled = !catalogReady || !cart.length;
}

function updateCart(next) {
  cart = next;
  persistCart();
  renderCart();
}

function addToCart(product, key) {
  updateCart(core.add(cart, products, product.id, key));
  showToast("Producto agregado a tu consulta");
}

function toggleCart(open) {
  if (open && activeProduct) closeProduct();
  const panel = byId("carrito-lateral");
  panel.classList.toggle("open", open);
  panel.inert = !open;
  panel.setAttribute("aria-hidden", String(!open));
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
    payment: byId("metodo-pago").value
  });
  window.open(url, "_blank", "noopener,noreferrer");
  showToast("Revisá y enviá tu consulta en WhatsApp");
}

function renderProducts(list) {
  const container = byId("catalogo");
  container.replaceChildren();
  byId("catalog-status").textContent = `${list.length} producto${list.length === 1 ? "" : "s"}`;
  if (!list.length) {
    container.append(node("p", "No encontramos productos con esos filtros.", "empty"));
    return;
  }
  list.forEach((product, index) => {
    const card = node("article", null, "card");
    const image = node("img");
    image.loading = "lazy";
    image.src = `img/${product.imagenes[0]}`;
    image.alt = product.nombre;
    image.className = "card-img";
    const body = node("div", null, "card-body");
    const prices = core.options(product).map(o => o.price);
    body.append(node("h3", product.nombre), node("p", product.descripcion || ""),
      node("p", `Desde ${core.formatPrice(Math.min(...prices))}`, "card-price"),
      button("Ver opciones", () => openProduct(product), "btn-agregar"));
    card.append(image, body);
    image.addEventListener("click", () => openProduct(product));
    container.append(card);
    setTimeout(() => card.classList.add("show"), Math.min(index * 40, 240));
  });
}

function applyFilters() {
  if (!catalogReady) return;
  renderProducts(core.filterProducts(products, {
    query: byId("buscador").value, category: byId("filtro-categoria").value,
    type: byId("filtro-tipo").value, finish: byId("filtro-estado").value,
    min: byId("filtro-min").value, max: byId("filtro-max").value, sort: byId("filtro-orden").value
  }));
}

function initFilters() {
  for (const [field, id] of [["categoria", "filtro-categoria"], ["tipo", "filtro-tipo"]]) {
    const select = byId(id);
    [...new Set(products.map(p => p[field]))].sort().forEach(value => select.add(new Option(titleCase(value), value)));
  }
  ["buscador", "filtro-categoria", "filtro-tipo", "filtro-estado", "filtro-min", "filtro-max", "filtro-orden"]
    .forEach(id => byId(id).addEventListener("input", applyFilters));
  byId("btn-limpiar-filtros").addEventListener("click", () => {
    ["buscador", "filtro-categoria", "filtro-tipo", "filtro-estado", "filtro-min", "filtro-max", "filtro-orden"]
      .forEach(id => byId(id).value = "");
    applyFilters();
  });
}

function updateImage() {
  if (!activeProduct) return;
  const images = activeProduct.imagenes;
  byId("modal-img").src = `img/${images[imageIndex]}`;
  byId("modal-img").alt = `${activeProduct.nombre} — foto ${imageIndex + 1}`;
  [...byId("modal-thumbs").children].forEach((thumb, i) => thumb.classList.toggle("active", i === imageIndex));
}

function openProduct(product) {
  previousFocus = document.activeElement;
  activeProduct = product;
  imageIndex = 0;
  byId("modal-nombre").textContent = product.nombre;
  byId("modal-descripcion").textContent = product.descripcion || "";
  const thumbs = byId("modal-thumbs");
  thumbs.replaceChildren();
  product.imagenes.forEach((image, index) => {
    const thumb = button("", () => { imageIndex = index; updateImage(); }, "", `Ver foto ${index + 1}`);
    const img = node("img");
    img.src = `img/${image}`;
    img.alt = "";
    thumb.append(img);
    thumbs.append(thumb);
  });
  byId("prev-img").hidden = product.imagenes.length <= 1;
  byId("next-img").hidden = product.imagenes.length <= 1;
  updateImage();
  const variants = byId("modal-precio");
  variants.replaceChildren();
  core.options(product).forEach(option => {
    const row = node("div", null, "modal-variante");
    const description = node("div");
    description.append(node("strong", option.label), node("span", core.formatPrice(option.price)));
    row.append(description, button("Agregar", () => addToCart(product, option.key), "btn-agregar", `Agregar ${option.label}`));
    variants.append(row);
  });
  byId("modal").classList.remove("hidden");
  byId("modal-close").focus();
}

function closeProduct() {
  byId("modal").classList.add("hidden");
  activeProduct = null;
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
    btn.textContent = dark ? "☀️ Modo claro" : "🌙 Modo oscuro";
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
  byId("btn-carrito-toggle").addEventListener("click", () => toggleCart(!byId("carrito-lateral").classList.contains("open")));
  byId("btn-carrito-cerrar").addEventListener("click", () => toggleCart(false));
  byId("quote-form").addEventListener("submit", submitQuote);
  byId("modal-close").addEventListener("click", closeProduct);
  byId("modal").addEventListener("click", event => { if (event.target === byId("modal")) closeProduct(); });
  byId("prev-img").addEventListener("click", () => moveImage(-1));
  byId("next-img").addEventListener("click", () => moveImage(1));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      if (activeProduct) closeProduct();
      else if (byId("carrito-lateral").classList.contains("open")) toggleCart(false);
    }
    if (activeProduct && event.key === "ArrowLeft") moveImage(-1);
    if (activeProduct && event.key === "ArrowRight") moveImage(1);
  });
  renderCart();

  try {
    const response = await fetch("data/productos.json");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    products = await response.json();
    if (!Array.isArray(products)) throw new Error("Catálogo inválido");
    cart = core.restoreCart(stored("carrito", []), products);
    catalogReady = true;
    persistCart();
    initFilters();
    renderCart();
    applyFilters();
  } catch (error) {
    console.error(error);
    byId("catalog-status").textContent = "No pudimos cargar el catálogo. Volvé a intentar más tarde o consultanos por WhatsApp.";
  }
});
