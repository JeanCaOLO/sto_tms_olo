# Plan de prueba en QA: flujo bandeja → planificación → priorización con el API de ePRAC v3.5.1.1

> Responsable: Eduardo (OMS). Coordinación con Planificación (Jesús). Escrito el 2026-12-11; **aún no se ejecutó**.
> Todo corre contra **eFlow QA** por el API (`EFLOW_API_MODE=qa`). La base SQL de eFlow de producción no se usa.

## Objetivo

1. Ver en la aplicación los pedidos en **Bandeja**, después en **Cola de Priorización** y los que el OMS **priorice**.
2. Validar en eFlow QA que el cambio de prioridad (`CambiarPrioridadExpedicion`) queda escrito (leído de vuelta con el GET).
3. **Fase 2** (solo con el OK explícito de Eduardo): validar el cambio de situación en eFlow (`GenerarAcciones`:
   `DISP → SOAC → GENE`) y la protección nueva contra liberar dos veces.

## Qué hay de nuevo que se prueba

- API v3.5.1.1 en QA (verificado con `GET /TestConexion` el 2026-12-11): el GET trae 57 campos de cabecera y las líneas
  (`detalles`), `tpexpe` llega como `EXPERP`/`EXPCRO`. Hay endpoints nuevos `CrearViajeWmh`/`AnularViajeWmh`.
- Planificación (Jesús, commit `e7de238` en `planificacion-2`, 2026-12-11): al planificar, el TMS llama `CrearViajeWmh`
  por cada viaje (descripción `TMS <nº de viaje>`) y asigna a sus pedidos el `journeyId` que devuelve WMH con
  `AsignarNumeroViajeWMH`. Si no entra ningún pedido, anula el viaje recién creado. Un replan crea viajes nuevos y WMH
  anula solo el anterior cuando pierde su último pedido (así quedaron anulados `8215` y `8216`). El usuario de WMH sale
  de `EFLOW_WMH_USUARIO`; en QA solo funcionó `admin` (hay que pedirle a ePRAC uno propio del TMS).
- OMS, `handoff_pedidos.reconciliar_pendientes`: antes de reintentar un `disparo_pendiente` consulta a eFlow y no
  vuelve a llamar `GenerarAcciones` si el pedido ya está en `SOAC/GENE/PREP/EXPA` (ver `docs/oms/pendientes/04`).
- `scripts/prueba_flujo_oms.py`: guardia de modo QA (no carga las credenciales SQL `*_EFLOW`, que son de producción)
  y comandos nuevos `priorizar` (pasadas 1 y 1b del barrido, **sin liberar**) y `qa`.

## Pedidos que se usan

QA tiene pocos pedidos `DISP/DISP` con entrega futura. Se usan los `DISP/DISP` **sin viaje** y **no Cross Docking**
(los `EXPCRO` quedan fuera: no hay decisión de negocio sobre el filtro). Lista tomada del API el 2026-12-11:

| Compañía | Expedición | Entrega real (eFlow) | Prioridad eFlow | Cliente |
|---|---|---|---|---|
| 0109 Cofersa | C33-00000109-N | 2026-12-08 | 5 | 010119022 |
| 0109 | C33-00000110-N | 2026-12-09 | 5 | 020201133 |
| 0109 | C33-00000112-N | 2026-12-09 | 5 | 020208019 |
| 0109 | C33-00000120-N | 2026-12-08 | 5 | 010201149 |
| 0109 | C33-00000124-N | 2026-12-10 | 5 | 010201153 |
| 0109 | C33-00000125-N | 2026-12-10 | 5 | 020201214 |
| 0109 | C33-00000126-M | 2026-12-09 | 5 | 010201149 |
| 0109 | C11-00004147-N | 2026-10-31 | 2 | 020706007 |
| 0109 | C11-00004155-N | 2026-10-29 | 2 | 010101003 |
| 0109 | JD00014-N | 2026-10-23 | 2 | 010101127 |
| 0109 | JD00017-N | 2026-10-23 | 2 | 020101308 |
| 0109 | P009200426082560013-M | 2026-08-26 | 5 | 020120100 |
| 0109 | P009200426082560013-N | 2026-08-26 | 5 | 020120100 |
| 0029 EPA | 2800000216 | 2026-12-12 | 2 | 005 |

Todos con almacén `0001` y sucursal `0001`, `tpexpe = EXPERP`. Antes de empezar se vuelve a leer la lista: si alguno ya
no está `DISP/DISP`, se quita.

## Pasos (D = día de la prueba)

Prerrequisitos: túnel a Aurora (`scripts/tunel-aurora.ps1`, `AWS_PROFILE=olo-tms`), VPN hacia `10.17.224.224:87`,
credenciales `EFLOW_QA_*` en `.env` y **nadie más corriendo ingesta/replan contra `tms_olo`** durante la prueba.

| # | Paso | Cómo | Escribe en | Se verifica |
|---|---|---|---|---|
| 0 | Foto inicial | `EFLOW_API_MODE=qa python scripts/prueba_flujo_oms.py estado` | — | Estado de la cola |
| 1 | Limpiar vencidos de la bandeja | Respaldo JSON de las filas a borrar y DELETE en una transacción: pedidos con `delivery_date < D`, `oms_processed_at IS NULL`, sin guía/devolución/tracking (mismo criterio que la limpieza del 2026-11-23), más sus viajes/paradas no liberados | Aurora | Conteo antes/después |
| 2 | Cargar los 14 pedidos | Script de una sola vez (no versionado) que llama `ingest_orders.ingest_cr` con la lectura del API restringida a esa lista (la ingesta normal los descarta por vencidos). Primero en `dry_run` para ver `faltantes` (FK de cliente/sucursal) | Aurora | `leidos=14`, `saltados=0` |
| 3 | Mover las fechas | `UPDATE tbl_orders SET delivery_date = …, delivery_date_changed_at = now()` (igual que el cambio de fecha de la Bandeja; `delivery_date_eflow` queda con la real). Cofersa repartida en D+1 (5), D+2 (4) y D+3 (4); EPA en su fecha real si sigue siendo ≥ D+1 | Aurora (no eFlow) | **Eduardo ve los 14 en Bandeja sin el badge "Vencido"** |
| 4 | Planificar | `EFLOW_API_MODE=qa python scripts/prueba_flujo_oms.py plan` (ventana `(D, D+3]`), con `e7de238` mezclado en la rama de prueba (ver nota) | Aurora; eFlow QA: `CrearViajeWmh` (un viaje WMH real por viaje del TMS, creado por `admin`) y `AsignarNumeroViajeWMH` con ese `journeyId` | **Eduardo ve los planificados en la Cola de Priorización**; GET de eFlow: `numeroViajeWmh` = `journeyId` creado y situación sigue `DISP` |
| 5 | Priorizar (sin liberar) | `EFLOW_API_MODE=qa python scripts/prueba_flujo_oms.py priorizar` | Aurora (prioridad/score); eFlow QA `CambiarPrioridadExpedicion` (Cofersa, solo si el número cambió) | Lista de prioridades nuevas; GET de eFlow con la prioridad escrita; EPA conserva su 2 |
| 6 | Foto final | `... prueba_flujo_oms.py estado` + GET de los 14 en eFlow | — | Situación sigue `DISP` en eFlow (no se liberó nada) |

**Nota del paso 4.** Sin el commit de Jesús, el paso 4 manda el número de viaje del TMS y eFlow responde
`ERROR_PROCESAMIENTO` (no afecta el plan). Con su commit se crean viajes reales en WMH QA y quedan asignados a los
pedidos; no hay forma de quitarle el viaje a un pedido por el API, solo reasignarlo con otro replan. Si se quiere
planificar sin tocar WMH, correr el paso 4 con `EFLOW_API_WRITE=off` (no crea ni asigna viajes) y el paso 5 con
`EFLOW_API_WRITE=on`: el interruptor se lee en cada comando.

### Fase 2 (con el OK de Eduardo; irreversible en QA)

| # | Paso | Se verifica |
|---|---|---|
| 7 | Liberar 1 pedido de Cofersa y el de EPA con la acción manual (`POST /api/v1/oms/pedidos/liberar` o `liberar_pedidos` local) | eFlow: prioridad 0 (Cofersa) y `DISP → SOAC → GENE` en ~2 min; Aurora `completado` |
| 8 | Protección del reintento: poner ese pedido de Cofersa en `handoff_status='disparo_pendiente'` en Aurora y correr `reconciliar_pendientes` | **No** se llama `GenerarAcciones`; el pedido queda `completado` y en eFlow sigue `GENE` (no vuelve a `SOAC`) |

## Riesgos

- **Aurora `tms_olo` es compartida con el sandbox.** Un barrido del OMS desplegado (modo `mock`) puede liberar en
  Aurora los pedidos de D+1 sin escribir en eFlow QA (pasó el 2026-12-03). Hay que confirmar si sigue activo y en qué
  horario, y correr los pasos 4–6 entre corridas, o pausarlo.
- **eFlow QA es compartido.** Las prioridades que se escriben en el paso 5 quedan en QA. Si hay que deshacerlas, se
  devuelven los valores de la tabla de arriba con `CambiarPrioridadExpedicion` (2 o 5).
- Los clientes sin punto de entrega con coordenadas en Aurora quedan sin zona; el replan los puede dejar sin viaje.
- **Cada replan crea viajes nuevos en WMH QA** (con `e7de238`). Planificar una sola vez en la prueba; si hay que
  repetir, revisar que los viajes anteriores queden anulados.
- Cuando un pedido ya tiene viaje WMH, la ingesta lo salta (`numeroViajeWmh` no nulo). Como ya está en Aurora no se
  pierde, pero una segunda carga no lo vuelve a traer.
