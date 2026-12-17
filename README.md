# El Laberinto · Catálogo artesanal

Catálogo comercial de El Laberinto, Bialet Massé, Córdoba. Presenta macetas, floreros, fuentes y figuras artesanales, con consultas minoristas y mayoristas a través del local.

**Sitio:** https://mirandafrancocba.github.io/Catalogo/

## Cómo funciona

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

## Estructura

- `index.html`: interfaz y formulario de consulta.
- `catalog-core.js`: reglas comerciales, filtros, carrito y composición de la consulta.
- `script.js`: interacciones, galería y renderizado.
- `style.css`, `responsive.css`: estilos y adaptación a pantallas.
- `data/productos.json`: catálogo y variantes existentes.
- `img/`: fotografías de productos.
- `tests/`: pruebas automatizadas de regresión.
- `docs/roadmap.md`: requisitos y plan de evolución.

Los datos y fotografías existentes son el punto de partida. Revisar precios, medidas y disponibilidad antes de publicitar productos nuevos. La evolución hacia un panel de administración permitirá actualizarlos sin editar JSON.

## Licencia

Ver `LICENSE`.
