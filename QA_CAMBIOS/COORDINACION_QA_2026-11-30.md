# Coordinación técnica QA — 30/11/2026

Actualización final: FIN COMPROBACION 200 Mobile recibido; selección A-1 conservada, B-0 deshabilitada, Continuar habilitado, sin error ni cantidad visible. GET 200 adicionales registrados, cantidades/atribución pendientes. Entrega consolidada al corrector: `ENTREGA_CORRECTOR_RONDA_02_2026-11-30.md` de ambos proyectos. El usuario autorizó después commit y push solo de QA_CAMBIOS; las restricciones anteriores de publicación en este historial quedan limitadas por esa petición específica.

Último estado Mobile MOB-QA-005: fase 503 finalizada, **200 restaurado** el 30/11 a las 20:11:11 UTC, hash original y GET API/proxy verificados. Extensión conserva una línea sin guardar; cambio de pestaña bloqueado. Dos GET 503 adicionales a probes CLI registrados, atribución exacta pendiente. Unidades y recuperación UI sin certificar. Ver `mobile/QA_CAMBIOS/RESULTADO_MOB_QA_005_503_2026-11-30.md`. No activar de nuevo por instrucciones históricas.

Esta sesión actúa como coordinador y probador técnico. La extensión hace la inspección visual en otra sesión; el corrector anterior es responsable de programar y corregir producto. Jean conserva las decisiones sobre permisos, residuos compartidos, historial, migraciones y despliegues. No existe comunicación automática ni un acuse nuevo del corrector.

## Evidencia reconciliada

Se incorporó sin modificar el informe recibido `RETEST_EXTENSION_2026-11-30.md` en ambos proyectos. Sus observaciones pertenecen a la sesión de extensión: bloqueo preventivo aprobado parcialmente; listado con un pedido frente a modal con cero reproducido visualmente; clics Mobile bloqueados por CDP. Esta sesión no repitió esas acciones ni usó control nativo.

Las lecturas de código y las comprobaciones de esta ronda son independientes. No se repitieron las suites históricas completas ni se aprobaron recorridos UI por los resultados técnicos siguientes.

## Entorno observado

Referencias consultadas tras fetch de los canales autorizados: TMS origin/dylan-tarifas `ff4ffe635b22cc1fbe2853378aa9e8d5830cd24e`, origin/main `0da565de6782212e3187c4e4eb9cf81c9365a6c0`; Mobile origin/QA `d052f97b5254f8fd4b89946c98a7a3a2da58e374`, origin/main `db3fc6807cfda2ac09e65fa2656adf1fb7cf29a2`. Son las referencias anteriores a publicar esta coordinación.

Los árboles de producto conservan cambios ajenos: TMS HEAD `2f47c06775bfef382bf6a32b2c3b55c58b6f9525`, rama dylan-tarifas; Mobile HEAD db3fc68, rama dylan_mobile, con archivos ajenos staged y sin staged. No se hizo merge/checkout en esos árboles ni se modificó su índice. No equivalen a los canales remotos ni a una versión desplegada.

| Puerto | Proceso observado | Alcance comprobado |
|---|---|---|
| 3000 | node/Vite, PID 17508, ejecutable bajo TMS AHORA SI/node_modules | HTTP 200 text/javascript en los módulos de tripSettlement, VerMasSection y CalculationContent. Sus marcadores concuerdan con la estructura inspeccionada. No se obtuvo un SHA de build de la pestaña de la extensión. |
| 4000 | Python local/serve.py, PID 14724, ligado a 127.0.0.1 | GET sin token de alerts/expirations volvió a dar 404. No se consultaron datos de negocio. |
| 4100 | Python local/serve.py, PID 7224 | Listener comprobado. En esta ronda no se acreditó su versión ni destino de BD. |
| 4102 | Python mock-api.py, PID 12976, ligado a 127.0.0.1 | Salud HTTP 200. Es el simulador documentado; no se usa para cerrar integración. El PID difiere del inicio anterior 20928; no se atribuye el reinicio a esta sesión ni se presume propiedad exclusiva del proceso. |
| 8082 | node/Expo web localhost, PID 23752 | Listener comprobado. La procedencia db3fc68 con parches y proxy a 4102 sigue siendo documental; no se revalidó desde la pestaña. |
| 8081 | node/Expo del árbol Mobile, PID 11824 | Solo identidad del proceso/listener. No se leyó almacenamiento ni se interactuó con la sesión o su cola. |

No se reinició, detuvo ni reconfiguró ningún servicio. Las comprobaciones HTTP de la CLI leyeron módulos públicos o salud/ruta sin autenticación; no extrajeron tokens de Chrome.

## Diagnóstico de Liquidaciones

Para listado y modal simple, `TripOrdersPanel` usa `listTripOrders(trip.id)` cuando no recibe pedidos controlados. `VerMasSection` no entrega `calculation.orders`, por lo que vuelve a leer. El modo extendido sí recibe esos pedidos del cálculo. En ambos caminos, la consulta filtra `tripOrder.route_id` y `tripOrderMark.trip_id` por el mismo argumento. No se encontró en ese código un filtro por zona o forma de cobro que explique la tabla con cero.

Se identificó un mecanismo concreto para el texto de reparto: `calculateTrip` conserva `orders`, pero con problemas de armado usa `emptyResult`, que fija `allocation: null`. `CalculationSidebar` entrega ese valor a `AllocationBlock`, que lo convierte en «El viaje no tiene pedidos cargados». Por tanto, ese mensaje no prueba ausencia de pedidos. Los bloqueos por zona/forma de cobro deben conservarse. La relación exacta con el cero de la tabla requiere todavía respuestas de red del caso, no solo el DOM.

Otro camino posible y aún no demostrado en esa ejecución es el rechazo de la lectura de pedidos: calculateTrip lo convierte en orders=[] y añade una advertencia. El sidebar solo muestra calculation.warnings en vista extendida. El panel simple hace su propia lectura y dispone de su propio error. No atribuir el caso a un fallo de red sin capturarlo.

## Verificación ejecutada aquí

Cinco suites existentes: `tripOrders.test.ts`, `tripSettlement.base.test.ts`, `TripOrdersPanel.test.tsx`, `TripOrdersPanel.error.test.tsx` y `CalcBreakdownPanel.test.tsx`. Resultado: **33 pruebas aprobadas, 5 archivos, salida 0**, Vitest 4.1.11, inicio 15:44:47 America/Caracas y duración informada 10,05 s. El setup inyecta MemoryDataSource/semilla; no certifica PostgreSQL, HTTP real ni navegador.

El primer intento en sandbox terminó con salida 1 antes de ejecutar las suites: esbuild no pudo leer un directorio ascendente/configuración por acceso denegado. Se repitió con el usuario propietario sin cambiar permisos ni configuración. Los logs crudos se conservan solo en el árbol local y no se publican. El resumen sanitizado y hashes de fuentes están en `evidencias/coordinacion-20261130/resumen.json`.

La caracterización existente de AllocationBlock espera el texto de ausencia para allocation=null. Su aprobación no demuestra que esa interpretación sea correcta cuando el cálculo está bloqueado. La regresión combinada queda solicitada al corrector.

## Trabajo y propietarios

| Pendiente vigente | Siguiente acción | Propietario |
|---|---|---|
| TMS-QA-006 / EXT-LIQ-02 | Captura de pedidos/marcas, diferenciando simple/extendida y el aviso de reparto; diagnóstico y regresión según solicitud. | Extensión observa; CLI contrasta; corrector corrige. |
| TMS-QA-006 emisión y saldo monetario | Fixture persistente aislado y dataset USD/VES/CRC accesibles por UI. Los tests en memoria y la transacción Aurora que revierte no habilitan ese recorrido. | Corrector entrega preparación reproducible; CLI valida; extensión recorre. |
| MOB-QA-003/004/005 | Mantener aprobación parcial del 28/11; falta variante red/5xx con selección y cadena 409/outbox real. | CLI prepara con herramientas existentes; extensión prueba; corrector cubre herramientas/correcciones faltantes. |
| TMS-QA-004 / MOB-QA-002 | Nueva preparación integrada V2; qa_v2_ui anterior fue retirado. | Corrector/CLI preparan según entregables existentes; extensión hace pantallas. |
| MOB-QA-001 / TMS-QA-005 | Frontend reproducible ausente del canal QA consultado; no repetir solicitud del backend PR #51. | Corrector entrega; CLI verifica; extensión retesta en cola nueva. |
| MOB-QA-007 | Aviso vigente, sin corrección nueva identificada; no repetir toda la secuencia por rutina. | Corrector; después extensión, con accesibilidad separada. |
| MOB-QA-006 alertas | Montaje local y exportación de ROUTES siguen ausentes en el árbol inspeccionado; servicio 4000 devuelve 404. | Corrector integra candidato; CLI retesta servicio y extensión representación. |
| TMS-QA-008 | Árbol local solo corrige REFERENCE; conserva skips/literal_eval y comparación exacta EVIDENCE_KINDS. Candidato completo todavía no integrado allí. | Corrector; después CLI. |
| MOB-QA-006 históricos | Configuración/inventarios por solo lectura cuando haya conexión; no repetir lockfile/Turf ni retirar endpoints con consumidores vigentes. | CLI; decisiones GPS/zona horaria con responsable/Jean. |
| TMS-QA-001/002/003/005 | Residuo compartido, retención inmutable, autorización real Liquidador y destino del lote histórico. | Jean decide; CLI verifica; extensión solo tras habilitación QA. |

TMS-QA-007 mantiene su retest local aprobado; no se reabre por esta coordinación. Android físico sigue excluido. No se conceden aprobaciones humanas AI-DLC.

## Entregas de esta ronda

- `PREPARACION_UI_LIQUIDACIONES_2026-11-30.md`: habilita únicamente diagnóstico visual/de red en lectura. No habilita emisión ni cambios del fixture histórico.
- `SOLICITUD_CORRECTOR_COORDINACION_2026-11-30.md`: diagnóstico, trabajo requerido y aceptación para el corrector.
- Mobile mantiene sus solicitudes bajo su propio QA_CAMBIOS; cada corrección tiene un propietario, sin duplicar la implementación del backend.

El usuario trasladará los documentos entre sesiones. Esperar un informe identificado antes de atribuir nuevas acciones a la extensión. No ejecutar a la vez sobre el mismo fixture ni publicar código con esta autorización.

## Actualización autoritativa — extensión ronda 02

Fuente recibida: `extensionNavegador/RETEST_EXTENSION_RONDA_02_2026-11-30.md`, conservada íntegra. Esta actualización limita las conclusiones anteriores, sin borrar su historial.

- **TMS-QA-006 / EXT-LIQ-02:** la extensión observó 0 durante carga y luego 1 en el mismo modal. Coincidencia final aprobada parcialmente; no hay ausencia persistente ni defecto de asociaciones demostrado. Latencia, payloads y relación de devolución siguen sin verificación backend nueva. No se alteró el fixture histórico.
- **EXT-LIQ-03** se vincula a TMS-QA-006 / EXT-LIQ-02-A de la solicitud al corrector, sin duplicar defecto: mensaje de reparto persiste con la tabla ya cargada. El mecanismo allocation=null descrito arriba explica por qué ese mensaje no acredita ausencia de pedidos. Solicitar representación correcta de los estados y conservar bloqueos legítimos por zona/forma de cobro. No se ha recibido corrección ni acuse.
- **MOB-QA-005:** Enter permitió navegar y seleccionar A-1, sin guardar; 503 continúa sin ejecutar. CLI encontró control existente, sin programar herramienta nueva. Entrega operativa: `mobile/QA_CAMBIOS/PREPARACION_UI_MOB_QA_005_5XX_2026-11-30.md`. Esperar confirmación manual de la extensión antes de activar el fallo.
- **Corrección de identidad de procesos:** CIM confirma 12976 como hijo de 20928, ambos mock-api.py; no son prueba de reinicio. Expo 23752 comparte padre 19344 con el lanzador. Catálogo 200 idéntico por 4102/8082; hashes y límites de atribución del bundle están en la preparación. Un probe CLI inicial usó una ruta incorrecta y obtuvo 404; no es fallo UI. La repetición con ruta correcta terminó con salida 0. Ningún proceso fue cambiado.

La caché Mobile absorbe errores reintentables con datos guardados; no exigir banner de error para aprobar esa variante. Es imprescindible confirmar una nueva petición 503 y selección conservada. No se ejecutaron suites adicionales, UI ni fallos en esta actualización. La documentación vieja del ZIP no reemplaza los informes actuales. Emisión integrada, V2, backend real/outbox, recaptura frontend, monedas y dependencias de Jean conservan sus bloqueos y propietarios anteriores.

Conforme a la instrucción AGENTS.md aportada más recientemente, esta ronda se conserva local: sin commit ni push. Las publicaciones previas referidas arriba son históricas. Solo se editaron documentos propios de QA_CAMBIOS; ESTADO_AGENTE e índices ajenos se conservaron.
