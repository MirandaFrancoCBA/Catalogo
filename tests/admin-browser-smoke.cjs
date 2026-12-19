"use strict";
const { chromium } = require("playwright");
const path = require("node:path");
const assert = require("node:assert/strict");

// Only run on the temporary database used by CI, never against production.
const base = process.env.CATALOG_TEST_URL;
if (!base || new URL(base).hostname !== "127.0.0.1") throw new Error("This test requires the local CI server");
const username = process.env.DJANGO_SUPERUSER_USERNAME;
const password = process.env.DJANGO_SUPERUSER_PASSWORD;
if (!username || !password) throw new Error("Missing test-only admin credentials");
const photo = path.join(__dirname, "..", "img", "ceramica", "pintada2.jpeg");

async function verify() {
  const browser = await chromium.launch({headless:true});
  try {
    for (const viewport of [{width:1280,height:900},{width:390,height:844},{width:320,height:740}]) {
      const page = await browser.newPage({viewport});
      await page.goto(base + "/admin/");
      await page.locator("#id_username").fill(username);
      await page.locator("#id_password").fill(password);
      await page.locator("#login-form input[type='submit']").click();
      await page.locator(".dashboard-card").first().waitFor();
      assert.equal(await page.locator(".dashboard-card").count(),8);
      await page.getByRole("link",{name:"Revisar catálogo",exact:true}).click();
      await page.locator("#readiness-published").waitFor({state:"visible"});
      assert.equal(await page.locator("#readiness-published").innerText(), "12");
      assert.ok(await page.locator("#readiness-wholesale").isVisible());
      const csvHref = await page.getByRole("link",{name:"Descargar lista CSV",exact:true}).getAttribute("href");
      const csvResponse = await page.request.get(base + csvHref);
      assert.equal(csvResponse.status(),200);
      assert.match(csvResponse.headers()["content-disposition"],/el-laberinto-lista-precios\.csv/);
      const csvBody = await csvResponse.text();
      assert.match(csvBody,/Precio mayorista \(ARS\)/);
      assert.match(csvBody,/Maceta Ollita;Macetas;15 cm · Crudo;15,00;Crudo;3200;2240;Sí;Sí/);
      assert.equal(csvBody.trim().split(/\r?\n/).length,94);
      assert.ok(await page.locator('[href$="#variants-group"]').first().isVisible());
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),true,"readiness overflow");
      await page.goto(base + "/admin/");
      await page.getByRole("link",{name:"Ver estadísticas",exact:true}).click();
      await page.locator("#stats-opens").waitFor({state:"visible"});
      assert.ok(await page.locator("#stats-quotes").isVisible());
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "statistics overflow");
      await page.locator("#statistics-days").selectOption("7");
      await page.getByRole("button",{name:"Ver período",exact:true}).click();
      assert.equal(await page.locator("#statistics-days").inputValue(), "7");
      await page.goto(base + "/admin/");
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),true,"dashboard overflow");
      await page.getByRole("link",{name:"Ver galería",exact:true}).click();
      await page.locator(".site-photo-card").first().waitFor();
      assert.equal(await page.locator(".site-photo-card").count(),7);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),true,"gallery overflow");
      const hero = page.locator('[data-photo-slot="hero"]');
      assert.match(await hero.locator("img").getAttribute("src"), /img\//);
      await hero.getByRole("link",{name:"Reemplazar foto",exact:true}).click();
      assert.equal(await page.locator("#id_slot").inputValue(),"hero");
      await page.locator("#id_upload").setInputFiles(photo);
      assert.match(await page.locator("[data-photo-preview] img").getAttribute("src"), /^blob:/);
      await page.locator("[data-photo-preview] img").evaluate(img => img.decode());
      assert.match(await page.locator("[data-photo-status]").innerText(),/Vista previa sin guardar/);
      if (viewport.width === 320) {
        await page.locator("#id_alt_text").fill("Portada de prueba CI");
        await page.locator('input[name="_save"]').click();
        await page.locator('[data-photo-slot="hero"] .is-custom').waitFor();
        const response = await page.request.get(base + "/api/fotos-del-sitio/");
        const photos = await response.json();
        assert.equal(photos.hero.alt,"Portada de prueba CI");
      }
      await page.goto(base + "/admin/");
      await page.getByRole("link", {name:"Editar página", exact:true}).click();
      await page.waitForURL("**/admin/catalog/sitecontent/1/change/");
      await page.locator("#id_hero_title").waitFor({state:"visible"});
      assert.ok(await page.locator("#id_whatsapp").isVisible());
      assert.equal(await page.locator("#id_wholesale_minimum").inputValue(), "200000");
      if (viewport.width === 320) {
        await page.locator("#id_hero_title").fill("Portada de prueba CI");
        await page.locator("#id_opening_hours").fill("Lunes a sábado: 9 a 14");
        await page.locator("#id_wholesale_minimum").fill("250000");
        await page.locator("#id_whatsapp").fill("5491112345678");
        await page.locator('input[name="_save"]').click();
        await page.goto(base + "/admin/");
        await page.getByRole("link", {name:"Agregar novedad",exact:true}).click();
        await page.locator("#id_title").fill("Promoción de prueba CI");
        await page.locator("#id_body").fill("Novedad temporal para pruebas.");
        await page.locator("#id_is_published").check();
        await page.locator('input[name="_save"]').click();
        const publicRequests = [];
        page.on("request", req => publicRequests.push(req.url()));
        await page.goto(base + "/");
        await page.locator("#catalogo article button.btn-agregar").first().waitFor();
        assert.match(await page.locator(".hero-image img").getAttribute("src"), /^\/fotos-del-sitio\//);
        await page.locator(".hero-image img").evaluate(img => img.decode());
        assert.match(await page.locator(".hero-image img").evaluate(img => img.currentSrc), /\/fotos-del-sitio\//);
        assert.ok(!publicRequests.some(url => url.includes("/img/IMG_6113-scaled.jpg") || url.includes("/img/optimized/v1/hero-")), "custom hero must not load either original or optimized fallback");
        assert.ok(!publicRequests.some(url => url.endsWith("/api/fotos-del-sitio/")));
        assert.match(await page.locator("#hero-title").innerText(), /Portada de prueba CI/);
        assert.match(await page.locator(".opening-hours").innerText(), /Lunes a sábado/);
        assert.match(await page.locator(".notice-card").innerText(), /Promoción de prueba CI/);
        assert.equal(await page.locator('meta[name="site-whatsapp"]').getAttribute("content"), "5491112345678");
        assert.equal(await page.locator('meta[name="wholesale-minimum"]').getAttribute("content"), "250000");
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "edited public page overflow");
        await page.evaluate(() => { window.open = url => { window.__quoteUrl = url; return null; }; });
        await page.getByRole("button", {name:"Ver medidas y precios"}).first().click();
        await page.locator("#modal-precio button").first().click();
        await page.locator("#modal-ir-carrito").click();
        await page.locator("#btn-cotizar").click();
        assert.equal(new URL(await page.evaluate(() => window.__quoteUrl)).pathname, "/5491112345678");
      }
      await page.goto(base + "/admin/catalog/product/");
      assert.ok(await page.locator(".product-thumb").count() >= 12);
      assert.match(await page.locator(".product-thumb").first().getAttribute("src"), /preview=1/);
      await page.locator("#result_list").getByRole("link",{name:"Maceta Ollita",exact:true}).click();
      await page.locator(".product-quick-nav").waitFor({state:"visible"});
      await page.locator(".product-quick-nav").getByRole("link", {name:"Precios",exact:true}).click();
      assert.equal(new URL(page.url()).hash, "#variants-group");
      assert.ok(await page.locator(".product-quick-save").isVisible());
      await page.locator(".product-quick-nav").getByRole("link", {name:"Fotos",exact:true}).click();
      assert.equal(new URL(page.url()).hash, "#images-group");
      if (viewport.width === 320) {
        await page.locator(".product-quick-nav").getByRole("link", {name:"Datos",exact:true}).click();
        await page.locator("#id_description").fill("Descripción de prueba con guardado rápido.");
        await page.locator(".product-quick-save").click();
        await page.waitForURL(url => url.pathname === "/admin/catalog/product/");
        const catalog = await (await page.request.get(base + "/api/catalogo/")).json();
        assert.equal(catalog.find(p=>p.id===1).descripcion, "Descripción de prueba con guardado rápido.");
        await page.locator("#result_list").getByRole("link",{name:"Maceta Ollita",exact:true}).click();
        await page.locator(".product-quick-nav").waitFor({state:"visible"});
      }
      await page.locator("#images-group .add-row a").click();
      const upload = page.locator("#images-group .inline-related:not(.empty-form) input[data-catalog-photo-upload]").last();
      await upload.setInputFiles(photo);
      const row = page.locator("#images-group .inline-related:not(.empty-form)").last();
      assert.match(await row.locator("[data-photo-preview] img").getAttribute("src"),/^blob:/);
      await row.locator("[data-photo-preview] img").evaluate(img => img.decode());
      assert.ok(await page.locator("#variants-group .field-retail_price input").first().isVisible());
      const dimensions = await page.evaluate(() => ({
        width: window.innerWidth, scroll: document.documentElement.scrollWidth
      }));
      assert.ok(dimensions.scroll <= dimensions.width + 1, "product edit form overflow: " + JSON.stringify(dimensions));
      await page.goto(base + "/admin/");
      await page.getByRole("link", {name:"Ajustar precios", exact:true}).click();
      await page.locator("#id_product").selectOption("1");
      await page.locator("#id_percentage").fill("10");
      await page.locator("#id_rounding").selectOption("1");
      const before = await (await page.request.get(base + "/api/catalogo/")).json();
      await page.getByRole("button", {name:"Calcular vista previa", exact:true}).click();
      await page.locator(".bulk-result").first().waitFor();
      assert.match(await page.locator(".bulk-preview").innerText(), /2\.240 → /);
      assert.match(await page.locator(".bulk-preview").innerText(), /3\.200 → /);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "bulk prices overflow");
      assert.deepEqual(await (await page.request.get(base + "/api/catalogo/")).json(), before);
      if (viewport.width === 320) {
        await page.getByRole("button", {name:/Confirmar.*cambios/}).click();
        await page.locator(".messagelist .success").waitFor();
        const after = await (await page.request.get(base + "/api/catalogo/")).json();
        const oldProduct = before.find(p => p.id === 1);
        const newProduct = after.find(p => p.id === 1);
        assert.deepEqual(newProduct.opciones.map(o => o.price), oldProduct.opciones.map(o => Math.round(o.price * 1.1)));
        assert.deepEqual(newProduct.opciones.map(o => o.wholesale_price), oldProduct.opciones.map(o => o.wholesale_price === null ? null : Math.round(o.wholesale_price * 1.1)));
        assert.deepEqual(after.filter(p => p.id !== 1), before.filter(p => p.id !== 1));
        await page.goto(base + "/admin/");
        await page.getByRole("link",{name:"Agregar colección",exact:true}).click();
        await page.locator("#id_name").fill("Botánica de prueba CI");
        await page.locator("#id_slug").fill("botanica-prueba-ci");
        await page.locator("#id_description").fill("Diseños florales de prueba.");
        await page.locator("#id_cover_alt_text").fill("Portada floral de prueba");
        await page.locator('input[name="products"][value="1"]').check();
        await page.locator("#id_cover_upload").setInputFiles(photo);
        assert.match(await page.locator("[data-photo-preview] img").getAttribute("src"),/^blob:/);
        await page.locator("[data-photo-preview] img").evaluate(img => img.decode());
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "collection editor overflow");
        await page.locator('input[name="_save"]').click();
        await page.waitForURL("**/admin/catalog/collection/");
        await page.goto(base + "/");
        await page.locator(".collection-card").first().waitFor({state:"visible"});
        assert.equal(await page.locator(".collection-card").count(),1);
        assert.match(await page.locator(".collection-card img").getAttribute("src"),/^\/fotos-colecciones\//);
        await page.locator(".collection-card img").scrollIntoViewIfNeeded();
        await page.locator(".collection-card img").evaluate(img => img.decode());
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "collection card overflow");
        await page.locator(".collection-card").click();
        await page.waitForSelector("#catalogo article button.btn-agregar");
        assert.equal(await page.locator("#filtro-coleccion").inputValue(),"botanica-prueba-ci");
        assert.equal(await page.locator("#catalogo article").count(),1);
        await page.locator("#btn-limpiar-filtros").click();
        assert.equal(await page.locator("#catalogo article").count(),12);
        assert.equal(new URL(page.url()).searchParams.get("coleccion"),null);
      }
      await page.close();
      console.log("Admin browser passed: " + viewport.width + "×" + viewport.height);
    }
  } finally {
    await browser.close();
  }
}
verify().catch(error => {console.error(error);process.exitCode=1;});
