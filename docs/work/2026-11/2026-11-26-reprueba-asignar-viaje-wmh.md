# 2026-11-26 — Nueva prueba de `AsignarNumeroViajeWMH` en QA

## Qué cambió

- Se volvió a probar `AsignarNumeroViajeWMH` en eFlow QA, solo por el API.
- El resultado se agregó a `docs/wms-eflow/pruebas-api-eprac-qa.md`, en la sección 6.

## Por qué

Jean preguntó cómo iban las pruebas si se deja de lado la asignación de viaje. Antes de responderle había que confirmar si ePRAC ya había corregido el endpoint.

## Cómo

Se usó `tms_common.eflow_api.asignar_viaje` con `EFLOW_API_MODE=qa` y `EFLOW_API_WRITE=on`.

- `VAS001031-M` (en GENE) con los viajes nuevos `202611260109017` y `900018`: ❌ `ERROR_PROCESAMIENTO`.
- `5600001759-002` (EPA, en DISP/DISP, sin viaje) con el viaje nuevo `202611260109017`: ❌ `ERROR_PROCESAMIENTO`.
- El mismo pedido con el viaje existente `8213`: ✅.

Conclusión: el endpoint sigue sin crear viajes y solo asigna los que ya existen en WMH. El estado del pedido no influye.

## Conocimiento promovido

Ninguno nuevo. Confirma lo que ya estaba registrado el 23-nov.

## Pendientes

- `5600001759-002` quedó en QA con el viaje `8213`. El API no permite quitarlo, así que si molesta hay que pedírselo a ePRAC.
- Sigue abierta la pregunta a ePRAC: ¿hay que seguir enviando el número de viaje? Es el punto B1 de `docs/wms-eflow/solicitud-eprac-api-v1-faltantes.md`.

## Reprueba 2026-12-07 (límite exacto)

Sobre `VAS001031-M`, por el API:

- ✅ Pasan 1, 3, 7, 100, 2026, 5000 y 8213.
- ❌ Fallan con `ERROR_PROCESAMIENTO` 8214, 8300, 8500, 9000, 9500, 9999, 10000, 32767, 32768, 65535, 99999,
  100000, 900018 y 202612070109001.

El corte está justo en 8213 (por lo visto, los viajes de WMH van del 1 al 8213; no se puede verificar sin SQL). No es por el tamaño del número: el endpoint
solo acepta viajes que ya existen en WMH. Los números de viaje del TMS (`AAAAMMDD…`) nunca existen ahí. El pedido
quedó con el viaje 2026.

Cruce por el API (solo lectura, sin SQL): de 5.364 pedidos de QA (2025–2026, todas las situaciones), 3.432 tienen
viaje y hay 1.779 viajes distintos, del 967 al 8213. Ninguno pasa de 8213. Los últimos que asignó eFlow son de
mediados de julio de 2026 (8212, del 14-jul). El 8213 solo aparece en `5600001759-002`, que se lo pusimos nosotros.
Esto cuadra con el corte 8213/8214: WMH QA dejó de crear viajes en julio y el endpoint solo acepta los que ya existen.
