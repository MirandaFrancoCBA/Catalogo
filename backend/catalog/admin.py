from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Max, Min, OuterRef, Q, Subquery
from django.template.response import TemplateResponse
from django.shortcuts import redirect
from django.urls import path, reverse
from django.utils.html import format_html

from .admin_prices import bulk_prices_view
from .admin_readiness import readiness_view, price_list_csv
from .metrics import statistics_view
from .forms import CollectionForm, CollectionProductsForm, ProductImageForm, ProductImageFormSet, SitePhotoForm, VariantForm
from .models import Category, Collection, Product, ProductImage, SitePhoto, Variant, SiteContent, Notice
from .site_photos import original_site_photos

admin.site.site_header = "El Laberinto · Administración"
admin.site.site_title = "El Laberinto"
admin.site.index_title = "Administrá tu catálogo"
admin.site.index_template = "catalog/admin/dashboard.html"


def saved_photo_preview(image, route):
    if image and image.pk:
        return format_html(
            '<figure class="catalog-photo-preview" data-photo-preview>'
            '<img src="{}" data-saved-src="{}" alt="{}" loading="lazy">'
            '<figcaption data-photo-status aria-live="polite">Foto guardada</figcaption></figure>',
            reverse(route, args=[image.pk]), reverse(route, args=[image.pk]), image.alt_text,
        )
    return format_html(
        '<figure class="catalog-photo-preview is-empty" data-photo-preview>'
        '<img alt="Vista previa de la foto elegida" hidden>'
        '<figcaption data-photo-status aria-live="polite">{}</figcaption></figure>',
        "Elegí una foto para ver la vista previa.",
    )


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "position", "is_active")
    list_editable = ("position", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    form = CollectionForm
    list_display = ("name", "product_count", "has_cover", "position", "is_active")
    list_editable = ("position", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)
    readonly_fields = ("cover_preview",)

    def get_queryset(self, request):
        return super().get_queryset(request).defer("cover_data").annotate(
            product_count_value=Count("products", distinct=True),
        )

    def get_form(self, request, obj=None, change=False, **kwargs):
        if request.user.has_perm("catalog.change_product") and (
            self.has_add_permission(request) if obj is None else self.has_change_permission(request, obj)
        ):
            kwargs["form"] = CollectionProductsForm
        return super().get_form(request, obj, change=change, **kwargs)

    def get_fields(self, request, obj=None):
        available = super().get_fields(request, obj)
        order = ("name", "slug", "description", "cover_preview", "cover_upload", "cover_alt_text",
                 "remove_cover", "products", "position", "is_active")
        return [field for field in order if field in available]

    @admin.display(description="Productos asignados", ordering="product_count_value")
    def product_count(self, collection):
        return collection.product_count_value

    @admin.display(description="Portada", boolean=True)
    def has_cover(self, collection):
        return bool(collection.cover_sha256)

    @admin.display(description="Vista previa de portada")
    def cover_preview(self, collection):
        if collection and collection.pk and collection.cover_sha256:
            url = reverse("admin-collection-cover", args=[collection.pk])
            return format_html(
                '<figure class="catalog-photo-preview" data-photo-preview>'
                '<img src="{}" data-saved-src="{}" alt="{}" loading="lazy">'
                '<figcaption data-photo-status aria-live="polite">Foto guardada</figcaption></figure>',
                url, url, collection.cover_alt_text or collection.name,
            )
        return format_html(
            '<figure class="catalog-photo-preview is-empty" data-photo-preview>'
            '<img alt="Vista previa de la foto elegida" hidden>'
            '<figcaption data-photo-status aria-live="polite">{}</figcaption></figure>',
            "Elegí una foto para ver la vista previa.",
        )


class VariantInline(admin.TabularInline):
    model = Variant
    form = VariantForm
    extra = 1
    fields = ("name", "size_cm", "finish", "retail_price", "wholesale_price", "position", "is_active")


class ProductImageInline(admin.StackedInline):
    model = ProductImage
    form = ProductImageForm
    formset = ProductImageFormSet
    fields = ("preview", "upload", "alt_text", ("position", "is_active"))
    readonly_fields = ("preview",)
    extra = 0
    verbose_name_plural = "Fotos del producto"

    def get_extra(self, request, obj=None, **kwargs):
        return 1 if obj is None else 0

    def get_queryset(self, request):
        return super().get_queryset(request).defer("data", "preview_data")

    @admin.display(description="Vista previa")
    def preview(self, image):
        return saved_photo_preview(image, "admin-photo")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    change_form_template = "catalog/admin/product_change_form.html"
    list_display = ("name", "thumbnail", "category", "retail_range", "is_published", "featured", "position")
    list_filter = ("category", "is_published", "featured", "collections")
    list_editable = ("is_published", "featured", "position")
    search_fields = ("name", "model_type", "description")
    prepopulated_fields = {"slug": ("name",)}
    inlines = (ProductImageInline, VariantInline)
    fieldsets = (
        ("Información del producto", {"fields": ("name", "slug", "category", "collections", "model_type", "material", "description")}),
        ("Publicación", {"fields": ("is_published", "featured", "position")}),
    )

    def get_urls(self):
        return [
            path("precios/", self.admin_site.admin_view(self.bulk_prices), name="catalog_product_bulk_prices"),
            path("revisar/exportar/", self.admin_site.admin_view(self.export_price_list), name="catalog_product_price_list"),
            path("revisar/", self.admin_site.admin_view(self.readiness), name="catalog_product_readiness"),
            path("estadisticas/", self.admin_site.admin_view(self.statistics), name="catalog_product_statistics"),
        ] + super().get_urls()

    def bulk_prices(self, request):
        return bulk_prices_view(self, request)

    def export_price_list(self, request):
        return price_list_csv(self, request)

    def readiness(self, request):
        return readiness_view(self, request)

    def statistics(self, request):
        return statistics_view(self, request)

    def formfield_for_manytomany(self, db_field, request, **kwargs):
        if db_field.name == "collections":
            kwargs["widget"] = forms.CheckboxSelectMultiple
            kwargs["queryset"] = Collection.objects.defer("cover_data")
            kwargs["help_text"] = "Marcá las colecciones que correspondan. Podés crear más desde el panel."
        return super().formfield_for_manytomany(db_field, request, **kwargs)

    def get_queryset(self, request):
        cover = ProductImage.objects.filter(product_id=OuterRef("pk"), is_active=True).order_by("position", "pk")
        active_options = Q(variants__is_active=True)
        return super().get_queryset(request).select_related("category").annotate(
            cover_id=Subquery(cover.values("pk")[:1]),
            variant_count=Count("variants", filter=active_options, distinct=True),
            min_retail=Min("variants__retail_price", filter=active_options),
            max_retail=Max("variants__retail_price", filter=active_options),
        )

    @admin.display(description="Foto")
    def thumbnail(self, product):
        if product.cover_id:
            return format_html('<img class="product-thumb" src="{}" alt="{}" width="60" height="60" loading="lazy">',
                               reverse("admin-photo", args=[product.cover_id]) + "?preview=1", product.name)
        return "Sin foto"

    @admin.display(description="Precios minoristas", ordering="min_retail")
    def retail_range(self, product):
        if not product.variant_count:
            return "Sin opciones activas"
        def number(price):
            return f"$ {price:,}".replace(",", ".")
        minimum, maximum = number(product.min_retail), number(product.max_retail)
        label = minimum if minimum == maximum else f"{minimum} – {maximum}"
        option_label = "1 opción" if product.variant_count == 1 else f"{product.variant_count} opciones"
        return format_html('<span class="price-range">{}</span><small class="option-count">{}</small>',
                           label, option_label)


@admin.register(SitePhoto)
class SitePhotoAdmin(admin.ModelAdmin):
    form = SitePhotoForm
    list_display = ("slot", "preview", "is_active", "updated_at")
    list_editable = ("is_active",)
    fields = ("slot", "preview", "upload", "alt_text", "is_active")
    readonly_fields = ("preview",)
    list_filter = ("is_active",)

    def get_queryset(self, request):
        return super().get_queryset(request).defer("data", "preview_data")

    @admin.display(description="Vista previa")
    def preview(self, image):
        return saved_photo_preview(image, "admin-site-photo")

    def get_urls(self):
        return [
            path("listado/", self.admin_site.admin_view(self.table_view), name="catalog_sitephoto_table"),
        ] + super().get_urls()

    def table_view(self, request):
        return super().changelist_view(request)

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        slot = initial.get("slot")
        if slot in SitePhoto.Slot.values and "alt_text" not in initial:
            initial["alt_text"] = original_site_photos().get(slot, {}).get("alt", "")
        return initial

    def changelist_view(self, request, extra_context=None):
        if request.method != "GET" or request.GET:
            return super().changelist_view(request, extra_context)
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied

        current = {photo.slot: photo for photo in self.get_queryset(request)}
        fallback = original_site_photos()
        cards = []
        for slot, label in SitePhoto.Slot.choices:
            photo, original = current.get(slot), fallback.get(slot, {})
            active = bool(photo and photo.is_active)
            card = {"slot": slot, "label": label, "custom_active": active}
            if active:
                card.update(url=reverse("admin-site-photo", args=[photo.pk]), alt=photo.alt_text, status="Personalizada")
            else:
                card.update(url=reverse("original-photo", args=[original["path"]]) if original.get("path") else "",
                            alt=original.get("alt", ""), status="Original · personalizada oculta" if photo else "Foto original")
            if photo and self.has_view_or_change_permission(request, photo):
                card.update(action_url=reverse("admin:catalog_sitephoto_change", args=[photo.pk]),
                            action_label="Cambiar foto" if self.has_change_permission(request, photo) else "Ver foto")
            elif not photo and self.has_add_permission(request):
                card.update(action_url=f'{reverse("admin:catalog_sitephoto_add")}?slot={slot}', action_label="Reemplazar foto")
            cards.append(card)
        context = {
            **self.admin_site.each_context(request),
            "title": "Fotos de la página",
            "opts": self.model._meta,
            "photo_cards": cards,
            **(extra_context or {}),
        }
        return TemplateResponse(request, "catalog/admin/site_photo_gallery.html", context)



@admin.register(SiteContent)
class SiteContentAdmin(admin.ModelAdmin):
    fieldsets = (
        ("Portada", {"fields": ("announcement", "hero_title", "hero_emphasis", "hero_description")}),
        ("Catálogo", {"fields": ("catalog_title", "catalog_description")}),
        ("Mayoristas", {"fields": ("wholesale_title", "wholesale_description", "wholesale_minimum")}),
        ("Visitas y horarios", {"fields": ("visit_title", "visit_description", "location_text", "opening_hours")}),
        ("Contacto y redes", {"fields": ("whatsapp", "secondary_phone", "email", "maps_url", "instagram_url", "facebook_url")}),
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        if not self.has_view_or_change_permission(request):
            raise PermissionDenied
        return redirect("admin:catalog_sitecontent_change", 1)


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("title", "is_published", "start_date", "end_date", "position")
    list_editable = ("is_published", "position")
    list_filter = ("is_published",)
    search_fields = ("title", "body")
    fieldsets = (
        ("Mensaje", {"fields": ("title", "body")}),
        ("Publicación", {"fields": ("is_published", "start_date", "end_date", "position"),
                         "description": "Las fechas son opcionales. Si no hay fecha final, estará visible hasta que la ocultes."}),
    )
