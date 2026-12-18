from html.parser import HTMLParser
from pathlib import Path

from django.conf import settings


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
