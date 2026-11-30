# Retest de pendientes TMS y backend mobile — 28/11/2026

El usuario autorizó continuar QA y publicar documentos únicamente en `QA_CAMBIOS/`, rama `dylan-tarifas`. Detalle del recorrido y límites en mobile `QA_CAMBIOS/RETEST_RESTANTES_2026-11-28.md`. Sin cambios de producto, despliegues, migraciones o escrituras en BD compartida.

## Pruebas nuevas

| Alcance | Resultado independiente | Salida |
|---|---|---|
| Geocercas y CalcBreakdownPanel | 12 pruebas web aprobadas | 0 |
| Representación web de Tracking y consumidor de notificaciones | 32 pruebas aprobadas | 0 |
| Backend móvil, transportista, recolecta y resolución de foto de devolución | 5 aprobadas, 78 no seleccionadas | 0 |
| Mobile, pantalla de parada y outbox | 38 pruebas aprobadas en copia SDK 58 | 0 |

Total de pruebas focales de esta ronda: 87. No son 87 casos adicionales a la suite histórica; algunos casos ya formaban parte de ella.

Se creó y retiró una BD local independiente `qa_v2_ui` dentro del contenedor QA verificado `04bfcdc1c95e23b781ef27d8bc72b5680b750f5d19dd48d796afce46dede939b`. La preparación sintética completó solicitud/replay, snapshot, asignación V2, inicio/replay, guías y bloqueo inicial. La nueva API localhost:4104 utilizó los handlers/SQL reales y el adaptador de evidencias locales existente.

**14 comprobaciones HTTP aprobadas:** catálogo con saldo 1, confirmación de photo_return, devolución válida, rechazo 409 de un intento basado en catálogo obsoleto, replay idempotente de la devolución aceptada, saldo final 0, evidencias de entrega/recolecta, transiciones y replays, mercancía pendiente de entregar y entrega a almacén con replay. Se verificó el mismo ID de devolución en la entrega repetida.

**8 comprobaciones de persistencia/recepción aprobadas:** dos devoluciones propias sin duplicados; un resultado de recolecta; cinco evidencias confirmadas; bloqueo hasta recepción; recepción y replay de cada devolución; liberación al recibir ambas; ruta Completada. La recepción administrativa se ejecutó con los handlers reales y contexto sintético, sin HTTP/UI administrativa.

Identificadores válidos solo durante esa corrida aislada:

- Ruta: `846ebb3b-1b78-4127-8f24-4c844f4b6651`.
- Guía delivery: `9f7e2569-2e3f-4492-ba97-68c99f772e6e`.
- Guía collection: `fc256e79-73ef-4cfa-b966-07a260b10726`.
- Solicitud: `98594d9f-f1dd-59e9-82b2-11f80ee9d5a9`.
- Intento: `1f8e0e57-e6f8-4479-aaa5-56b0de0033fd`.

Los IDs deterministas de solicitud coinciden con los de otra BD QA por reutilizar el generador; **no son referencias a la BD compartida**. La ruta nueva y el nombre de BD distinguen esta corrida.

En navegador se comprobó la asignación V2, tipo de parada y obligación de foto del producto. El selector de archivos no pudo completarse con la herramienta nativa; se canceló y no se envió desde ese formulario. La recepción y cierre se comprobaron fuera de la UI. Imágenes y firma fueron un icono ficticio del proyecto; coordenadas sintéticas del fixture. No hubo S3, GPS físico ni cámara. No certificar el recorrido UI completo de TMS-QA-004/MOB-QA-002.

## Históricos revalidados

- **Alertas locales: confirmado 404.** El endpoint existe en `backend/alerts/src/app.py` y su template; `src/hooks/use-notifications.ts` lo consume. `backend/local/serve.py` omite alerts en STACKS. Acción del corrector: revisar su montaje local y agregar la verificación de integración correspondiente, manteniendo autenticación y alcance. No cambiar permisos como remedio.
- **Lockfile: nota de dependencias ausentes superada.** Se compararon todos los specifier de dependencies/devDependencies de package.json con el importer raíz de pnpm-lock.yaml v9: ninguna diferencia. Están Turf, ExcelJS, html2canvas y jsPDF. No se ejecutó instalación frozen completa ni build de Amplify; se conservaron los archivos.
- **TMS-QA-006:** CalcBreakdownPanel pasó. No se reprodujo una emisión nueva de liquidación ni se reabrió una ya emitida para investigar. Los fallos históricos de fetch/hooks no quedan certificados como solucionados por estas pruebas de componente.
- **Zona horaria, volumen GPS y planes sin transportista:** los SELECT en transacción READ ONLY no consiguieron conexión, incluso ejecutándolos con el usuario propietario. Error InterfaceError, sin SQLSTATE. No se verificó valor/inventario actual ni se modificó configuración. El test aislado de 409/no_carrier sí pasó.
- **Endpoints Tracking heredados:** se encontraron consumidores vigentes en scripts, mock y pruebas; no retirarlos por la nota histórica.

## Pendientes que siguen abiertos

| ID | Pendiente concreto |
|---|---|
| TMS-QA-001 | Jean decide sobre el residuo compartido; SQL ya probado en aislado. No repetir baja de acceso ni generador. |
| TMS-QA-002 | Conservar historial inmutable QA y definir su retención con Jean; no desactivar triggers para borrarlo. |
| TMS-QA-003 | Revisar con Jean `tarifas.proformas/edit` del Liquidador antes de retestar fase 2. No ampliar permisos desde QA. |
| TMS-QA-004 / MOB-QA-002 | HTTP/BD ampliados; falta completar recorrido de pantallas y recepción UI. |
| TMS-QA-005 / MOB-QA-001 | Entrega reproducible de recaptura y coordinación de cola histórica antes del retiro. |
| TMS-QA-006 | Retest seguro de emisión/UI cuando conexión y sesión estén disponibles; el componente aislado no sustituye esa prueba. |
| TMS-QA-008 | Corregir contrato de pruebas con extensión mobile photo_return explícita y su regresión. No hay artefacto nuevo del corrector. |
| MOB-QA-006 | Montaje local de alertas; revalidar configuración cuando haya conexión; decisiones de retención GPS con su responsable. |
| MOB-QA-007 | Teclado/foco del modal pasaron; aviso aria-hidden y lector de pantalla no revalidados. |

## Limpieza de esta corrida

Verificados PID/command line y propietario antes de actuar: se detuvieron solo 32612/API4104 y 33992/Metro8084; los puertos quedaron cerrados. Se comprobó que qa_v2_ui contenía una sola organización QA y la ruta exclusiva antes de retirar la BD. Ausencia de qa_v2_ui verificada; qa_v2_fixed y contenedor preservados. Se retiró solo la carpeta de imágenes ficticias `%TEMP%/qa-v2-ui-evidencias`, con ruta absoluta validada, y se comprobó su ausencia.

Informes conservados: `%TEMP%/qa-v2-ui-http-report.json`, `qa-v2-ui-reception-report.json`, `qa-v2-ui-cleanup-report.json`. No se tocaron el lote compartido, la cola original, las imágenes fuente del proyecto ni las otras BDs QA. Las pruebas físicas siguen excluidas por decisión del usuario.
