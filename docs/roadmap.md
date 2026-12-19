# Roadmap · El Laberinto

## Objetivo comercial

Incrementar consultas calificadas y ventas minoristas y mayoristas, evitando responder repetidamente por tamaño, precio y variedad. Facilitar que turistas y comercios encuentren el negocio y coordinen el retiro de sus compras.

## Restricciones confirmadas

- No habrá cobro online automático.
- Formas de pago: efectivo, transferencia bancaria o combinación de ambas, coordinadas con el negocio.
- No hay servicio de flete. Las compras se retiran en el local.
- Toda consulta requiere confirmación de disponibilidad y precio final.
- No inventar precios, tamaños, stock ni condiciones mayoristas.

## Etapas

| Etapa | Resultado | Estado |
| --- | --- | --- |
| 1 | Retirar integración de pagos y corregir el flujo de consulta, filtros y carrito | Desplegada en GitHub Pages |
| 2 | Landing institucional, navegación por categorías, diseño mobile-first y catálogo comercial | Desplegada |
| 3 | Modelo de productos, variantes, colección, fotos y precios diferenciados | Desplegada en Django + Neon |
| 4 | Panel de administración seguro, con persistencia y gestión editorial | Desplegada |
| 5 | Cotización mayorista, cantidades editables y ajuste masivo de precios con vista previa | Implementada con compra mínima configurable y recálculo mayorista |
| 6 | SEO local, accesibilidad, rendimiento y pruebas end-to-end | Fichas permanentes, sitemap, robots, HTML inicial, miniaturas y pruebas responsive; pendiente seguimiento de indexación |

## Criterios de aceptación para la primera entrega

- El cliente selecciona la variante exacta y cantidad.
- El importe se calcula desde los datos del catálogo vigente.
- La consulta contiene los productos, variantes, cantidades, total estimado, retiro en local, medio de pago y aclaraciones.
- La web deriva a WhatsApp y no afirma haber cobrado ni completado una venta.
- Los medios válidos son únicamente efectivo y transferencia bancaria; se pueden combinar sin procesar ningún cobro en la web.
- El catálogo y la consulta que ya funciona siguen disponibles sin backend de pagos.

## Regla mayorista confirmada

- Mínimo de $200.000 sobre el total descontado, editable en Contenido de la página. Precios iniciales al 70% del minorista (30% de descuento), redondeados al peso más cercano. Los importes pueden recalcularse desde Actualizar precios, eligiendo Recalcular mayoristas desde precio minorista, ajuste -30 y redondeo a $1. Los precios individuales siguen siendo editables. El carrito muestra el faltante y bloquea la cotización con total conocido inferior al mínimo; los precios por confirmar no se declaran elegibles.

## Decisiones pendientes
- Lista actualizada de precios minoristas y mayoristas, dimensiones y colecciones; nuevas fotografías de producto.
- La disponibilidad continúa a confirmar; evaluar stock exacto solo si el negocio necesita mantenerlo al día.
- El rol Editor del catálogo mantiene los permisos de gestión de productos, contenido y fotos; estadísticas de solo lectura. Asignar cuentas de editores individuales solo cuando se necesiten.

**Arquitectura vigente:** Django en Render y PostgreSQL en Neon, con panel administrativo y catálogo público conectado a la base de datos. Se mantienen ambos servicios con sus planes actuales; GitHub Pages conserva el catálogo estático como respaldo histórico.


## Revisión de la primera entrega

La gestión de precios, fotos, medidas, colecciones y contenido ya existe en el panel. La opción **Revisar catálogo** permite detectar variantes sin precio mayorista y sin medida numérica, revisar fotos y colecciones, y acceder a la edición. No cambia datos ni supone que los importes cargados sean correctos. La prioridad comercial es verificar los precios reales, completar dimensiones aplicables y reemplazar fotos de baja calidad antes de promocionar el catálogo.

Las consultas por WhatsApp permiten aclarar el medio de pago, incluido efectivo combinado con transferencia. El negocio confirma disponibilidad, precio y retiro. El seguimiento de interés por producto y consultas es orientativo: no registra ventas ni sustituye el seguimiento comercial.

## Atribución y revisión de precios

El pie de la portada y de las fichas incluye una invitación a conocer MasseDev, con enlace a su sitio institucional. El enlace identifica la procedencia mediante parámetros UTM; no se agrega ningún rastreador.

Desde **Revisar catálogo** se descarga una lista CSV interna para verificar variantes, medidas y precios en una planilla. Es de solo lectura, requiere permisos de producto y variante y no modifica el catálogo. Las opciones ocultas se identifican explícitamente.

## Colecciones visuales

El administrador permite seleccionar productos de una colección y subir, reemplazar o quitar una portada real optimizada en WebP. La selección requiere permisos para editar productos. Solo las colecciones activas que contienen productos publicados aparecen en la portada, sin inventar fotografías; las que no tienen portada muestran una tarjeta de texto. Cada tarjeta enlaza a un filtro compartible del catálogo, usable también sin JavaScript.

## Catálogo administrable

La versión Django permite administrar cada producto, sus variantes y fotos, además de reemplazar las imágenes de portada, categorías y mayoristas. El catálogo estático existente sigue funcionando como respaldo histórico, no sincronizado con las ediciones en producción. La importación inicial no sobrescribe cambios posteriores. Las fotos se guardan como WebP en la base de datos para evitar pérdida por almacenamiento efímero; se reevaluará almacenamiento de objetos si aumenta significativamente el catálogo.

## Cierre de la entrega inicial

### Desarrollo y verificación técnica

- [x] Flujo minorista y mayorista, cotización en WhatsApp sin pasarela de pagos.
- [x] Catálogo persistente en Neon y administración de productos, variantes, fotos, colecciones, precios y contenido.
- [x] Compra mínima mayorista configurable, recálculo masivo explícito y revisión/exportación de catálogo.
- [x] Diseño adaptable, fichas públicas, navegación por categorías y colecciones, enlaces de contacto y crédito de MasseDev.
- [x] SEO técnico: metadatos, sitemap dinámico y robots; Search Console verificado y sitemap enviado por el propietario.
- [x] Base de seguridad: secreto y base de datos obligatorios en producción, HTTPS, HSTS, cookies seguras, protección CSRF, validación de imágenes y permisos de administración. Política de contenido restrictiva en portada y fichas y permisos del navegador limitados (sin cámara, micrófono ni geolocalización). El administrador conserva su protección Django; la política de contenido pública no se impone a sus widgets. La revisión de despliegue de Django mantiene dos avisos de HSTS (subdominios y precarga): se conserva HTTPS obligatorio y HSTS en el host actual, sin imponer compromisos sobre subdominios ni precarga antes de tener un dominio propio.
- [x] Verificación de producción del cierre técnico: salud, portada, API, todas las fichas del sitemap, navegación y miniaturas. Usar [la lista de aceptación](acceptance.md) y repetir las comprobaciones después de cada despliegue; revisar errores en Render.
- [x] Limitar la frecuencia de envío del acceso al administrador con contadores atómicos en PostgreSQL, usando una huella derivada de la IP y no guardando credenciales. Diez envíos por origen en quince minutos, respuesta 429 con tiempo de espera y expiración automática durante la actividad de acceso. No afecta al catálogo público; la protección por origen no detiene todos los ataques distribuidos.
- [x] Restringir permisos del rol de editores a modelos editoriales y consulta de métricas; no conceder permisos de seguridad, usuarios, grupos o inicialización.
- [x] Crear snapshot manual de Neon y probar su recuperación aislada. Ver [procedimiento de respaldo](backup.md): precios e integridad de fotos comprobados.
- [ ] Ejecutar el primer respaldo independiente local y practicar la recuperación del archivo exportado; mantener una rutina periódica. Se documentó un script que no guarda la contraseña.
- [ ] Mantener dependencias actualizadas y revisar periódicamente cuentas y permisos de administración. No equivale a una auditoría externa de seguridad.

### Aceptación y contenido del negocio

- [ ] Confirmar precios de venta reales y revisar el CSV de variantes.
- [ ] Completar las medidas numéricas y materiales cuando correspondan; evitar datos inventados.
- [ ] Reemplazar o agregar fotografías reales y asociar productos a sus colecciones; verificar horarios, contacto y condiciones comerciales.
- [ ] Validar una consulta real minorista y mayorista con la persona que administra el negocio (sin procesar pagos automáticos).
- [ ] Revisar cobertura e indexación en Search Console después del rastreo. La indexación no queda garantizada por enviar el sitemap.

### Mejoras futuras (fuera del alcance de esta entrega)

- Novedades y piezas de temporada: explorar una sección editorial para productos esporádicos, como figuras de cemento (mexicanos dormidos). Preferir una categoría descriptiva «Figuras de cemento» y una marca administrable de novedad/temporada para exhibición temporal. No crear productos ficticios ni implementar hasta acordar el cierre de la entrega inicial.
