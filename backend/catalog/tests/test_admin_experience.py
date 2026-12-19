from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalog.images import optimize_image
from catalog.models import Product, ProductImage, SitePhoto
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
