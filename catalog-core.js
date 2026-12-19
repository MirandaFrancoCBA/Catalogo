"use strict";

/* Business rules shared by the browser and the automated tests. */
(function (root, factory) {
  const core = factory();
  if (typeof module === "object" && module.exports) module.exports = core;
  else root.CatalogCore = core;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  const PAYMENT_METHODS = Object.freeze(["A coordinar", "Efectivo", "Transferencia bancaria", "Efectivo y transferencia bancaria"]);
  const MAX_QUANTITY = 999;
  const DEFAULT_WHOLESALE_MINIMUM = 200000;

  function normalize(value) {
    return String(value ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
  }

  function price(value) {
    return Number.isFinite(value) && value >= 0;
  }

  function retailOptions(product) {
    // The Django catalog uses independent, stable option keys and prices.
    // The legacy JSON format remains supported by the static Pages fallback.
    if (Array.isArray(product.opciones)) return product.opciones
      .filter(option => typeof option.key === "string" && price(option.price))
      .map(option => ({
        ...option,
        legacyLabels: [
          option.label,
          ...(option.size_cm != null && option.finish ? [`${option.size_cm}cm (${option.finish})`] : []),
          ...(option.size_cm != null && option.finish === "Crudo" ? [String(option.size_cm)] : [])
        ]
      }));
    return (product.variantes || []).flatMap(variant => {
      const entries = [];
      for (const [field, finish] of [["crudo", "Crudo"], ["pintado", "Pintado"]]) {
        if (price(variant[field])) entries.push({
          key: `size:${variant.tamano}:${field}`, label: `${variant.tamano} cm · ${finish}`,
          legacyLabels: [`${variant.tamano}cm (${finish})`, ...(field === "crudo" ? [String(variant.tamano)] : [])],
          finish, size_cm: variant.tamano, price: variant[field]
        });
      }
      if (price(variant.precio)) entries.push({
        key: `name:${normalize(variant.nombre || "Única")}`, label: variant.nombre || "Única",
        legacyLabels: [variant.nombre || "Única"], finish: /pintad/.test(normalize(variant.nombre)) ? "Pintado" : /crudo/.test(normalize(variant.nombre)) ? "Crudo" : "", price: variant.precio
      });
      return entries;
    });
  }

  function options(product, mode = "retail") {
    const available = retailOptions(product);
    return mode === "wholesale" ? available.map(option => ({
      ...option, price: price(option.wholesale_price) ? option.wholesale_price : null
    })) : available;
  }

  function formatPrice(value) {
    if (!price(value)) return "A consultar";
    return new Intl.NumberFormat("es-AR", { style: "currency", currency: "ARS", maximumFractionDigits: 0 }).format(value);
  }

  function subtotal(cart) {
    return cart.some(item => !price(item.price)) ? null : cart.reduce((sum, item) => sum + item.price * item.quantity, 0);
  }

  function wholesaleStatus(cart, minimum = DEFAULT_WHOLESALE_MINIMUM) {
    if (!Number.isSafeInteger(minimum) || minimum < 1) minimum = DEFAULT_WHOLESALE_MINIMUM;
    const total = subtotal(cart);
    return { minimum, total, remaining: total == null ? null : Math.max(0, minimum - total),
      status: total == null ? "pending" : total >= minimum ? "eligible" : "below" };
  }

  function findOption(products, id, key, legacyLabel, mode) {
    const product = products.find(p => p.id === id);
    if (!product) return null;
    const available = options(product, mode);
    const choice = available.find(o => (key && o.key === key) || (!key && o.legacyLabels.includes(String(legacyLabel))));
    return choice ? { product, choice } : null;
  }

  function add(cart, products, id, key, quantity = 1, mode = "retail") {
    const match = findOption(products, id, key, undefined, mode);
    if (!match || !Number.isSafeInteger(quantity) || quantity < 1) return cart;
    const { product, choice } = match;
    const existing = cart.find(item => item.id === id && item.key === choice.key);
    const totalQuantity = Math.min(MAX_QUANTITY, (existing?.quantity || 0) + quantity);
    const item = { id, key: choice.key, name: product.nombre, variant: choice.label, price: choice.price, quantity: totalQuantity };
    return existing ? cart.map(row => row === existing ? item : row) : [...cart, item];
  }

  function restoreCart(raw, products, mode = "retail") {
    if (!Array.isArray(raw)) return [];
    return raw.reduce((cart, item) => {
      if (!item || typeof item !== "object") return cart;
      const match = findOption(products, item.id, item.key, item.variante, mode);
      const quantity = item.quantity ?? item.cantidad;
      return match ? add(cart, products, match.product.id, match.choice.key, quantity, mode) : cart;
    }, []);
  }

  function changeQuantity(cart, id, key, delta) {
    return cart.map(item => item.id === id && item.key === key
      ? { ...item, quantity: Math.min(MAX_QUANTITY, item.quantity + delta) }
      : item).filter(item => item.quantity > 0);
  }

  function setQuantity(cart, id, key, quantity) {
    if (!Number.isSafeInteger(quantity) || quantity < 1 || quantity > MAX_QUANTITY) return cart;
    return cart.map(item => item.id === id && item.key === key ? { ...item, quantity } : item);
  }

  function matchingOptions(product, filters = {}) {
    const min = filters.min === "" || filters.min == null ? 0 : Number(filters.min);
    const max = filters.max === "" || filters.max == null ? Infinity : Number(filters.max);
    const hasPriceFilter = (filters.min != null && filters.min !== "") || (filters.max != null && filters.max !== "");
    return options(product, filters.mode).filter(o =>
      (!filters.finish || normalize(o.finish) === normalize(filters.finish)) &&
      (price(o.price) ? o.price >= min && o.price <= max : !hasPriceFilter));
  }

  function filterProducts(products, filters = {}) {
    const query = normalize(filters.query);
    const eligible = p => matchingOptions(p, filters);
    const filtered = products.filter(p =>
      (!query || normalize([p.nombre, p.descripcion, p.categoria, p.tipo, p.material, ...(p.colecciones || []).map(c => c.nombre)].join(" ")).includes(query)) &&
      (!filters.category || p.categoria === filters.category) &&
      (!filters.type || p.tipo === filters.type) &&
      (!filters.collection || (p.colecciones || []).some(c => c.slug === filters.collection)) &&
      (!filters.featured || p.destacado === true) && eligible(p).length
    );
    const firstPrice = p => {
      const prices = eligible(p).map(o => o.price).filter(price);
      return prices.length ? Math.min(...prices) : null;
    };
    const comparePrices = direction => (a, b) => {
      const x = firstPrice(a), y = firstPrice(b);
      if (x == null) return y == null ? 0 : 1;
      if (y == null) return -1;
      return direction * (x - y);
    };
    switch (filters.sort) {
      case "precio-asc": return filtered.sort(comparePrices(1));
      case "precio-desc": return filtered.sort(comparePrices(-1));
      case "nombre-asc": return filtered.sort((a, b) => a.nombre.localeCompare(b.nombre, "es"));
      case "nombre-desc": return filtered.sort((a, b) => b.nombre.localeCompare(a.nombre, "es"));
      default: return filtered.sort((a, b) => Number(b.destacado === true) - Number(a.destacado === true));
    }
  }

  function quoteMessage(cart, { name = "", note = "", payment = "A coordinar", mode = "retail", wholesaleMinimum = DEFAULT_WHOLESALE_MINIMUM } = {}) {
    if (!cart.length) throw new Error("El carrito está vacío");
    if (!PAYMENT_METHODS.includes(payment)) throw new Error("Medio de pago inválido");
    const wholesale = mode === "wholesale" ? wholesaleStatus(cart, wholesaleMinimum) : null;
    if (wholesale?.status === "below") throw new Error("No alcanza la compra mínima mayorista");
    const items = cart.map(item =>
      `• ${item.name} — ${item.variant} x${item.quantity} — ${price(item.price) ? formatPrice(item.price * item.quantity) : "Precio a confirmar"}`).join("\n");
    return [
      mode === "wholesale" ? "¡Hola, El Laberinto! Quisiera hacer una consulta mayorista:" : "¡Hola, El Laberinto! Quisiera consultar por este pedido:",
      name.trim() ? `Nombre: ${name.trim()}` : "",
      "",
      items,
      "",
      subtotal(cart) == null ? "Total pendiente de confirmar" : `Total estimado: ${formatPrice(subtotal(cart))}`,
      wholesale ? (wholesale.status === "pending" ? `Mínimo mayorista de ${formatPrice(wholesale.minimum)} con descuento aplicado, pendiente de verificar.` : `Compra mínima mayorista de ${formatPrice(wholesale.minimum)} alcanzada (total con descuento).`) : "",
      "Entrega: retiro en el local (Bialet Massé)",
      `Pago: ${payment === "A coordinar" ? "A coordinar (efectivo o transferencia)" : payment}`,
      note.trim() ? `Aclaraciones: ${note.trim()}` : "",
      "¿Podrían confirmar disponibilidad y precio final?"
    ].filter(line => line !== "").join("\n");
  }

  function quoteUrl(cart, details, whatsapp = "5493541527600") {
    if (!/^[1-9][0-9]{7,14}$/.test(whatsapp) || /\s/.test(whatsapp)) throw new Error("Número de WhatsApp inválido");
    return `https://wa.me/${whatsapp}?text=${encodeURIComponent(quoteMessage(cart, details))}`;
  }

  return { MAX_QUANTITY, DEFAULT_WHOLESALE_MINIMUM, wholesaleStatus, setQuantity, PAYMENT_METHODS, options, formatPrice, subtotal, add, restoreCart, changeQuantity, matchingOptions, filterProducts, quoteMessage, quoteUrl };
});
