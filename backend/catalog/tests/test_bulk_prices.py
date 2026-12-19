from decimal import Decimal

from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, Variant
from catalog.pricing import adjust_price


class BulkPriceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_superuser("price-owner")
        cls.category = Category.objects.create(name="Macetas", slug="macetas")
        other = Category.objects.create(name="Fuentes", slug="fuentes")
        hidden = Category.objects.create(name="Oculta", slug="oculta", is_active=False)
        cls.product = Product.objects.create(name="Maceta", slug="maceta", category=cls.category, is_published=True)
        cls.other = Product.objects.create(name="Fuente", slug="fuente", category=other, is_published=True)
        draft = Product.objects.create(name="Borrador", slug="borrador", category=cls.category)
        hidden_product = Product.objects.create(name="Oculto", slug="oculto", category=hidden, is_published=True)
        cls.known = Variant.objects.create(product=cls.product, name="Pintada", retail_price=3200, wholesale_price=2400)
        cls.missing = Variant.objects.create(product=cls.product, name="Cruda", retail_price=1500)
        cls.excluded = [
            Variant.objects.create(product=cls.other, name="Fuente", retail_price=1000),
            Variant.objects.create(product=cls.product, name="Inactiva", retail_price=1000, is_active=False),
            Variant.objects.create(product=draft, name="Borrador", retail_price=1000),
            Variant.objects.create(product=hidden_product, name="Oculta", retail_price=1000),
        ]

    def setUp(self):
        self.url = reverse("admin:catalog_product_bulk_prices")
        self.client.force_login(self.owner)

    def preview(self, **kwargs):
        data = {"action": "preview", "product": self.product.pk, "category": "", "target": "both",
                "percentage": "10", "rounding": "1", **kwargs}
        return self.client.post(self.url, data)

    def apply(self, token):
        return self.client.post(self.url, {"action": "apply", "token": token}, follow=True)

    def test_preview_then_apply_and_audit(self):
        response = self.preview()
        self.assertEqual(response.context["changed_count"], 2)
        self.assertEqual(response.context["missing_count"], 1)
        self.assertContains(response, "$ 3.520")
        self.assertContains(response, "A consultar")
        self.known.refresh_from_db()
        self.assertEqual(self.known.retail_price, 3200)
        token = response.context["token"]
        result = self.apply(token)
        self.assertContains(result, "Se actualizaron 2 variantes")
        self.known.refresh_from_db()
        self.missing.refresh_from_db()
        self.assertEqual((self.known.retail_price, self.known.wholesale_price), (3520, 2640))
        self.assertEqual((self.missing.retail_price, self.missing.wholesale_price), (1650, None))
        for variant in self.excluded:
            variant.refresh_from_db()
            self.assertEqual(variant.retail_price, 1000)
        log = LogEntry.objects.get(object_id=str(self.product.pk))
        self.assertIn("$ 3.200 → $ 3.520", log.change_message)
        self.assertIn("A consultar", log.change_message)
        self.assertContains(self.apply(token), "cambiaron desde la vista previa")
        self.known.refresh_from_db()
        self.assertEqual(self.known.retail_price, 3520)

    def test_stale_preview_does_not_overwrite_price(self):
        token = self.preview().context["token"]
        Variant.objects.filter(pk=self.known.pk).update(retail_price=3350)
        self.assertContains(self.apply(token), "cambiaron desde la vista previa")
        self.known.refresh_from_db()
        self.missing.refresh_from_db()
        self.assertEqual(self.known.retail_price, 3350)
        self.assertEqual(self.missing.retail_price, 1500)

    def test_forgery_and_user_binding(self):
        token = self.preview().context["token"]
        self.assertContains(self.apply("bad-token"), "no es válida o venció")
        self.client.force_login(get_user_model().objects.create_superuser("other-owner"))
        self.assertContains(self.apply(token), "no es válida o venció")
        self.known.refresh_from_db()
        self.assertEqual(self.known.retail_price, 3200)

    def test_requires_both_permissions(self):
        user = get_user_model().objects.create_user("price-editor", is_staff=True)
        user.user_permissions.add(Permission.objects.get(codename="change_product", content_type__app_label="catalog"))
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.preview().status_code, 403)
        user.user_permissions.add(Permission.objects.get(codename="change_variant", content_type__app_label="catalog"))
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_invalid_adjustment_is_blocked(self):
        response = self.preview(target="retail", percentage="-50")
        self.assertIsNone(response.context["token"])
        self.assertContains(response, "El mayorista superaría al minorista")
        response = self.preview(percentage="-99.99", rounding="1000")
        self.assertIsNone(response.context["token"])
        self.assertContains(response, "dejaría un precio en cero")
        Variant.objects.filter(pk=self.known.pk).update(retail_price=999_999_999)
        response = self.preview(percentage="100")
        self.assertIsNone(response.context["token"])
        self.assertContains(response, "fuera del límite permitido")

    def test_category_scope_and_wholesale_only(self):
        response = self.preview(product="", category=self.category.pk, target="wholesale", percentage="-5", rounding="100")
        self.assertEqual(response.context["changed_count"], 1)
        self.apply(response.context["token"])
        self.known.refresh_from_db()
        self.missing.refresh_from_db()
        self.assertEqual((self.known.retail_price, self.known.wholesale_price), (3200, 2300))
        self.assertIsNone(self.missing.wholesale_price)
        response = self.preview(category=self.other.category_id)
        self.assertContains(response, "no pertenece a la categoría")

    def test_half_up_rounding(self):
        self.assertEqual(adjust_price(1500, Decimal("3.5"), 100), 1600)
        self.assertEqual(adjust_price(1000, Decimal("5"), 100), 1100)
        self.assertIsNone(adjust_price(None, Decimal("10"), 100))

    def test_recalculate_wholesale_from_retail_without_changing_retail(self):
        response = self.preview(target="derive", percentage="-30")
        self.assertEqual(response.context["missing_count"], 0)
        self.assertEqual(response.context["changed_count"], 2)
        self.assertContains(response, "$ 2.240")
        self.assertContains(response, "$ 1.050")
        self.apply(response.context["token"])
        self.known.refresh_from_db()
        self.missing.refresh_from_db()
        self.assertEqual((self.known.retail_price, self.known.wholesale_price), (3200, 2240))
        self.assertEqual((self.missing.retail_price, self.missing.wholesale_price), (1500, 1050))
        for variant in self.excluded:
            variant.refresh_from_db()
            self.assertIsNone(variant.wholesale_price)
        self.assertIsNone(self.preview(target="derive", percentage="30").context["token"])
