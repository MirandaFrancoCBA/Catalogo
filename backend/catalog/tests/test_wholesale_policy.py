from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.db import connection
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, Variant, SiteContent


class WholesalePolicyTests(TestCase):
    def test_price_migration_changes_all_variants_and_preserves_retail(self):
        category = Category.objects.create(name="Macetas", slug="macetas")
        product = Product.objects.create(category=category, name="Maceta", slug="maceta")
        a = Variant.objects.create(product=product, name="A", retail_price=6500, wholesale_price=4550)
        b = Variant.objects.create(product=product, name="B", retail_price=15, is_active=False)
        c = Variant.objects.create(product=product, name="C", retail_price=100, wholesale_price=80)
        migration = import_module("catalog.migrations.0008_wholesale_policy")
        migration.set_wholesale_prices(apps, SimpleNamespace(connection=connection))
        for obj, expected in [(a, (6500, 4550)), (b, (15, 11)), (c, (100, 70))]:
            obj.refresh_from_db()
            self.assertEqual((obj.retail_price, obj.wholesale_price), expected)

    def test_invalid_minimum_is_rejected(self):
        from django.core.exceptions import ValidationError
        config = SiteContent.objects.get(pk=1)
        config.wholesale_minimum = 0
        with self.assertRaises(ValidationError):
            config.full_clean()
