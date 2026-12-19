"""Daily, anonymous commercial counters. Not unique people, sales, or actual messages."""
import json
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Sum
from django.http import HttpResponse, HttpResponseNotAllowed
from django.template.response import TemplateResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from .models import DailyProductMetric, DailyQuoteMetric
from .public_products import visible_products

QUOTE_FIELDS = {"quote_retail": "retail", "quote_wholesale": "wholesale", "quote_direct": "direct"}
MAX_PRODUCTS = 200
MAX_BODY_BYTES = 4096


def metric_response(status):
    response = HttpResponse(status=status)
    response["X-Robots-Tag"] = "noindex"
    return response


@require_POST
@csrf_protect
@never_cache
def record_event(request):
    # Staff previewing their store and visitors opting out do not generate events.
    if request.user.is_staff or request.headers.get("DNT") == "1" or request.headers.get("Sec-GPC") == "1":
        return metric_response(204)
    if request.content_type != "application/json":
        return metric_response(415)
    try:
        if len(request.body) > MAX_BODY_BYTES:
            return metric_response(413)
        payload = json.loads(request.body)
    except (ValueError, UnicodeError):
        return metric_response(400)
    if not isinstance(payload, dict) or set(payload) != {"event", "product_ids"}:
        return metric_response(400)
    event, ids = payload["event"], payload["product_ids"]
    if not isinstance(event, str) or event not in {"view", *QUOTE_FIELDS}:
        return metric_response(400)
    if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_PRODUCTS:
        return metric_response(400)
    if any(type(pk) is not int or not 0 < pk <= 2**63-1 for pk in ids):
        return metric_response(400)
    ids = sorted(set(ids))
    if event in {"view", "quote_direct"} and len(ids) != 1:
        return metric_response(400)
    if set(visible_products().filter(pk__in=ids).values_list("pk", flat=True)) != set(ids):
        return metric_response(400)

    today = timezone.localdate()
    # Unique day/product keys plus atomic increments prevent lost updates even across workers.
    with transaction.atomic():
        DailyProductMetric.objects.bulk_create(
            [DailyProductMetric(day=today, product_id=pk) for pk in ids], ignore_conflicts=True
        )
        field = "opens" if event == "view" else "quote_mentions"
        DailyProductMetric.objects.filter(day=today, product_id__in=ids).update(**{field: F(field) + 1})
        if event in QUOTE_FIELDS:
            field = QUOTE_FIELDS[event]
            DailyQuoteMetric.objects.get_or_create(day=today)
            DailyQuoteMetric.objects.filter(day=today).update(**{field: F(field) + 1})
    return metric_response(204)


def statistics_view(model_admin, request):
    if request.method not in {"GET", "HEAD"}:
        return HttpResponseNotAllowed(["GET", "HEAD"])
    if not (request.user.has_perm("catalog.view_dailyproductmetric") and
            request.user.has_perm("catalog.view_dailyquotemetric")):
        raise PermissionDenied
    # Only bounded date ranges, expressed in the business's local timezone.
    days = {"7": 7, "30": 30, "90": 90}.get(request.GET.get("dias", "30"), 30)
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    metrics = DailyProductMetric.objects.filter(day__range=(start, today))
    rows = list(metrics.values("product_id", "product__name", "product__category__name").annotate(
        opens_total=Sum("opens"), mentions_total=Sum("quote_mentions")
    ).order_by("-opens_total", "-mentions_total", "product__name"))
    counts = DailyQuoteMetric.objects.filter(day__range=(start, today)).aggregate(
        retail=Sum("retail", default=0), wholesale=Sum("wholesale", default=0), direct=Sum("direct", default=0)
    )
    return TemplateResponse(request, "catalog/admin/statistics.html", {
        **model_admin.admin_site.each_context(request),
        "title": "Estadísticas del catálogo",
        "opts": model_admin.model._meta,
        "days": days,
        "start": start,
        "today": today,
        "rows": rows,
        "total_opens": sum(row["opens_total"] for row in rows),
        "total_quotes": sum(counts.values()),
        "counts": counts,
    })
