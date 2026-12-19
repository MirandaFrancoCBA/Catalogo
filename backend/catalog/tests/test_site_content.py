import json
import re
from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.forms.models import model_to_dict
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import Notice, SiteContent


class SiteContentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("setup_catalog_editors", stdout=StringIO())
        cls.editor = get_user_model().objects.create_user("editor-content", is_staff=True)
        cls.editor.groups.add(Group.objects.get(name="Editores del catálogo"))

    def test_initial_content_preserves_current_page_and_has_no_fake_news_or_hours(self):
        self.assertEqual(SiteContent.objects.count(), 1)
        page = self.client.get(reverse("home"))
        self.assertContains(page, "Macetas y decoración <em>directo de fábrica.</em>")
        self.assertContains(page, 'name="site-whatsapp" content="5493541527600"')
        self.assertContains(page, 'name="wholesale-minimum" content="200000"')
        self.assertContains(page, "Compra mínima mayorista: $ 200.000")
        self.assertContains(page, "no realizamos envíos")
        self.assertEqual(SiteContent.objects.get().instagram_url, "https://www.instagram.com/el.laberinto.bialet/")
        self.assertContains(page, 'href="https://www.instagram.com/el.laberinto.bialet/"')
        self.assertNotContains(page, "https://www.instagram.com/laberintobialet/")
        structured = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page.content.decode(), re.S)[1])
        self.assertIn("https://www.instagram.com/el.laberinto.bialet/", structured["sameAs"])
        self.assertNotContains(page, 'id="notices-title"')
        self.assertNotContains(page, 'class="opening-hours"')

    def test_editor_saves_public_copy_and_all_contact_links(self):
        self.client.force_login(self.editor)
        self.assertRedirects(self.client.get(reverse("admin:catalog_sitecontent_changelist")),
                             reverse("admin:catalog_sitecontent_change", args=[1]))
        content = SiteContent.objects.get()
        data = model_to_dict(content)
        data.update(hero_title="Nuevas piezas", hero_emphasis="Hechas a mano",
                    hero_description="Texto <especial> & original", opening_hours="Lunes: 9 a 14\nMartes: 10 a 18",
                    whatsapp="5491112345678", secondary_phone="", email="contacto+prueba@example.com",
                    wholesale_description="Consultar cantidades mínimas.", wholesale_minimum=250000, instagram_url="https://www.instagram.com/prueba/",
                    maps_url="https://maps.app.goo.gl/prueba", facebook_url="https://www.facebook.com/prueba")
        response = self.client.post(reverse("admin:catalog_sitecontent_change", args=[1]), data)
        self.assertEqual(response.status_code, 302, response.content[:250])
        self.client.logout()
        page = self.client.get(reverse("home"))
        self.assertContains(page, "Nuevas piezas <em>Hechas a mano</em>")
        self.assertContains(page, "Texto &lt;especial&gt; &amp; original")
        self.assertContains(page, "Consultar cantidades mínimas.")
        self.assertContains(page, 'name="wholesale-minimum" content="250000"')
        self.assertContains(page, "Compra mínima mayorista: $ 250.000")
        self.assertContains(page, "Lunes: 9 a 14\nMartes: 10 a 18")
        self.assertContains(page, 'name="site-whatsapp" content="5491112345678"')
        self.assertContains(page, 'href="https://wa.me/5491112345678"')
        self.assertContains(page, 'href="https://wa.me/5491112345678?text=')
        self.assertContains(page, 'href="tel:+5491112345678"')
        self.assertContains(page, 'href="mailto:contacto%2Bprueba@example.com"')
        self.assertContains(page, 'href="https://maps.app.goo.gl/prueba"')
        self.assertContains(page, 'href="https://www.instagram.com/prueba/"')
        self.assertContains(page, 'href="https://www.facebook.com/prueba"')
        self.assertNotContains(page, "5493541527600")
        self.assertNotContains(page, "5493804682803")
        structured = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page.content.decode(), re.S)[1])
        self.assertEqual(structured["telephone"], "+5491112345678")
        self.assertEqual(structured["email"], "contacto+prueba@example.com")
        self.assertContains(page, "Efectivo y transferencia bancaria.")
        self.assertIn("no-store", page["Cache-Control"])
        call_command("setup_catalog_editors", stdout=StringIO())
        self.assertEqual(SiteContent.objects.get().whatsapp, "5491112345678")

    def test_malformed_links_and_numbers_are_rejected(self):
        content = SiteContent.objects.get()
        content.whatsapp = "549123?text=bad"
        content.secondary_phone = "+5491112345678"
        content.maps_url = "https://www.google.com.evil.example/maps"
        content.instagram_url = "http://www.instagram.com/prueba/"
        content.facebook_url = "https://www.facebook.com@evil.example/"
        with self.assertRaises(ValidationError) as caught:
            content.full_clean()
        for field in ("whatsapp", "secondary_phone", "maps_url", "instagram_url", "facebook_url"):
            self.assertIn(field, caught.exception.message_dict)

    def test_singleton_admin_cannot_add_or_delete_and_respects_permissions(self):
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(reverse("admin:catalog_sitecontent_add")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:catalog_sitecontent_delete", args=[1])).status_code, 403)
        viewer = get_user_model().objects.create_user("viewer-content", is_staff=True)
        self.client.force_login(viewer)
        change = reverse("admin:catalog_sitecontent_change", args=[1])
        self.assertEqual(self.client.get(change).status_code, 403)
        viewer.user_permissions.add(Permission.objects.get(codename="view_sitecontent"))
        self.assertEqual(self.client.get(change).status_code, 200)
        self.assertEqual(self.client.post(change, {"hero_title":"Unauthorized"}).status_code, 403)


class NoticeTests(TestCase):
    def test_publication_schedule_including_boundaries_and_escaping(self):
        today = timezone.localdate()
        Notice.objects.create(title="Vigente hoy", body="Línea uno\n<script>alert(1)</script>", is_published=True, start_date=today, end_date=today)
        Notice.objects.create(title="Borrador secreto", body="No mostrar", is_published=False)
        Notice.objects.create(title="Aviso futuro", body="No mostrar", is_published=True, start_date=today + timedelta(days=1))
        Notice.objects.create(title="Aviso vencido", body="No mostrar", is_published=True, end_date=today - timedelta(days=1))
        Notice.objects.create(title="Sin vencimiento", body="Mensaje", is_published=True, position=5)
        page = self.client.get(reverse("home"))
        self.assertContains(page, "Vigente hoy")
        self.assertContains(page, "Sin vencimiento")
        self.assertContains(page, "&lt;script&gt;alert(1)&lt;/script&gt;")
        self.assertNotContains(page, "<script>alert(1)</script>")
        for hidden in ("Borrador secreto", "Aviso futuro", "Aviso vencido"):
            self.assertNotContains(page, hidden)

    def test_invalid_date_range_rejected(self):
        today = timezone.localdate()
        with self.assertRaises(ValidationError):
            Notice(title="Prueba", body="Prueba", start_date=today, end_date=today - timedelta(days=1)).full_clean()

    def test_editor_can_publish_and_hide_notice(self):
        call_command("setup_catalog_editors", stdout=StringIO())
        editor = get_user_model().objects.create_user("editor-notice", is_staff=True)
        editor.groups.add(Group.objects.get(name="Editores del catálogo"))
        self.client.force_login(editor)
        data = {"title": "Novedad de prueba", "body": "Una pieza nueva.", "is_published": "on", "position": "0"}
        response = self.client.post(reverse("admin:catalog_notice_add"), data)
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get(reverse("home")), "Novedad de prueba")
        notice = Notice.objects.get()
        data.pop("is_published")
        self.assertEqual(self.client.post(reverse("admin:catalog_notice_change", args=[notice.pk]), data).status_code, 302)
        self.assertNotContains(self.client.get(reverse("home")), "Novedad de prueba")
