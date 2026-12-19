"""Read-only inventory of catalog data still needing editorial review."""
import csv

from django.core.exceptions import PermissionDenied
from django.db.models import Count, Prefetch, Q
from django.http import HttpResponse, HttpResponseNotAllowed
from django.template.response import TemplateResponse

from .models import Collection, Variant
from .public_products import visible_products


def require_readiness_permission(model_admin, request):
    can_view_variants = request.user.has_perm("catalog.view_variant") or request.user.has_perm("catalog.change_variant")
    if not (model_admin.has_view_or_change_permission(request) and can_view_variants):
        raise PermissionDenied


def readiness_view(model_admin, request):
    require_readiness_permission(model_admin, request)
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])

    active = Q(variants__is_active=True)
    rows = list(model_admin.model.objects.select_related("category").annotate(
        active_count=Count("variants", filter=active, distinct=True),
        missing_wholesale=Count("variants", filter=active & Q(variants__wholesale_price__isnull=True), distinct=True),
        missing_size=Count("variants", filter=active & Q(variants__size_cm__isnull=True), distinct=True),
        photo_count=Count("images", filter=Q(images__is_active=True), distinct=True),
        collection_count=Count("collections", filter=Q(collections__is_active=True), distinct=True),
    ))
    visible_ids = set(visible_products().values_list("pk", flat=True))
    for row in rows:
        row.visible = row.pk in visible_ids
    public_rows = [row for row in rows if row.visible]
    rows.sort(key=lambda row: (not row.visible, -row.missing_wholesale, row.position, row.name))
    return TemplateResponse(request, "catalog/admin/readiness.html", {
        **model_admin.admin_site.each_context(request),
        "title": "Revisar catálogo",
        "opts": model_admin.model._meta,
        "rows": rows,
        "published_count": len(public_rows),
        "public_variants": sum(row.active_count for row in public_rows),
        "pending_wholesale": sum(row.missing_wholesale for row in public_rows),
        "can_edit_product": model_admin.has_change_permission(request),
        "can_edit_variants": request.user.has_perm("catalog.change_variant"),
        "can_edit_photos": request.user.has_perm("catalog.change_productimage"),
    })


def spreadsheet_text(value):
    """Neutralize text that spreadsheet applications could interpret as a formula."""
    value = str(value)
    if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def price_list_csv(model_admin, request):
    require_readiness_permission(model_admin, request)
    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="el-laberinto-lista-precios.csv"'
    # UTF-8 BOM and semicolon delimiters work with common Argentine Excel settings.
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow([
        "ID variante", "Producto", "Categoría", "Variante", "Medida (cm)", "Terminación",
        "Precio público (ARS)", "Precio mayorista (ARS)", "Variante activa", "Visible en catálogo",
        "Material", "Colecciones activas",
    ])
    visible_ids = set(visible_products().values_list("pk", flat=True))
    variants = Variant.objects.select_related("product", "product__category").prefetch_related(
        Prefetch("product__collections", queryset=Collection.objects.defer("cover_data"))
    ).order_by("product__position", "product__name", "position", "pk")
    for variant in variants.iterator(chunk_size=200):
        product = variant.product
        writer.writerow([
            variant.pk, spreadsheet_text(product.name), spreadsheet_text(product.category.name),
            spreadsheet_text(variant.display_label), str(variant.size_cm).replace(".", ",") if variant.size_cm is not None else "",
            variant.get_finish_display(), variant.retail_price, variant.wholesale_price if variant.wholesale_price is not None else "",
            "Sí" if variant.is_active else "No", "Sí" if variant.is_active and product.pk in visible_ids else "No",
            spreadsheet_text(product.material),
            spreadsheet_text(" · ".join(c.name for c in product.collections.all() if c.is_active)),
        ])
    return response
