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


def render_site_photos(html, request=None):
    """Choose active photos before the browser starts loading image resources."""
    photos = {p.slot: p for p in SitePhoto.objects.filter(is_active=True).defer("data", "preview_data")}
    pattern = re.compile(r'(<img data-site-image="([^"]+)") src="[^"]*" alt="[^"]*"([^>]*?)>')

    def replace(match):
        photo = photos.get(match[2])
        if photo is None:
            return match[0]
        # Never keep the original photo's srcset for a customized slot.
        sizes = re.search(r'\ssizes="([^"]*)"', match[3])
        attrs = re.sub(r'\s+(?:width|height|srcset|sizes)="[^"]*"', "", match[3])
        src = reverse("site-photo", args=[photo.pk, photo.sha256])
        if 0 < photo.preview_width < photo.width and sizes:
            preview = reverse("site-photo-preview", args=[photo.pk, photo.sha256])
            attrs += str(format_html(' srcset="{} {}w, {} {}w" sizes="{}"',
                                     preview, photo.preview_width, src, photo.width, sizes[1]))
        return match[1] + str(format_html(' src="{}" alt="{}" width="{}" height="{}"', src, photo.alt_text, photo.width, photo.height)) + attrs + ">"

    html = pattern.sub(replace, html)
    hero = photos.get("hero")
    if hero and request is not None:
        source = request.build_absolute_uri("/img/IMG_6113-scaled.jpg")
        target = request.build_absolute_uri(reverse("site-photo", args=[hero.pk, hero.sha256]))
        html = html.replace(source, target)
        html = re.sub(r'<meta property="og:image:alt" content="[^"]*">', lambda _:
                      str(format_html('<meta property="og:image:alt" content="{}">', hero.alt_text)), html)
    return html
