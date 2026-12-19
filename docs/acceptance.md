# Aceptación de la primera versión · El Laberinto

## Revisión técnica del 19/12/2026

La versión desplegada en Render utiliza PostgreSQL en Neon. La comprobación de producción fue de solo lectura; no se enviaron consultas reales ni se editaron datos. El snapshot de cierre fue restaurado y comparado en una rama aislada; la rama temporal se eliminó una vez integrada la corrección de seguridad y autorizada la limpieza. El snapshot y la rama productiva permanecen intactos.

| Control | Resultado al revisar |
|---|---|
| Estado, página principal, API, robots, sitemap y formulario protegido del administrador | HTTP 200, administrador redirige al login |
| Sitemap | 13/13 URLs (inicio y 12 fichas), todas responden con canonical, título, descripción y JSON-LD |
| Miniaturas públicas | 27/27 responden como WebP |
| Catálogo | 12 productos, 93 variantes, 27 fotografías |
| Precio mayorista | 93/93 coinciden con el 70 % del precio público; mínimo actual $200.000 sobre total mayorista |
| Enlaces de portada | Instagram vigente, WhatsApp, ubicación y MasseDev presentes; enlaces internos con destino |
| Datos comerciales | 12 productos sin material declarado; 17 variantes sin medida numérica (varias tienen nombre de opción); ningún producto asociado a colección; horarios sin cargar |
| SEO | Sitemap enviado en Search Console según confirmación del propietario; indexación no verificada |

Estas cifras son una foto del catálogo al momento de la comprobación; cambiarán cuando el propietario gestione productos. La coincidencia matemática de un precio no significa que su valor comercial haya sido confirmado. No hay stock real en línea: disponibilidad y total final se confirman personalmente.

## Repetir la verificación técnica

Tras cada cambio desplegado, verificar primero el estado **live** del commit correcto en Render y sus logs. Desde el directorio del repositorio:

```bash
python scripts/check_public_site.py --photos
```

El script solo consulta el sitio (GET y HEAD), revisa la correspondencia entre catálogo y sitemap, robots, metadatos, protección del login y miniaturas. No realiza pagos ni envía mensajes. Si crece mucho el catálogo, omitir `--photos` para reducir las solicitudes y verificar fotos por separado. Si el servicio gratis estaba suspendido, puede demorar en arrancar; repetir después de que esté disponible.

## Revisión con el negocio (pendiente de aceptación)

Ingresar en el [panel](https://el-laberinto-lvar.onrender.com/admin/) y abrir [Revisar catálogo](https://el-laberinto-lvar.onrender.com/admin/catalog/product/revisar/). Exportar la lista de precios CSV para confirmar los importes.

- [ ] Confirmar precios públicos de las 93 variantes. Si cambia el precio público, recalcular el precio mayorista con el ajuste masivo o editarlo expresamente (70 % del precio público).
- [ ] Completar materiales reales, según el modelo de producto.
- [ ] Revisar medidas faltantes en Fuente Cuadro (2), Fuente Plato (2), Fuente Groot (2), Figura Sol (2), Figura Luna (2) y Figura Negra Africana (7). Completar cuando corresponda; las opciones no dimensionales pueden conservar su nombre.
- [ ] Revisar las 27 fotografías, cambiar las que no representen correctamente el producto y asignar colecciones reales. Las colecciones vacías no aparecen al público.
- [ ] En Contenido de la página, confirmar horarios, WhatsApp, ubicación y condiciones de retiro. Si los horarios están vacíos, la portada indica consultar.
- [ ] Desde un celular, abrir un producto, elegir una variante, añadir cantidad, revisar el total y abrir el mensaje de consulta minorista de WhatsApp **sin realizar un pago**. Confirmar con la persona que recibe las consultas que el mensaje es claro.
- [ ] Activar modo mayorista, probar un armado por debajo del mínimo y uno que llegue al mínimo después del descuento. Verificar variante, cantidades, total y forma de pago. El negocio confirma la venta.
- [ ] Probar la edición de un producto y su imagen con el permiso correspondiente; no crear ni publicar a modo de prueba productos ficticios.
- [ ] Ejecutar el [respaldo local independiente](backup.md) en una carpeta protegida y ensayar una restauración aislada.
- [ ] Revisar en Search Console **Páginas**, **Sitemaps** e **Inspección de URLs** para el inicio y una ficha. La indexación depende de Google y no es un criterio para garantizar una posición de búsqueda.

Con los puntos comerciales aceptados, se puede declarar cerrada la versión inicial y priorizar las nuevas funcionalidades. El seguimiento de copias, permisos, dependencias e indexación pasa a ser mantenimiento recurrente.
