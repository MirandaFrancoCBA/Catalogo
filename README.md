# El Laberinto · Catálogo artesanal

Catálogo comercial de El Laberinto, Bialet Massé, Córdoba. Presenta macetas, floreros, fuentes y figuras artesanales, con consultas minoristas y mayoristas a través del local.

**Sitio de producción:** https://el-laberinto-lvar.onrender.com/ · [Administración](https://el-laberinto-lvar.onrender.com/admin/)

**Respaldo estático:** https://mirandafrancocba.github.io/Catalogo/

## Cómo funciona

- Página institucional con navegación a catálogo, ventas mayoristas y ubicación del local.
- Diseño responsive y fotografías de productos existentes, sin dependencias de estilos externas. Miniaturas ligeras en tarjetas y galería en mayor resolución al abrir el producto.
- Fichas individuales con URL permanente, títulos, descripciones, Open Graph y datos estructurados; mapa del sitio y robots.txt generados desde el catálogo publicado.
- El HTML inicial incluye las fichas y los datos del catálogo, de forma que no se necesita una segunda solicitud a la API para comenzar a explorar.

- Exploración por nombre, categoría, tipo, terminación, precio y orden.
- Galería y selección de variantes con precios específicos y cantidades editables (1 a 999 por variante).
- Ajuste masivo de precios por producto, categoría o catálogo desde el administrador, con vista previa y confirmación.
- Modo minorista y mayorista con listas de consulta independientes. Los precios mayoristas sin cargar se muestran como «A consultar» y no se calculan totales incompletos.
- Colecciones activas y productos destacados configurables desde la administración; aparecen al estar asociados a productos publicados.
- Textos principales, horarios, contactos y promociones programables desde la administración, sin modificar HTML ni JSON.
- Listas persistentes en el navegador; al cargarlas se vuelven a consultar los precios del catálogo.
- El cliente envía una consulta de productos, cantidades y total estimado por WhatsApp.
- Retiro en el local; no realizamos envíos.
- Pago acordado con el negocio: efectivo o transferencia bancaria. No se efectúan pagos en la web.
- Las consultas no reservan stock ni confirman una venta.

## Desarrollo y pruebas

Para ejecutar el respaldo estático sin Django, usar un servidor HTTP para cargar el catálogo JSON (no abrir directamente mediante `file://`). Para la versión de producción, consultar [la guía del backend](backend/README.md).

```bash
python -m http.server 8000
```

Abrir http://localhost:8000. Para ejecutar las pruebas, usar Node.js 22 o superior:

```bash
node --test tests/*.test.cjs
```

La CI también ejecuta una prueba del flujo en Chromium con Playwright, en tamaños de escritorio y móvil. El test intercepta el enlace de WhatsApp y no envía mensajes.

## Estructura

- `index.html`: interfaz y formulario de consulta.
- `catalog-core.js`: reglas comerciales, filtros, carrito y composición de la consulta.
- `script.js`: interacciones, galería y renderizado.
- `style.css`, `responsive.css`: estilos y adaptación a pantallas.
- `data/productos.json`: catálogo y variantes existentes.
- `img/`: fotografías de productos.
- `tests/`: pruebas automatizadas de regresión.
- `docs/roadmap.md`: requisitos y plan de evolución.
- `backend/`: aplicación Django, catálogo en base de datos, API y panel administrativo. Ver [guía del backend](backend/README.md).

Los datos y fotografías existentes son el punto de partida. Revisar precios, medidas y disponibilidad antes de publicitar productos nuevos. La aplicación Django permite actualizarlos sin editar JSON. GitHub Pages sigue sirviendo los datos JSON originales como respaldo histórico y declara como canónica la página de producción; los cambios del administrador se ven en el sitio de producción, no en ese respaldo.

## Licencia

Ver `LICENSE`.
