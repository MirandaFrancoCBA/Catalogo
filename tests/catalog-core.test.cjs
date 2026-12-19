"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const core = require("../catalog-core.js");
const products = require("../data/productos.json");
const maceta = products.find(p => p.id === 1);
const options = core.options(maceta);
const raw = options[0];
const painted = options[1];

test("catalog has 12 products and 93 purchasable options with valid prices", () => {
  assert.equal(products.length, 12);
  assert.equal(products.flatMap(core.options).length, 93);
  for (const p of products) {
    const opts = core.options(p);
    assert.equal(new Set(opts.map(o => o.key)).size, opts.length);
    assert.ok(opts.every(o => Number.isFinite(o.price) && o.price > 0));
  }
});

test("raw and painted finishes stay separate, with their actual price", () => {
  let cart = core.add([], products, maceta.id, raw.key);
  cart = core.add(cart, products, maceta.id, painted.key);
  cart = core.add(cart, products, maceta.id, raw.key);
  assert.equal(cart.length, 2);
  assert.equal(cart[0].quantity, 2);
  assert.equal(cart[1].quantity, 1);
  assert.equal(core.subtotal(cart), raw.price * 2 + painted.price);
});

test("restores old cart format, ignores corrupt entries and refreshes prices", () => {
  const old = [
    { id: 1, variante: "15cm (Crudo)", precio: 1, cantidad: 2 },
    { id: 1, variante: 15, precio: 1, cantidad: 1 },
    { id: 1, variante: "15cm (Pintado)", precio: 1, cantidad: 1 },
    { id: 987, variante: "missing", cantidad: 1 },
    { id: 1, variante: "15cm (Crudo)", cantidad: -9 },
    null
  ];
  const cart = core.restoreCart(old, products);
  assert.equal(cart.length, 2);
  assert.equal(cart[0].quantity, 3);
  assert.equal(cart[0].price, raw.price);
  assert.equal(cart[1].price, painted.price);
  assert.deepEqual(core.restoreCart("broken", products), []);
});

test("stable variant keys survive a reordered catalog", () => {
  const cart = core.add([], products, maceta.id, painted.key);
  const reordered = products.map(p => p.id === maceta.id ? { ...p, variantes: [...p.variantes].reverse() } : p);
  assert.deepEqual(core.restoreCart(cart, reordered), cart);
});

test("quantity cannot grow beyond 999 and items disappear at zero", () => {
  let cart = core.add([], products, maceta.id, raw.key, 1000);
  assert.equal(cart[0].quantity, 999);
  cart = core.changeQuantity(cart, maceta.id, raw.key, 1);
  assert.equal(cart[0].quantity, 999);
  cart = core.changeQuantity(cart, maceta.id, raw.key, -999);
  assert.deepEqual(cart, []);
  assert.deepEqual(core.add([], products, maceta.id, "not-found"), []);
  assert.deepEqual(core.add([], products, maceta.id, raw.key, -1), []);
});

test("filters handle accented search, category, type, finish and price", () => {
  assert.equal(core.filterProducts(products, { query: "conica" })[0].id, 2);
  assert.equal(core.filterProducts(products, { category: "fuentes" }).length, 3);
  assert.equal(core.filterProducts(products, { type: "ollita" }).length, 1);
  const filtered = core.filterProducts(products, { category: "macetas", finish: "Pintado", min: 3000, max: 4000 });
  assert.equal(filtered.length, 0);
  assert.equal(core.filterProducts(products, { finish: "Crudo", min: 3200, max: 3200 }).length, 5);
});

test("price and name ordering is deterministic", () => {
  const sorted = core.filterProducts(products, { sort: "precio-asc" });
  const prices = sorted.map(p => Math.min(...core.options(p).map(o => o.price)));
  assert.deepEqual(prices, [...prices].sort((a, b) => a - b));
  const desc = core.filterProducts(products, { sort: "nombre-desc" }).map(p => p.nombre);
  assert.deepEqual(desc, [...desc].sort((a, b) => b.localeCompare(a, "es")));
});

test("WhatsApp quote contains actual selected variant, pickup and allowed payment", () => {
  const cart = core.add([], products, maceta.id, painted.key, 2);
  const url = new URL(core.quoteUrl(cart, { name: "Ana", note: "Azul & verde", payment: "Transferencia bancaria" }));
  const message = url.searchParams.get("text");
  assert.equal(url.origin, "https://wa.me");
  assert.equal(url.pathname, "/5493541527600");
  assert.match(message, /Nombre: Ana/);
  assert.match(message, /15 cm · Pintado x2/);
  assert.ok(message.includes(core.formatPrice(painted.price * 2)));
  assert.match(message, /retiro en el local/);
  assert.match(message, /Pago: Transferencia bancaria/);
  assert.match(message, /Azul & verde/);
  assert.match(message, /confirmar disponibilidad y precio final/);
  assert.match(core.quoteMessage(cart, { payment: "Efectivo" }), /Pago: Efectivo/);
  assert.match(core.quoteMessage(cart, { payment: "Efectivo y transferencia bancaria" }), /Pago: Efectivo y transferencia bancaria/);
  assert.match(core.quoteMessage(cart), /efectivo o transferencia/);
  assert.throws(() => core.quoteUrl([], {}), /vacío/);
  assert.throws(() => core.quoteUrl(cart, { payment: "Tarjeta" }), /inválido/);
});

test("HTML uses quote form and has no payment gateway or shipping controls", () => {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  assert.match(html, /id="quote-form"/);
  assert.match(html, /value="Efectivo"/);
  assert.match(html, /value="Transferencia bancaria"/);
  assert.match(html, /value="Efectivo y transferencia bancaria"/);
  assert.match(html, /no realizamos envíos/);
  assert.doesNotMatch(html, /id="(?:provincia|ciudad|cp|direccion)"|crear-pago|mercadopago|gracias\.html|error\.html/i);
  assert.ok(html.search(/src="catalog-core\.js(?:\?[^"]*)?"/) >= 0);
  assert.ok(html.search(/src="catalog-core\.js(?:\?[^"]*)?"/) < html.search(/src="script\.js(?:\?[^"]*)?"/));
});

test("every required element read from the script exists once in HTML", () => {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  const js = fs.readFileSync(path.join(__dirname, "../script.js"), "utf8");
  const ids = [...new Set([...js.matchAll(/byId\("([^"]+)"\)/g)].map(m => m[1]))];
  for (const id of ids) assert.equal(html.split(`id="${id}"`).length - 1, 1, id);
});

test("filtered cards and sorting use the prices of matching variants", () => {
  const filters = { finish: "Pintado", min: "9000", max: "15000" };
  const matches = core.matchingOptions(maceta, filters);
  assert.deepEqual(matches.map(o => o.price), [10000, 15000]);
  assert.equal(core.matchingOptions(maceta, { finish: "Crudo" })[0].price, 3200);
  const africanFigure = products.find(p => p.id === 32);
  assert.equal(core.matchingOptions(africanFigure, { finish: "Pintado" }).length, 4);
});

test("landing has dedicated catalog, wholesale and local pickup navigation", () => {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  for (const anchor of ["catalogo-seccion", "mayoristas", "visitanos"]) {
    assert.match(html, new RegExp(`href="#${anchor}"`));
    assert.match(html, new RegExp(`id="${anchor}"`));
  }
  const structured = JSON.parse(html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)[1]);
  assert.equal(structured["@type"], "LocalBusiness");
  assert.equal(structured.address.addressLocality, "Bialet Massé");
  assert.doesNotMatch(html, /cdn\.jsdelivr\.net/);
  assert.match(html, /<footer[\s\S]*?class="developer-link" href="https:\/\/massedev-ar\.github\.io\/\?utm_source=el_laberinto&amp;utm_medium=referral&amp;utm_campaign=portfolio"/);
});

test("database catalog options preserve keys, labels, prices and legacy cart compatibility", () => {
  const fromDatabase = {
    id: 1, nombre: "Ollita", categoria: "macetas", tipo: "ollita", descripcion: "Artesanal",
    material: "Arcilla", colecciones: [{ nombre: "Jardín pintado" }],
    opciones: [{ key: "size:15:crudo", label: "15 cm · Crudo", finish: "Crudo", size_cm: 15, price: 4500, wholesale_price: 4000 }]
  };
  const cart = core.restoreCart([{id:1,variante:"15cm (Crudo)",cantidad:2,precio:1}], [fromDatabase]);
  assert.equal(core.subtotal(cart), 9000);
  assert.equal(core.options(fromDatabase)[0].wholesale_price,4000);
  assert.deepEqual(core.filterProducts([fromDatabase],{query:"jardin pintado"}),[fromDatabase]);
  assert.deepEqual(core.filterProducts([fromDatabase],{query:"arcilla"}),[fromDatabase]);
});

const commercial = {
  id: 40, nombre: "Pieza de prueba", categoria: "macetas", tipo: "test",
  colecciones: [{ slug: "jardin", nombre: "Jardín" }], destacado: true,
  opciones: [
    { key: "a", label: "Crudo", finish: "Crudo", price: 1000, wholesale_price: 800 },
    { key: "b", label: "Pintado", finish: "Pintado", price: 1500, wholesale_price: null }
  ]
};

test("wholesale uses only explicitly configured prices, including zero", () => {
  assert.deepEqual(core.options(commercial).map(o => o.price), [1000, 1500]);
  assert.deepEqual(core.options(commercial, "wholesale").map(o => o.price), [800, null]);
  assert.ok(core.options(maceta, "wholesale").every(o => o.price === null));
  assert.equal(core.options({ opciones: [{key:"zero",price:100,wholesale_price:0}] }, "wholesale")[0].price, 0);
  assert.equal(core.formatPrice(null), "A consultar");
});

test("wholesale quote never invents a subtotal for missing prices", () => {
  let cart = core.add([], [commercial], 40, "a", 3, "wholesale");
  assert.equal(core.subtotal(cart), 2400);
  assert.throws(() => core.quoteMessage(cart, {mode:"wholesale"}), /mínima mayorista/);
  assert.match(core.quoteMessage(cart, {mode:"wholesale", wholesaleMinimum:2400}), /consulta mayorista/);
  assert.match(core.quoteMessage(cart, {mode:"wholesale", wholesaleMinimum:2400}), /Total estimado:/);
  cart = core.add(cart, [commercial], 40, "b", 2, "wholesale");
  assert.equal(core.subtotal(cart), null);
  const message = core.quoteMessage(cart, {mode:"wholesale", payment:"Efectivo"});
  assert.match(message, /Pintado x2 — Precio a confirmar/);
  assert.match(message, /Total pendiente de confirmar/);
  assert.doesNotMatch(message, /Total estimado|\$\s*0(?:\D|$)/);
  const restored = core.restoreCart(cart, [commercial], "retail");
  assert.equal(core.subtotal(restored), 6000);
  const updated = {...commercial, opciones: commercial.opciones.map(o => ({...o, wholesale_price:900}))};
  assert.equal(core.subtotal(core.restoreCart(cart, [updated], "wholesale")), 4500);
});

test("unknown wholesale prices remain visible unless a price filter is applied", () => {
  const all = [maceta, commercial];
  const mode = "wholesale";
  assert.equal(core.matchingOptions(commercial, {mode}).length, 2);
  assert.deepEqual(core.matchingOptions(commercial, {mode, max:1000}).map(o => o.key), ["a"]);
  assert.deepEqual(core.filterProducts(all, {mode, min:0}), [commercial]);
  assert.deepEqual(core.filterProducts(all, {mode, sort:"precio-asc"}), [commercial,maceta]);
  assert.deepEqual(core.filterProducts(all, {mode, sort:"precio-desc"}), [commercial,maceta]);
  assert.deepEqual(core.filterProducts(all, {mode, finish:"Pintado", max:2000}), []);
});

test("collections and featured products are filterable without changing ordinary data", () => {
  assert.deepEqual(core.filterProducts([maceta, commercial]), [commercial, maceta]);
  assert.deepEqual(core.filterProducts([maceta, commercial], {collection:"jardin"}), [commercial]);
  assert.deepEqual(core.filterProducts([maceta, commercial], {featured:true}), [commercial]);
  assert.deepEqual(core.filterProducts([maceta, commercial], {collection:"missing"}), []);
});

test("quote destination uses the configured WhatsApp and rejects injected URLs", () => {
  const cart = core.add([], products, maceta.id, raw.key);
  const destination = new URL(core.quoteUrl(cart, {}, "5491112345678"));
  assert.equal(destination.origin, "https://wa.me");
  assert.equal(destination.pathname, "/5491112345678");
  for (const number of ["", "54912345678?text=bad", "https://example.com", "549123456789\n", "+5491112345678"]) {
    assert.throws(() => core.quoteUrl(cart, {}, number), /WhatsApp inválido/);
  }
});

test("direct bulk quantity updates preserve mode, prices and quote totals", () => {
  const cart = core.add([], products, maceta.id, raw.key, 24);
  assert.equal(core.subtotal(cart), raw.price * 24);
  const updated = core.setQuantity(cart, maceta.id, raw.key, 120);
  assert.equal(cart[0].quantity, 24);
  assert.equal(core.subtotal(updated), raw.price * 120);
  assert.match(core.quoteMessage(updated), /x120/);
  for (const invalid of [0, -1, 1000, 1.5, NaN, "30"]) {
    assert.equal(core.setQuantity(updated, maceta.id, raw.key, invalid), updated);
  }
  assert.equal(core.setQuantity(updated, maceta.id, raw.key, core.MAX_QUANTITY)[0].quantity, 999);
  const wholesale = core.setQuantity(core.add([], products, maceta.id, raw.key, 15, "wholesale"), maceta.id, raw.key, 50);
  assert.equal(wholesale[0].quantity, 50);
  assert.equal(wholesale[0].price, null);
  assert.equal(core.subtotal(wholesale), null);
  assert.match(core.quoteMessage(wholesale, {mode:"wholesale"}), /x50 — Precio a confirmar/);
});


test("consultation drawer keeps the submit button bound to the quote form and preview read-only", () => {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  assert.match(html, /<button[^>]+type="submit"[^>]+form="quote-form"[^>]+id="btn-cotizar"[^>]+disabled/);
  assert.match(html, /<textarea id="quote-message" readonly/);
  assert.match(html, /id="quick-cart"[^>]+aria-controls="carrito-lateral"[^>]+hidden/);
  assert.match(html, /id="active-filters"[^>]+hidden/);
});

test("wholesale minimum uses the discounted total, accepts equality and rejects below minimum", () => {
  const items = [{name:"Maceta",variant:"Grande",price:7000,quantity:28}];
  assert.deepEqual(core.wholesaleStatus(items), {minimum:200000,total:196000,remaining:4000,status:"below"});
  assert.throws(() => core.quoteMessage(items, {mode:"wholesale"}), /mínima mayorista/);
  assert.match(core.quoteMessage(items, {mode:"retail"}), /Total estimado/);
  const exact = [{...items[0],price:10000,quantity:20}];
  assert.equal(core.wholesaleStatus(exact).status,"eligible");
  assert.match(core.quoteMessage(exact, {mode:"wholesale"}), /alcanzada/);
  assert.throws(() => core.quoteMessage(exact, {mode:"wholesale",wholesaleMinimum:250000}), /mínima mayorista/);
  assert.equal(core.wholesaleStatus([{...items[0],price:null}]).status, "pending");
});
