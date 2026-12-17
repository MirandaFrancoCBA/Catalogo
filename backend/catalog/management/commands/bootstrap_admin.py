import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import BaseCommand, CommandError
from django.db import transaction

from catalog.models import CatalogInitialization


class Command(BaseCommand):
    help = "Opcional: prepara una cuenta administradora inicial con una clave definida en el entorno."

    @transaction.atomic
    def handle(self, *args, **options):
        if CatalogInitialization.objects.filter(key="initial-admin-v1").exists():
            self.stdout.write("Configuración inicial de administrador completada anteriormente.")
            return
        username = os.getenv("DJANGO_SUPERUSER_USERNAME", "").strip()
        password = os.getenv("DJANGO_SUPERUSER_PASSWORD", "")
        email = os.getenv("DJANGO_SUPERUSER_EMAIL", "").strip()
        if not username and not password:
            self.stdout.write("Alta inicial de administrador no configurada.")
            return
        if not username or not password:
            raise CommandError("Configurá usuario y contraseña iniciales juntos.")
        user_model = get_user_model()
        if user_model.objects.filter(username=username).exists():
            self.stdout.write("La cuenta inicial ya existe; no se modifica la contraseña ni los permisos.")
            return
        if user_model.objects.filter(is_superuser=True).exists():
            raise CommandError("Ya existe un administrador; las cuentas adicionales se crean desde el panel.")
        user = user_model(username=username, email=email, is_staff=True, is_superuser=True)
        try:
            validate_password(password, user)
            user.full_clean(exclude=["password"])
        except ValidationError:
            raise CommandError("Los datos iniciales no son válidos; revisá usuario, correo y seguridad de la contraseña.") from None
        # El marcador se guarda en la misma transacción que la cuenta.
        _, created = CatalogInitialization.objects.get_or_create(key="initial-admin-v1")
        if not created:
            return
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS("Cuenta administradora inicial creada."))
