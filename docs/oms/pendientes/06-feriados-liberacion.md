# 06 — Liberar saltando domingos y feriados de CR

**Estado:** pendiente por implementar (la tabla y la columna ya están aplicadas en QA el 2026-12-21).

## Qué se decidió

Reunión de equipo de diciembre de 2026:

- La bodega no prepara pedidos en **domingo ni en feriado**. El **sábado es día de trabajo**.
- Planificación **no cambia** su fecha de salida (entrega − días de tránsito, en calendario). Aunque caiga en domingo o feriado, no se corre.
- El OMS libera el pedido **N días de trabajo antes de la salida** (N = `tbl_zones.dias_anticipo`, o `dias_prep_picking` por defecto). Ejemplo: salida el sábado 26, con el 24 y el 25 feriados → se libera el miércoles 23, no el viernes 25.
- La tabla de feriados es lo **único compartido** con Planificación. Cada módulo hace su propio cálculo: Planificación alarga su ventana hasta el 3.er día de trabajo; el OMS calcula el día de liberación.

## Qué ya está hecho

- `sql/83_feriados.sql`: tabla `tbl_holidays` (país, fecha, nombre, `kind` = `oficial` | `cierre_operacion`), cargada con los 18 feriados obligatorios de CR de 2026 y 2027. Aplicada en QA el 2026-12-21.
- `sql/84_oms_motivo_liberacion.sql`: columna `tbl_orders.oms_release_reason` (`ventana`, `dia_no_laborable`, `sin_fecha_salida`, `manual`, `cliente_retira`). Aplicada en QA el 2026-12-21. Todavía no la escribe nadie.

## Qué falta

1. **Cálculo de liberación** en `backend/oms/src/handoff_pedidos.py` (`en_ventana_liberacion`): contar N días de trabajo hacia atrás desde `dispatch_date`, saltando domingos y las fechas de `tbl_holidays` del país del almacén (solo `kind = 'oficial'` por ahora). Función propia del OMS, no compartida con Planificación. El barrido carga los feriados una vez por corrida.
2. **Motivo:** escribir `oms_release_reason` en el mismo `UPDATE` que estampa `oms_processed_at` (barrido y liberación manual).
3. **Horario del barrido:** pasar `BarridoSchedule` de `backend/oms/template.yaml` a `ScheduleV2` con `cron(15 5-16 * * ? *)` y `America/Costa_Rica`, todos los días (Planificación replanifica a la hora en punto, de 05:00 a 16:00, todos los días). Cambia ADR-013 (v1 = 5 barridos al día).
4. **Pantalla:** el filtro de la Cola (`MAX_DIAS_ANTELACION` en `src/pages/oms/cola/useColaController.ts`) tiene que usar la misma ventana que Planificación, o quitarse (la Cola ya trae solo planificados). "Por liberar pronto" del Panel (`src/pages/oms/api/omsApi.ts`, ~366-380) tiene que mostrar el día de liberación calculado en el backend, no recalcularlo en el navegador en días de calendario.
5. **Pruebas:** unitarias del cálculo (domingo, feriados seguidos, salida en feriado, sin fecha de salida, manual) y una prueba local que crea sus propios datos, corre con `EFLOW_API_WRITE=off` y los borra al terminar.
6. **Documentación:** ADR-013, requerimientos del intent 260826-modulo-oms (ventana de liberación) y aviso a Planificación cuando la tabla esté lista (ya lo está).

## Abierto con el equipo

- ¿Se trabaja el **24 y el 31 de diciembre**? Si no, cargarlos como `cierre_operacion`.
- ¿Se trabajan los 3 feriados de **pago no obligatorio** (2 de agosto, 31 de agosto, 1 de diciembre)?
- ¿Alguna compañía o bodega trabaja distinto? Si sí, la tabla necesita una columna de alcance.
- Prioridad de Cofersa en días de trabajo en vez de días de calendario: a confirmar con Antonio. No cambia el orden de urgencia, solo el número que se muestra y se manda a eFlow.

## Recordatorio anual

Cargar los feriados del **año siguiente antes de diciembre** (la ventana de Planificación mira hasta una semana adelante). Fuente: la carta anual del MTSS con los feriados y sus traslados.
