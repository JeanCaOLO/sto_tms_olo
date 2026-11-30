# Recuperación de Chrome y retest del modal — 30/11/2026

Corte: 13:48 America/Caracas. Continúa RETEST_UI_BLOQUEO_2026-11-30.md. Se recuperó el acceso nativo a Chrome mediante reinicio de la sesión de herramientas. El host de navegador sigue no disponible; no se cambiaron permisos ni configuración para eludirlo.

**MOB-QA-007 REPRODUCIDO:** después de limpiar Console y abrir «Devoluciones» en QA Normal, Chrome volvió a registrar `Blocked aria-hidden on an element because its descendant retained focus`. El registro identifica un button con foco bajo el div que se intenta ocultar mediante aria-hidden=true. La transferencia inicial sigue fallando en esta copia QA.

En capturas se comprobó Tab hacia A-1 y Shift+Tab hacia Volver. Con A-1 seleccionado y Continuar habilitado, Shift+Tab desde Volver envuelve a Continuar y Tab vuelve a Volver. Escape cierra el modal y devuelve foco visible a Devoluciones. No se envió una devolución. Lector de pantalla no probado; no declarar accesibilidad completa.

Se reactivó exclusivamente la copia temporal QA anterior, base mobile db3fc6807cfda2ac09e65fa2656adf1fb7cf29a2 con parches acumulados, usando API simulada local 127.0.0.1:4102 (PID 20928) y Metro localhost:8082 (PID 23752). No es una certificación del HEAD actual, backend real o despliegue. Los dos procesos y la pestaña QA se conservaron para continuar. La cola histórica localhost:8081 quedó intacta.

Detalle de reproducción, límites y transcripción de capturas en el workspace hermano `../../mobile/QA_CAMBIOS/RETEST_MODAL_CHROME_2026-11-30.md`. Las capturas se observaron en la sesión, sin exportación a archivos. Logs de ejecución en `%TEMP%/qa-mobile-retest-20261127-db3fc68/qa-20261130-*`.

Sin modificaciones de producto, BD/AWS, datos reales, permisos, migraciones o despliegues. Ningún recorrido integrado se cierra con este simulador. El bloqueo inicial de control nativo queda superado; los pendientes UI y dependencias anteriores conservan su estado.
