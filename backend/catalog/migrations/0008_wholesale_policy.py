from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import migrations, models


def set_wholesale_prices(apps, schema_editor):
    # The owner confirmed that every current variant is 30% below retail.
    # Round in integer pesos, half up, without altering retail prices.
    Variant = apps.get_model("catalog", "Variant")
    variants = Variant.objects.using(schema_editor.connection.alias)
    batch = []
    for variant in variants.only("id", "retail_price").iterator(chunk_size=200):
        variant.wholesale_price = (variant.retail_price * 7 + 5) // 10
        batch.append(variant)
        if len(batch) == 200:
            variants.bulk_update(batch, ["wholesale_price"], batch_size=200)
            batch = []
    if batch:
        variants.bulk_update(batch, ["wholesale_price"], batch_size=200)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0007_commercial_metrics_and_instagram")]
    operations = [
        migrations.AddField(
            model_name="sitecontent",
            name="wholesale_minimum",
            field=models.PositiveIntegerField(
                "compra mínima mayorista (ARS)", default=200_000,
                validators=[MinValueValidator(1), MaxValueValidator(999_999_999)],
                help_text="Monto mínimo del total mayorista, después del descuento.",
            ),
        ),
        # Prices are intentional business data and cannot be reconstructed on rollback.
        migrations.RunPython(set_wholesale_prices, migrations.RunPython.noop),
    ]
