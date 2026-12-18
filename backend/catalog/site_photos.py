import re
from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings
from django.urls import reverse
from django.utils.html import format_html

from .models import SitePhoto


class SitePhotoParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.photos = {}

    def handle_starttag(self, tag, attrs):
        if tag != "img":
            return
        attrs = dict(attrs)
        slot, src = attrs.get("data-site-image"), attrs.get("src", "")
        if slot and src.startswith("img/"):
            self.photos[slot] = {"path": src.removeprefix("img/"), "alt": attrs.get("alt", "")}


def original_site_photos():
    """Read the exact fallback images from the shared storefront HTML."""
    parser = SitePhotoParser()
    parser.feed((Path(settings.BASE_DIR).parent / "index.html").read_text(encoding="utf-8"))
    return parser.photos


def render_site_photos(html):
    """Choose active photos before the browser starts loading image resources."""
    photos = {p.slot: p for p in SitePhoto.objects.filter(is_active=True).defer("data")}
    pattern = re.compile(r'(<img data-site-image="([^"]+)") src="[^"]*" alt="[^"]*"([^>]*?)>')

    def replace(match):
        photo = photos.get(match[2])
        if photo is None:
            return match[0]
        attrs = re.sub(r'\s+(?:width|height)="[^"]*"', "", match[3])
        src = reverse("site-photo", args=[photo.pk, photo.sha256])
        return match[1] + str(format_html(' src="{}" alt="{}" width="{}" height="{}"', src, photo.alt_text, photo.width, photo.height)) + attrs + ">"

    return pattern.sub(replace, html)
