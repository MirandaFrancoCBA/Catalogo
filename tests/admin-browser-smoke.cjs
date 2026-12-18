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
      assert.equal(await page.locator(".dashboard-card").count(),4);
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
      await page.goto(base + "/admin/catalog/product/");
      assert.ok(await page.locator(".product-thumb").count() >= 12);
      await page.getByRole("link",{name:"Maceta Ollita",exact:true}).click();
      await page.locator("#images-group .add-row a").click();
      const upload = page.locator("#images-group .inline-related:not(.empty-form) input[data-catalog-photo-upload]").last();
      await upload.setInputFiles(photo);
      const row = page.locator("#images-group .inline-related:not(.empty-form)").last();
      assert.match(await row.locator("[data-photo-preview] img").getAttribute("src"),/^blob:/);
      await row.locator("[data-photo-preview] img").evaluate(img => img.decode());
      assert.ok(await page.locator("#variants-group .field-retail_price input").first().isVisible());
      await page.close();
      console.log("Admin browser passed: " + viewport.width + "×" + viewport.height);
    }
  } finally {
    await browser.close();
  }
}
verify().catch(error => {console.error(error);process.exitCode=1;});
