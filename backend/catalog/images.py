from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError
from django.core.exceptions import ValidationError

MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 25_000_000
MAX_EDGE = 1600
PREVIEW_EDGE = 520
MAX_OUTPUT_BYTES = 2 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass(frozen=True)
class OptimizedPhoto:
    data: bytes
    sha256: str
    width: int
    height: int


def make_preview_v1(data):
    """Stable 520px card derivative of an already validated full WebP photo."""
    data = bytes(data)
    with Image.open(BytesIO(data)) as image:
        if max(image.size) <= PREVIEW_EDGE:
            return data
        image.thumbnail((PREVIEW_EDGE, PREVIEW_EDGE), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, format="WEBP", quality=76, method=4)
        return output.getvalue()


def optimize_image(upload):
    """Validate and re-encode photos, discarding EXIF and original file names."""
    try:
        upload.seek(0)
        raw = upload.read(MAX_INPUT_BYTES + 1)
        if not raw or len(raw) > MAX_INPUT_BYTES:
            raise ValidationError("La foto debe pesar como máximo 8 MB.")
        with Image.open(BytesIO(raw)) as source:
            if source.format not in ALLOWED_FORMATS or getattr(source, "is_animated", False):
                raise ValidationError("Usá una foto JPG, PNG o WebP no animada.")
            if source.width * source.height > MAX_PIXELS:
                raise ValidationError("La foto excede los 25 megapíxeles.")
            source.load()
            image = ImageOps.exif_transpose(source)
            image = image.convert("RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB")
            image.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            width, height = image.size
            output = BytesIO()
            image.save(output, format="WEBP", quality=82, method=4)
            data = output.getvalue()
            if len(data) > MAX_OUTPUT_BYTES:
                raise ValidationError("La foto optimizada es demasiado pesada. Elegí una imagen más pequeña.")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ValidationError("El archivo no es una imagen válida.") from exc
    return OptimizedPhoto(data, sha256(data).hexdigest(), width, height)
