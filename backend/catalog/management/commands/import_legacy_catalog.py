import json
from pathlib import Path
from unicodedata import normalize

from django.core.management import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connection, transaction
from django.utils.text import slugify

from catalog.images import make_preview_v1, optimize_image
from catalog.models import Category, Product, ProductImage, Variant


def named_finish(name):
    name = normalize("NFD", name or "").casefold()
    if "pintad" in name:
        return Variant.Finish.PAINTED
    if "crudo" in name:
        return Variant.Finish.RAW
    return Variant.Finish.OTHER


def normalized_key(label):
    return "".join(char for char in normalize("NFD", label.lower().strip()) if not 0x300 <= ord(char) <= 0x36F)


def photo_path(root, relative):
    root = root.resolve()
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise CommandError(f"Archivo de foto inexistente o inválido: {relative}")
    return candidate


class Command(BaseCommand):
    help = "Importa el catálogo existente una sola vez, preservando los IDs y precios. No sobrescribe productos editados."

    def add_arguments(self, parser):
        repository = Path(__file__).resolve().parents[4]
        parser.add_argument("--catalog", type=Path, default=repository / "data" / "productos.json")
        parser.add_argument("--images", type=Path, default=repository / "img")
        parser.add_argument("--dry-run", action="store_true", help="Valida e importa en una transacción que se revierte.")

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            source = json.loads(options["catalog"].read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CommandError("No se pudo leer el catálogo original.") from exc
        if not isinstance(source, list) or not source:
            raise CommandError("El catálogo original debe contener una lista de productos.")
        imported = skipped = variants_count = images_count = 0
        ids = set()
        category_names = {"macetas": "Macetas", "floreros": "Floreros", "fuentes": "Fuentes", "figuras_yeso": "Figuras de yeso"}
        try:
            for index, record in enumerate(source):
                product_id = record["id"]
                if type(product_id) is not int or product_id <= 0 or product_id in ids:
                    raise CommandError("Hay IDs de productos inválidos o duplicados en el catálogo original.")
                ids.add(product_id)
                product_slug = slugify(record["nombre"])
                existing = Product.objects.filter(pk=product_id).first()
                if existing:
                    if existing.slug != product_slug:
                        raise CommandError(f"El ID {product_id} ya pertenece a otro producto. No se sobrescribió nada.")
                    skipped += 1
                    continue

                category, _ = Category.objects.get_or_create(
                    slug=slugify(record["categoria"]).replace("-", "_"),
                    defaults={"name": category_names.get(record["categoria"], record["categoria"].replace("_", " ").capitalize())},
                )
                product = Product(
                    id=product_id, category=category, name=record["nombre"], slug=product_slug,
                    model_type=record.get("tipo", "").replace("_", " "), description=record.get("descripcion", ""),
                    position=index, is_published=True,
                )
                product.full_clean()
                product.save(force_insert=True)

                variant_position = 0
                for item in record["variantes"]:
                    choices = []
                    for field, finish in (("crudo", Variant.Finish.RAW), ("pintado", Variant.Finish.PAINTED)):
                        if field in item:
                            choices.append({
                                "key": f"size:{item['tamano']}:{field}", "size_cm": item["tamano"],
                                "finish": finish, "retail_price": item[field]
                            })
                    if "precio" in item:
                        name = item["nombre"]
                        choices.append({
                            "key": f"name:{normalized_key(name)}", "name": name,
                            "finish": named_finish(name), "retail_price": item["precio"],
                        })
                    for choice in choices:
                        variant = Variant(product=product, position=variant_position, wholesale_price=(choice["retail_price"] * 7 + 5) // 10, **choice)
                        variant.full_clean()
                        variant.save()
                        variant_position += 1
                        variants_count += 1

                seen = set()
                image_position = 0
                for relative in record["imagenes"]:
                    with photo_path(options["images"], relative).open("rb") as file:
                        optimized = optimize_image(file)
                    if optimized.sha256 in seen:
                        continue
                    seen.add(optimized.sha256)
                    ProductImage.objects.create(
                        product=product, position=image_position, alt_text=product.name,
                        data=optimized.data, preview_data=make_preview_v1(optimized.data), sha256=optimized.sha256, width=optimized.width, height=optimized.height,
                    )
                    image_position += 1
                    images_count += 1
                if not variant_position or not image_position:
                    raise CommandError(f"El producto {product.name} no tiene fotos o variantes.")
                imported += 1
        except (KeyError, TypeError, ValueError) as exc:
            raise CommandError("La estructura del catálogo no es válida.") from exc

        if options["dry_run"]:
            transaction.set_rollback(True)
        else:
            # IDs explícitos preservan la compatibilidad con las consultas existentes;
            # en PostgreSQL sincronizamos la secuencia para las futuras altas.
            with connection.cursor() as cursor:
                for statement in connection.ops.sequence_reset_sql(no_style(), [Product]):
                    cursor.execute(statement)
        prefix = "Simulación" if options["dry_run"] else "Importación"
        self.stdout.write(self.style.SUCCESS(f"{prefix}: {imported} productos, {variants_count} variantes, {images_count} fotos, {skipped} productos existentes sin cambios."))
