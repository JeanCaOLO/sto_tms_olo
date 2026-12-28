# Logos de proformas

Archivos usados por el PDF de proformas:

- `ologistics.png`: emisor O Logistics. Se generó a partir de `public/logo-olo.svg`.
- `epa.png`: casa comercial EPA.
- `cofersa.png`: casa comercial Cofersa, recortado al contenido visible sin redimensionar el original.
- `ologistics.svg`: original vectorial de O Logistics, conservado como respaldo.

Los originales proporcionados por el equipo están en `public/epa.png`, `public/cofersa.png` y `public/logo-olo.svg`.

La Lambda de correo no puede leer la carpeta `public/`: necesita copias en `backend/tarifas-mail/src/assets/logos/`. Si se reemplaza un logo, hay que actualizar ambas carpetas. La prueba `test_logos_frontend_y_backend_son_identicos` detecta diferencias entre los PNG.

Si falta un archivo, el documento muestra el nombre como texto y continúa la generación. No se bloquea el envío por un logo ausente.
