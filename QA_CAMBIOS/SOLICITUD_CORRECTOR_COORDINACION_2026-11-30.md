# Solicitudes al corrector — coordinación QA 30/11/2026

Solicitudes del probador técnico. No hay acuse nuevo de recepción ni implementación. Conservar los IDs existentes; el corrector reclama la tarea y entrega código reproducible antes del retest independiente. Esta sesión solo diagnosticó, ejecutó suites existentes y documentó; no aplicó parches.

## TMS-QA-006 / EXT-LIQ-02-A — P3 — estado de reparto confundido con ausencia de pedidos

**Evidencia:** informe visual de extensión: fixture QAFL-20261127-HTTP-590570, ruta 2e345292-5315-4e2b-a37d-d156dc4bf288. Listado con un pedido; modal bloqueado por zona y forma de cobro, total ₡0 y mensaje «El viaje no tiene pedidos cargados». Reproducción visual recibida, no repetida desde CLI.

**Ronda 02, EXT-LIQ-03:** el mensaje permanece incluso cuando la tabla del mismo modal termina mostrando 1 pedido. Es evidencia adicional de esta solicitud, no otro defecto. Informe íntegro en extensionNavegador/RETEST_EXTENSION_RONDA_02_2026-11-30.md. No acredita error de cálculo ni relación incorrecta de la devolución.

**Causa demostrable en el código inspeccionado:** src/lib/tarifas/tripSettlement.ts:110 y :149 leen pedidos independientemente de la base. Con problemas de armado, :168 usa emptyResult; :272–287 devuelve allocation=null, sin borrar calculation.orders. src/pages/liquidaciones/components/CalculationSidebar.tsx:78 entrega ese resultado a src/components/tarifas/breakdown/AllocationBlock.tsx:16–19, que interpreta todo null como ausencia de pedidos. También pueden existir otros motivos de no reparto; no usar ese valor como prueba de que no se cargaron pedidos.

**Esperado:** explicar que el cálculo/reparto no está disponible por los problemas concretos, conservando los pedidos que sí se leyeron. Ausencia real de pedidos y fallo de lectura deben distinguirse. **Trabajo requerido:** corregir la representación en la capa responsable y añadir regresiones que cubran esos estados, sin relajar el bloqueo de emisión ni inventar importes o cargar pedidos ficticios como remedio.

**Regresiones/aceptación:** viaje con un pedido válido y zona ausente; viaje con pedido y forma de cobro ausente; viaje legítimamente vacío; fallo de lectura de pedidos; viaje válido con reparto. Verificar texto/estado, pedidos conservados, total no confiable/bloqueo cuando corresponda, y cálculo normal sin cambios. La suite existente de AllocationBlock caracteriza allocation=null como «sin pedidos» y no prueba esta combinación. Las cinco suites focales pasaron 33 pruebas, salida 0, en memoria; no cerrar por ese verde.

## TMS-QA-006 / EXT-LIQ-02-B — P2 de investigación — tabla con cero frente a listado con uno

**Estado actualizado por ronda 02:** se observó 0 durante carga y luego 1 en el mismo modal, coincidiendo finalmente con el listado. Queda limitada la conclusión anterior de divergencia reproducida: no se acredita un cero estable, pérdida de pedidos ni defecto de asociaciones. Falta medir carga y respuestas; no corregir consultas basándose únicamente en la primera lectura.

**Rutas responsables:** TripsTable.tsx renderiza TripOrdersPanel sin orders; VerMasSection.tsx también lo renderiza sin orders. Ambos usan listTripOrders(trip.id). CalculationContent.tsx entrega calculation.orders al panel extendido. orderHandling.ts consulta tarifas_v_viaje_pedidos por route_id y tarifas_trip_order_marks por trip_id. No se encontró allí un filtro que vacíe pedidos por falta de zona/base.

**Siguiente prueba:** PREPARACION_UI_LIQUIDACIONES_2026-11-30.md solicita respuestas/status de las lecturas del mismo viaje, filtros visibles, avisos y comparación simple/extendida. Esperar esa evidencia antes de cambiar las consultas. Si no puede obtenerse mediante la extensión, entregar un probe existente o nuevo de solo lectura por IDs, con configuración de conexión fuera del informe y resultados sanitizados. No exigir tokens extraídos de Chrome ni ampliar permisos.

**Aceptación:** explicar o corregir la divergencia con datos de la misma ruta y versión; errores de lectura visibles y diferenciados del vacío; ninguna modificación a guías, marcas, zona, transportista o devoluciones para hacer desaparecer el síntoma. Verificar por IDs la referencia de devolución indicada por la extensión antes de calificarla de ajena; el nombre [MOCK] de un artículo no demuestra contaminación.

## TMS-QA-006 / saldo monetario — preparación integrada faltante

El fixture histórico tiene bloqueos legítimos: no sirve para certificar emisión. El arnés existente .test/liquidaciones-ui reemplaza componentes/API con mocks. aurora.e2e.test.ts crea datos dentro de una transacción compartida que revierte: no es un entorno persistente accesible desde otra sesión UI y no se ejecutó. El arnés V2 temporal anterior atiende Mobile sobre qa_v2_ui retirada; no entrega por sí solo el backend TMS/tarifas web aislado.

**Trabajo requerido al corrector si no existe otro procedimiento entregable:** preparación reproducible con esquema/BD local aislados, backend TMS real y web conectada a ese destino, autenticación QA, viaje/guía/pedido y configuración de tarifas completos, propiedad/manifiesto y retiro o conservación compatibles. Incluir dataset USD/VES/CRC para sumar moneda operativa sin cambiar comprobantes históricos. Aprovechar herramientas existentes y entregar lo que falte; no incorporar datos reales ni requerir migración compartida.

**Aceptación de preparación por CLI:** probar identidad/destino de BD, URLs y versión/base; emisión única e historial por IDs en aislado; ausencia de tráfico de escritura al entorno compartido; manifestar usuarios, roles QA ya previstos, configuración, fixtures y procedimiento de retiro. Después la extensión ejecutará emisión, Historial/reapertura y comparación monetaria. No usar usuarios reales ni el rol visual de SuperAdministrador como sustituto de autorización.

## MOB-QA-006 alertas y TMS-QA-008 — candidatos pendientes

El 30/11 se volvió a observar en el árbol local: STACKS de backend/local/serve.py no contiene alerts y backend/alerts/src/app.py no exporta ROUTES. El servicio 4000 devuelve 404 a GET /api/v1/alerts/expirations sin token. El candidato completo y su aceptación de autenticación, permiso/país y digest no público están en ENTREGA_ALERTAS_Y_CONTRATO_2026-11-30.md. Integrar en producto con regresión; no repetir ni debilitar autorización para obtener 200.

backend/mobile/tests/test_web_contract.py está modificado por terceros en el árbol local: REFERENCE ya apunta a backend/tracking/src, pero constants conserva ast.literal_eval, skips por nombre no literal y comparación exacta de EVIDENCE_KINDS. No es el candidato completo de 25 pruebas sin omisiones del informe. Entregar integración de ese contrato con extensión photo_return explícita y regresión de consumidores; no retirar photo_return ni sustituir fallos por skips. No se modificó ni volvió a ejecutar ese archivo en esta ronda.

La comparación de cf700b94..origin/main (0da565de) de los cuatro archivos específicos de alertas, contrato y evidence no mostró cambios; no se atribuye por ello un despliegue o una corrección al servicio local. Los 33 tests ejecutados en esta ronda son de Liquidaciones, no de estos candidatos.

## TMS-QA-004 / MOB-QA-002 — entrega de entorno V2

Los checks HTTP/handlers anteriores se conservan como parciales. Para la cadena UI hace falta procedimiento reproducible que conecte backend Mobile y administración web a la misma BD aislada con solicitud completa, asignación collection V2, credenciales QA, evidencias sintéticas y recepción por pantallas. qa_v2_ui fue retirada; no ejecutar el preparador --resume como limpieza de una BD existente. Si requiere programación nueva, entregarla con tests/manifiesto para que CLI prepare y verifique antes de entregar URLs a la extensión.

## Formato obligatorio de entrega y límites

Por solicitud: diff unificado completo contra base identificable, archivos nuevos íntegros, comandos/dependencias, resultados/códigos de salida y pasos de retest. Si el cambio solo existe localmente, incluir el artefacto reproducible en el canal QA; un ZIP o ruta de otra máquina no basta. Informar LISTO PARA RETEST, no aprobar la propia corrección ni conceder aprobación humana AI-DLC.

Frontend de recaptura, MOB-QA-005/004 y accesibilidad tienen propietario en Mobile; ver su SOLICITUD_CORRECTOR_COORDINACION. No duplicar la solución del backend PR #51. TMS-QA-001/002/003/005 mantienen dependencias de Jean. Sin intervención de cola 8081, cambios de datos reales, permisos, migraciones compartidas, despliegues, pagos/correos o Android físico. Publicación autorizada únicamente de QA_CAMBIOS.
