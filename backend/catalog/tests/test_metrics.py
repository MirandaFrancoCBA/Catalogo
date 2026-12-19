import json
import re
from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.images import optimize_image
from catalog.models import Category, DailyProductMetric, DailyQuoteMetric, Product, ProductImage, Variant
from .test_catalog import uploaded_photo


class MetricsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(name="Macetas", slug="macetas-metrics")
        photo = optimize_image(uploaded_photo())
        for label, published in [("Primera", True), ("Segunda", True), ("Oculta", False)]:
            product = Product.objects.create(name=label, slug=label.lower(), category=category, is_published=published)
            Variant.objects.create(product=product, name="Medida", retail_price=1000, wholesale_price=900)
            ProductImage.objects.create(product=product, data=photo.data, sha256=photo.sha256,
                                        width=photo.width, height=photo.height)
            setattr(cls, label.lower(), product)
        call_command("setup_catalog_editors", stdout=StringIO())
        cls.editor = get_user_model().objects.create_user("metrics-admin", is_staff=True)
        cls.editor.groups.add(Group.objects.get(name="Editores del catálogo"))
        cls.unprivileged = get_user_model().objects.create_user("metrics-no-access", is_staff=True)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.url = reverse("catalog-event")
        self.token = self.page_token(reverse("home"))

    def page_token(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("csrftoken", self.client.cookies)
        match = re.search(r'<meta name="catalog-csrf-token" content="([^"]+)">', response.content.decode())
        self.assertTrue(match)
        return match[1]

    def post(self, event, ids, **headers):
        return self.client.post(self.url, {"event": event, "product_ids": ids}, content_type="application/json",
                                HTTP_X_CSRFTOKEN=self.token, **headers)

    def test_anonymous_daily_events_count_distinct_products_not_people_or_sales(self):
        p, q = self.primera.pk, self.segunda.pk
        for event, ids in [("view", [p]), ("view", [p]), ("quote_retail", [p, p, q]),
                           ("quote_wholesale", [q]), ("quote_direct", [p])]:
            response = self.post(event, ids)
            self.assertEqual(response.status_code, 204)
            self.assertEqual(response["X-Robots-Tag"], "noindex")
            self.assertIn("no-store", response["Cache-Control"])
        today = timezone.localdate()
        self.assertEqual(DailyProductMetric.objects.count(), 2)
        first = DailyProductMetric.objects.get(day=today, product_id=p)
        second = DailyProductMetric.objects.get(day=today, product_id=q)
        self.assertEqual((first.opens, first.quote_mentions), (2, 2))
        self.assertEqual((second.opens, second.quote_mentions), (0, 2))
        summary = DailyQuoteMetric.objects.get(day=today)
        self.assertEqual((summary.retail, summary.wholesale, summary.direct), (1, 1, 1))

    def test_invalid_or_cross_site_events_cannot_write(self):
        p = self.primera.pk
        self.assertEqual(self.client.post(self.url, {"event": "view", "product_ids": [p]},
                                         content_type="application/json").status_code, 403)
        self.assertEqual(self.post("view", [p], HTTP_ORIGIN="https://elsewhere.example").status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        invalid = [("purchase", [p]), ("view", [True]), ("view", [p, self.segunda.pk]),
                   ("view", [self.oculta.pk]), ("view", [2**63]), ("view", ["1"]),
                   ("quote_retail", [p, 99999999]), ("quote_direct", []), ("quote_wholesale", [p]*201)]
        for event, ids in invalid:
            with self.subTest(event=event, ids=ids):
                self.assertEqual(self.post(event, ids).status_code, 400)
        self.assertEqual(self.client.post(self.url, {"event":"view", "product_ids":[p], "name":"reject"},
                                          content_type="application/json", HTTP_X_CSRFTOKEN=self.token).status_code, 400)
        self.assertEqual(self.client.post(self.url, '{"event":"view","product_ids":[' + " "*4100 + ']}',
                                          content_type="application/json", HTTP_X_CSRFTOKEN=self.token).status_code, 413)
        self.assertFalse(DailyProductMetric.objects.exists())
        self.assertFalse(DailyQuoteMetric.objects.exists())

    def test_privacy_optout_and_staff_previews_do_not_count(self):
        p = self.primera.pk
        self.assertEqual(self.post("view", [p], HTTP_DNT="1").status_code, 204)
        self.assertEqual(self.post("quote_direct", [p], HTTP_SEC_GPC="1").status_code, 204)
        self.client.force_login(self.editor)
        self.token = self.page_token(reverse("home"))
        self.assertEqual(self.post("view", [p]).status_code, 204)
        self.assertFalse(DailyProductMetric.objects.exists())
        self.assertFalse(DailyQuoteMetric.objects.exists())

    def test_detail_has_working_token_and_link_but_no_get_side_effect(self):
        p = self.primera
        detail = reverse("product-detail", args=[p.pk, p.slug])
        token = self.page_token(detail)
        self.assertFalse(DailyProductMetric.objects.exists())
        response = self.client.get(detail)
        self.assertContains(response, f'name="catalog-product-id" content="{p.pk}"')
        self.assertContains(response, "data-product-quote")
        self.assertEqual(self.client.post(self.url, {"event":"quote_direct", "product_ids":[p.pk]},
                                          content_type="application/json", HTTP_X_CSRFTOKEN=token).status_code, 204)

    def test_private_read_only_report_filters_local_days_and_distinguishes_clicks(self):
        today = timezone.localdate()
        DailyProductMetric.objects.create(day=today, product=self.primera, opens=8, quote_mentions=2)
        DailyProductMetric.objects.create(day=today-timedelta(days=7), product=self.segunda, opens=50, quote_mentions=9)
        DailyQuoteMetric.objects.create(day=today, retail=1, wholesale=2, direct=3)
        DailyQuoteMetric.objects.create(day=today-timedelta(days=7), retail=99)
        report = reverse("admin:catalog_product_statistics")
        self.assertEqual(self.client.get(report).status_code, 302)
        self.client.force_login(self.unprivileged)
        self.assertEqual(self.client.get(report).status_code, 403)
        self.client.force_login(self.editor)
        page = self.client.get(report, {"dias":"7"})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Primera")
        self.assertNotContains(page, "Segunda")
        self.assertEqual(page.context["total_opens"], 8)
        self.assertEqual(page.context["total_quotes"], 6)
        self.assertIn("no-store", page["Cache-Control"])
        self.assertEqual(self.client.get(report, {"dias":"invalid"}).context["days"], 30)
        self.assertEqual(self.client.get(report, {"dias":"30"}).context["total_opens"], 58)
        self.assertEqual(self.client.get(report, {"dias":"30"}).context["total_quotes"], 105)
