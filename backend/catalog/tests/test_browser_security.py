from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductImage, Variant
from catalog.images import optimize_image
from config.middleware import PERMISSIONS_POLICY, PUBLIC_CONTENT_SECURITY_POLICY
from .test_catalog import uploaded_photo


class BrowserSecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(name="Macetas", slug="macetas")
        cls.product = Product.objects.create(
            name="Maceta", slug="maceta", category=category, is_published=True
        )
        Variant.objects.create(product=cls.product, name="15 cm", retail_price=3200)
        photo = optimize_image(uploaded_photo())
        ProductImage.objects.create(
            product=cls.product, data=photo.data, sha256=photo.sha256,
            width=photo.width, height=photo.height, alt_text="Maceta",
        )

    def test_storefront_policy_restricts_execution_and_framing(self):
        urls = [
            reverse("home"),
            reverse("product-detail", args=[self.product.pk, self.product.slug]),
        ]
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                policy = response.headers["Content-Security-Policy"]
                self.assertEqual(policy, PUBLIC_CONTENT_SECURITY_POLICY)
                self.assertIn("script-src 'self'", policy)
                self.assertIn("frame-ancestors 'none'", policy)
                self.assertNotIn("'unsafe-inline'", policy)
                self.assertNotIn("'unsafe-eval'", policy)
                self.assertEqual(response.headers["Permissions-Policy"], PERMISSIONS_POLICY)
                self.assertEqual(response.headers["X-Frame-Options"], "DENY")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_admin_login_retains_existing_django_protection(self):
        response = self.client.get(reverse("admin:login"))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Content-Security-Policy", response.headers)
        self.assertEqual(response.headers["Permissions-Policy"], PERMISSIONS_POLICY)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_permissions_policy_also_covers_api(self):
        response = self.client.get(reverse("public-catalog"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Permissions-Policy"], PERMISSIONS_POLICY)
        self.assertNotIn("Content-Security-Policy", response.headers)
