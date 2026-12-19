import uuid
from decimal import Decimal
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.db import models
from django.utils.text import slugify


def new_variant_key():
    return f"option:{uuid.uuid4().hex}"


class Category(models.Model):
    name = models.CharField("nombre", max_length=100)
    slug = models.SlugField("identificador", max_length=100, unique=True)
    position = models.PositiveIntegerField("orden", default=0)
    is_active = models.BooleanField("visible", default=True)

    class Meta:
        ordering = ("position", "name")
        verbose_name = "categoría"
        verbose_name_plural = "categorías"

    def __str__(self):
        return self.name


class Collection(models.Model):
    name = models.CharField("nombre", max_length=100)
    slug = models.SlugField("identificador", max_length=100, unique=True)
    description = models.TextField("descripción", blank=True)
    cover_alt_text = models.CharField("descripción de portada", max_length=180, blank=True)
    cover_data = models.BinaryField(editable=False, default=bytes)
    cover_sha256 = models.CharField(max_length=64, editable=False, blank=True, default="")
    position = models.PositiveIntegerField("orden", default=0)
    is_active = models.BooleanField("visible", default=True)

    class Meta:
        ordering = ("position", "name")
        verbose_name = "colección"
        verbose_name_plural = "colecciones"

    def __str__(self):
        return self.name


class Product(models.Model):
    category = models.ForeignKey(Category, verbose_name="categoría", on_delete=models.PROTECT, related_name="products")
    collections = models.ManyToManyField(Collection, verbose_name="colecciones", blank=True, related_name="products")
    name = models.CharField("nombre", max_length=150)
    slug = models.SlugField("identificador", max_length=150, unique=True)
    model_type = models.CharField("modelo", max_length=100, blank=True)
    material = models.CharField("material", max_length=100, blank=True)
    description = models.TextField("descripción", blank=True)
    is_published = models.BooleanField("publicado", default=False, help_text="Solo aparece cuando está publicado, tiene fotos y opciones activas.")
    featured = models.BooleanField("destacado", default=False)
    position = models.PositiveIntegerField("orden", default=0)
    created_at = models.DateTimeField("creado", auto_now_add=True)
    updated_at = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        ordering = ("position", "name")
        verbose_name = "producto"
        verbose_name_plural = "productos"

    def __str__(self):
        return self.name

    @property
    def type_slug(self):
        return slugify(self.model_type).replace("-", "_")


class Variant(models.Model):
    class Finish(models.TextChoices):
        RAW = "crudo", "Crudo"
        PAINTED = "pintado", "Pintado"
        OTHER = "otro", "Otra terminación"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants", verbose_name="producto")
    key = models.CharField("identificador interno", max_length=160, default=new_variant_key, editable=False)
    name = models.CharField("nombre de la opción", max_length=150, blank=True, help_text="Opcional para opciones con tamaño y terminación; ej. Con cuarzo.")
    size_cm = models.DecimalField("medida (cm)", max_digits=6, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal('0.01'))])
    finish = models.CharField("terminación", choices=Finish.choices, max_length=12, default=Finish.OTHER)
    retail_price = models.PositiveIntegerField("precio minorista (ARS)", validators=[MaxValueValidator(999_999_999)])
    wholesale_price = models.PositiveIntegerField("precio mayorista (ARS)", null=True, blank=True, validators=[MaxValueValidator(999_999_999)], help_text="Opcional. No se inventa ni se calcula automáticamente.")
    is_active = models.BooleanField("disponible para consulta", default=True)
    position = models.PositiveIntegerField("orden", default=0)

    class Meta:
        ordering = ("position", "id")
        verbose_name = "variante"
        verbose_name_plural = "variantes"
        constraints = [
            models.UniqueConstraint(fields=["product", "key"], name="unique_variant_key_in_product"),
            models.CheckConstraint(condition=models.Q(wholesale_price__isnull=True) | models.Q(wholesale_price__lte=models.F("retail_price")), name="wholesale_lte_retail"),
        ]

    def clean(self):
        super().clean()
        if not self.name.strip() and self.size_cm is None and self.finish == self.Finish.OTHER:
            raise ValidationError({"name": "Ingresá un nombre, una medida o una terminación."})
        if self.retail_price is not None and self.wholesale_price is not None and self.wholesale_price > self.retail_price:
            raise ValidationError({"wholesale_price": "El precio mayorista no puede superar al minorista."})

    @property
    def display_label(self):
        if self.name.strip():
            return self.name
        parts = []
        if self.size_cm is not None:
            parts.append(f"{format(Decimal(self.size_cm).normalize(), 'f')} cm")
        if self.finish != self.Finish.OTHER:
            parts.append(self.get_finish_display())
        return " · ".join(parts) or "Única"

    def __str__(self):
        return self.display_label


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images", verbose_name="producto")
    alt_text = models.CharField("descripción de la foto", max_length=180, blank=True)
    position = models.PositiveIntegerField("orden", default=0, help_text="La foto con el número más bajo será la portada.")
    is_active = models.BooleanField("visible", default=True)
    data = models.BinaryField(editable=False)
    preview_data = models.BinaryField(editable=False, default=bytes)
    sha256 = models.CharField(max_length=64, editable=False)
    width = models.PositiveIntegerField(editable=False)
    height = models.PositiveIntegerField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("position", "id")
        verbose_name = "foto"
        verbose_name_plural = "fotos"
        constraints = [
            models.UniqueConstraint(fields=["product", "sha256"], name="unique_image_per_product")
        ]

    def __str__(self):
        return self.alt_text or f"Foto de {self.product.name}"


class SitePhoto(models.Model):
    class Slot(models.TextChoices):
        HERO = "hero", "Portada principal"
        MACETAS = "category-macetas", "Tarjeta de macetas"
        FLOREROS = "category-floreros", "Tarjeta de floreros"
        FUENTES = "category-fuentes", "Tarjeta de fuentes"
        FIGURAS = "category-figuras_yeso", "Tarjeta de figuras de yeso"
        WHOLESALE_1 = "wholesale-1", "Mayoristas · foto 1"
        WHOLESALE_2 = "wholesale-2", "Mayoristas · foto 2"

    slot = models.CharField("lugar en la página", max_length=40, choices=Slot.choices, unique=True)
    alt_text = models.CharField("descripción de la foto", max_length=180)
    is_active = models.BooleanField("usar esta foto", default=True, help_text="Si está desactivada, se usa la foto original del sitio.")
    data = models.BinaryField(editable=False)
    preview_data = models.BinaryField(editable=False, default=bytes)
    preview_width = models.PositiveIntegerField(editable=False, default=0)
    sha256 = models.CharField(max_length=64, editable=False)
    width = models.PositiveIntegerField(editable=False)
    height = models.PositiveIntegerField(editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("slot",)
        verbose_name = "foto de portada y secciones"
        verbose_name_plural = "fotos de portada y secciones"

    def __str__(self):
        return self.get_slot_display()


class CatalogInitialization(models.Model):
    """Durable, internal marker for one-time initialization tasks."""

    key = models.CharField(max_length=64, primary_key=True)
    completed_at = models.DateTimeField(auto_now_add=True)



class SiteContent(models.Model):
    """One editable configuration for the public store; the initial copy is seeded once."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    announcement = models.CharField("franja superior", max_length=120, default="Fabricación propia · Bialet Massé, Córdoba")
    hero_title = models.CharField("título de portada", max_length=90, default="Macetas y decoración")
    hero_emphasis = models.CharField("frase destacada del título", max_length=65, blank=True, default="directo de fábrica.")
    hero_description = models.CharField("presentación", max_length=400, default="Piezas artesanales para darle vida a tu casa, jardín o negocio. Elegí entre nuestros modelos y terminaciones, consultá precios y coordiná tu visita.")
    catalog_title = models.CharField("título del catálogo", max_length=80, default="Nuestro catálogo")
    catalog_description = models.CharField("introducción al catálogo", max_length=240, default="Elegí una pieza para ver sus medidas, terminaciones y precios.")
    wholesale_title = models.CharField("título de mayoristas", max_length=100, default="Una variedad de piezas para tu negocio.")
    wholesale_minimum = models.PositiveIntegerField("compra mínima mayorista (ARS)", default=200_000, validators=[MinValueValidator(1), MaxValueValidator(999_999_999)], help_text="Monto mínimo del total mayorista, después del descuento.")
    wholesale_description = models.TextField("condiciones de venta mayorista", max_length=1200, default="Si tenés un vivero, una tienda de decoración o revendés productos, consultanos por modelos, disponibilidad y condiciones mayoristas. Comprá directo de fábrica y coordiná el retiro.")
    visit_title = models.CharField("título de visitas", max_length=100, default="¿Venís a las sierras? Pasá a visitarnos.")
    visit_description = models.TextField("información para visitantes", max_length=800, default="Estamos en Bialet Massé, Córdoba. Podés elegir los productos desde el catálogo, confirmar disponibilidad y retirarlos personalmente en el local.")
    location_text = models.CharField("ubicación que se muestra", max_length=180, default="Bialet Massé, Córdoba, Argentina")
    opening_hours = models.TextField("horarios de atención", max_length=400, blank=True, default="", help_text="Un horario por línea. Si lo dejás vacío, seguirá apareciendo el botón para consultar horarios.")
    whatsapp = models.CharField("WhatsApp principal", max_length=15, default="5493541527600",
        validators=[RegexValidator(r"^[1-9][0-9]{7,14}\Z", "Ingresá entre 8 y 15 dígitos con código de país, sin +, espacios ni guiones.")],
        help_text="Todas las consultas del carrito y los enlaces de WhatsApp usarán este número. Ejemplo: 5493541527600.")
    secondary_phone = models.CharField("teléfono secundario", max_length=15, blank=True, default="5493804682803",
        validators=[RegexValidator(r"^[1-9][0-9]{7,14}\Z", "Ingresá entre 8 y 15 dígitos con código de país, sin +, espacios ni guiones.")])
    email = models.EmailField("correo de contacto", default="laberintobialet@gmail.com")
    maps_url = models.URLField("enlace de Google Maps", max_length=500, default="https://maps.app.goo.gl/BGNhnpkbM5bbHUBv5")
    instagram_url = models.URLField("enlace de Instagram", max_length=500, default="https://www.instagram.com/el.laberinto.bialet/")
    facebook_url = models.URLField("enlace de Facebook", max_length=500, default="https://www.facebook.com/alfareriaellaberinto")
    updated_at = models.DateTimeField("última modificación", auto_now=True)

    class Meta:
        verbose_name = "contenido de la página"
        verbose_name_plural = "contenido de la página"
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="single_site_content")]

    def __str__(self):
        return "Textos, horarios y contacto"

    def clean(self):
        super().clean()
        errors = {}
        destinations = {
            "maps_url": {"maps.app.goo.gl", "goo.gl", "maps.google.com", "www.google.com", "google.com"},
            "instagram_url": {"instagram.com", "www.instagram.com"},
            "facebook_url": {"facebook.com", "www.facebook.com", "m.facebook.com", "fb.com", "www.fb.com"},
        }
        for field, hosts in destinations.items():
            try:
                parsed = urlsplit(getattr(self, field))
                if parsed.scheme != "https" or parsed.hostname not in hosts or parsed.username is not None or parsed.password is not None or parsed.port not in (None, 443):
                    errors[field] = "Ingresá un enlace HTTPS de la plataforma indicada."
            except (TypeError, ValueError):
                errors[field] = "Ingresá un enlace válido."
        if errors:
            raise ValidationError(errors)


class Notice(models.Model):
    title = models.CharField("título", max_length=120)
    body = models.TextField("mensaje", max_length=1200)
    is_published = models.BooleanField("publicar", default=False, help_text="Desmarcá para ocultar la novedad sin borrarla.")
    start_date = models.DateField("visible desde", null=True, blank=True)
    end_date = models.DateField("visible hasta (inclusive)", null=True, blank=True)
    position = models.PositiveIntegerField("orden", default=0)

    class Meta:
        verbose_name = "novedad o promoción"
        verbose_name_plural = "novedades y promociones"
        ordering = ("position", "-pk")
        constraints = [models.CheckConstraint(
            condition=models.Q(start_date__isnull=True) | models.Q(end_date__isnull=True) | models.Q(start_date__lte=models.F("end_date")),
            name="notice_valid_dates",
        )]

    def __str__(self):
        return self.title

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "La fecha final no puede ser anterior al inicio."})

class DailyProductMetric(models.Model):
    """Anonymous aggregates: no user, session, IP, URL or message fields."""
    day = models.DateField()
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="daily_metrics")
    opens = models.PositiveBigIntegerField(default=0)
    quote_mentions = models.PositiveBigIntegerField(default=0)

    class Meta:
        default_permissions = ("view",)
        verbose_name = "estadística diaria de producto"
        verbose_name_plural = "estadísticas diarias de productos"
        constraints = [
            models.UniqueConstraint(fields=("day", "product"), name="one_product_metric_per_day")
        ]


class DailyQuoteMetric(models.Model):
    """One row per local calendar day, regardless of catalog size."""
    day = models.DateField(primary_key=True)
    retail = models.PositiveBigIntegerField(default=0)
    wholesale = models.PositiveBigIntegerField(default=0)
    direct = models.PositiveBigIntegerField(default=0)

    class Meta:
        default_permissions = ("view",)
        verbose_name = "estadística diaria de consultas"
        verbose_name_plural = "estadísticas diarias de consultas"


class AdminLoginWindow(models.Model):
    """Short-lived, hashed client keys used only for the admin login throttle."""

    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        # This infrastructure model is deliberately not exposed to catalog editors.
        default_permissions = ()
