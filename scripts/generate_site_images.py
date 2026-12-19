"""Regenerate the checked-in responsive WebP versions of the seven original photos.

Run from any directory: python scripts/generate_site_images.py
Keep the original src for older browsers, admin previews and social metadata.
When replacing source files, bump VERSION to invalidate cached derivative URLs.
"""
import re
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
VERSION = "v1"
SIZES = {
    "hero": "(max-width: 720px) calc(100vw - 32px), (max-width: 1024px) calc((100vw - 80px) * 0.48), 526px",
    "category": "(max-width: 720px) calc((100vw - 42px) / 2), (max-width: 1024px) calc((100vw - 102px) / 4), 277px",
    "wholesale": "(max-width: 720px) calc((100vw - 43px) / 2), (max-width: 1024px) calc((100vw - 80px) * 0.225), 241px",
}


def generate():
    index = ROOT / "index.html"
    html = index.read_text(encoding="utf-8")
    destination = ROOT / "img" / "optimized" / VERSION
    destination.mkdir(parents=True, exist_ok=True)

    def replace(match):
        slot, src = match[1], match[2]
        kind = "hero" if slot == "hero" else slot.split("-")[0]
        widths = (480, 800, 1200) if kind == "hero" else (360, 640)
        candidates = []
        with Image.open(ROOT / src) as original:
            image = ImageOps.exif_transpose(original).convert("RGB")
            for width in dict.fromkeys(min(w, image.width) for w in widths):
                height = round(image.height * width / image.width)
                resized = image.resize((width, height), Image.Resampling.LANCZOS)
                path = destination / f"{slot}-{width}.webp"
                resized.save(path, "WEBP", quality=78, method=6)
                candidates.append(f"{path.relative_to(ROOT).as_posix()} {width}w")
                print(f"{slot}: {width}w, {path.stat().st_size:,} bytes")
        tag = re.sub(r'\s+(?:srcset|sizes|decoding)="[^"]*"', "", match[0])
        return tag[:-1] + f' decoding="async" srcset="{", ".join(candidates)}" sizes="{SIZES[kind]}">'

    updated, count = re.subn(r'<img data-site-image="([^"]+)" src="(img/[^"]+)"[^>]*>', replace, html)
    if count != 7:
        raise RuntimeError(f"Expected seven site photos; got {count}")
    index.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    generate()
