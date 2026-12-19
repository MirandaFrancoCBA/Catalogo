"""Read-only inventory of catalog data still needing editorial review."""
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import HttpResponseNotAllowed
from django.template.response import TemplateResponse

from .public_products import visible_products


def readiness_view(model_admin, request):
    can_view_variants = request.user.has_perm("catalog.view_variant") or request.user.has_perm("catalog.change_variant")
    if not (model_admin.has_view_or_change_permission(request) and can_view_variants):
        raise PermissionDenied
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
