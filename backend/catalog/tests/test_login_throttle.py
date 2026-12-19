from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import close_old_connections, connection, connections
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalog.login_throttle import client_key, reserve_attempt
from catalog.models import AdminLoginWindow


@override_settings(ADMIN_LOGIN_LIMIT=3, ADMIN_LOGIN_WINDOW_SECONDS=900,
                   ADMIN_LOGIN_TRUST_RENDER_PROXY=False,
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AdminLoginThrottleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_superuser(
            "owner-test", "owner@example.invalid", "Valid-password-for-test!"
        )

    def login_post(self, *, username="owner-test", password="wrong", ip="192.0.2.10", **headers):
        return self.client.post(reverse("admin:login"), {"username": username, "password": password},
                                REMOTE_ADDR=ip, **headers)

    def test_limits_submissions_before_authentication_and_does_not_extend_lock(self):
        for _ in range(3):
            self.assertEqual(self.login_post().status_code, 200)
        expires_at = AdminLoginWindow.objects.get().expires_at
        with patch("django.contrib.auth.forms.authenticate") as authenticate:
            blocked = self.login_post(password="Valid-password-for-test!")
            self.assertEqual(blocked.status_code, 429)
            self.assertContains(blocked, "Demasiados intentos", status_code=429)
            self.assertTrue(0 < int(blocked["Retry-After"]) <= 900)
            self.assertIn("no-store", blocked["Cache-Control"])
            authenticate.assert_not_called()
        window = AdminLoginWindow.objects.get()
        self.assertEqual(window.attempts, 3)
        self.assertEqual(window.expires_at, expires_at)
        self.assertNotIn("192.0.2.10", window.key)
        self.assertEqual(len(window.key), 64)

    def test_different_username_and_spoofed_forwarded_headers_do_not_evade_limit(self):
        for i in range(3):
            self.assertEqual(self.login_post(username=f"user-{i}", HTTP_X_FORWARDED_FOR=f"198.51.100.{i}").status_code, 200)
        self.assertEqual(self.login_post(username="other", HTTP_CF_CONNECTING_IP="198.51.100.90").status_code, 429)

    def test_other_client_can_login_and_expired_window_is_removed(self):
        for _ in range(3):
            self.login_post()
        self.assertEqual(self.login_post(ip="192.0.2.11", password="Valid-password-for-test!").status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.owner.pk)
        self.client.logout()
        first_key = client_key(RequestFactory().get("/", REMOTE_ADDR="192.0.2.10"))
        AdminLoginWindow.objects.filter(key=first_key).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.login_post(password="Valid-password-for-test!").status_code, 302)
        self.assertEqual(AdminLoginWindow.objects.get(key=first_key).attempts, 1)

    def test_get_public_requests_and_invalid_csrf_do_not_consume_attempts(self):
        self.assertEqual(self.client.get(reverse("admin:login")).status_code, 200)
        self.assertEqual(self.client.get(reverse("health")).status_code, 200)
        response = Client(enforce_csrf_checks=True).post(reverse("admin:login"),
            {"username": "owner-test", "password": "wrong"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(AdminLoginWindow.objects.exists())

    @override_settings(ADMIN_LOGIN_TRUST_RENDER_PROXY=True)
    def test_render_ip_header_is_used_and_normalized(self):
        factory = RequestFactory()
        a = factory.get("/", REMOTE_ADDR="10.0.0.5", HTTP_CF_CONNECTING_IP="192.0.2.1",
                        HTTP_X_FORWARDED_FOR="198.51.100.1")
        b = factory.get("/", REMOTE_ADDR="10.0.0.8", HTTP_CF_CONNECTING_IP="192.0.2.1",
                        HTTP_X_FORWARDED_FOR="198.51.100.2")
        c = factory.get("/", REMOTE_ADDR="10.0.0.5", HTTP_CF_CONNECTING_IP="192.0.2.2")
        self.assertEqual(client_key(a), client_key(b))
        self.assertNotEqual(client_key(a), client_key(c))
        v6a = factory.get("/", HTTP_CF_CONNECTING_IP="2001:db8:1:2::3")
        v6b = factory.get("/", HTTP_CF_CONNECTING_IP="2001:db8:1:2::4")
        self.assertEqual(client_key(v6a), client_key(v6b))

    def test_editor_permissions_are_explicit_and_metrics_read_only(self):
        call_command("setup_catalog_editors", stdout=StringIO())
        editor = get_user_model().objects.create_user("editor-test", is_staff=True)
        editor.groups.add(Group.objects.get(name="Editores del catálogo"))
        for permission in ("change_product", "change_variant", "change_sitephoto", "change_collection",
                           "change_sitecontent", "view_dailyproductmetric", "view_dailyquotemetric"):
            self.assertTrue(editor.has_perm("catalog." + permission), permission)
        for permission in ("change_dailyproductmetric", "delete_dailyquotemetric",
                           "change_cataloginitialization", "view_adminloginwindow"):
            self.assertFalse(editor.has_perm("catalog." + permission), permission)
        self.assertFalse(editor.has_perm("auth.change_user"))
        self.assertFalse(editor.has_perm("auth.change_group"))


@override_settings(ADMIN_LOGIN_LIMIT=3, ADMIN_LOGIN_WINDOW_SECONDS=900)
class ConcurrentLoginThrottleTests(TransactionTestCase):
    def test_parallel_reservations_cannot_exceed_limit_in_postgres(self):
        if connection.vendor != "postgresql":
            self.skipTest("PostgreSQL row-lock test runs in the PostgreSQL CI job")
        barrier = Barrier(6)

        def attempt(_):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return reserve_attempt("a" * 64)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(attempt, range(6)))
        self.assertEqual(results.count(0), 3)
        self.assertTrue(all(result > 0 for result in results if result != 0))
        self.assertEqual(AdminLoginWindow.objects.get().attempts, 3)
