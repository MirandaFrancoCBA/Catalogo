from hashlib import sha256

from django import forms
from django.core.exceptions import ValidationError

from .images import make_preview_v1, make_site_preview_v1, optimize_image
from .models import Collection, Product, ProductImage, SitePhoto, Variant


class ProductImageForm(forms.ModelForm):
    upload = forms.FileField(
        label="Subir o reemplazar foto",
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-catalog-photo-upload": "true"}),
        help_text="JPG, PNG o WebP, máximo 8 MB. Se optimiza automáticamente.",
    )

    class Meta:
        model = ProductImage
        fields = ("upload", "alt_text", "position", "is_active")

    def clean_upload(self):
        upload = self.cleaned_data.get("upload")
        if not upload:
            if not self.instance.pk:
                raise ValidationError("Seleccioná una foto para subir.")
            return None
        self.optimized_photo = optimize_image(upload)
        if self.instance.product_id:
            duplicate = ProductImage.objects.filter(product_id=self.instance.product_id, sha256=self.optimized_photo.sha256)
            if self.instance.pk:
                duplicate = duplicate.exclude(pk=self.instance.pk)
            if duplicate.exists():
                raise ValidationError("Esta foto ya está cargada en el producto.")
        return upload

    def save(self, commit=True):
        instance = super().save(commit=False)
        if getattr(self, "optimized_photo", None):
            photo = self.optimized_photo
            instance.data, instance.sha256 = photo.data, photo.sha256
            instance.width, instance.height = photo.width, photo.height
            if isinstance(instance, ProductImage):
                instance.preview_data = make_preview_v1(photo.data)
            elif isinstance(instance, SitePhoto):
                instance.preview_data, instance.preview_width = make_site_preview_v1(photo.data)
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class ProductImageFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        hashes = set()
        for form in self.forms:
            if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                continue
            optimized = getattr(form, "optimized_photo", None)
            digest = optimized.sha256 if optimized else form.instance.sha256
            if digest and digest in hashes:
                raise ValidationError("No se puede cargar la misma imagen dos veces en un producto.")
            if digest:
                hashes.add(digest)


class SitePhotoForm(ProductImageForm):
    class Meta:
        model = SitePhoto
        fields = ("slot", "upload", "alt_text", "is_active")

    def clean_upload(self):
        upload = self.cleaned_data.get("upload")
        if upload:
            self.optimized_photo = optimize_image(upload)
        elif not self.instance.pk:
            raise ValidationError("Seleccioná una foto para subir.")
        return upload


class CollectionForm(forms.ModelForm):
    cover_upload = forms.FileField(
        label="Subir o reemplazar portada", required=False,
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp", "data-catalog-photo-upload": "true"}),
        help_text="Foto real de la colección. JPG, PNG o WebP, máximo 8 MB. Se optimiza automáticamente.",
    )
    remove_cover = forms.BooleanField(label="Quitar portada actual", required=False)

    class Meta:
        model = Collection
        fields = ("name", "slug", "description", "cover_alt_text", "position", "is_active")

    def clean_cover_upload(self):
        upload = self.cleaned_data.get("cover_upload")
        if upload:
            self.cover_preview_data = make_preview_v1(optimize_image(upload).data)
        return upload

    def clean(self):
        data = super().clean()
        if data.get("cover_upload") and data.get("remove_cover"):
            self.add_error("remove_cover", "Elegí reemplazar la portada o quitarla, no ambas opciones.")
        return data

    def save(self, commit=True):
        instance = super().save(commit=False)
        if getattr(self, "cover_preview_data", None):
            instance.cover_data = self.cover_preview_data
            instance.cover_sha256 = sha256(instance.cover_data).hexdigest()
        elif self.cleaned_data.get("remove_cover"):
            instance.cover_data = b""
            instance.cover_sha256 = ""
        if commit:
            instance.save()
            self.save_m2m()
        return instance


class CollectionProductsForm(CollectionForm):
    products = forms.ModelMultipleChoiceField(
        label="Productos de esta colección", queryset=Product.objects.all(),
        widget=forms.CheckboxSelectMultiple, required=False,
        help_text="Marcá las piezas que realmente pertenecen a este diseño. Las que están ocultas no aparecen en la web.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["products"].initial = self.instance.products.values_list("pk", flat=True)

    def _save_m2m(self):
        super()._save_m2m()
        if "products" in self.cleaned_data:
            self.instance.products.set(self.cleaned_data["products"])


class VariantForm(forms.ModelForm):
    class Meta:
        model = Variant
        fields = ("name", "size_cm", "finish", "retail_price", "wholesale_price", "position", "is_active")
        widgets = {
            "name": forms.TextInput(attrs={"aria-label": "Nombre de la opción", "placeholder": "Opcional"}),
            "size_cm": forms.NumberInput(attrs={"inputmode": "decimal", "aria-label": "Medida en centímetros"}),
            "finish": forms.Select(attrs={"aria-label": "Terminación"}),
            "retail_price": forms.NumberInput(attrs={"inputmode": "numeric", "aria-label": "Precio minorista (ARS)"}),
            "wholesale_price": forms.NumberInput(attrs={"inputmode": "numeric", "aria-label": "Precio mayorista (ARS)"}),
            "position": forms.NumberInput(attrs={"inputmode": "numeric", "aria-label": "Orden"}),
            "is_active": forms.CheckboxInput(attrs={"aria-label": "Disponible para consulta"}),
        }
