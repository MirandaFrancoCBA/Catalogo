from io import BytesIO, StringIO

from PIL import Image
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalog.forms import ProductImageForm
from catalog.images import MAX_EDGE, PREVIEW_EDGE, make_preview_v1, optimize_image
from catalog.models import Category, Collection, Product, ProductImage, Variant


def uploaded_photo(color="red", dimensions=(40, 30), fmt="PNG"):
    stream = BytesIO()
    Image.new("RGB", dimensions, color).save(stream, fmt)
    return SimpleUploadedFile("photo." + fmt.lower(), stream.getvalue(), content_type="image/" + fmt.lower())


class CatalogTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Macetas", slug="macetas")
        cls.product = Product.objects.create(name="Ollita", slug="ollita", category=cls.category, is_published=True)
        cls.variant = Variant.objects.create(product=cls.product, size_cm=15, finish=Variant.Finish.RAW, retail_price=3000, wholesale_price=2000)
        photo = optimize_image(uploaded_photo())
        cls.image = ProductImage.objects.create(
            product=cls.product, data=photo.data, preview_data=make_preview_v1(photo.data), sha256=photo.sha256,
            width=photo.width, height=photo.height, alt_text="Ollita original", position=10,
        )

    def test_catalog_exposes_normalized_data_and_photo_urls_not_binary(self):
        result = self.client.get(reverse("public-catalog"))
        self.assertEqual(result.status_code, 200)
        data = result.json()[0]
        self.assertEqual(data["nombre"], "Ollita")
        self.assertEqual(data["opciones"][0]["label"], "15 cm · Crudo")
        self.assertEqual(data["opciones"][0]["price"], 3000)
        self.assertEqual(data["opciones"][0]["wholesale_price"], 2000)
        self.assertEqual(data["fotos"][0]["alt"], "Ollita original")
        self.assertNotIn("data", data["fotos"][0])
        self.assertNotIn("preview_data", data["fotos"][0])
        self.assertEqual(data["fotos"][0]["preview_url"], reverse("product-preview", args=[self.image.pk, self.image.sha256]))
        image = self.client.get(data["imagenes"][0])
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image["Content-Type"], "image/webp")
        self.assertEqual(bytes(self.image.data), image.content)
        self.assertEqual(self.client.get(data["imagenes"][0], HTTP_IF_NONE_MATCH=image["ETag"]).status_code, 304)
        preview = self.client.get(data["fotos"][0]["preview_url"])
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview["Content-Type"], "image/webp")
        self.assertNotEqual(preview["ETag"], image["ETag"])
        self.assertEqual(self.client.get(data["fotos"][0]["preview_url"], HTTP_IF_NONE_MATCH=preview["ETag"]).status_code, 304)

    def test_large_upload_stores_small_card_preview_and_preserves_full_photo(self):
        form = ProductImageForm(data={"alt_text": "Foto grande", "position": 0, "is_active": True},
                                files={"upload": uploaded_photo("green", dimensions=(2000, 1200))},
                                instance=ProductImage(product=self.product))
        self.assertTrue(form.is_valid(), form.errors)
        photo = form.save()
        self.assertTrue(photo.preview_data)
        with Image.open(BytesIO(bytes(photo.data))) as full, Image.open(BytesIO(bytes(photo.preview_data))) as preview:
            self.assertEqual(max(full.size), MAX_EDGE)
            self.assertEqual(max(preview.size), PREVIEW_EDGE)
            self.assertEqual(preview.format, "WEBP")
        url = reverse("product-preview", args=[photo.pk, photo.sha256])
        self.assertEqual(self.client.get(url).content, bytes(photo.preview_data))

    def test_new_photos_appear_in_display_order(self):
        form = ProductImageForm(
            data={"alt_text": "Nueva portada", "position": 1, "is_active": True},
            files={"upload": uploaded_photo("green")},
            instance=ProductImage(product=self.product),
        )
        self.assertTrue(form.is_valid(), form.errors)
        added = form.save()
        data = self.client.get(reverse("public-catalog")).json()[0]
        self.assertEqual(data["fotos"][0]["alt"], "Nueva portada")
        self.assertIn(str(added.id), data["fotos"][0]["url"])

    def test_replacing_photo_updates_url_and_does_not_need_json(self):
        previous_url = reverse("product-photo", args=[self.image.pk, self.image.sha256])
        previous_preview = reverse("product-preview", args=[self.image.pk, self.image.sha256])
        form = ProductImageForm(
            data={"alt_text": "Reemplazo", "position": 0, "is_active": True},
            files={"upload": uploaded_photo("blue")},
            instance=self.image,
        )
        self.assertTrue(form.is_valid(), form.errors)
        updated = form.save()
        self.assertEqual(updated.pk, self.image.pk)
        self.assertEqual(self.client.get(previous_url).status_code, 404)
        self.assertEqual(self.client.get(previous_preview).status_code, 404)
        data = self.client.get(reverse("public-catalog")).json()[0]
        self.assertEqual(data["fotos"][0]["alt"], "Reemplazo")
        self.assertEqual(self.client.get(data["imagenes"][0]).status_code, 200)
        self.assertEqual(self.client.get(data["fotos"][0]["preview_url"]).content, bytes(updated.preview_data))

    def test_invalid_and_duplicate_uploads_are_rejected(self):
        form = ProductImageForm(
            data={"position": 0, "is_active": True},
            files={"upload": SimpleUploadedFile("fake.jpg", b"this is not an image", content_type="image/jpeg")},
            instance=ProductImage(product=self.product),
        )
        self.assertFalse(form.is_valid())
        form = ProductImageForm(data={"position": 0, "is_active": True}, files={"upload": uploaded_photo()}, instance=ProductImage(product=self.product))
        self.assertFalse(form.is_valid(), "duplicate bytes should be detected")

    def test_existing_photo_can_be_reordered_without_upload(self):
        form = ProductImageForm(data={"alt_text": "Editada", "position": 0, "is_active": True}, instance=self.image)
        self.assertTrue(form.is_valid(), form.errors)
        saved = form.save()
        self.assertEqual(saved.sha256, self.image.sha256)
        self.assertEqual(saved.position, 0)

    def test_unpublished_products_and_hidden_photos_are_not_public(self):
        url = reverse("product-photo", args=[self.image.pk, self.image.sha256])
        preview = reverse("product-preview", args=[self.image.pk, self.image.sha256])
        self.product.is_published = False
        self.product.save()
        self.assertEqual(self.client.get(reverse("public-catalog")).json(), [])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(preview).status_code, 404)
        self.product.is_published = True
        self.product.save()
        self.image.is_active = False
        self.image.save()
        self.assertEqual(self.client.get(reverse("public-catalog")).json(), [])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(preview).status_code, 404)

    def test_inactive_variants_and_categories_are_not_listed(self):
        self.variant.is_active = False
        self.variant.save()
        self.assertEqual(self.client.get(reverse("public-catalog")).json(), [])
        self.variant.is_active = True
        self.variant.save()
        self.category.is_active = False
        self.category.save()
        self.assertEqual(self.client.get(reverse("public-catalog")).json(), [])

    def test_wholesale_price_cannot_exceed_retail(self):
        self.variant.wholesale_price = 4000
        with self.assertRaises(ValidationError):
            self.variant.full_clean()

    def test_private_photo_preview_requires_catalog_permission(self):
        preview = reverse("admin-photo", args=[self.image.pk])
        self.assertEqual(self.client.get(preview).status_code, 302)
        user = get_user_model().objects.create_user("staff", password="password-for-test", is_staff=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get(preview).status_code, 404)
        call_command("setup_catalog_editors", stdout=StringIO())
        user.groups.add(Group.objects.get(name="Editores del catálogo"))
        self.assertEqual(self.client.get(preview).status_code, 200)
        self.assertFalse(user.has_perm("auth.change_user"))

    def test_catalog_editor_can_create_product_with_image_and_prices_via_admin(self):
        call_command("setup_catalog_editors", stdout=StringIO())
        editor = get_user_model().objects.create_user("editor", password="password-for-test", is_staff=True)
        editor.groups.add(Group.objects.get(name="Editores del catálogo"))
        self.client.force_login(editor)
        add_url = reverse("admin:catalog_product_add")
        collection = Collection.objects.create(name="Colección de prueba", slug="coleccion-prueba")
        form_page = self.client.get(add_url)
        self.assertEqual(form_page.status_code, 200)
        self.assertContains(form_page, 'type="checkbox" name="collections"')
        data = {
            "collections": [collection.pk],
            "name": "Producto de prueba", "slug": "producto-de-prueba", "category": self.category.pk,
            "model_type": "Cilindro", "material": "Arcilla", "description": "Una pieza artesanal.",
            "is_published": "on", "position": "0",
            "images-TOTAL_FORMS": "1", "images-INITIAL_FORMS": "0", "images-MIN_NUM_FORMS": "0", "images-MAX_NUM_FORMS": "1000",
            "images-0-upload": uploaded_photo("purple"), "images-0-alt_text": "Portada nueva", "images-0-position": "0", "images-0-is_active": "on",
            "variants-TOTAL_FORMS": "1", "variants-INITIAL_FORMS": "0", "variants-MIN_NUM_FORMS": "0", "variants-MAX_NUM_FORMS": "1000",
            "variants-0-size_cm": "20", "variants-0-finish": "pintado", "variants-0-retail_price": "5000",
            "variants-0-wholesale_price": "3500", "variants-0-position": "0", "variants-0-is_active": "on",
            "_save": "Guardar",
        }
        response = self.client.post(add_url, data)
        if response.status_code != 302:
            self.fail(str(response.context["adminform"].form.errors) + str([inline.formset.errors for inline in response.context["inline_admin_formsets"]]))
        product = Product.objects.get(slug="producto-de-prueba")
        self.assertEqual(product.images.count(), 1)
        self.assertEqual(list(product.collections.all()), [collection])
        self.assertEqual(product.variants.get().wholesale_price, 3500)
        self.assertTrue(any(p["id"] == product.pk for p in self.client.get(reverse("public-catalog")).json()))
        self.assertEqual(self.client.get(reverse("admin:auth_user_changelist")).status_code, 403)

    def test_collection_visible_in_api_only_when_active(self):
        collection = Collection.objects.create(name="Colección prueba", slug="prueba")
        self.product.collections.add(collection)
        self.assertEqual(self.client.get(reverse("public-catalog")).json()[0]["colecciones"], [{"slug": "prueba", "nombre": "Colección prueba"}])
        collection.is_active = False
        collection.save()
        self.assertEqual(self.client.get(reverse("public-catalog")).json()[0]["colecciones"], [])


class ImageProcessingTestCase(TestCase):
    def test_large_image_is_resized_and_webp_encoded(self):
        photo = optimize_image(uploaded_photo(dimensions=(2400, 1200)))
        self.assertEqual((photo.width, photo.height), (MAX_EDGE, MAX_EDGE // 2))
        with Image.open(BytesIO(photo.data)) as image:
            self.assertEqual(image.format, "WEBP")
            self.assertFalse(image.getexif())

    def test_oversize_and_unsupported_images_fail(self):
        with self.assertRaises(ValidationError):
            optimize_image(SimpleUploadedFile("large.jpg", b"x" * (8 * 1024 * 1024 + 1)))
        with self.assertRaises(ValidationError):
            optimize_image(uploaded_photo(fmt="GIF"))


class ImportTestCase(TestCase):
    def test_dry_run_import_and_repeated_import_preserve_changes(self):
        command_options = {"stdout": StringIO()}
        call_command("import_legacy_catalog", dry_run=True, **command_options)
        self.assertEqual(Product.objects.count(), 0)
        call_command("import_legacy_catalog", **command_options)
        self.assertEqual(Product.objects.count(), 12)
        self.assertEqual(Variant.objects.count(), 93)
        self.assertEqual(ProductImage.objects.count(), 27)
        variant = Variant.objects.get(product_id=1, key="size:15:crudo")
        self.assertEqual(variant.retail_price, 3200)
        variant.retail_price = 12345
        variant.save()
        call_command("import_legacy_catalog", **command_options)
        variant.refresh_from_db()
        self.assertEqual(variant.retail_price, 12345)
        self.assertEqual(ProductImage.objects.count(), 27)
        self.assertEqual(Variant.objects.filter(wholesale_price__isnull=False).count(), 93)
        self.assertEqual(variant.wholesale_price, 2240)


class SitePhotoTestCase(TestCase):
    def test_dynamic_home_uses_database_api_and_only_allowed_assets(self):
        home = self.client.get(reverse("home"))
        self.assertContains(home, '<link rel="canonical" href="http://testserver/">')
        self.assertContains(home, '<meta property="og:url" content="http://testserver/">')
        self.assertNotContains(home, "mirandafrancocba.github.io/Catalogo/")
        self.assertContains(home, 'name="catalog-api" content="/api/catalogo/"')
        self.assertNotContains(home, 'name="site-images-api"')
        self.assertEqual(self.client.get("/script.js").status_code, 200)
        self.assertEqual(self.client.get("/requirements.txt").status_code, 404)
        self.assertEqual(self.client.get("/img/../backend/config/settings.py").status_code, 404)

    def test_site_photo_can_be_changed_independently_from_products(self):
        from catalog.forms import SitePhotoForm
        from catalog.models import SitePhoto
        editor = get_user_model().objects.create_user("webeditor", password="password-for-test", is_staff=True)
        call_command("setup_catalog_editors", stdout=StringIO())
        editor.groups.add(Group.objects.get(name="Editores del catálogo"))
        self.client.force_login(editor)
        url = reverse("admin:catalog_sitephoto_add")
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, {
            "slot": "hero", "alt_text": "Nueva portada", "is_active": "on",
            "upload": uploaded_photo("orange"), "_save": "Guardar",
        })
        self.assertEqual(response.status_code, 302)
        photo = SitePhoto.objects.get(slot="hero")
        result = self.client.get(reverse("public-site-images")).json()
        self.assertEqual(result["hero"]["alt"], "Nueva portada")
        previous_url = result["hero"]["url"]
        home = self.client.get(reverse("home"))
        self.assertContains(home, f'data-site-image="hero" src="{previous_url}" alt="Nueva portada"')
        self.assertNotContains(home, 'data-site-image="hero" src="img/')
        self.assertEqual(self.client.get(previous_url)["Content-Type"], "image/webp")
        form = SitePhotoForm(data={"slot": "hero", "alt_text": "Otra portada", "is_active": True}, files={"upload": uploaded_photo("pink")}, instance=photo)
        self.assertTrue(form.is_valid(), form.errors)
        photo = form.save()
        self.assertEqual(self.client.get(previous_url).status_code, 404)
        self.assertEqual(self.client.get(reverse("public-site-images")).json()["hero"]["alt"], "Otra portada")
        photo.is_active = False
        photo.save()
        self.assertEqual(self.client.get(reverse("public-site-images")).json(), {})
        self.assertContains(self.client.get(reverse("home")), 'data-site-image="hero" src="img/IMG_6113-scaled.jpg"')
