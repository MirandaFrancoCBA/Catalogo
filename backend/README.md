# Administración El Laberinto

El backend usa Django 5.2 y PostgreSQL en producción (SQLite para desarrollo). Las imágenes son datos administrables, no rutas de un JSON editado a mano.

## Desarrollo local

Desde la raíz del repositorio, crear un entorno virtual e instalar las dependencias de `backend/requirements.txt`. Dentro de `backend`, configurar `DJANGO_DEBUG=1` únicamente para desarrollo:

```powershell
# Windows PowerShell, desde backend/
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:DJANGO_DEBUG="1"
python manage.py migrate
python manage.py import_legacy_catalog --dry-run
python manage.py initialize_catalog
python manage.py setup_catalog_editors
python manage.py createsuperuser
python manage.py runserver
```

En Linux/macOS: activar `.venv/bin/activate` y usar `export DJANGO_DEBUG=1`.

- Web dinámica: http://127.0.0.1:8000/
- Administración: http://127.0.0.1:8000/admin/
- Catálogo público: http://127.0.0.1:8000/api/catalogo/

En la web dinámica, el catálogo se lee exclusivamente de la base de datos; la versión GitHub Pages conserva el JSON como respaldo hasta el cambio de hosting.

## Guía para la administración

1. Entrá al panel y elegí **Productos**. El listado muestra la foto de portada y el rango de precios minoristas.
2. Elegí el producto o creá uno nuevo. Administrá categoría, colección, modelo y descripción.
3. En **Fotos**, seleccioná un archivo en «Subir o reemplazar foto». Podés agregar filas para más fotos, sustituir una existente o desmarcar «visible». Antes de guardar podés ver una vista previa en el navegador. La foto visible de menor orden queda como portada.
4. En **Variantes**, indicá medida, terminación, precio minorista y, cuando esté definido, precio mayorista.
5. Guardá. Marcá «Publicado» cuando tenga fotos y variantes activas.
6. En **Fotos de la página** abrí la galería. Se muestran las siete ubicaciones y las imágenes que actualmente están en la página pública. Elegí «Reemplazar foto» o «Cambiar foto» y subí la imagen nueva. No hay que editar el HTML. Si se deshabilita, se utiliza la imagen original.

Los archivos JPG, PNG y WebP de hasta 8 MB se validan y re-encodan a WebP de hasta 1600 px; se descarta EXIF y se previenen duplicados dentro de un producto. No se requiere editar manualmente el JSON. Las fotografías se almacenan como binarios optimizados en PostgreSQL para no depender del disco efímero del servidor. Para este catálogo pequeño evita otro servicio de almacenamiento; reevaluar almacenamiento de objetos al crecer.

Crear cuentas individuales de personal (staff) y asignar el grupo **Editores del catálogo** mediante la cuenta administradora. Ese rol no tiene permiso para administrar usuarios ni grupos. No compartir credenciales de superusuario.

## Importación del catálogo existente

`python manage.py import_legacy_catalog --dry-run` comprueba primero la migración, sin conservar cambios. `python manage.py import_legacy_catalog` conserva IDs, datos, variantes y precios existentes. Omite fotos duplicadas, no inventa precios mayoristas y no sobrescribe productos importados al repetirlo.

## Producción

Configurar variables de entorno en el hosting, nunca en Git:

- `DJANGO_SECRET_KEY`: secreto aleatorio robusto, generado para el entorno.
- `DJANGO_DEBUG=false`.
- `DATABASE_URL`: conexión PostgreSQL persistente; usar SSL si lo exige el proveedor.
- `DJANGO_ALLOWED_HOSTS`: dominio autorizado, sin esquema.
- `DJANGO_CSRF_TRUSTED_ORIGINS`: orígenes HTTPS permitidos para administración.
- El hosting debe proteger el proxy HTTPS y sobrescribir el encabezado de protocolo.

Instalar dependencias, validar `python manage.py check --deploy`, ejecutar `python manage.py collectstatic --noinput`, aplicar migraciones, importar la base inicial y crear usuarios autorizados. Iniciar con `gunicorn config.wsgi:application` desde `backend/`. El endpoint `/healthz/` permite comprobar que el proceso responde.

Las copias de seguridad de PostgreSQL incluyen las imágenes. No usar SQLite en el hosting.

## Testing

```bash
DJANGO_DEBUG=1 python manage.py test catalog
```

La CI valida SQLite/PostgreSQL y el frontend tanto con el catálogo estático como con la API. Los tests no envían mensajes externos ni realizan pagos.

### Despliegue en Render

Servicio web Python, raíz del repositorio (no seleccionar solo `backend/`, pues las plantillas e imágenes originales están en el directorio padre).

- Build: `pip install -r backend/requirements.txt && python backend/manage.py collectstatic --noinput`
- Start: `bash backend/start.sh`
- Health check: `/healthz/`

El script aplica migraciones y registra la carga inicial en PostgreSQL; los sucesivos despliegues no restauran productos borrados, ni alteran fotos o precios. No usar el comando de importación manual para las actualizaciones habituales. Render informa el hostname mediante `RENDER_EXTERNAL_HOSTNAME`; para dominios propios, configurar también los hosts y orígenes de confianza.

Para el primer acceso, configurar en **Environment** de Render `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL` (opcional) y `DJANGO_SUPERUSER_PASSWORD` con una contraseña fuerte elegida por el dueño. Guardar y desplegar, entrar en `/admin/` y eliminar estas tres variables después de verificar el acceso. La inicialización no cambia contraseñas existentes. No compartir la contraseña por chat ni guardarla en el repositorio.

La prueba de navegador del administrador usa una base temporal y comprueba la galería, las vistas previas locales y el guardado en dimensiones de escritorio y teléfono. Nunca se ejecuta contra producción.
