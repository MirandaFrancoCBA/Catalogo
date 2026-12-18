from collections import defaultdict

from django.contrib import messages
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import HttpResponseNotAllowed
from django.shortcuts import redirect
from django.template.response import TemplateResponse

from .models import Variant
from .pricing import BulkPriceForm, build_plan, fingerprint

SIGNING_SALT = "catalog.bulk-prices.v1"
PREVIEW_AGE = 900


def bulk_prices_view(model_admin, request):
    if not (model_admin.has_change_permission(request) and request.user.has_perm("catalog.change_variant")):
        raise PermissionDenied
    if request.method not in ("GET", "POST"):
        return HttpResponseNotAllowed(["GET", "POST"])

    url_name = "admin:catalog_product_bulk_prices"
    if request.method == "POST" and request.POST.get("action") == "apply":
        try:
            payload = signing.loads(request.POST.get("token", ""), salt=SIGNING_SALT, max_age=PREVIEW_AGE)
            if payload["user"] != request.user.pk:
                raise signing.BadSignature
            form = BulkPriceForm(payload["selection"])
            if not form.is_valid():
                raise ValidationError("El alcance cambió. Generá una nueva vista previa.")
            with transaction.atomic():
                rows = build_plan(form, lock=True)
                if fingerprint(rows) != payload["fingerprint"]:
                    raise ValidationError("Los precios o variantes cambiaron desde la vista previa. Revisalos nuevamente.")
                changes = [row for row in rows if row.changed]
                if not changes or any(row.error for row in rows):
                    raise ValidationError("No hay un ajuste válido para aplicar.")
                history = defaultdict(list)
                products = {}
                for row in changes:
                    variant = row.variant
                    products[variant.product_id] = variant.product
                    history[variant.product_id].append(
                        f"{variant.display_label}: minorista {row.retail_before} → {row.retail_after}; "
                        f"mayorista {row.wholesale_before} → {row.wholesale_after}"
                    )
                    variant.retail_price, variant.wholesale_price = row.retail, row.wholesale
                Variant.objects.bulk_update([row.variant for row in changes], ["retail_price", "wholesale_price"], batch_size=200)
                for product_id, entries in history.items():
                    model_admin.log_change(request, products[product_id], "Ajuste masivo de precios. " + " | ".join(entries))
            model_admin.message_user(request, f"Se actualizaron {len(changes)} variantes. Los precios sin cargar permanecieron sin cambios.", messages.SUCCESS)
        except signing.BadSignature:
            model_admin.message_user(request, "La vista previa no es válida o venció. Generá una nueva.", messages.ERROR)
        except ValidationError as exc:
            model_admin.message_user(request, " ".join(exc.messages), messages.ERROR)
        return redirect(url_name)

    form = BulkPriceForm(request.POST if request.method == "POST" else None)
    rows = None
    token = None
    changed_count = missing_count = invalid_count = 0
    if request.method == "POST" and request.POST.get("action") == "preview" and form.is_valid():
        try:
            rows = build_plan(form)
        except ValidationError as exc:
            form.add_error(None, exc)
        if rows is not None:
            changed_count = sum(row.changed for row in rows)
            missing_count = sum(row.variant.wholesale_price is None for row in rows)
            invalid_count = sum(bool(row.error) for row in rows)
            if changed_count and not invalid_count:
                token = signing.dumps({"user": request.user.pk, "selection": form.selection(),
                                       "fingerprint": fingerprint(rows)}, salt=SIGNING_SALT, compress=True)
    return TemplateResponse(request, "catalog/admin/bulk_prices.html", {
        **model_admin.admin_site.each_context(request),
        "title": "Actualización masiva de precios",
        "opts": model_admin.model._meta,
        "form": form,
        "rows": rows,
        "previewed": rows is not None,
        "changed_count": changed_count,
        "missing_count": missing_count,
        "invalid_count": invalid_count,
        "token": token,
    })
