"use strict";
const { chromium } = require("playwright");
const { createServer } = require("node:http");
const { readFile } = require("node:fs/promises");
const path = require("node:path");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const types = { ".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp" };
const server = createServer(async (req, res) => {
  try {
    const pathname = new URL(req.url, "http://localhost").pathname;
    const filename = path.resolve(root, "." + (pathname === "/" ? "/index.html" : pathname));
    if (!filename.startsWith(root + path.sep)) throw new Error("Invalid path");
    res.setHeader("Content-Type", types[path.extname(filename)] || "application/octet-stream");
    res.end(await readFile(filename));
  } catch {
    res.statusCode = 404;
    res.end("Not found");
  }
});

async function run() {
  const externalBase = process.env.CATALOG_TEST_URL;
  if (!externalBase) await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const base = externalBase || `http://127.0.0.1:${server.address().port}`;
  let browser;
  try {
    browser = await chromium.launch({ headless: true });
    for (const viewport of [{width:1280,height:900},{width:390,height:844},{width:320,height:740}]) {
      const page = await browser.newPage({viewport, deviceScaleFactor: viewport.width <= 720 ? 2 : 1});
      const errors = [];
      const requests = [];
      const policyViolations = [];
      const metricEvents = [];
      page.on("request", request => {
        requests.push(request.url());
        if (request.url().endsWith("/api/estadisticas/evento/") && request.method() === "POST") metricEvents.push(request.postDataJSON());
      });
      const eventResponse = event => page.waitForResponse(response =>
        response.url().endsWith("/api/estadisticas/evento/") && response.request().method() === "POST" &&
        response.request().postDataJSON().event === event
      );
      page.on("pageerror", error => errors.push(error.message));
      page.on("console", message => {
        if (message.type() === "error" && message.text().includes("Content Security Policy")) {
          policyViolations.push(message.text());
        }
      });
      await page.route("**/*", route => route.request().url().startsWith(base) ? route.continue() : route.abort());
      // Never submit a real WhatsApp message from a test.
      await page.addInitScript(() => {
        window.__quoteUrl = null;
        window.open = url => { window.__quoteUrl = url; return null; };
        window.__copiedQuote = null;
        window.__copyReject = false;
        Object.defineProperty(navigator, "clipboard", {configurable:true, value:{
          writeText: async text => {
            if (window.__copyReject) throw new Error("Clipboard blocked for test");
            window.__copiedQuote = text;
          }
        }});
      });
      const homeResponse = await page.goto(base + "/");
      await page.waitForSelector("#catalogo article button.btn-agregar");
      assert.equal(await page.locator("#catalogo article").count(), 12);
      if (externalBase) {
        const headers = homeResponse.headers();
        assert.match(headers["content-security-policy"], /script-src 'self'/);
        assert.match(headers["content-security-policy"], /frame-ancestors 'none'/);
        assert.equal(headers["permissions-policy"], "camera=(), microphone=(), geolocation=()");
        assert.ok(!requests.some(url => url.endsWith("/api/catalogo/")), "server-rendered catalog avoids duplicate API request");
        assert.equal(await page.locator("#catalog-initial-data").count(), 1);
        const api = await (await page.request.get(base + "/api/catalogo/")).json();
        assert.equal(api.length, 12);
        assert.ok(!requests.some(url => url.endsWith("/data/productos.json")), "dynamic site must not read legacy JSON");
        const cover = page.locator("#catalogo article img").first();
        assert.match(await cover.getAttribute("src"), /^\/fotos\/.+\/mini-v1\.webp$/);
        await cover.scrollIntoViewIfNeeded();
        await cover.evaluate(img => img.decode());
        assert.ok(!requests.some(url => /\/fotos\/\d+\/[a-f0-9]+\.webp$/.test(url)), "full product photos must not load before opening the gallery");
        assert.ok(!requests.some(url => url.endsWith("/api/fotos-del-sitio/")), "site photos are selected in the HTML");
      }
      const hero = page.locator(".hero-image img");
      await hero.evaluate(img => img.decode());
      assert.ok(await hero.evaluate(img => img.complete && img.naturalWidth > 0));
      assert.match(await hero.evaluate(img => img.currentSrc), /img\/optimized\/v1\/hero-(480|800|1200)\.webp$/);
      assert.ok(!requests.some(url => url.endsWith("/img/IMG_6113-scaled.jpg")), "modern browsers must not download the original heavy hero");
      // Scroll through sections and confirm their real selected resources, not just the HTML.
      for (const image of await page.locator("img[data-site-image]:not([data-site-image=hero])").all()) {
        await image.scrollIntoViewIfNeeded();
        await image.evaluate(img => img.decode());
        assert.match(await image.evaluate(img => img.currentSrc), /img\/optimized\/v1\/.+-(360|640)\.webp$/);
      }
      const credit = page.locator(".site-footer .developer-credit");
      assert.ok(await credit.isVisible());
      const developerUrl = new URL(await credit.getByRole("link",{name:"Conocé MasseDev",exact:true}).getAttribute("href"));
      assert.equal(developerUrl.origin,"https://massedev-ar.github.io");
      assert.equal(developerUrl.searchParams.get("utm_source"),"el_laberinto");
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "horizontal overflow");
      await page.locator('[data-category="fuentes"]').click();
      assert.equal(await page.locator("#catalogo article").count(), 3);
      assert.match(await page.locator('[data-filter="filtro-categoria"]').innerText(), /Fuentes/i);
      await page.locator('[data-filter="filtro-categoria"]').click();
      assert.equal(await page.locator("#catalogo article").count(), 12);
      await page.locator('[data-category=""]').click();
      assert.equal(await page.locator("#catalogo article").count(), 12);
      await page.locator("#buscador").fill("conica");
      assert.equal(await page.locator("#catalogo article").count(), 1);
      assert.match(await page.locator('[data-filter="buscador"]').innerText(), /conica/);
      await page.locator("#advanced-filters summary").click();
      await page.locator("#filtro-estado").selectOption("Pintado");
      await page.locator("#advanced-filters summary").click();
      assert.ok(await page.locator('[data-filter="filtro-estado"]').isVisible(), "hidden advanced filters remain visible as chips");
      const openedMetric = externalBase ? eventResponse("view") : null;
      await page.getByRole("button", {name:"Ver medidas y precios"}).click();
      if (openedMetric) {
        const response = await openedMetric;
        assert.equal(response.status(),204);
        assert.deepEqual(response.request().postDataJSON(), {event:"view",product_ids:[2]});
      }
      assert.equal(await page.locator("#main-content").evaluate(el=>el.inert), true);
      assert.ok(await page.locator("#modal-filter").isVisible());
      assert.equal(await page.getByRole("button", {name:"Agregar 15 cm · Crudo",exact:true}).count(), 0);
      await page.locator("#modal-show-all").click();
      assert.ok(await page.getByRole("button", {name:"Agregar 15 cm · Crudo",exact:true}).isVisible());
      await page.locator("#modal-show-all").click();
      assert.equal(await page.getByRole("button", {name:"Agregar 15 cm · Crudo",exact:true}).count(), 0);
      await page.locator("#modal-show-all").click();
      if (externalBase) {
        assert.match(await page.locator("#modal-img").getAttribute("src"), /^\/fotos\/\d+\/[a-f0-9]+\.webp$/);
        assert.match(await page.locator("#modal-thumbs img").first().getAttribute("src"), /mini-v1\.webp$/);
        assert.match(await page.locator("#modal-detail-link").getAttribute("href"), /^\/productos\/2\//);
        assert.ok(await page.locator("#modal-detail-link").isVisible());
      }
      if (await page.locator("#modal-thumbs button").count() > 1) {
        assert.match(await page.locator("#gallery-count").textContent(), /de/);
        await page.locator("#modal-thumbs button").nth(1).click();
        assert.equal(await page.locator("#modal-thumbs button").nth(1).getAttribute("aria-pressed"), "true");
        await page.locator("#modal-close").focus();
      }
      assert.equal(await page.locator("#modal-close").evaluate(el => document.activeElement === el), true);
      await page.keyboard.press("Shift+Tab");
      assert.equal(await page.locator("#modal-ir-carrito").evaluate(el => document.activeElement === el), true);
      await page.getByRole("button", {name:"Agregar 15 cm · Pintado",exact:true}).click();
      assert.match(await page.locator("#modal-precio .variant-selected:not([hidden])").first().textContent(), /1 unidad/);
      await page.getByRole("button", {name:"Agregar 15 cm · Crudo",exact:true}).click();
      assert.match(await page.locator("#modal-quantity").textContent(), /2 unidades/);
      assert.ok(await page.locator("#modal-ir-carrito").evaluate(el => {
        const rect=el.getBoundingClientRect();
        return rect.bottom <= innerHeight && rect.top >= 0;
      }), "modal checkout button is always inside the viewport");
      await page.locator("#modal-ir-carrito").click();
      assert.equal(await page.locator("#carrito-items .carrito-item").count(), 2);
      await page.locator("#nombre").fill("Prueba automatizada");
      await page.locator("#metodo-pago").selectOption("Efectivo y transferencia bancaria");
      await page.locator("#nota").fill("Validación local");
      assert.ok(await page.locator("#btn-cotizar").evaluate(el => {
        const rect=el.getBoundingClientRect();return rect.bottom <= innerHeight && rect.top >= 0;
      }), "WhatsApp CTA stays inside the viewport while editing");
      await page.locator("#quote-preview summary").click();
      const preview = await page.locator("#quote-message").inputValue();
      assert.match(preview,/Validación local/);
      await page.locator("#copy-quote").click();
      await page.waitForFunction(() => window.__copiedQuote !== null);
      assert.equal(await page.evaluate(() => window.__copiedQuote),preview);
      assert.equal(await page.evaluate(() => window.__quoteUrl),null,"copy does not open WhatsApp");
      await page.evaluate(() => {window.__copyReject = true;});
      await page.locator("#copy-quote").click();
      await page.waitForFunction(() => document.activeElement?.id === "quote-message");
      assert.equal(await page.locator("#quote-message").evaluate(el => el.selectionEnd-el.selectionStart),preview.length);
      const quoteMetric = externalBase ? eventResponse("quote_retail") : null;
      await page.locator("#btn-cotizar").click();
      if (quoteMetric) {
        const response = await quoteMetric;
        assert.equal(response.status(),204);
        assert.deepEqual(response.request().postDataJSON(),{event:"quote_retail",product_ids:[2]});
      }
      const msg = new URL(await page.evaluate(() => window.__quoteUrl)).searchParams.get("text");
      assert.match(msg, /15 cm · Pintado x1/);
      assert.match(msg, /15 cm · Crudo x1/);
      assert.match(msg, /Pago: Efectivo y transferencia bancaria/);
      assert.match(msg, /retiro en el local/i);
      assert.equal(msg, preview, "preview, copied text and WhatsApp draft match");
      await page.keyboard.press("Escape");
      assert.equal(await page.locator("#main-content").evaluate(el => el.inert), false);
      // Closing a consultation returns to its product, not the header.
      assert.equal(await page.getByRole("button",{name:"Ver medidas y precios"}).evaluate(el => document.activeElement === el),true);
      await page.locator('[data-filter="filtro-estado"]').click();
      assert.equal(await page.locator("#filtro-estado").inputValue(),"");
      if (viewport.width <= 720) {
        const quick = page.locator("#quick-cart");
        assert.ok(await quick.isVisible());
        assert.match(await page.locator("#quick-cart-count").innerText(), /2 unidades/);
        await page.locator("#visitanos").scrollIntoViewIfNeeded();
        await quick.click();
        assert.equal(await page.locator("#carrito-items .carrito-item").count(),2);
        assert.equal(await quick.isVisible(),false);
        await page.keyboard.press("Escape");
        assert.equal(await quick.evaluate(el => document.activeElement===el),true);
      }
      await page.reload();
      await page.waitForSelector("#catalogo article button.btn-agregar");
      await page.locator("#btn-carrito-toggle").click();
      assert.equal(await page.locator("#carrito-items .carrito-item").count(), 2);
      await page.keyboard.press("Escape");
      await page.locator('[data-mode-choice="wholesale"]').click();
      assert.equal(await page.locator("#cart-count").textContent(), "0");
      assert.equal(await page.locator('[data-mode-choice="wholesale"]').getAttribute("aria-pressed"), "true");
      assert.match(await page.locator("#catalogo article .card-price").first().textContent(), externalBase ? /2\.240/ : /A consultar/);
      await page.locator("#buscador").fill("conica");
      await page.getByRole("button", {name:"Ver medidas y precios"}).click();
      assert.match(await page.locator("#modal-precio").textContent(), externalBase ? /4\.550/ : /A consultar/);
      const bulkInput = page.getByRole("spinbutton", {name:"Cantidad de 15 cm · Pintado", exact:true});
      await bulkInput.fill("0");
      await page.getByRole("button", {name:"Agregar 15 cm · Pintado", exact:true}).click();
      assert.equal(await page.locator("#cart-count").textContent(), "0");
      await bulkInput.fill("12");
      await page.getByRole("button", {name:"Agregar 15 cm · Pintado", exact:true}).click();
      await page.locator("#modal-ir-carrito").click();
      assert.equal(await page.locator("#carrito-items .carrito-item").count(), 1);
      assert.equal(await page.locator("#cart-count").textContent(), "12");
      const plus = page.getByRole("button",{name:/Sumar una unidad de/});
      const minus = page.getByRole("button",{name:/Restar una unidad de/});
      await plus.click();
      assert.equal(await page.locator("#cart-count").textContent(),"13");
      assert.equal(await plus.evaluate(el=>document.activeElement===el),true);
      await minus.click();
      assert.equal(await page.locator("#cart-count").textContent(),"12");
      const bulkCartInput = page.locator("#carrito-items .quantity-input");
      await bulkCartInput.fill("25");
      await bulkCartInput.press("Tab");
      assert.equal(await page.locator("#cart-count").textContent(), "25");
      await bulkCartInput.fill("0");
      await bulkCartInput.press("Tab");
      assert.equal(await bulkCartInput.inputValue(), "25");
      if (externalBase) {
        assert.match(await page.locator("#total").textContent(), /113\.750/);
        assert.match(await page.locator("#wholesale-progress").textContent(), /86\.250/);
        assert.ok(await page.locator("#btn-cotizar").isDisabled());
        assert.ok(await page.locator("#quote-preview").isHidden());
        await bulkCartInput.fill("44");
        await bulkCartInput.press("Tab");
        assert.match(await page.locator("#total").textContent(), /200\.200/);
        assert.match(await page.locator("#wholesale-progress").textContent(), /Alcanzaste/);
        assert.ok(await page.locator("#btn-cotizar").isEnabled());
      } else {
        assert.equal(await page.locator("#total").textContent(), "A consultar");
        assert.match(await page.locator("#wholesale-progress").textContent(), /Falta confirmar/);
      }
      const wholesaleMetric = externalBase ? eventResponse("quote_wholesale") : null;
      await page.locator("#btn-cotizar").click();
      if (wholesaleMetric) {
        const response = await wholesaleMetric;
        assert.equal(response.status(),204);
        assert.deepEqual(response.request().postDataJSON(),{event:"quote_wholesale",product_ids:[2]});
      }
      const wholesale = new URL(await page.evaluate(() => window.__quoteUrl)).searchParams.get("text");
      assert.match(wholesale, /consulta mayorista/);
      assert.match(wholesale, externalBase ? /Pintado x44/ : /Pintado x25/);
      assert.match(wholesale, externalBase ? /200\.200/ : /Precio a confirmar/);
      assert.match(wholesale, externalBase ? /alcanzada/ : /Total pendiente de confirmar/);
      await page.keyboard.press("Escape");
      await page.reload();
      await page.waitForSelector("#catalogo article button.btn-agregar");
      assert.equal(await page.locator('[data-mode-choice="wholesale"]').getAttribute("aria-pressed"), "true");
      assert.equal(await page.locator("#cart-count").textContent(), externalBase ? "44" : "25");
      await page.locator('[data-mode-choice="retail"]').click();
      assert.equal(await page.locator("#cart-count").textContent(), "2");
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "horizontal overflow with mode selector");
      if (externalBase) {
        const detail = page.locator("#catalogo article h3 a").first();
        const href = await detail.getAttribute("href");
        assert.match(href, /^\/productos\/\d+\/[a-z0-9_-]+\/$/);
        const detailMetric = eventResponse("view");
        await detail.click();
        await page.waitForLoadState("load");
        assert.equal((await detailMetric).status(),204);
        // Intercept navigation; the real contact link must not open a real WhatsApp session.
        await page.locator("[data-product-quote]").evaluate(link => link.addEventListener("click",e => e.preventDefault(),{once:true}));
        const directMetric = eventResponse("quote_direct");
        await page.locator("[data-product-quote]").click();
        assert.equal((await directMetric).status(),204);
        assert.ok(await page.locator(".detail-heading h1").isVisible());
        assert.ok(await page.locator(".site-footer .developer-link").isVisible());
        assert.equal(await page.locator('link[rel="canonical"]').getAttribute("href"), base + href);
        assert.ok(await page.locator(".detail-prices tbody tr").count() > 0);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "product detail overflow");
        await page.getByRole("link", {name:"Elegir cantidades en el catálogo"}).click();
        await page.locator("#modal .quantity-input").first().waitFor({state:"visible"});
        await page.locator("#modal-close").click();
        // Clear the query parameter before testing restored filters.
        await page.goto(base + "/");
        await page.waitForSelector("#catalogo article button.btn-agregar");
        if (viewport.width === 320) {
          const noJS = await browser.newPage({viewport, javaScriptEnabled:false});
          await noJS.goto(base + "/");
          assert.equal(await noJS.locator("#catalogo article h3 a").count(), 12);
          await noJS.locator("#catalogo article h3 a").first().click();
          assert.ok(await noJS.locator(".detail-heading h1").isVisible());
          assert.ok(await noJS.getByRole("link", {name:"Consultar por WhatsApp"}).isVisible());
          await noJS.close();
        }
      }
      // Exercise the public UI with configured commercial data without modifying the test database.
      if (externalBase && viewport.width === 390) {
        await page.route(base + "/", async route => {
          const response = await route.fetch();
          const html = await response.text();
          const updated = html.replace(/(<script id="catalog-initial-data" type="application\/json">)([\s\S]*?)(<\/script>)/,
            (_, start, json, end) => {
              const payload = JSON.parse(json);
              const product = payload.find(p => p.id === 2);
              product.colecciones = [{slug:"prueba-coleccion", nombre:"Colección prueba"}];
              product.destacado = true;
              product.opciones = product.opciones.map(o => ({...o, wholesale_price:1234}));
              return start + JSON.stringify(payload) + end;
            });
          assert.notEqual(updated, html);
          await route.fulfill({response, body:updated});
        });
        await page.reload();
        await page.waitForSelector("#catalogo article button.btn-agregar");
        assert.match(await page.locator("#catalogo article").first().textContent(), /Destacado/);
        assert.match(await page.locator("#catalogo article").first().textContent(), /Colección prueba/);
        await page.locator("#filtro-coleccion").selectOption("prueba-coleccion");
        assert.equal(await page.locator("#catalogo article").count(), 1);
        await page.locator('[data-mode-choice="wholesale"]').click();
        assert.match(await page.locator(".card-price").textContent(), /1\.234/);
        await page.getByRole("button", {name:"Ver medidas y precios"}).click();
        assert.match(await page.locator("#modal-precio").textContent(), /1\.234/);
        await page.locator("#modal-close").click();
        await page.locator("#btn-carrito-toggle").click();
        assert.match(await page.locator("#total").textContent(), /54\.296/);
        await page.keyboard.press("Escape");
        await page.locator("#filtro-coleccion").selectOption("");
        await page.locator("#filtro-destacados").selectOption("featured");
        assert.equal(await page.locator("#catalogo article").count(), 1);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      }
      if (!externalBase) assert.equal(metricEvents.length,0,"GitHub Pages fallback does not send analytics");
      assert.ok(metricEvents.every(payload => Object.keys(payload).length === 2 &&
        Array.isArray(payload.product_ids) && payload.product_ids.every(Number.isSafeInteger)),
        "analytics payload contains event and product IDs only");
      assert.deepEqual(errors, []);
      assert.deepEqual(policyViolations, [], "storefront features must work within the enforced browser policy");
      await page.close();
      console.log(`Browser smoke passed: ${viewport.width}×${viewport.height}`);
    }
  } finally {
    await browser?.close();
    if (!externalBase) server.close();
  }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
