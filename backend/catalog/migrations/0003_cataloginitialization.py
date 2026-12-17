from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("catalog", "0002_sitephoto")]

    operations = [
        migrations.CreateModel(
            name="CatalogInitialization",
            fields=[
                ("key", models.CharField(max_length=64, primary_key=True, serialize=False)),
                ("completed_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
