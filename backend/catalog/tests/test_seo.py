import json
import re
from xml.etree import ElementTree

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.html import escape

from catalog.images import make_preview_v1, optimize_image
from catalog.models import Category, Collection, Product, ProductImage, SiteContent, SitePhoto, Variant
from .test_catalog import uploaded_photo


class SeoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Macetas", slug="macetas")
        cls.product = Product.objects.create(name="Maceta artesanal", slug="maceta-artesanal", category=cls.category,
                                             is_published=True, description="Hecha a mano.")
        cls.variant = Variant.objects.create(product=cls.product, name="15 cm", retail_price=3200)
        photo = optimize_image(uploaded_photo())
        cls.image = ProductImage.objects.create(product=cls.product, data=photo.data,
            preview_data=make_preview_v1(photo.data), sha256=photo.sha256, width=photo.width, height=photo.height,
            alt_text="Maceta en el taller")
        Variant.objects.create(product=cls.product, name="Oculta", retail_price=400, is_active=False)

    def detail_url(self):
        return reverse("product-detail", args=[self.product.pk, self.product.slug])

    def sitemap_urls(self):
        response = self.client.get(reverse("sitemap"))
        self.assertEqual(response.status_code, 200)
        root = ElementTree.fromstring(response.content)
        return [node.text for node in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]

    def test_home_contains_real_links_and_same_initial_data_as_api(self):
        page = self.client.get(reverse("home"))
        self.assertContains(page, f'href="{self.detail_url()}"')
        self.assertContains(page, "Maceta artesanal")
        self.assertContains(page, "$ 3.200")
        raw = re.search(r'<script id="catalog-initial-data" type="application/json">(.*?)</script>', page.content.decode(), re.S)[1]
        api = self.client.get(reverse("public-catalog"))
        self.assertEqual(json.loads(raw), api.json())
        self.assertEqual(api.json()[0]["url"], self.detail_url())
        self.assertEqual(api["X-Robots-Tag"], "noindex")

    def test_detail_metadata_prices_photos_and_no_fabricated_data(self):
        response = self.client.get(self.detail_url(), {"utm_source": "test"}, secure=True)
        canonical = "https://testserver" + self.detail_url()
        self.assertContains(response, f'<link rel="canonical" href="{canonical}">')
        self.assertContains(response, f'<meta property="og:url" content="{canonical}">')
        self.assertContains(response, "<h1>Maceta artesanal</h1>")
        self.assertContains(response, "$ 3.200")
        self.assertContains(response, "A consultar")
        self.assertNotContains(response, "Oculta")
        self.assertContains(response, "Maceta en el taller")
        self.assertContains(response, f'/?producto={self.product.pk}#catalogo-seccion')
        scripts = [json.loads(item) for item in re.findall(r'<script type="application/ld\+json">(.*?)</script>', response.content.decode(), re.S)]
        self.assertEqual(scripts[0]["@type"], "ItemPage")
        self.assertEqual(scripts[0]["url"], canonical)
        self.assertEqual(scripts[1]["@type"], "BreadcrumbList")
        self.assertNotIn("offers", scripts[0])
        self.assertNotIn("aggregateRating", scripts[0])
        self.assertIn("no-store", response["Cache-Control"])

    def test_developer_credit_is_visible_on_home_and_product_without_javascript(self):
        for url in (reverse("home"), self.detail_url()):
            page = self.client.get(url)
            self.assertContains(page, "¿Querés una web así para tu negocio?")
            self.assertContains(page, "Conocé MasseDev")
            self.assertContains(page, 'href="https://massedev-ar.github.io/?utm_source=el_laberinto&amp;utm_medium=referral&amp;utm_campaign=portfolio"')
            self.assertContains(page, 'class="container developer-credit"', count=1)

    def test_visibility_consistent_across_public_surfaces(self):
        url = self.detail_url()
        for model, obj, field in [(Product, self.product, "is_published"), (Category, self.category, "is_active"),
                                  (Variant, self.variant, "is_active"), (ProductImage, self.image, "is_active")]:
            with self.subTest(field=field, model=model.__name__):
                model.objects.filter(pk=obj.pk).update(**{field:False})
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertNotContains(self.client.get(reverse("home")), f'href="{url}"')
                self.assertEqual(self.client.get(reverse("public-catalog")).json(), [])
                self.assertEqual(self.sitemap_urls(), ["http://testserver/"])
                model.objects.filter(pk=obj.pk).update(**{field:True})
        self.assertEqual(self.sitemap_urls(), ["http://testserver/", "http://testserver" + url])

    def test_renamed_product_redirects_and_sitemap_uses_current_url(self):
        old = self.detail_url()
        self.product.slug = "nuevo-modelo"
        self.product.save()
        new = self.detail_url()
        self.assertRedirects(self.client.get(old), new, status_code=301)
        self.assertIn("http://testserver" + new, self.sitemap_urls())
        self.assertNotIn("http://testserver" + old, self.sitemap_urls())
        self.assertEqual(self.client.get("/productos/999/inexistente/").status_code, 404)

    def test_metadata_and_initial_json_are_safe_with_hostile_text(self):
        text = '</script><img src=x onerror=alert(1)> & "'
        self.product.description = text
        self.product.name = text
        self.product.save()
        for url in (self.detail_url(), reverse("home")):
            response = self.client.get(url)
            self.assertNotContains(response, "<img src=x onerror=alert(1)>")
            self.assertContains(response, escape(text))

    def test_updates_photo_social_metadata_and_product_contact(self):
        photo = optimize_image(uploaded_photo("blue"))
        hero = SitePhoto.objects.create(slot="hero", alt_text="Portada nueva", data=photo.data,
            sha256=photo.sha256, width=photo.width, height=photo.height)
        url = reverse("site-photo", args=[hero.pk, hero.sha256])
        page = self.client.get(reverse("home"))
        self.assertContains(page, f'<meta property="og:image" content="http://testserver{url}">')
        self.assertContains(page, '<meta property="og:image:alt" content="Portada nueva">')
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page.content.decode(), re.S)[1])
        self.assertEqual(schema["image"], "http://testserver" + url)
        SiteContent.objects.filter(pk=1).update(whatsapp="5491112345678")
        self.assertContains(self.client.get(self.detail_url()), "https://wa.me/5491112345678?text=")

    def test_robots_references_sitemap_and_does_not_block_public_assets(self):
        response = self.client.get(reverse("robots"))
        self.assertContains(response, "Sitemap: http://testserver/sitemap.xml")
        for path in ("/admin/", "/admin-fotos/", "/admin-fotos-del-sitio/", "/admin-fotos-colecciones/"):
            self.assertContains(response, f"Disallow: {path}")
        self.assertNotContains(response, "Disallow: /productos/")
        self.assertNotContains(response, "Disallow: /fotos/")
        self.assertNotContains(response, "Disallow: /fotos-colecciones/")
        self.assertNotContains(response, "Disallow: /api/")
        self.assertEqual(self.client.head(reverse("sitemap")).status_code, 200)

    @override_settings(GOOGLE_SITE_VERIFICATION="test-public-verification_token-123")
    def test_optional_site_verification_is_in_public_home_head_only(self):
        page = self.client.get(reverse("home"))
        head = page.content.decode().split("</head>", 1)[0]
        tag = '<meta name="google-site-verification" content="test-public-verification_token-123">'
        self.assertIn(tag, head)
        self.assertContains(page, tag, count=1)
        self.assertNotContains(self.client.get(self.detail_url()), "google-site-verification")

    @override_settings(GOOGLE_SITE_VERIFICATION="")
    def test_blank_verification_does_not_emit_tag(self):
        self.assertNotContains(self.client.get(reverse("home")), "google-site-verification")

    @override_settings(GOOGLE_SITE_VERIFICATION='"><script>alert(1)</script>')
    def test_invalid_verification_does_not_emit_markup(self):
        page = self.client.get(reverse("home"))
        self.assertNotContains(page, "google-site-verification")
        self.assertNotContains(page, "<script>alert(1)</script>")

    def test_collection_cards_filters_cover_and_visibility(self):
        self.assertNotContains(self.client.get(reverse("home")), 'id="colecciones"')
        collection = Collection.objects.create(name="Botánica", slug="botanica", description="Piezas florales")
        empty = Collection.objects.create(name="Vacía", slug="vacia")
        hidden = Collection.objects.create(name="Oculta", slug="oculta", is_active=False)
        self.product.collections.add(collection, hidden)
        other = Product.objects.create(name="Otro producto", slug="otro-producto", category=self.category, is_published=True)
        Variant.objects.create(product=other, name="Única", retail_price=100)
        ProductImage.objects.create(product=other, data=self.image.data, preview_data=self.image.preview_data,
            sha256=self.image.sha256, width=self.image.width, height=self.image.height)
        page = self.client.get(reverse("home"))
        self.assertContains(page, 'id="colecciones"')
        self.assertContains(page, "Botánica")
        self.assertContains(page, "Piezas florales")
        self.assertContains(page, "?coleccion=botanica#catalogo-seccion")
        self.assertNotContains(page, "?coleccion=vacia")
        self.assertNotContains(page, "?coleccion=oculta")
        self.assertNotContains(page, "fotos-colecciones/")
        page = self.client.get(reverse("home"), {"coleccion": "botanica"})
        self.assertContains(page, f'<h3><a href="{self.detail_url()}">Maceta artesanal</a></h3>')
        self.assertNotContains(page, f'<h3><a href="/productos/{other.pk}/otro-producto/">Otro producto</a></h3>')
        self.assertEqual(self.client.get(reverse("public-catalog")).json()[0]["colecciones"], [{"slug": "botanica", "nombre": "Botánica"}])
        from hashlib import sha256
        data = make_preview_v1(self.image.data)
        collection.cover_data = data
        collection.cover_sha256 = sha256(data).hexdigest()
        collection.cover_alt_text = "Portada floral"
        collection.save()
        url = reverse("collection-cover", args=[collection.pk, collection.cover_sha256])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/webp")
        self.assertEqual(response.content, data)
        page = self.client.get(reverse("home"))
        self.assertContains(page, url)
        self.assertContains(page, 'alt="Portada floral"')
        self.assertEqual(self.client.get(url, headers={"If-None-Match": response["ETag"]}).status_code, 304)
        self.assertEqual(self.client.get(reverse("admin-collection-cover", args=[collection.pk])).status_code, 302)
        collection.is_active = False
        collection.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotContains(self.client.get(reverse("home")), 'id="colecciones"')
