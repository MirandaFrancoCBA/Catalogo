from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Crea o actualiza el rol de editores del catálogo sin acceso a usuarios ni configuración general."

    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name="Editores del catálogo")
        permissions = Permission.objects.filter(content_type__app_label="catalog")
        group.permissions.set(permissions)
        self.stdout.write(self.style.SUCCESS("Rol Editores del catálogo preparado. Asignarlo a usuarios activos con acceso de personal (staff)."))
