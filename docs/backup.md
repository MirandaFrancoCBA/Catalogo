# Copias de seguridad y recuperación

La base del catálogo es PostgreSQL (Neon); Render no es el repositorio de datos. El histórico JSON y el CSV de revisión de variantes **no son backups completos**: no guardan todas las modificaciones, fotos ni configuración del panel.

## Estado del cierre (19/12/2026)

- El proyecto está en el plan gratuito de Neon: historial de hasta seis horas y un snapshot manual incluido, sin copias programadas.
- Snapshot manual: `cierre-v1-2026-12-19`. Se restauró en la rama aislada `prueba-recuperacion-v1` sin finalizar el reemplazo de producción.
- La comprobación de solo lectura recuperó 12 productos, 93 variantes, 27 fotografías con datos binarios y las nueve migraciones originales del catálogo. La huella de todos los precios coincide con producción y los 27 archivos binarios coinciden con sus respectivos SHA-256 almacenados. La rama de verificación no se conectó a Render. Se eliminó después de la integración del PR #237 y la confirmación del propietario; se verificó que permanecen la rama de producción y el snapshot original.
- La copia manual de Neon no sustituye un respaldo independiente. La exportación local descrita a continuación todavía debe ejecutarse en un equipo del propietario.

## Rutina sin cambiar el plan

1. Guardar un dump local semanal y antes de cualquier carga masiva de precios, fotografías o migración importante; crear una copia adicional en un medio cifrado fuera del equipo.
2. Usar una carpeta privada protegida con control de acceso y cifrado del disco (por ejemplo BitLocker), nunca GitHub, un enlace público ni una carpeta de sincronización sin protección. El dump contiene datos internos, usuarios, hashes de contraseñas e imágenes.
3. Conservar cuatro copias semanales y una mensual reciente. Verificar el SHA-256 y probar una restauración aislada al menos una vez al mes o antes de una migración. No eliminar la última copia válida hasta comprobar otra.
4. El snapshot actual de Neon queda como punto de recuperación inmediato. La actualización del snapshot manual requiere revisar que exista otra copia válida. No finalizar restauraciones ni eliminar ramas de producción durante las pruebas.

## Crear el dump desde Windows (PowerShell)

Instalar herramientas cliente PostgreSQL 16 o posterior (`pg_dump` y `pg_restore`) y comprobar que estén en PATH. En Neon Console, seleccionar el proyecto El Laberinto y la rama **production**, abrir Connect y elegir conexión directa, sin `-pooler`. Copiar únicamente host, base y usuario; el script solicita la contraseña interactivamente y no la guarda. El ejemplo contiene marcadores, no credenciales reales.

```powershell
python scripts/backup_catalog.py --host "HOST_DIRECTO.neon.tech" --database "neondb" --user "USUARIO" --output-dir "D:\RespaldosPrivados\ElLaberinto"
```

La carpeta debe existir antes de ejecutar el comando. El script genera un archivo de formato custom y un archivo SHA-256, verifica que `pg_restore --list` pueda abrir el archivo y elimina temporales si la exportación falla. No modifica datos ni guarda la contraseña, no admite el host de pool y exige TLS y channel binding. Esto valida que el archivo puede abrirse, no que la recuperación completa haya sido probada.

Verificar el SHA-256 con `Get-FileHash -Algorithm SHA256 -Path "RUTA_DEL_DUMP"` y compararlo con el archivo `.sha256`.

## Probar la recuperación sin tocar Neon de producción

El procedimiento siguiente requiere un servidor PostgreSQL **local y aislado** en el equipo, versión 16 o posterior, con una base vacía creada específicamente para la prueba, un usuario local con permisos de creación de tablas y un puerto local conocido. No reutilizar datos de otra aplicación. No cambiar el host a Neon ni usar las credenciales de producción para restaurar.

```powershell
pg_restore --host 127.0.0.1 --port 5432 --username USUARIO_LOCAL --dbname laberinto_restore_test --no-owner --no-acl --exit-on-error --single-transaction --password "RUTA_DEL_DUMP"
```

Si no existe una base local vacía para la prueba, crearla primero con las herramientas locales de PostgreSQL. El archivo es un dump de la base de la aplicación; no incluye roles globales del servidor ni secretos de Render. En la base restaurada comprobar cantidades de productos, variantes y fotos, que las imágenes tengan datos, que estén las migraciones de Django y que el acceso a la copia esté aislado. Comparar con las cifras registradas al crear el dump, no con una producción que haya cambiado después. No conectar Render a esta base de prueba.

Ante un incidente real, preservar la base actual antes de intentar recuperar y revisar por separado qué datos posteriores al respaldo se perderían. Un cambio de producción requiere decisión explícita del propietario.

Referencias oficiales: [pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html), [pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html), [Neon: planes y copias](https://neon.com/docs/introduction/plans), [Neon: recuperación](https://neon.com/docs/postgres/backup-restore/branch-restore).
