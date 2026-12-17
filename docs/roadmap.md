# Roadmap · El Laberinto

## Objetivo comercial

Incrementar consultas calificadas y ventas minoristas y mayoristas, evitando responder repetidamente por tamaño, precio y variedad. Facilitar que turistas y comercios encuentren el negocio y coordinen el retiro de sus compras.

## Restricciones confirmadas

- No habrá cobro online automático.
- Formas de pago: efectivo o transferencia bancaria, coordinadas con el negocio.
- No hay servicio de flete. Las compras se retiran en el local.
- Toda consulta requiere confirmación de disponibilidad y precio final.
- No inventar precios, tamaños, stock ni condiciones mayoristas.

## Etapas

| Etapa | Resultado | Estado |
| --- | --- | --- |
| 1 | Retirar integración de pagos y corregir el flujo de consulta, filtros y carrito | Desplegada en GitHub Pages |
| 2 | Landing institucional, navegación por categorías, diseño mobile-first y catálogo comercial | Implementada |
| 3 | Modelo de productos, variantes, colección, fotos y precios diferenciados | Implementado y migrado en pruebas |
| 4 | Panel de administración seguro, con persistencia y gestión editorial | Implementado; pendiente despliegue productivo |
| 5 | Cotización mayorista, cantidades y validación de condiciones | Pendiente |
| 6 | SEO local, accesibilidad, rendimiento y pruebas end-to-end | Pendiente |

## Criterios de aceptación para la primera entrega

- El cliente selecciona la variante exacta y cantidad.
- El importe se calcula desde los datos del catálogo vigente.
- La consulta contiene los productos, variantes, cantidades, total estimado, retiro en local, medio de pago y aclaraciones.
- La web deriva a WhatsApp y no afirma haber cobrado ni completado una venta.
- Los medios válidos son únicamente efectivo o transferencia bancaria.
- El catálogo y la consulta que ya funciona siguen disponibles sin backend de pagos.

## Decisiones pendientes

- Condición mínima para el precio mayorista y si se muestra públicamente o se aplica a partir de un umbral.
- Lista actualizada de precios minoristas y mayoristas, dimensiones y colecciones; nuevas fotografías de producto.
- Si se administrará stock exacto o solo disponibilidad a confirmar.
- Roles de administradores y presupuesto/hosting para la nueva arquitectura.

**Propuesta de evolución:** Django y PostgreSQL, con páginas públicas renderizadas en servidor y un panel administrativo. No migrar el catálogo que funciona hasta que exista una alternativa probada y un plan de despliegue. El frontend estático sigue siendo válido para la primera entrega y puede mantenerse sin costo de servidor de aplicación mientras se define el panel.


## Catálogo administrable

La versión Django permite administrar cada producto, sus variantes y fotos, además de reemplazar las imágenes de portada, categorías y mayoristas. El catálogo estático existente sigue funcionando como respaldo hasta configurar un entorno productivo con PostgreSQL. La importación inicial no sobrescribe cambios posteriores. Las fotos se guardan como WebP en la base de datos para evitar pérdida por almacenamiento efímero; se reevaluará almacenamiento de objetos si aumenta significativamente el catálogo.
