from django.core.management import BaseCommand, call_command
from django.db import transaction

from catalog.models import CatalogInitialization


class Command(BaseCommand):
    help = "Importa el catálogo original solamente en la primera inicialización de la base."

    @transaction.atomic
    def handle(self, *args, **options):
        _, created = CatalogInitialization.objects.get_or_create(key="legacy-catalog-v1")
        if not created:
            self.stdout.write("Catálogo inicializado anteriormente; no se vuelve a importar.")
            return
        call_command("import_legacy_catalog", stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS("Inicialización del catálogo registrada."))
