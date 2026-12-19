from django.db import migrations, models


def populate_previews(apps, schema_editor):
    from catalog.images import make_site_preview_v1

    SitePhoto = apps.get_model("catalog", "SitePhoto")
    photos = SitePhoto.objects.using(schema_editor.connection.alias).only("data").iterator(chunk_size=2)
    for photo in photos:
        photo.preview_data, photo.preview_width = make_site_preview_v1(photo.data)
        photo.save(using=schema_editor.connection.alias, update_fields=["preview_data", "preview_width"])


class Migration(migrations.Migration):
    dependencies = [("catalog", "0005_productimage_preview_data")]
    operations = [
        migrations.AddField(
            model_name="sitephoto", name="preview_data",
            field=models.BinaryField(default=bytes),
        ),
        migrations.AddField(
            model_name="sitephoto", name="preview_width",
            field=models.PositiveIntegerField(default=0, editable=False),
        ),
        migrations.RunPython(populate_previews, migrations.RunPython.noop),
    ]
