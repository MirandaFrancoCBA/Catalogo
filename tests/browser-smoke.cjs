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
      page.on("request", request => requests.push(request.url()));
      page.on("pageerror", error => errors.push(error.message));
      await page.route("**/*", route => route.request().url().startsWith(base) ? route.continue() : route.abort());
      // Never submit a real WhatsApp message from a test.
      await page.addInitScript(() => { window.__quoteUrl = null; window.open = url => { window.__quoteUrl = url; return null; }; });
      await page.goto(base + "/");
      await page.waitForSelector("#catalogo article button.btn-agregar");
      assert.equal(await page.locator("#catalogo article").count(), 12);
      if (externalBase) {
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
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "horizontal overflow");
      await page.locator('[data-category="fuentes"]').click();
      assert.equal(await page.locator("#catalogo article").count(), 3);
      await page.locator('[data-category=""]').click();
      assert.equal(await page.locator("#catalogo article").count(), 12);
      await page.locator("#buscador").fill("conica");
      assert.equal(await page.locator("#catalogo article").count(), 1);
      await page.getByRole("button", {name:"Ver medidas y precios"}).click();
      assert.equal(await page.locator("#main-content").evaluate(el=>el.inert), true);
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
      await page.getByRole("button", {name:"Agregar 15 cm · Crudo",exact:true}).click();
      await page.locator("#modal-ir-carrito").click();
      assert.equal(await page.locator("#carrito-items .carrito-item").count(), 2);
      await page.locator("#nombre").fill("Prueba automatizada");
      await page.locator("#metodo-pago").selectOption("Transferencia bancaria");
      await page.locator("#nota").fill("Validación local");
      await page.locator("#btn-cotizar").click();
      const msg = new URL(await page.evaluate(() => window.__quoteUrl)).searchParams.get("text");
      assert.match(msg, /15 cm · Pintado x1/);
      assert.match(msg, /15 cm · Crudo x1/);
      assert.match(msg, /Pago: Transferencia bancaria/);
      assert.match(msg, /retiro en el local/i);
      await page.keyboard.press("Escape");
      assert.equal(await page.locator("#main-content").evaluate(el => el.inert), false);
      await page.reload();
      await page.waitForSelector("#catalogo article button.btn-agregar");
      await page.locator("#btn-carrito-toggle").click();
      assert.equal(await page.locator("#carrito-items .carrito-item").count(), 2);
      await page.keyboard.press("Escape");
      await page.locator('[data-mode-choice="wholesale"]').click();
      assert.equal(await page.locator("#cart-count").textContent(), "0");
      assert.equal(await page.locator('[data-mode-choice="wholesale"]').getAttribute("aria-pressed"), "true");
      assert.match(await page.locator("#catalogo article .card-price").first().textContent(), /A consultar/);
      await page.locator("#buscador").fill("conica");
      await page.getByRole("button", {name:"Ver medidas y precios"}).click();
      assert.match(await page.locator("#modal-precio").textContent(), /A consultar/);
      const bulkInput = page.getByRole("spinbutton", {name:"Cantidad de 15 cm · Pintado", exact:true});
      await bulkInput.fill("0");
      await page.getByRole("button", {name:"Agregar 15 cm · Pintado", exact:true}).click();
      assert.equal(await page.locator("#cart-count").textContent(), "0");
      await bulkInput.fill("12");
      await page.getByRole("button", {name:"Agregar 15 cm · Pintado", exact:true}).click();
      await page.locator("#modal-ir-carrito").click();
      assert.equal(await page.locator("#carrito-items .carrito-item").count(), 1);
      assert.equal(await page.locator("#cart-count").textContent(), "12");
      const bulkCartInput = page.locator("#carrito-items .quantity-input");
      await bulkCartInput.fill("25");
      await bulkCartInput.press("Tab");
      assert.equal(await page.locator("#cart-count").textContent(), "25");
      await bulkCartInput.fill("0");
      await bulkCartInput.press("Tab");
      assert.equal(await bulkCartInput.inputValue(), "25");
      assert.equal(await page.locator("#total").textContent(), "A consultar");
      await page.locator("#btn-cotizar").click();
      const wholesale = new URL(await page.evaluate(() => window.__quoteUrl)).searchParams.get("text");
      assert.match(wholesale, /consulta mayorista/);
      assert.match(wholesale, /Pintado x25/);
      assert.match(wholesale, /Precio a confirmar/);
      assert.match(wholesale, /Total pendiente de confirmar/);
      await page.keyboard.press("Escape");
      await page.reload();
      await page.waitForSelector("#catalogo article button.btn-agregar");
      assert.equal(await page.locator('[data-mode-choice="wholesale"]').getAttribute("aria-pressed"), "true");
      assert.equal(await page.locator("#cart-count").textContent(), "25");
      await page.locator('[data-mode-choice="retail"]').click();
      assert.equal(await page.locator("#cart-count").textContent(), "2");
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "horizontal overflow with mode selector");
      if (externalBase) {
        const detail = page.locator("#catalogo article h3 a").first();
        const href = await detail.getAttribute("href");
        assert.match(href, /^\/productos\/\d+\/[a-z0-9_-]+\/$/);
        await detail.click();
        await page.waitForLoadState("load");
        assert.ok(await page.locator(".detail-heading h1").isVisible());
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
        assert.match(await page.locator("#total").textContent(), /30\.850/);
        await page.keyboard.press("Escape");
        await page.locator("#filtro-coleccion").selectOption("");
        await page.locator("#filtro-destacados").selectOption("featured");
        assert.equal(await page.locator("#catalogo article").count(), 1);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      }
      assert.deepEqual(errors, []);
      await page.close();
      console.log(`Browser smoke passed: ${viewport.width}×${viewport.height}`);
    }
  } finally {
    await browser?.close();
    if (!externalBase) server.close();
  }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
