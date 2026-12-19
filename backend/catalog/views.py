from collections import Counter
from pathlib import Path
import re

from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.html import format_html, json_script
from django.views.decorators.cache import never_cache, cache_control
from django.views.decorators.http import require_safe

from .models import Collection, ProductImage, SitePhoto
from .public_products import catalog_payload, catalog_products, price_text, visible_products
from .site_content import render_site_content
from .site_photos import render_site_photos


@require_safe
def health(request):
    return JsonResponse({"status": "ok"})


@require_safe
@cache_control(public=True, max_age=60)
def public_catalog(request):
    response = JsonResponse(catalog_payload(catalog_products()), safe=False, json_dumps_params={"ensure_ascii": False})
    response["X-Robots-Tag"] = "noindex"
    return response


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

@require_safe
@cache_control(public=True, max_age=86400)
def public_collection_cover(request, pk, digest):
    if not visible_products().filter(collections__pk=pk, collections__is_active=True).exists():
        raise Http404
    try:
        collection = Collection.objects.only("cover_data", "cover_sha256").get(
            pk=pk, cover_sha256=digest, is_active=True,
        )
    except Collection.DoesNotExist as exc:
        raise Http404 from exc
    if not collection.cover_data:
        raise Http404
    if request.headers.get("If-None-Match") == f'"{collection.cover_sha256}"':
        return HttpResponse(status=304, headers={"ETag": f'"{collection.cover_sha256}"'})
    return image_bytes_response(collection.cover_data, collection.cover_sha256)


@staff_member_required
@never_cache
@require_safe
def admin_collection_cover(request, pk):
    if not (request.user.has_perm("catalog.view_collection") or request.user.has_perm("catalog.change_collection")):
        raise Http404
    try:
        collection = Collection.objects.only("cover_data", "cover_sha256").get(pk=pk)
    except Collection.DoesNotExist as exc:
        raise Http404 from exc
    if not collection.cover_data:
        raise Http404
    return image_bytes_response(collection.cover_data, collection.cover_sha256)


REPOSITORY = Path(settings.BASE_DIR).parent
FRONTEND_ASSETS = {"style.css", "responsive.css", "script.js", "catalog-core.js", "catalog-metrics.js"}


@require_safe
@never_cache
def public_home(request):
    # One HTML source is shared with the existing GitHub Pages fallback.
    # Only the Django version activates the database-backed catalog.
    html = (REPOSITORY / "index.html").read_text(encoding="utf-8")
    html = html.replace('<head>', '<head>\n  <meta name="catalog-api" content="/api/catalogo/">', 1)
    # Use Django's ordinary CSRF protection, not a visitor/tracking identifier.
    metrics_meta = format_html('<meta name="catalog-events" content="{}">\n  <meta name="catalog-csrf-token" content="{}">',
                               reverse("catalog-event"), get_token(request))
    html = html.replace("</head>", "  " + str(metrics_meta) + "\n</head>", 1)
    verification = settings.GOOGLE_SITE_VERIFICATION
    # Accept only the public token, not HTML or credentials. Invalid input must
    # not interfere with the public shop or add an arbitrary tag.
    if re.fullmatch(r"[A-Za-z0-9_-]{1,512}", verification):
        meta = format_html('<meta name="google-site-verification" content="{}">', verification)
        html = html.replace("</head>", "  " + str(meta) + "\n</head>", 1)
    # Canonical, Open Graph and LocalBusiness URLs must refer to the dynamic site.
    # Django validates the request host and recognizes HTTPS behind Render's proxy.
    html = html.replace("https://el-laberinto-lvar.onrender.com/", request.build_absolute_uri("/"))
    # The initial HTML exposes real detail links even before JS or if it fails.
    entries = catalog_payload(catalog_products())
    counts = Counter(c["slug"] for entry in entries for c in entry["colecciones"])
    selected = request.GET.get("coleccion", "")
    selected = selected if selected in counts else ""
    collections = []
    for collection in Collection.objects.filter(is_active=True, slug__in=counts).defer("cover_data"):
        collections.append({
            "name": collection.name,
            "slug": collection.slug,
            "description": collection.description,
            "count": counts[collection.slug],
            "cover_url": reverse("collection-cover", args=[collection.pk, collection.cover_sha256])
                if collection.cover_sha256 else "",
            "alt": collection.cover_alt_text or collection.name,
        })
    collection_markup = render_to_string("catalog/public_collections.html", {"collections": collections})
    html = html.replace("<!--catalog-collections-->", collection_markup, 1)
    displayed = [entry for entry in entries if not selected or any(c["slug"] == selected for c in entry["colecciones"])]
    cards_entries = [{**entry, "min_price": price_text(min(option["price"] for option in entry["opciones"]))}
                     for entry in displayed]
    cards = render_to_string("catalog/public_cards.html", {"products": cards_entries})
    html = html.replace("</body>", str(json_script(entries, "catalog-initial-data")) + "\n</body>", 1)
    html = html.replace('<section id="catalogo" class="grid" aria-label="Productos"></section>',
                        '<section id="catalogo" class="grid" aria-label="Productos">' + cards + '</section>', 1)
    html = html.replace("Cargando catálogo…", f"{len(displayed)} producto" + ("s" if len(displayed) != 1 else ""), 1)
    html = html.replace("Activá JavaScript para explorar el catálogo.", "Podés abrir las fichas de los productos o activar JavaScript para usar los filtros y el carrito.", 1)
    return HttpResponse(render_site_content(render_site_photos(html, request)), content_type="text/html; charset=utf-8")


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
    response = JsonResponse({
        photo.slot: {"url": reverse("site-photo", args=[photo.pk, photo.sha256]), "alt": photo.alt_text}
        for photo in SitePhoto.objects.filter(is_active=True).defer("data", "preview_data")
    }, json_dumps_params={"ensure_ascii": False})
    response["X-Robots-Tag"] = "noindex"
    return response


@require_safe
@cache_control(public=True, max_age=86400)
def public_site_photo(request, pk, digest):
    try:
        photo = SitePhoto.objects.defer("preview_data").get(pk=pk, sha256=digest, is_active=True)
    except SitePhoto.DoesNotExist as exc:
        raise Http404 from exc
    if request.headers.get("If-None-Match") == f'"{photo.sha256}"':
        return HttpResponse(status=304, headers={"ETag": f'"{photo.sha256}"'})
    return photo_response(photo)


@require_safe
@cache_control(public=True, max_age=86400)
def public_site_preview(request, pk, digest):
    try:
        photo = SitePhoto.objects.only("preview_data", "sha256").get(
            pk=pk, sha256=digest, is_active=True, preview_width__gt=0
        )
    except SitePhoto.DoesNotExist as exc:
        raise Http404 from exc
    if not photo.preview_data:
        raise Http404
    etag = f"{photo.sha256}-site-mini-v1"
    if request.headers.get("If-None-Match") == f'"{etag}"':
        return HttpResponse(status=304, headers={"ETag": f'"{etag}"'})
    return image_bytes_response(photo.preview_data, etag)


@staff_member_required
@never_cache
@require_safe
def admin_site_photo(request, pk):
    if not request.user.has_perm("catalog.view_sitephoto") and not request.user.has_perm("catalog.change_sitephoto"):
        raise Http404
    try:
        photo = SitePhoto.objects.defer("preview_data").get(pk=pk)
    except SitePhoto.DoesNotExist as exc:
        raise Http404 from exc
    return photo_response(photo)
