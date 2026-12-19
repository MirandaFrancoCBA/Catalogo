from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from catalog.forms import SitePhotoForm
from catalog.images import SITE_PREVIEW_WIDTH
from catalog.models import SitePhoto
from .test_catalog import uploaded_photo


class SiteImageParser(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.slots = {}
        self.feed(response.content.decode())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "img" and "data-site-image" in attrs:
            self.slots[attrs["data-site-image"]] = attrs


class SitePerformanceTests(TestCase):
    def test_original_responsive_photos_are_webp_and_smaller(self):
        slots = SiteImageParser(self.client.get(reverse("home"))).slots
        self.assertEqual(set(slots), set(SitePhoto.Slot.values))
        root = Path(settings.BASE_DIR).parent
        for slot, attrs in slots.items():
            with self.subTest(slot=slot):
                size = (root / attrs["src"]).stat().st_size
                self.assertIn("sizes", attrs)
                self.assertEqual(attrs["decoding"], "async")
                if slot == "hero":
                    self.assertEqual(attrs["fetchpriority"], "high")
                    self.assertNotIn("loading", attrs)
                else:
                    self.assertEqual(attrs["loading"], "lazy")
                for candidate in attrs["srcset"].split(","):
                    path, width = candidate.strip().split()
                    response = self.client.get("/" + path)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response["Content-Type"], "image/webp")
                    data = b"".join(response.streaming_content)
                    self.assertLess(len(data), size)
                    with Image.open(BytesIO(data)) as image:
                        self.assertEqual(image.format, "WEBP")
                        self.assertEqual(image.width, int(width.removesuffix("w")))

    def create_photo(self, dimensions=(1400, 1000), instance=None, color="orange"):
        form = SitePhotoForm(data={"slot": "hero", "alt_text": "Mi portada", "is_active": True},
                             files={"upload": uploaded_photo(color, dimensions)}, instance=instance)
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def test_uploaded_large_photo_uses_its_own_responsive_preview(self):
        photo = self.create_photo()
        self.assertEqual(photo.preview_width, SITE_PREVIEW_WIDTH)
        self.assertLess(len(photo.preview_data), len(photo.data))
        preview = reverse("site-photo-preview", args=[photo.pk, photo.sha256])
        full = reverse("site-photo", args=[photo.pk, photo.sha256])
        hero = SiteImageParser(self.client.get(reverse("home"))).slots["hero"]
        self.assertEqual(hero["src"], full)
        self.assertEqual(hero["srcset"], f"{preview} {photo.preview_width}w, {full} {photo.width}w")
        self.assertIn("sizes", hero)
        self.assertNotIn("img/optimized", hero["srcset"])
        response = self.client.get(preview)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/webp")
        self.assertEqual(response.content, bytes(photo.preview_data))
        with Image.open(BytesIO(response.content)) as image:
            self.assertEqual(image.width, photo.preview_width)
        self.assertEqual(self.client.get(preview, HTTP_IF_NONE_MATCH=response["ETag"]).status_code, 304)
        full_response = self.client.get(full)
        self.assertEqual(self.client.get(full, HTTP_IF_NONE_MATCH=full_response["ETag"]).status_code, 304)

        # A replacement invalidates old full and preview URLs; hiding the slot restores the original.
        photo = self.create_photo(instance=photo, color="pink")
        self.assertEqual(self.client.get(preview).status_code, 404)
        self.assertEqual(self.client.get(full).status_code, 404)
        replacement_preview = reverse("site-photo-preview", args=[photo.pk, photo.sha256])
        photo.is_active = False
        photo.save()
        self.assertEqual(self.client.get(replacement_preview).status_code, 404)
        hero = SiteImageParser(self.client.get(reverse("home"))).slots["hero"]
        self.assertIn("img/optimized/v1/hero-", hero["srcset"])

    def test_small_upload_does_not_use_stale_original_or_redundant_derivative(self):
        photo = self.create_photo(dimensions=(400, 300))
        self.assertEqual(photo.preview_width, 0)
        self.assertFalse(photo.preview_data)
        self.assertEqual(self.client.get(reverse("site-photo-preview", args=[photo.pk, photo.sha256])).status_code, 404)
        hero = SiteImageParser(self.client.get(reverse("home"))).slots["hero"]
        self.assertEqual(hero["src"], reverse("site-photo", args=[photo.pk, photo.sha256]))
        self.assertNotIn("srcset", hero)
        self.assertNotIn("sizes", hero)
