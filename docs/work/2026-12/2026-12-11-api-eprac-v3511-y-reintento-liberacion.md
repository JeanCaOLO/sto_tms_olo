# 2026-12-11 — API de ePRAC v3.5.1.1 y protección del reintento de liberación (OMS)

## Contexto
- Vuelta de vacaciones (desde el 17-nov). La rama `oms` estaba en `70b350c` (16-nov), 129 commits detrás de main.
- ePRAC envió la documentación v3.5.1.1 del API (fecha 2026-12-09).

## Hecho
- `oms` adelantada (fast-forward) a `github/main` (`58de831`). Sin conflictos; los cambios locales sin commitear
  se conservaron.
- `GET /TestConexion` en QA (`10.17.224.224:87`): responde `version: 3.5.1.1`, base `EFLOW_OLO_QA_SAP`.
- Comparación de la v3.5.1.1 con lo pedido a ePRAC: anotada en
  `docs/wms-eflow/solicitud-eprac-api-v1-faltantes.md` (sección "Qué respondió la v3.5.1.1").
- **Protección contra liberar dos veces** (pendiente OMS 04, punto 6):
  - `eflow_api.llaves_en_situacion(situaciones, desde, hasta)`: llaves de las expediciones en esas situaciones.
  - `handoff_pedidos.EflowApiWriter.ya_generadas(pks)`: de los pendientes, los que ya están en `SOAC/GENE/PREP/EXPA`
    (60 días por fecha de creación).
  - `reconciliar_pendientes`: a esos no les vuelve a llamar `GenerarAcciones` (solo reenvía la prioridad y los marca
    `completado`); si la consulta a eFlow falla, no reintenta nada en ese barrido. Con el escritor simulado se comporta
    igual que antes.
- Corrección en `docs/guides/eflow-fuentes-reales.md`: EPA no es solo Cross Docking; tiene `EXPCRO` y `EXPERP`.

## Decisiones
- **Cross Docking:** no se aplica filtro por ahora; está pendiente de validar con negocio. Si se aplica, por el
  `tpexpe` de cada pedido, no por compañía.

## Verificación
- `pytest tests/test_eflow_api.py`: 19 passed (4 nuevos).
- Suite del backend: 1060 passed, 3 skipped. `tests/test_return_evidence_infrastructure.py` no carga en el `.venv`
  local (falta `PyYAML`); no tiene que ver con este cambio.
- **No verificado contra QA:** no hay credenciales del API de QA en el entorno local. La protección se probó solo con el
  servidor falso.

## Lectura de eFlow QA por el API (solo lectura, `EFLOW_API_WRITE=off`)
- GET con 57 campos + `detalles`; `tpexpe` = `EXPERP`/`EXPCRO`. EPA `DISP/DISP`: 20 `EXPCRO` y 9 `EXPERP`.
- WMH QA ya tiene el viaje `8215`.
- `DISP/DISP` sin viaje y no `EXPCRO`: 21 (13 Cofersa, 8 EPA); solo `0029/2800000216` tiene entrega futura.

## Plan de prueba (no ejecutado)
- `docs/oms/pruebas-qa-api-eprac-v3511.md`: limpiar vencidos de la bandeja, cargar 14 pedidos de QA (13 Cofersa + EPA
  `2800000216`) moviendo la fecha en Aurora, planificar y priorizar sin liberar; fase 2 (liberar + protección) con OK
  de Eduardo.
- `scripts/prueba_flujo_oms.py`: guardia de modo QA y comandos `priorizar` / `qa`.
- Mensaje a la IA de Planificación en `.agents/CANAL.md` (Jesús está ajustando Planificación): no se corre nada hasta
  su respuesta.

## Boletas de expedición de prueba con datos reales de QA
- `scripts/generar_boletas_eflow_qa.py` genera la "BOLETA DE EXPEDICIONES" de eFlow (una hoja por pedido) para
  cargar en QA. Lee en solo lectura `EFLOW_OLO_QA_SAP` (clientes, artículos con stock, último número de pedido), el
  API de ePRAC QA (precios, zonas, referencias y tamaños de pedidos reales) y Aurora (clientes con punto de entrega
  con coordenadas). Se niega a conectar al servidor de eFlow de producción (`EFLOW_CR_HOST`).
- Primer uso: 200 pedidos (150 Cofersa `TMS0000001-N`… y 50 EPA `9900000001`…) para cargar el lunes 2026-12-14,
  con entregas en D+1 (20), D+2 (70), D+3 (70) y más de 3 días (40, quedan en Bandeja). Verificado sin errores.
- La plantilla no se versiona: trae un vínculo externo con datos en caché de otro libro y nombres de personas en sus
  propiedades. Se pasa por `--plantilla` y debe tener solo las hojas `S.O.` y `SERIES`.
- En QA `ARTICULOSPROVEEDOR` está vacía para 0109/0029 y casi ningún artículo trae `IDPROVEEDOR`: no se usa proveedor.
- `docs/guides/eflow-qa-data.md` tiene la contraseña de `sa` de QA en texto plano (baseline R1): moverla a `.env`.

## Pendientes
- Correr el plan de prueba cuando Planificación responda.
- Probar `CrearViajeWmh` / `AnularViajeWmh` (Planificación).
- No se pudo contar los tipos de expedición de EPA por SQL: las credenciales de `.env` (`*_EFLOW`) apuntan a
  `EFLOW_OLO` (producción) y el usuario no entra al servidor de QA.
