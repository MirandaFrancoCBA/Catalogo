# El Laberinto · Catálogo artesanal

Catálogo comercial de El Laberinto, Bialet Massé, Córdoba. Presenta macetas, floreros, fuentes y figuras artesanales, con consultas minoristas y mayoristas a través del local.

**Sitio:** https://mirandafrancocba.github.io/Catalogo/

## Cómo funciona

- Página institucional con navegación a catálogo, ventas mayoristas y ubicación del local.
- Diseño responsive y fotografías de productos existentes, sin dependencias de estilos externas.
- Metadatos básicos y datos estructurados del local para facilitar su descubrimiento.

- Exploración por nombre, categoría, tipo, terminación, precio y orden.
- Galería y selección de variantes con precios específicos.
- Lista de consulta persistente en el navegador; al cargarla se vuelven a consultar los precios del catálogo.
- El cliente envía una consulta de productos, cantidades y total estimado por WhatsApp.
- Retiro en el local; no realizamos envíos.
- Pago acordado con el negocio: efectivo o transferencia bancaria. No se efectúan pagos en la web.
- Las consultas no reservan stock ni confirman una venta.

## Desarrollo y pruebas

Sitio estático sin servidor de aplicación ni dependencias de pago. Requiere un servidor HTTP para cargar el catálogo JSON (no abrir directamente mediante `file://`).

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

Los datos y fotografías existentes son el punto de partida. Revisar precios, medidas y disponibilidad antes de publicitar productos nuevos. La aplicación Django permite actualizarlos sin editar JSON. GitHub Pages sigue sirviendo el catálogo original hasta la puesta en producción del backend.

## Licencia

Ver `LICENSE`.
