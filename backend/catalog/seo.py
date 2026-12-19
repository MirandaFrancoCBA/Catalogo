"""Search and social metadata for publicly visible products."""
import json
from urllib.parse import urlencode
from xml.etree.ElementTree import Element, SubElement, tostring

from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import cache_control, never_cache
from django.views.decorators.http import require_safe

from .models import SiteContent
from .public_products import catalog_payload, catalog_products, price_text, product_url, visible_products


def json_ld(data):
    # Escape HTML-significant characters before embedding JSON in a script tag.
    return json.dumps(data, ensure_ascii=False).replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")


@require_safe
@never_cache
def product_detail(request, pk, slug):
    product = catalog_products().filter(pk=pk).first()
    if product is None:
        raise Http404
    entries = catalog_payload([product])
    if not entries:
        raise Http404
    if product.slug != slug:
        return redirect(product_url(product), permanent=True)
    entry = entries[0]
    home = reverse("home")
    canonical = request.build_absolute_uri(entry["url"])
    photos = entry["fotos"]
    description = " ".join(product.description.split())
    summary = f"{product.name} de El Laberinto, en Bialet Massé, Córdoba. Consultá medidas, terminaciones y precios."
    if description:
        summary = description + " · " + summary
    description_meta = summary if len(summary) <= 160 else summary[:157].rsplit(" ", 1)[0] + "…"
    schema = {
        "@context": "https://schema.org",
        "@type": "ItemPage",
        "name": product.name,
        "url": canonical,
        "description": summary,
        "image": [request.build_absolute_uri(photo["url"]) for photo in photos],
        "primaryImageOfPage": {"@type": "ImageObject", "url": request.build_absolute_uri(photos[0]["url"])},
        "mainEntity": {"@type": "Thing", "name": product.name},
    }
    # Use ItemPage rather than incomplete Product rich-result markup.
    # Different variants have different prices; stock and reviews are not managed.
    # The full real price table is visible in the HTML without fabricating offers.
    breadcrumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "El Laberinto", "item": request.build_absolute_uri(home)},
            {"@type": "ListItem", "position": 2, "name": product.name, "item": canonical},
        ],
    }
    content = SiteContent.objects.filter(pk=1).first() or SiteContent()
    options = [{**option, "retail_text": price_text(option["price"]), "wholesale_text": price_text(option["wholesale_price"])}
               for option in entry["opciones"]]
    quote = "https://wa.me/" + content.whatsapp + "?" + urlencode({
        "text": f"¡Hola, El Laberinto! Quisiera consultar por {product.name}: {canonical}. ¿Podrían confirmar disponibilidad y precio final?"
    })
    return render(request, "catalog/product_detail.html", {
        "product": product,
        "entry": entry,
        "photos": photos,
        "options": options,
        "canonical": canonical,
        "description_meta": description_meta,
        "image_url": request.build_absolute_uri(photos[0]["url"]),
        "schema": json_ld(schema),
        "breadcrumbs": json_ld(breadcrumbs),
        "catalog_link": home + "?" + urlencode({"producto": product.pk}) + "#catalogo-seccion",
        "quote": quote,
        "content": content,
        "wholesale_minimum_text": price_text(content.wholesale_minimum),
    })


@require_safe
@cache_control(public=True, max_age=300)
def sitemap(request):
    root = Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    urls = [reverse("home")] + [product_url(p) for p in visible_products().only("pk", "slug").order_by("pk")]
    for path in urls:
        SubElement(SubElement(root, "url"), "loc").text = request.build_absolute_uri(path)
    # Deliberately omit lastmod: variant and photo changes don't modify Product.updated_at.
    return HttpResponse(tostring(root, encoding="utf-8", xml_declaration=True), content_type="application/xml; charset=utf-8")


@require_safe
@cache_control(public=True, max_age=300)
def robots(request):
    # Public assets must be crawlable for search engines to render the catalog.
    # Administration and API endpoints are not landing pages.
    text = ("User-agent: *\nDisallow: /admin/\nDisallow: /admin-fotos/\n"
            "Disallow: /admin-fotos-del-sitio/\nDisallow: /admin-fotos-colecciones/\nDisallow: /healthz/\n"
            f"Sitemap: {request.build_absolute_uri(reverse('sitemap'))}\n")
    return HttpResponse(text, content_type="text/plain; charset=utf-8")
