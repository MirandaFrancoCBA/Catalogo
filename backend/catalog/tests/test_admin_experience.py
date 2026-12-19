import csv
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalog.images import optimize_image
from catalog.models import Collection, Product, ProductImage, SitePhoto, Variant
from catalog.site_photos import original_site_photos
from .test_catalog import uploaded_photo


class AdminExperienceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("initialize_catalog", stdout=StringIO())
        call_command("setup_catalog_editors", stdout=StringIO())
        cls.editor = get_user_model().objects.create_user("editor-ui", password="Just-for-tests-2050", is_staff=True)
        cls.editor.groups.add(Group.objects.get(name="Editores del catálogo"))

    def setUp(self):
        self.client.force_login(self.editor)

    def test_dashboard_shows_eight_catalog_cards_and_not_user_administration(self):
        page = self.client.get(reverse("admin:index"))
        self.assertContains(page, "Administrá tu catálogo")
        for card in ("products", "site-photos", "categories", "collections", "site-content", "notices", "bulk-prices", "statistics"):
            self.assertContains(page, f'data-dashboard-card="{card}"')
        self.assertNotContains(page, reverse("admin:auth_user_changelist"))
        self.assertContains(page, "catalog/admin/panel.css")
        self.assertContains(page, "catalog/admin/photo-preview.js")

    def test_gallery_starts_with_every_current_fallback_and_prefills_slot(self):
        fallback = original_site_photos()
        self.assertEqual(set(fallback), set(SitePhoto.Slot.values))
        response = self.client.get(reverse("admin:catalog_sitephoto_changelist"))
        self.assertEqual(len(response.context["photo_cards"]), 7)
        for card in response.context["photo_cards"]:
            self.assertEqual(card["url"], reverse("original-photo", args=[fallback[card["slot"]]["path"]]))
            self.assertEqual(card["status"], "Foto original")
            self.assertEqual(card["action_label"], "Reemplazar foto")
        form_page = self.client.get(reverse("admin:catalog_sitephoto_add"), {"slot": "hero"})
        self.assertEqual(form_page.context["adminform"].form.initial["slot"], "hero")
        self.assertEqual(form_page.context["adminform"].form.initial["alt_text"], fallback["hero"]["alt"])
        self.assertContains(form_page, "data-catalog-photo-upload")
        self.assertEqual(self.client.get(reverse("admin:catalog_sitephoto_table")).status_code, 200)

    def test_gallery_uses_actual_custom_image_and_falls_back_if_hidden(self):
        optimized = optimize_image(uploaded_photo("orange"))
        photo = SitePhoto.objects.create(slot=SitePhoto.Slot.HERO, alt_text="Mi portada",
            data=optimized.data, sha256=optimized.sha256, width=optimized.width, height=optimized.height)
        response = self.client.get(reverse("admin:catalog_sitephoto_changelist"))
        hero = response.context["photo_cards"][0]
        self.assertEqual(hero["url"], reverse("admin-site-photo", args=[photo.pk]))
        self.assertEqual(hero["status"], "Personalizada")
        self.assertEqual(hero["action_label"], "Cambiar foto")
        photo.is_active = False
        photo.save()
        hero = self.client.get(reverse("admin:catalog_sitephoto_changelist")).context["photo_cards"][0]
        self.assertFalse(hero["custom_active"])
        self.assertIn("oculta", hero["status"])
        self.assertEqual(hero["url"], reverse("original-photo", args=[original_site_photos()["hero"]["path"]]))

    def test_gallery_respects_read_only_and_absent_permissions(self):
        viewer = get_user_model().objects.create_user("viewer-ui", password="Just-for-tests-2050", is_staff=True)
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(reverse("admin:catalog_sitephoto_changelist")).status_code, 403)
        viewer.user_permissions.add(Permission.objects.get(codename="view_sitephoto"))
        page = self.client.get(reverse("admin:catalog_sitephoto_changelist"))
        self.assertEqual(page.status_code, 200)
        self.assertTrue(all("action_url" not in card for card in page.context["photo_cards"]))
        self.assertEqual(self.client.get(reverse("admin:catalog_sitephoto_add")).status_code, 403)

    def test_product_list_thumbnail_prices_and_edit_form_preview(self):
        product = Product.objects.get(pk=1)
        page = self.client.get(reverse("admin:catalog_product_changelist"))
        self.assertContains(page, 'class="product-thumb"')
        self.assertContains(page, "$ 3.200")
        image = ProductImage.objects.filter(product=product, is_active=True).order_by("position", "id").first()
        self.assertContains(page, reverse("admin-photo", args=[image.pk]))
        change = self.client.get(reverse("admin:catalog_product_change", args=[product.pk]))
        self.assertContains(change, "data-photo-preview")
        self.assertContains(change, "data-catalog-photo-upload")
        self.assertContains(change, 'inputmode="numeric"')
        self.assertContains(change, 'class="product-quick-nav"')
        self.assertContains(change, 'href="#variants-group"')
        self.assertContains(page, '?preview=1')

    def test_readiness_counts_only_active_public_variants_and_links_to_editor(self):
        url = reverse("admin:catalog_product_readiness")
        response = self.client.get(url)
        self.assertEqual(response.context["pending_wholesale"], 0)
        Variant.objects.update(wholesale_price=None)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["published_count"], 12)
        self.assertEqual(response.context["public_variants"], 93)
        self.assertEqual(response.context["pending_wholesale"], 93)
        self.assertContains(response, reverse("admin:catalog_product_change", args=[1]) + "#variants-group")
        self.assertContains(response, reverse("admin:catalog_product_change", args=[1]) + "#images-group")
        product = Product.objects.get(pk=1)
        variant = product.variants.first()
        variant.wholesale_price = 0
        variant.save(update_fields=["wholesale_price"])
        response = self.client.get(url)
        self.assertEqual(response.context["pending_wholesale"], 92)
        row = next(row for row in response.context["rows"] if row.pk == 1)
        self.assertEqual(row.active_count, 14)
        self.assertEqual(row.photo_count, 5)
        self.assertEqual(row.missing_wholesale, 13)
        self.assertEqual(row.missing_size, 0)
        variant.is_active = False
        variant.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(url).context["public_variants"], 92)
        product.is_published = False
        product.save(update_fields=["is_published"])
        response = self.client.get(url)
        self.assertEqual(response.context["published_count"], 11)
        self.assertEqual(response.context["public_variants"], 79)
        self.assertEqual(response.context["pending_wholesale"], 79)
        self.assertFalse(next(row for row in response.context["rows"] if row.pk == 1).visible)
        self.assertEqual(self.client.post(url).status_code, 405)

    def test_readiness_requires_product_and_variant_permissions(self):
        viewer = get_user_model().objects.create_user("readiness-viewer", is_staff=True)
        url = reverse("admin:catalog_product_readiness")
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(url).status_code, 403)
        viewer.user_permissions.add(Permission.objects.get(codename="view_product"))
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertNotContains(self.client.get(reverse("admin:index")), url)
        viewer.user_permissions.add(Permission.objects.get(codename="view_variant"))
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "Editar precios y medidas")
        self.assertNotContains(page, "Cambiar fotos")
        self.assertContains(page, "Ver producto")
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_csv_exports_prices_and_statuses_without_changing_catalog(self):
        url = reverse("admin:catalog_product_price_list")
        self.assertContains(self.client.get(reverse("admin:catalog_product_readiness")), url)
        product = Product.objects.get(pk=1)
        variant = product.variants.first()
        initial = self.client.get(url)
        self.assertEqual(initial.status_code, 200)
        self.assertEqual(initial["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("el-laberinto-lista-precios.csv", initial["Content-Disposition"])
        self.assertIn("no-store", initial["Cache-Control"])
        self.assertTrue(initial.content.startswith(b"\xef\xbb\xbf"))
        rows = list(csv.DictReader(StringIO(initial.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(len(rows), 93)
        row = next(row for row in rows if row["ID variante"] == str(variant.pk))
        self.assertEqual(row["Precio público (ARS)"], "3200")
        self.assertEqual(row["Precio mayorista (ARS)"], "2240")
        self.assertEqual(row["Medida (cm)"], "15,00")
        self.assertEqual(row["Visible en catálogo"], "Sí")
        variant.name = "  =SUM(1;2)"
        variant.wholesale_price = None
        variant.is_active = False
        variant.save(update_fields=["name", "wholesale_price", "is_active"])
        product.material = "@material"
        product.save(update_fields=["material"])
        response = self.client.get(url)
        rows = list(csv.DictReader(StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
        row = next(row for row in rows if row["ID variante"] == str(variant.pk))
        self.assertEqual(row["Variante"], "'  =SUM(1;2)")
        self.assertEqual(row["Material"], "'@material")
        self.assertEqual(row["Precio mayorista (ARS)"], "")
        self.assertEqual(row["Variante activa"], "No")
        self.assertEqual(row["Visible en catálogo"], "No")
        variant.refresh_from_db()
        self.assertEqual(variant.name, "  =SUM(1;2)")
        self.assertIsNone(variant.wholesale_price)
        self.assertEqual(self.client.post(url).status_code, 405)

    def test_csv_download_respects_readiness_permissions(self):
        url = reverse("admin:catalog_product_price_list")
        viewer = get_user_model().objects.create_user("price-list-viewer", is_staff=True)
        self.client.force_login(viewer)
        self.assertEqual(self.client.get(url).status_code, 403)
        viewer.user_permissions.add(Permission.objects.get(codename="view_product"))
        self.assertEqual(self.client.get(url).status_code, 403)
        viewer.user_permissions.add(Permission.objects.get(codename="view_variant"))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_collection_editor_assigns_products_and_manages_own_cover(self):
        add = reverse("admin:catalog_collection_add")
        page = self.client.get(add)
        self.assertContains(page, 'name="products"')
        self.assertContains(page, 'name="cover_upload"')
        response = self.client.post(add, {
            "name": "Jardín de prueba", "slug": "jardin-prueba", "description": "Diseños de prueba",
            "cover_alt_text": "Detalle floral", "position": "1", "is_active": "on",
            "products": ["1", "2"], "cover_upload": uploaded_photo("orange", dimensions=(1600, 900)),
            "_save": "Guardar",
        })
        self.assertEqual(response.status_code, 302, response.content[:300])
        collection = Collection.objects.get(slug="jardin-prueba")
        self.assertEqual(set(collection.products.values_list("pk", flat=True)), {1, 2})
        self.assertTrue(collection.cover_data)
        digest = collection.cover_sha256
        cover = reverse("collection-cover", args=[collection.pk, digest])
        self.assertEqual(self.client.get(cover)["Content-Type"], "image/webp")
        from PIL import Image
        from io import BytesIO
        image = Image.open(BytesIO(bytes(collection.cover_data)))
        self.assertLessEqual(max(image.size), 520)
        change = reverse("admin:catalog_collection_change", args=[collection.pk])
        page = self.client.get(change)
        self.assertContains(page, reverse("admin-collection-cover", args=[collection.pk]))
        self.assertContains(page, 'data-photo-preview')
        self.assertEqual(set(page.context["adminform"].form["products"].value()), {1, 2})
        response = self.client.post(change, {
            "name": collection.name, "slug": collection.slug, "description": collection.description,
            "cover_alt_text": collection.cover_alt_text, "position": "1", "is_active": "on",
            "products": ["2"], "remove_cover": "on", "_save": "Guardar",
        })
        self.assertEqual(response.status_code, 302)
        collection.refresh_from_db()
        self.assertEqual(set(collection.products.values_list("pk", flat=True)), {2})
        self.assertEqual(collection.cover_sha256, "")
        self.assertEqual(self.client.get(cover).status_code, 404)
        self.assertEqual(self.client.get(reverse("admin-collection-cover", args=[collection.pk])).status_code, 404)

    def test_collection_membership_requires_product_change_permission(self):
        collection = Collection.objects.create(name="Prueba", slug="prueba")
        collection.products.add(1)
        editor = get_user_model().objects.create_user("collection-only", is_staff=True)
        editor.user_permissions.add(Permission.objects.get(codename="change_collection"))
        self.client.force_login(editor)
        url = reverse("admin:catalog_collection_change", args=[collection.pk])
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="products"')
        response = self.client.post(url, {
            "name": "Prueba editada", "slug": "prueba", "description": "",
            "cover_alt_text": "", "position": "0", "is_active": "on",
            "products": ["2"], "_save": "Guardar",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(set(collection.products.values_list("pk", flat=True)), {1})
