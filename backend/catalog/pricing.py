"""Explicit, previewed bulk price adjustments and retail-based wholesale derivation."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json

from django import forms
from django.core.exceptions import ValidationError

from .models import Category, Product, Variant

MAX_PRICE = 999_999_999
MAX_ROWS = 1000


class BulkPriceForm(forms.Form):
    category = forms.ModelChoiceField(
        label="Categoría", queryset=Category.objects.filter(is_active=True),
        required=False, empty_label="Todas las categorías",
    )
    product = forms.ModelChoiceField(
        label="Producto", queryset=Product.objects.filter(is_published=True, category__is_active=True),
        required=False, empty_label="Todos los productos",
    )
    target = forms.ChoiceField(label="Precios a ajustar", choices=(
        ("both", "Minoristas y mayoristas cargados"),
        ("retail", "Solo minoristas"),
        ("wholesale", "Solo mayoristas cargados"),
        ("derive", "Recalcular mayoristas desde precio minorista"),
    ), initial="both")
    percentage = forms.DecimalField(
        label="Ajuste (%)", min_value=Decimal("-99.99"), max_value=Decimal("1000"),
        max_digits=6, decimal_places=2,
        widget=forms.NumberInput(attrs={"step": "0.01", "inputmode": "decimal", "placeholder": "Ej. 10 o -5"}),
        help_text="Positivo aumenta; negativo reduce. Para recalcular mayoristas desde minoristas, ingresá -30 para un descuento del 30%.",
    )
    rounding = forms.TypedChoiceField(label="Redondear al múltiplo de", coerce=int,
        choices=[(str(amount), f"$ {amount:,}".replace(",", ".")) for amount in (1, 10, 50, 100, 500, 1000)], initial=1)

    def clean(self):
        data = super().clean()
        category, product = data.get("category"), data.get("product")
        if category and product and product.category_id != category.pk:
            self.add_error("product", "El producto no pertenece a la categoría seleccionada.")
        return data

    def selection(self):
        data = self.cleaned_data
        return {
            "category": data["category"].pk if data["category"] else "",
            "product": data["product"].pk if data["product"] else "",
            "target": data["target"],
            "percentage": str(data["percentage"]),
            "rounding": str(data["rounding"]),
        }


def adjust_price(price, percentage, rounding):
    if price is None:
        return None
    factor = Decimal(1) + percentage / Decimal(100)
    units = (Decimal(price) * factor / Decimal(rounding)).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(units * rounding)


def price_text(price):
    return "A consultar" if price is None else f"$ {price:,}".replace(",", ".")


@dataclass(frozen=True)
class PriceRow:
    variant: Variant
    retail: int
    wholesale: int | None
    error: str = ""

    @property
    def changed(self):
        return (self.retail, self.wholesale) != (self.variant.retail_price, self.variant.wholesale_price)

    @property
    def retail_before(self):
        return price_text(self.variant.retail_price)

    @property
    def retail_after(self):
        return price_text(self.retail)

    @property
    def wholesale_before(self):
        return price_text(self.variant.wholesale_price)

    @property
    def wholesale_after(self):
        return price_text(self.wholesale)


def build_plan(form, *, lock=False):
    data = form.cleaned_data
    qs = Variant.objects.filter(is_active=True, product__is_published=True, product__category__is_active=True)
    if data["category"]:
        qs = qs.filter(product__category=data["category"])
    if data["product"]:
        qs = qs.filter(product=data["product"])
    qs = qs.select_related("product").order_by("product__name", "product_id", "position", "pk")
    if lock:
        qs = qs.select_for_update(of=("self",))
    variants = list(qs[:MAX_ROWS + 1])
    if len(variants) > MAX_ROWS:
        raise ValidationError("Hay demasiadas variantes para un solo ajuste. Elegí una categoría o producto.")
    rows = []
    for variant in variants:
        target = data["target"]
        retail, wholesale = variant.retail_price, variant.wholesale_price
        if target in ("both", "retail"):
            retail = adjust_price(retail, data["percentage"], data["rounding"])
        if target in ("both", "wholesale"):
            wholesale = adjust_price(wholesale, data["percentage"], data["rounding"])
        elif target == "derive":
            wholesale = adjust_price(retail, data["percentage"], data["rounding"])
        error = ""
        if retail < 0 or retail > MAX_PRICE or (wholesale is not None and not 0 <= wholesale <= MAX_PRICE):
            error = "El resultado está fuera del límite permitido."
        elif (variant.retail_price > 0 and retail == 0) or (variant.wholesale_price and wholesale == 0):
            error = "El ajuste dejaría un precio en cero. Usá otro ajuste o redondeo."
        elif wholesale is not None and wholesale > retail:
            error = "El mayorista superaría al minorista."
        rows.append(PriceRow(variant, retail, wholesale, error))
    return rows


def fingerprint(rows):
    """Bind confirmation to exactly the prices, products and options shown in the preview."""
    snapshot = [[r.variant.pk, r.variant.product_id, r.variant.product.name, r.variant.display_label,
                 r.variant.retail_price, r.variant.wholesale_price, r.retail, r.wholesale]
                for r in rows]
    return sha256(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
