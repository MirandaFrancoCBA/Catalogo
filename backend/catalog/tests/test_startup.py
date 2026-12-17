from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command, CommandError
from django.test import TestCase

from catalog.models import CatalogInitialization, Product, Variant


class InitializationTests(TestCase):
    def test_initializes_only_once_and_preserves_edits_and_deletions(self):
        call_command("initialize_catalog", stdout=StringIO())
        self.assertEqual(Product.objects.count(), 12)
        self.assertTrue(CatalogInitialization.objects.filter(key="legacy-catalog-v1").exists())
        Product.objects.get(pk=1).delete()
        p = Product.objects.exclude(pk=1).first()
        p.slug = "modificado-manualmente"
        p.save()
        v = Variant.objects.filter(product=p).first()
        v.retail_price = 87654
        v.save()
        call_command("initialize_catalog", stdout=StringIO())
        self.assertEqual(Product.objects.count(), 11)
        self.assertFalse(Product.objects.filter(pk=1).exists())
        p.refresh_from_db()
        v.refresh_from_db()
        self.assertEqual(p.slug, "modificado-manualmente")
        self.assertEqual(v.retail_price, 87654)

    def test_failed_initialization_does_not_mark_as_completed(self):
        with patch("catalog.management.commands.initialize_catalog.call_command", side_effect=CommandError("Simulación")):
            with self.assertRaises(CommandError):
                call_command("initialize_catalog", stdout=StringIO())
        self.assertFalse(CatalogInitialization.objects.exists())


class BootstrapAdminTests(TestCase):
    def test_creates_admin_once_and_never_resets_password(self):
        env = {
            "DJANGO_SUPERUSER_USERNAME": "initial-owner",
            "DJANGO_SUPERUSER_PASSWORD": "Test-strong-password-2030!",
            "DJANGO_SUPERUSER_EMAIL": "owner@example.invalid",
        }
        with patch.dict("os.environ", env, clear=False):
            call_command("bootstrap_admin", stdout=StringIO())
        user = get_user_model().objects.get(username=env["DJANGO_SUPERUSER_USERNAME"])
        self.assertTrue(user.is_staff and user.is_superuser)
        self.assertTrue(user.check_password(env["DJANGO_SUPERUSER_PASSWORD"]))
        user.set_password("Changed-strong-password-6790!")
        user.save()
        with patch.dict("os.environ", env, clear=False):
            call_command("bootstrap_admin", stdout=StringIO())
        user.refresh_from_db()
        self.assertTrue(user.check_password("Changed-strong-password-6790!"))
        with patch.dict("os.environ", {**env, "DJANGO_SUPERUSER_USERNAME": "second-owner"}, clear=False):
            call_command("bootstrap_admin", stdout=StringIO())
        self.assertEqual(get_user_model().objects.filter(is_superuser=True).count(), 1)
        user.delete()
        with patch.dict("os.environ", env, clear=False):
            call_command("bootstrap_admin", stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())

    def test_missing_and_weak_admin_credentials(self):
        with patch.dict("os.environ", {"DJANGO_SUPERUSER_USERNAME": "", "DJANGO_SUPERUSER_PASSWORD": ""}, clear=False):
            call_command("bootstrap_admin", stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())
        with patch.dict("os.environ", {"DJANGO_SUPERUSER_USERNAME": "owner", "DJANGO_SUPERUSER_PASSWORD": "123"}, clear=False):
            with self.assertRaises(CommandError):
                call_command("bootstrap_admin", stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())
