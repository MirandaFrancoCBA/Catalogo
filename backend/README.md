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

En la web dinámica, el catálogo se lee exclusivamente de la base de datos; la versión GitHub Pages conserva el JSON como respaldo estático sin sincronización con los cambios del administrador.

## Guía para la administración

1. Entrá al panel y elegí **Productos**. El listado muestra la foto de portada y el rango de precios minoristas.
2. Elegí el producto o creá uno nuevo. Administrá categoría, colección, modelo y descripción. La barra de navegación permite saltar directamente a Datos, Publicación, Fotos o Precios y guardar sin desplazarte hasta el final.
3. En **Fotos**, seleccioná un archivo en «Subir o reemplazar foto». Podés agregar filas para más fotos, sustituir una existente o desmarcar «visible». Antes de guardar podés ver una vista previa en el navegador. La foto visible de menor orden queda como portada.
4. En **Variantes**, indicá medida, terminación, precio minorista y, cuando esté definido, precio mayorista.
5. Guardá. Marcá «Publicado» cuando tenga fotos y variantes activas.
6. En **Fotos de la página** abrí la galería. Se muestran las siete ubicaciones y las imágenes que actualmente están en la página pública. Elegí «Reemplazar foto» o «Cambiar foto» y subí la imagen nueva. No hay que editar el HTML. Si se deshabilita, se utiliza la imagen original.

7. En **Textos y contacto** modificá la portada, la descripción del catálogo, las condiciones mayoristas, la información de visitas, los horarios, los teléfonos y las redes. Guardá y recargá la página pública. El WhatsApp principal requiere código internacional sin signos; todos los enlaces y las consultas preparadas desde el carrito usan ese número. Los horarios pueden quedar vacíos. Los pagos y el retiro en el local siguen fijos.
8. En **Novedades y promociones** creá un mensaje, elegí si publicarlo y, opcionalmente, las fechas de inicio y final. La fecha final es inclusive según la hora local de Córdoba. Las novedades no se muestran si están en borrador, todavía no comenzaron o ya vencieron. No se altera ningún precio del catálogo al publicar un aviso.
9. En **Actualizar precios**, elegí el alcance, porcentaje, tipo de precio y múltiplo de redondeo. Revisá la vista previa antes de confirmar. Solo se ajustan variantes activas de productos publicados en categorías activas; no se completan precios mayoristas ausentes. Se rechazan resultados inválidos y vistas previas vencidas (15 minutos) o desactualizadas. El historial de cada producto registra los precios anteriores y nuevos; no existe un botón de reversión automática. Los cambios aparecen en el catálogo al volver a cargarlo, considerando hasta 60 segundos de caché.


Los archivos JPG, PNG y WebP de hasta 8 MB se validan y re-encodan a WebP de hasta 1600 px; se descarta EXIF y se previenen duplicados dentro de un producto. No se requiere editar manualmente el JSON. Cada foto de producto tiene también una miniatura WebP de hasta 520 px para las tarjetas y vistas previas. La galería abre la foto de hasta 1600 px solo cuando se selecciona. Las miniaturas existentes se generan mediante una migración sin alterar los originales. Las fotos personalizadas de la página se seleccionan desde Django antes de cargar el HTML. Las fotografías se almacenan como binarios optimizados en PostgreSQL para no depender del disco efímero del servidor. Para este catálogo pequeño evita otro servicio de almacenamiento; reevaluar almacenamiento de objetos al crecer.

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

La CI valida SQLite/PostgreSQL y el frontend tanto con el catálogo estático como con el HTML y los datos generados por Django. Los tests no envían mensajes externos ni realizan pagos.

### Despliegue en Render

Servicio web Python, raíz del repositorio (no seleccionar solo `backend/`, pues las plantillas e imágenes originales están en el directorio padre).

- Build: `pip install -r backend/requirements.txt && python backend/manage.py collectstatic --noinput`
- Start: `bash backend/start.sh`
- Health check: `/healthz/`

El script aplica migraciones y registra la carga inicial en PostgreSQL. La migración de contenido crea una configuración única con los textos originales, sin sobrescribir las ediciones posteriores; los sucesivos despliegues no restauran productos borrados, ni alteran fotos o precios. No usar el comando de importación manual para las actualizaciones habituales. Render informa el hostname mediante `RENDER_EXTERNAL_HOSTNAME`; para dominios propios, configurar también los hosts y orígenes de confianza.

Para el primer acceso, configurar en **Environment** de Render `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL` (opcional) y `DJANGO_SUPERUSER_PASSWORD` con una contraseña fuerte elegida por el dueño. Guardar y desplegar, entrar en `/admin/` y eliminar estas tres variables después de verificar el acceso. La inicialización no cambia contraseñas existentes. No compartir la contraseña por chat ni guardarla en el repositorio.

La prueba de navegador del administrador usa una base temporal y comprueba la galería, las vistas previas locales y el guardado en dimensiones de escritorio y teléfono. Nunca se ejecuta contra producción.

## SEO y catálogo público

- Cada producto visible dispone de una ficha en `/productos/<id>/<slug>/`, con título, descripción, fotos, variantes y precios vigentes. Un cambio del slug redirige permanentemente a la dirección nueva. Los borradores, las categorías ocultas y los productos sin variantes o fotos activas no tienen ficha pública.
- La página inicial contiene enlaces HTML a las fichas y una copia JSON segura del mismo catálogo, evitando otra consulta al backend. Los filtros y carritos siguen siendo interactivos. La API `/api/catalogo/` se mantiene para integraciones.
- `/sitemap.xml` enumera la portada y las fichas visibles; `/robots.txt` anuncia ese mapa. El sitemap no declara fechas de modificación imprecisas. El catálogo JSON lleva `X-Robots-Tag: noindex`.
- La portada mantiene datos LocalBusiness y utiliza la foto configurada como imagen para redes. Las fichas contienen datos ItemPage y BreadcrumbList. No se agrega marcado Product incompleto para resultados enriquecidos: las variantes tienen distintos precios y el local confirma disponibilidad; no se inventan stock, valoraciones ni ofertas.
- Para pedir indexación, el propietario debe verificar el dominio en Google Search Console y enviar el sitemap. La indexación y los resultados enriquecidos no están garantizados. Completar horario, descripción real, fotos y perfil de Google Business ayuda al mantenimiento editorial.

### Verificar la propiedad en Google Search Console

1. En la cuenta de Google del propietario del comercio, agregar una propiedad de tipo **Prefijo de URL** con `https://el-laberinto-lvar.onrender.com/`. No utilizar una propiedad de dominio sobre `onrender.com`, que pertenece al proveedor de hosting.
2. Seleccionar verificación por etiqueta HTML. Copiar solamente el valor de `content` de la etiqueta `google-site-verification`. Es una prueba pública de propiedad, no una contraseña ni un código de inicio de sesión.
3. En las variables de entorno del servicio web existente de Render, establecer `GOOGLE_SITE_VERIFICATION` con ese valor (sin etiquetas, comillas ni espacios). El valor se publica en el encabezado de la página principal una vez desplegado. No se añade a GitHub ni al administrador editorial.
4. En Google Search Console, verificar la propiedad y enviar `sitemap.xml` desde la sección Sitemaps. Mantener la etiqueta para conservar la verificación.
5. Utilizar Inspección de URLs y el informe Rendimiento para revisar indexación, impresiones, clics y consultas; Google puede tardar en procesar las nuevas URLs y no hay garantía de indexación o ranking.

Si la variable no está configurada o no contiene un token válido, el sitio sigue funcionando normalmente, sin etiqueta de verificación.

### Carga de fotos adaptada a la pantalla

Las siete fotos originales de portada, categorías y mayoristas mantienen sus JPG para compatibilidad, vista del administrador y metadatos sociales. Los navegadores actuales eligen WebP de 480/800/1200 px de ancho para la portada y 360/640 px para las secciones según el tamaño real de la imagen y la densidad de pantalla. Para regenerar esas versiones tras cambiar un archivo original, ejecutá `python scripts/generate_site_images.py` desde la raíz y actualizá la versión de las URLs si cambia el contenido. Las fotos originales no se eliminan.

Al subir o reemplazar una foto desde el administrador, el backend conserva la versión WebP completa y, cuando conviene, genera una variante de 640 px de ancho; ambas se versionan con el hash de la imagen. La portada personalizada nunca descarga la foto original del sitio por error. Las fotos pequeñas no se duplican, las imágenes de secciones siguen con carga diferida y las respuestas de fotos personalizadas admiten validación mediante ETag. Las fotos anteriores se procesan una sola vez al aplicar la migración 0006.

### Experiencia de consulta

Los filtros aplicados aparecen como chips eliminables incluso cuando se cierran los filtros avanzados. La ficha rápida prioriza las opciones que coinciden con el precio y la terminación seleccionados, con la posibilidad de ver todas sin cambiar el filtro del catálogo.

En pantallas pequeñas, el acceso flotante a la consulta se muestra cuando hay unidades seleccionadas. La ficha rápida y la consulta tienen pie fijo dentro de cada diálogo, con cantidad y total (o precio pendiente si falta un mayorista). Los controles de cantidad permiten edición directa y ajuste por unidad sin recrear la fila. La consulta ofrece un mensaje de WhatsApp editable después de abrir la aplicación y una vista previa que permite copiar el mismo texto. No se registran pedidos ni se envían mensajes automáticamente; nombre y aclaraciones siguen siendo opcionales y no se guardan en el backend.

### Estadísticas comerciales
En el administrador, **Estadísticas** cuenta aperturas de fichas rápidas y páginas de producto, e intentos de abrir WhatsApp (minorista, mayorista y desde una ficha). Cada consulta de carrito incrementa una vez el total general y una vez el interés por cada producto distinto que incluye. No equivale a visitantes únicos, mensajes enviados, pedidos ni ventas. El panel permite consultar 7, 30 o 90 días corridos en horario local de Argentina; no reconstruye estadísticas anteriores a la instalación.

Se guardan exclusivamente contadores diarios agregados en Neon, sin identificadores de visitantes, direcciones IP, ubicación, texto de consulta, nombres, precios ni cookies de seguimiento. Se usa la cookie técnica de CSRF de Django para proteger el POST; no se registra su valor en las tablas de estadísticas. La medición respeta DNT y Global Privacy Control y no incluye administradores autenticados. El endpoint limita la carga, valida los IDs publicados y las clases de evento, y realiza incrementos atómicos. Puede haber aperturas repetidas, tráfico automático u omisiones por restricciones del navegador; los números son orientativos. El sitio estático no realiza mediciones.
