from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


EDITOR_MODELS = {
    "category", "collection", "product", "variant", "productimage",
    "sitephoto", "sitecontent", "notice",
}
METRIC_VIEW_PERMISSIONS = {"view_dailyproductmetric", "view_dailyquotemetric"}


class Command(BaseCommand):
    help = "Crea o actualiza el rol de editores del catálogo sin acceso a usuarios ni configuración general."

    def handle(self, *args, **options):
        group, _ = Group.objects.get_or_create(name="Editores del catálogo")
        # Explicit allowlist: future infrastructure models must not silently
        # grant privileges to an editing role. Metrics are read-only.
        editor_codenames = {
            f"{action}_{model}"
            for model in EDITOR_MODELS
            for action in ("add", "change", "delete", "view")
        }
        permissions = Permission.objects.filter(
            content_type__app_label="catalog",
            codename__in=editor_codenames | METRIC_VIEW_PERMISSIONS,
        )
        group.permissions.set(permissions)
        self.stdout.write(self.style.SUCCESS("Rol Editores del catálogo preparado. Asignarlo a usuarios activos con acceso de personal (staff)."))
