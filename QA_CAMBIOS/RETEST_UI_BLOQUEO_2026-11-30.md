# Continuación QA visual — 30/11/2026

Corte: 11:20 America/Caracas. **BLOQUEADO por acceso a Chrome antes del primer retest visual.** No se aprobaron casos nuevos ni se cerraron recorridos.

Se leyó ENTREGA_ALERTAS_Y_CONTRATO_2026-11-30.md y la coordinación QA de ambos proyectos. El informe detallado del intento y el orden de retoma están en `../../mobile/QA_CAMBIOS/RETEST_UI_BLOQUEO_2026-11-30.md` del workspace hermano.

## Evidencia nueva

- El inventario encontró Chrome y la ventana «TMS - Sistema de Transportes OLO», pero devolvió `browsers: []` y `Browsers: Error: The browser access host is unavailable`.
- Seleccionar la ventana por acceso nativo terminó con `Computer Use app approval timed out` después de aproximadamente 300 segundos.
- La comprobación posterior de navegadores volvió a devolver `The browser access host is unavailable`.
- No se accedió a una pestaña ni se capturó consola, foco o modal. MOB-QA-007 conserva su estado abierto; la evidencia parcial del 28/11 no se convierte en aprobación actual.

## Retoma prevista

Primero MOB-QA-007: consola y aria-hidden, foco inicial, contención mediante Tab/Shift+Tab, Escape y retorno al disparador, usando datos QA aislados. Después catálogo y saldo; UI de liquidación TMS-QA-006; 409 desde outbox; V2 completo con recepción TMS-QA-004/MOB-QA-002; recaptura tras entrega frontend; fase 2 de proformas tras autorización de Jean. Cada recorrido requiere evidencia UI propia: los mocks, handlers y HTTP históricos no lo cierran.

El qa_v2_ui del 28/11 fue retirado. No se preparó otro fixture durante este bloqueo. Se conserva la cola histórica localhost:8081. Sin cambios de producto, datos reales, servicios, permisos, migraciones o despliegues. Android físico excluido.

## Estado de Git observado

La lectura inicial desde sandbox fue rechazada por propiedad distinta (`detected dubious ownership`). La consulta posterior con usuario propietario pasó, sin cambiar safe.directory ni permisos. TMS: dylan-tarifas, ahead 2/behind 28 frente a su referencia local, múltiples modificaciones ajenas y QA_CAMBIOS sin seguimiento. Mobile: dylan_mobile, cambios ajenos staged y sin staged. No publicar esos commits de producto. Solo se permite documentación QA en origin/dylan-tarifas y origin/QA, verificando rutas y todos los commits salientes desde una preparación independiente.
