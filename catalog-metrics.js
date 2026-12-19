"use strict";

// Only the Django version supplies the endpoint and anti-CSRF token.
// The payload is intentionally limited to an event name and distinct product IDs.
(function () {
  const endpoint = document.querySelector('meta[name="catalog-events"]')?.content;
  const token = document.querySelector('meta[name="catalog-csrf-token"]')?.content;
  function track(event, ids) {
    if (!endpoint || !endpoint.startsWith("/") || endpoint.startsWith("//") || !token ||
        navigator.doNotTrack === "1" || navigator.globalPrivacyControl === true) return;
    try {
      const product_ids = [...new Set(ids)].filter(id => Number.isSafeInteger(id) && id > 0);
      if (!product_ids.length || product_ids.length > 200) return;
      fetch(endpoint, {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRFToken": token},
        credentials: "same-origin",
        keepalive: true,
        body: JSON.stringify({event, product_ids})
      }).catch(() => {});
    } catch { /* An analytics failure must never affect browsing or consultation. */ }
  }
  window.CatalogMetrics = Object.freeze({track});
  const productId = Number(document.querySelector('meta[name="catalog-product-id"]')?.content);
  if (Number.isSafeInteger(productId) && productId > 0) {
    track("view", [productId]);
    document.querySelector("[data-product-quote]")?.addEventListener("click", () => track("quote_direct", [productId]));
  }
})();
