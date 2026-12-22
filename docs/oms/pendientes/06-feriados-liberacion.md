# 06 — Liberar saltando domingos y feriados de CR
**Estado:** implementado en el repo (rama `oms`); falta desplegar (Intelix) y probar en QA.

## Qué se decidió
Reunión de equipo de diciembre de 2026:
- La bodega no prepara pedidos en **domingo ni en feriado**. El **sábado es día de trabajo**.
- Planificación **no cambia** su fecha de salida (entrega − días de tránsito, en calendario). Aunque caiga en domingo o feriado, no se corre.
- El OMS libera el pedido **N días de trabajo antes de la salida** (N = `tbl_zones.dias_anticipo`, o `dias_prep_picking` por defecto). Ejemplo: salida el sábado 26, con el 24 y el 25 feriados → se libera el miércoles 23, no el viernes 25.
- La tabla de feriados es lo **único compartido** con Planificación. Cada módulo hace su propio cálculo: Planificación alarga su ventana hasta el 3.er día de trabajo; el OMS calcula el día de liberación.
- No se restringe liberar en un día no laborable: si el barrido corre un feriado y el pedido ya está en su ventana, se libera.
- La prioridad de Cofersa (`dias_hasta_salida`) **no cambia**: sigue en días de calendario hasta que negocio confirme.

## Qué está hecho
- Base (aplicada en QA el 2026-12-21): `sql/83_feriados.sql` (`tbl_holidays`, 18 feriados obligatorios de CR de 2026 y 2027, `kind = 'oficial'`) y `sql/84_oms_motivo_liberacion.sql` (`tbl_orders.oms_release_reason`).
- **Cálculo** (`backend/oms/src/dias_trabajo_oms.py`, funciones puras; no se llama `dias_trabajo.py` para no chocar con el de Planificación en las pruebas y en `backend/local/serve.py`, que cargan todos los backends en el mismo proceso): `es_dia_trabajo` y `n_dias_trabajo_antes`. `handoff_pedidos.evaluar_liberacion` / `fecha_apertura` devuelven apertura y motivo; `en_ventana_liberacion` queda como envoltorio que devuelve `bool`.
- **Feriados en el barrido** (`backend/oms/src/feriados.py`): una consulta por corrida, solo `kind = 'oficial'`, de hoy − 15 a hoy + 60 días, por país del almacén. La cola (`cola_candidatos.py`) ahora trae `w.country_id` por `JOIN tbl_warehouses`. En QA no existen filas de `tbl_oms_rule_configs` con `scope_type = 'country'` ni `'warehouse'`, así que llenar `country_id` no cambia la resolución de reglas; solo lo haría una fila de país que se cree más adelante.
- **"Hoy" en hora de Costa Rica** (UTC−6 fijo) en `correr`, `procesar_viaje` y `liberar_pedidos` (`feriados.hoy_cr`, copiada del patrón de Planificación, no importada).
- **Motivo de liberación**: `oms_release_reason` se escribe en las dos escrituras del handoff (`disparo_pendiente` y `completado`). Barrido: `ventana`, `dia_no_laborable`, `sin_fecha_salida` o `cliente_retira`. Acciones manuales ("Procesar a Eflow" y "Liberar pedido"): `manual`. El motivo escrito por el usuario sigue yendo solo a `tbl_oms_logs`.
- **Horario del barrido** (`backend/oms/template.yaml`): `ScheduleV2`, zona `America/Costa_Rica`, `cron(15 5-16 * * ? *)` (a los :15, de 05:15 a 16:15, todos los días). El `Input` replica el "Scheduled Event" para que `app.handler` lo reconozca. `CorridasProgramadas` se conserva (`State: ENABLED | DISABLED`) y el override de `samconfig.toml` para dev también.
- **Pantalla**: la Cola ya no filtra por 3 días de calendario (solo muestra planificados). "Por liberar pronto" del Panel viene de `GET /api/v1/oms/por-liberar` (permiso `("oms.panel","view")`, ruta en `template.yaml` y en `app.py`), con el día de liberación y el motivo; el navegador ya no calcula la regla.
- **Pruebas**: `backend/tests/test_oms_dias_trabajo.py` (29 pruebas) y la prueba local `scripts/prueba_oms_feriados_qa.py` contra QA (crea sus propios pedidos `ZZPF`, `EFLOW_API_WRITE=off`, los borra siempre).
- **Documentación**: FR4.5, FR4.7 y NFR1 de `requirements.md` y ADR-013 de `decisions.md` (intent `260826-modulo-oms`).

## Qué falta
1. **Desplegar** `backend/oms` (Intelix). Al pasar a `ScheduleV2` el despliegue crea un schedule de EventBridge Scheduler y su rol: el rol de despliegue necesita permisos de `scheduler:*` y `iam:PassRole`. La ruta nueva `GET /api/v1/oms/por-liberar` y el frontend van juntos.
2. **Probar en QA** después del despliegue (pasos abajo).
3. Mostrar `oms_release_reason` en Auditoría o en el detalle del pedido, con i18n en `src/i18n/local/{es,en}/` (opcional, no se hizo).
4. Avisar a Planificación de que el OMS ya usa `tbl_holidays` (la tabla ya estaba lista).

## Cómo probarlo en QA
1. Pedido planificado y priorizado con `dispatch_date` = sábado 26-12-2026 (N = 1). En QA `tbl_holidays` solo tiene el 25-12 de esa semana: el barrido de las 05:15 del miércoles 23-12 no lo toca y el del jueves 24-12 lo libera con `oms_release_reason = 'dia_no_laborable'` (sin la tabla se liberaría el viernes 25). Si se cargan el 24-12 y el 25-12 como no laborables, se libera el miércoles 23-12.
2. Salida un lunes: se libera el sábado con `dia_no_laborable`.
3. Salida un jueves normal: se libera el miércoles con `ventana`.
4. Pedido planificado sin `dispatch_date`: se libera por `delivery_date` con `sin_fecha_salida`.
5. "Liberar pedido" desde la Cola o "Procesar a Eflow" por viaje: `manual`.
6. Panel → "Por liberar pronto": cada fila muestra "se libera {día}" y, si un domingo o feriado la adelantó, "(salta domingo o feriado)".
7. Consulta de apoyo: `SELECT eflow_id_expedicion, dispatch_date, oms_processed_at, oms_release_reason FROM tbl_orders WHERE oms_release_reason IS NOT NULL ORDER BY oms_processed_at DESC;`

## Abierto con el equipo
- ¿Se trabaja el **24 y el 31 de diciembre**? Si no, cargarlos como `cierre_operacion` (el OMS hoy solo salta `oficial`; habría que incluir ese tipo).
- ¿Se trabajan los 3 feriados de **pago no obligatorio** (2 de agosto, 31 de agosto, 1 de diciembre)?
- ¿Alguna compañía o bodega trabaja distinto? Si sí, la tabla necesita una columna de alcance.
- Prioridad de Cofersa en días de trabajo en vez de días de calendario: a confirmar con Antonio. No cambia el orden de urgencia, solo el número que se muestra y se manda a eFlow.

## Recordatorio anual
Cargar los feriados del **año siguiente antes de diciembre** (la ventana de Planificación mira hasta una semana adelante). Fuente: la carta anual del MTSS con los feriados y sus traslados.
