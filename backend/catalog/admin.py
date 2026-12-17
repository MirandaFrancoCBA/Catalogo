from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .forms import ProductImageForm, ProductImageFormSet, SitePhotoForm
from .models import Category, Collection, Product, ProductImage, SitePhoto, Variant

admin.site.site_header = "El Laberinto · Administración"
admin.site.site_title = "El Laberinto"
admin.site.index_title = "Gestioná productos, fotos y precios"


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "position", "is_active")
    list_editable = ("position", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


@admin.register(Collection)
class CollectionAdmin(admin.ModelAdmin):
    list_display = ("name", "position", "is_active")
    list_editable = ("position", "is_active")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name",)


class VariantInline(admin.TabularInline):
    model = Variant
    extra = 1
    fields = ("name", "size_cm", "finish", "retail_price", "wholesale_price", "position", "is_active")


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    form = ProductImageForm
    formset = ProductImageFormSet
    fields = ("preview", "upload", "alt_text", "position", "is_active")
    readonly_fields = ("preview",)
    extra = 1

    def get_queryset(self, request):
        return super().get_queryset(request).defer("data")

    @admin.display(description="Vista previa")
    def preview(self, image):
        if image.pk:
            return format_html('<img src="{}" alt="{}" width="100" style="height:85px;object-fit:contain">', reverse("admin-photo", args=[image.pk]), image.alt_text)
        return "Nueva foto"


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "is_published", "featured", "position", "updated_at")
    list_filter = ("category", "is_published", "featured", "collections")
    list_editable = ("is_published", "featured", "position")
    search_fields = ("name", "model_type", "description")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("collections",)
    inlines = (ProductImageInline, VariantInline)
    fieldsets = (
        ("Información del producto", {"fields": ("name", "slug", "category", "collections", "model_type", "material", "description")}),
        ("Publicación", {"fields": ("is_published", "featured", "position")}),
    )


@admin.register(SitePhoto)
class SitePhotoAdmin(admin.ModelAdmin):
    form = SitePhotoForm
    list_display = ("slot", "preview", "is_active", "updated_at")
    list_editable = ("is_active",)
    fields = ("slot", "preview", "upload", "alt_text", "is_active")
    readonly_fields = ("preview",)
    list_filter = ("is_active",)

    def get_queryset(self, request):
        return super().get_queryset(request).defer("data")

    @admin.display(description="Vista previa")
    def preview(self, image):
        if image.pk:
            return format_html('<img src="{}" alt="{}" width="120" style="height:90px;object-fit:contain">', reverse("admin-site-photo", args=[image.pk]), image.alt_text)
        return "Nueva foto"
