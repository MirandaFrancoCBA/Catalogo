"""One public visibility and URL policy for the catalog, product pages and sitemap."""
from django.db.models import Exists, OuterRef, Prefetch
from django.urls import reverse

from .models import Collection, Product, ProductImage, Variant


def visible_products():
    return Product.objects.filter(
        is_published=True, category__is_active=True,
    ).filter(
        Exists(Variant.objects.filter(product_id=OuterRef("pk"), is_active=True)),
        Exists(ProductImage.objects.filter(product_id=OuterRef("pk"), is_active=True)),
    )


def catalog_products():
    return visible_products().select_related("category").prefetch_related(
        Prefetch("variants", queryset=Variant.objects.filter(is_active=True), to_attr="public_variants"),
        Prefetch("images", queryset=ProductImage.objects.filter(is_active=True).defer("data", "preview_data"), to_attr="public_images"),
        Prefetch("collections", queryset=Collection.objects.filter(is_active=True).defer("cover_data"), to_attr="public_collections"),
    )


def product_url(product):
    return reverse("product-detail", args=[product.pk, product.slug])


def catalog_payload(products):
    result = []
    for product in products:
        # Recheck prefetched content in case publication changes between queries.
        if not product.public_variants or not product.public_images:
            continue
        photos = [{
            "url": reverse("product-photo", args=[image.id, image.sha256]),
            "preview_url": reverse("product-preview", args=[image.id, image.sha256]),
            "alt": image.alt_text or product.name,
            "width": image.width,
            "height": image.height,
        } for image in product.public_images]
        variants = [{
            "key": variant.key,
            "label": variant.display_label,
            "finish": variant.get_finish_display() if variant.finish != Variant.Finish.OTHER else "",
            "size_cm": float(variant.size_cm) if variant.size_cm is not None else None,
            "price": variant.retail_price,
            "wholesale_price": variant.wholesale_price,
        } for variant in product.public_variants]
        result.append({
            "id": product.id,
            "nombre": product.name,
            "slug": product.slug,
            "url": product_url(product),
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
    return result


def price_text(price):
    return "A consultar" if price is None else f"$ {price:,}".replace(",", ".")
