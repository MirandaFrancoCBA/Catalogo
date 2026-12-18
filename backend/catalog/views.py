from pathlib import Path

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Prefetch
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache, cache_control
from django.views.decorators.http import require_safe

from .models import Collection, Product, ProductImage, SitePhoto, Variant
from .site_content import render_site_content
from .site_photos import render_site_photos


@require_safe
def health(request):
    return JsonResponse({"status": "ok"})


@require_safe
@cache_control(public=True, max_age=60)
def public_catalog(request):
    products = Product.objects.filter(is_published=True, category__is_active=True).select_related("category").prefetch_related(
        Prefetch("variants", queryset=Variant.objects.filter(is_active=True), to_attr="public_variants"),
        Prefetch("images", queryset=ProductImage.objects.filter(is_active=True).defer("data", "preview_data"), to_attr="public_images"),
        Prefetch("collections", queryset=Collection.objects.filter(is_active=True), to_attr="public_collections"),
    )
    result = []
    for product in products:
        if not product.public_variants or not product.public_images:
            continue
        photos = [
            {
                "url": reverse("product-photo", args=[image.id, image.sha256]),
                "preview_url": reverse("product-preview", args=[image.id, image.sha256]),
                "alt": image.alt_text or product.name,
                "width": image.width,
                "height": image.height,
            }
            for image in product.public_images
        ]
        variants = [
            {
                "key": variant.key,
                "label": variant.display_label,
                "finish": variant.get_finish_display() if variant.finish != Variant.Finish.OTHER else "",
                "size_cm": float(variant.size_cm) if variant.size_cm is not None else None,
                "price": variant.retail_price,
                "wholesale_price": variant.wholesale_price,
            }
            for variant in product.public_variants
        ]
        result.append({
            "id": product.id,
            "nombre": product.name,
            "slug": product.slug,
            "categoria": product.category.slug,
            "categoria_nombre": product.category.name,
            "tipo": product.type_slug,
            "material": product.material,
            "descripcion": product.description,
            "colecciones": [{"slug": c.slug, "nombre": c.name} for c in product.public_collections],
            "imagenes": [photo["url"] for photo in photos],
            "fotos": photos,
            "opciones": variants,
            "destacado": product.featured,
        })
    return JsonResponse(result, safe=False, json_dumps_params={"ensure_ascii": False})


def image_bytes_response(data, digest):
    response = HttpResponse(bytes(data), content_type="image/webp")
    response["Content-Length"] = len(data)
    response["ETag"] = f'"{digest}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


def photo_response(image):
    return image_bytes_response(image.data, image.sha256)


@require_safe
@cache_control(public=True, max_age=86400)
def public_photo(request, pk, digest):
    try:
        image = ProductImage.objects.defer("preview_data").get(
            pk=pk, sha256=digest, is_active=True, product__is_published=True, product__category__is_active=True
        )
    except ProductImage.DoesNotExist as exc:
        raise Http404 from exc
    if request.headers.get("If-None-Match") == f'"{image.sha256}"':
        response = HttpResponse(status=304)
        response["ETag"] = f'"{image.sha256}"'
        return response
    return photo_response(image)


@require_safe
@cache_control(public=True, max_age=86400)
def public_preview(request, pk, digest):
    # The original hash versions both URLs; replacing an image invalidates its old routes.
    try:
        image = ProductImage.objects.only("preview_data", "sha256").get(
            pk=pk, sha256=digest, is_active=True, product__is_published=True, product__category__is_active=True
        )
    except ProductImage.DoesNotExist as exc:
        raise Http404 from exc
    etag = f'{image.sha256}-mini-v1'
    if request.headers.get("If-None-Match") == f'"{etag}"':
        return HttpResponse(status=304, headers={"ETag": f'"{etag}"'})
    return image_bytes_response(image.preview_data or image.data, etag)


@staff_member_required
@never_cache
@require_safe
def admin_photo(request, pk):
    if not request.user.has_perm("catalog.view_product") and not request.user.has_perm("catalog.change_product"):
        raise Http404
    try:
        preview = request.GET.get("preview") == "1"
        image = ProductImage.objects.defer("data" if preview else "preview_data").get(pk=pk)
    except ProductImage.DoesNotExist as exc:
        raise Http404 from exc
    if preview:
        return image_bytes_response(image.preview_data or image.data, image.sha256 + "-mini-v1")
    return photo_response(image)

REPOSITORY = Path(settings.BASE_DIR).parent
FRONTEND_ASSETS = {"style.css", "responsive.css", "script.js", "catalog-core.js"}


@require_safe
@never_cache
def public_home(request):
    # One HTML source is shared with the existing GitHub Pages fallback.
    # Only the Django version activates the database-backed catalog.
    html = (REPOSITORY / "index.html").read_text(encoding="utf-8")
    html = html.replace('<head>', '<head>\n  <meta name="catalog-api" content="/api/catalogo/">', 1)
    # Canonical, Open Graph and LocalBusiness URLs must refer to the dynamic site.
    # Django validates the request host and recognizes HTTPS behind Render's proxy.
    html = html.replace("https://mirandafrancocba.github.io/Catalogo/", request.build_absolute_uri("/"))
    return HttpResponse(render_site_content(render_site_photos(html)), content_type="text/html; charset=utf-8")


@require_safe
@cache_control(public=True, max_age=300)
def frontend_asset(request, filename):
    if filename not in FRONTEND_ASSETS:
        raise Http404
    return FileResponse((REPOSITORY / filename).open("rb"))


@require_safe
@cache_control(public=True, max_age=86400)
def original_photo(request, filename):
    root = (REPOSITORY / "img").resolve()
    file = (root / filename).resolve()
    if not file.is_relative_to(root) or not file.is_file() or file.suffix.lower() not in {".jpeg", ".jpg", ".png", ".webp"}:
        raise Http404
    return FileResponse(file.open("rb"))


@require_safe
@cache_control(public=True, max_age=60)
def public_site_images(request):
    return JsonResponse({
        photo.slot: {"url": reverse("site-photo", args=[photo.pk, photo.sha256]), "alt": photo.alt_text}
        for photo in SitePhoto.objects.filter(is_active=True).defer("data")
    }, json_dumps_params={"ensure_ascii": False})


@require_safe
@cache_control(public=True, max_age=86400)
def public_site_photo(request, pk, digest):
    try:
        photo = SitePhoto.objects.get(pk=pk, sha256=digest, is_active=True)
    except SitePhoto.DoesNotExist as exc:
        raise Http404 from exc
    return photo_response(photo)


@staff_member_required
@never_cache
@require_safe
def admin_site_photo(request, pk):
    if not request.user.has_perm("catalog.view_sitephoto") and not request.user.has_perm("catalog.change_sitephoto"):
        raise Http404
    try:
        photo = SitePhoto.objects.get(pk=pk)
    except SitePhoto.DoesNotExist as exc:
        raise Http404 from exc
    return photo_response(photo)
