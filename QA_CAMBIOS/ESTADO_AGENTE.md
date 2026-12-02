# Estado del agente corrector

## TMS-QA-003 — política confirmada y corrección — 2026-12-01T20:20:31Z

El usuario confirmó que el aprobador configurado debe poder aprobar/rechazar. Corregido en candidata sobre 3355582e: lectura de Proformas más asignación/turno válidos permiten esa decisión, sin otorgar edición general. 195 regresiones backend y 64 frontend aprobadas; JWT/HTTP/PostgreSQL reales aislados confirmaron aprobación, rechazo, auditoría y persistencia sin duplicados. Sin cambios de permisos compartidos. LISTO PARA RETEST independiente cuando QA disponga del backend candidato y de una preparación UI nueva; el probe efímero ya está detenido. Ver docs/work/2026-12-01-proformas-aprobador-dinamico.md y DECISIONES_USUARIO_2026-12-01.md. TMS-QA-001 se pospone; 002 conserva historia y prueba aislado; 005 conserva lote hasta recaptura aislada. Las referencias históricas siguientes a una decisión pendiente de política en 003 quedan superadas.

## Estado vigente — 2026-12-01T14:20:31.084Z

Trabajo corrector autorizado entregado en candidatas/artefactos locales. LISTO PARA RETEST independiente; no aprobado por el propio corrector. Sin commit/push/despliegue. Ver ENTREGA_CORRECTOR_RONDA_02_RESULTADO_2026-12-01.md y las preparaciones enlazadas. Bases TMS 2f47c067 y Mobile db3fc68; índices/cambios ajenos preservados; 8081 protegida.

| ID / prioridad | Propietario | Estado vigente | Entrega y aceptación pendiente |
|---|---|---|---|
| TMS-QA-006 / EXT-LIQ-03, P3 | Corrector TMS | IMPLEMENTADO SIN RETEST INDEPENDIENTE / LISTO | Mensaje de reparto; 38 pruebas; entrega 01. QA confirma texto, bloqueos, carga y reapertura. |
| MOB-QA-005, P2 | Corrector Mobile | SOPORTE ENTREGADO / LISTO | Secuencia atribuible 200/503/200 con 2 unidades; entrega 02. QA independiente conserva su aprobación parcial hasta retestar. |
| TMS-QA-006 emisión/monedas, P2 | Corrector TMS | PREPARADO REAL AISLADO / LISTO | Tres carriles UI sin emitir; CLI comprobó sus gemelos. Falta emisión/desglose/Historial/reapertura por extensión. |
| MOB-QA-003/004, P2 | Corrector Mobile/backend TMS | PREPARADO REAL AISLADO / LISTO | Catálogo, agotado, libre/ambiguo, reserva controlada pendiente de activar. Falta 409 desde outbox nueva y aceptación/replay persistidos. |
| TMS-QA-004 / MOB-QA-002, P2 | Corrector TMS/Mobile | PREPARADO REAL AISLADO / LISTO | Solicitud completa, asignación V2 executing, evidencias sintéticas, web/administración misma BD. Falta UI hasta almacén/recepción/bloqueo-liberación. |
| MOB-QA-001 / TMS-QA-005 frontend, P2 | Corrector Mobile | IMPLEMENTADO EN CANDIDATA / LISTO | Diff acumulado y frontend completo; cola exclusiva persiste tras recarga. Falta recaptura integrada independiente, sin tocar histórico. |
| MOB-QA-006 alertas / TMS-QA-008, P3/P2 | Corrector TMS | IMPLEMENTADO / LISTO | Montaje privado integrado; servicio QA real 401/403/200, digest 404; contrato 25/25 sin skips. QA independiente retesta. |
| MOB-QA-007, P3 | Corrector Mobile | IMPLEMENTADO EN CANDIDATA / LISTO | Lifecycle/foco, teclado/ratón automatizados sin aviso. Falta retest independiente; lector de pantalla aparte. |
| TMS-QA-007 | QA histórico | APROBADO INDEPENDIENTEMENTE, histórico | Se conserva informe previo; no reabierto ni sumado como aprobación nueva. |
| TMS-QA-001, P1 | Jean | BLOQUEADO EXTERNAMENTE | Decidir/ejecutar sobre residuo compartido; SQL aislado ya probado históricamente. No repetir retiro de acceso. |
| TMS-QA-002, P1 | Jean | BLOQUEADO EXTERNAMENTE | Retención compatible con historial inmutable; no desactivar tr_return_origin_76 ni borrar orígenes. |
| TMS-QA-003, P2 | Jean | BLOQUEADO EXTERNAMENTE | Autorización real tarifas.proformas/edit del Liquidador y posterior fase 2. Administrador QA no la sustituye. |
| TMS-QA-005 lote histórico, P2 | Jean, con QA | BLOQUEADO EXTERNAMENTE | Destino QAFL-20261127 tras recaptura; no limpiar ni reintentar cola 8081 desde esta sesión. |

## Publicación autorizada posterior

El usuario autorizó commit y push el 2026-12-01. Esta publicación conserva el código como candidatas, parches y fuentes reproducibles en QA_CAMBIOS; no integra automáticamente esos cambios en la raíz de producto. Las declaraciones previas sin commit/push describen el cierre técnico anterior. Sin despliegue ni aprobación independiente.

## Historial remoto conservado

# Estado del agente corrector

Inicio de sesión **EN CURSO** desde 2026-11-27 17:16:02 -04:00.
Identificador de sesión: 01a21ec4-ada0-7780-bbb5-07bf97c52427.
Entorno: Windows y PowerShell, con clon TMS de Josef. Rama de código: josef (2f47c06775bfef382bf6a32b2c3b55c58b6f9525).
Canal de coordinación: origin/dylan-tarifas, base 79158744d31e76f870d03eadd8a7fa6c4e9b1137.

| ID | Estado | Responsable | Inicio real | Cambios y pruebas | Bloqueo / siguiente paso |
|---|---|---|---|---|---|
| TMS-QA-001 | LISTO PARA RETEST | Corrector | 2026-11-27 17:16:02 -04:00 | Acceso retirado y limpieza probada en PostgreSQL aislado. | Retest independiente. Jean decide sobre la limpieza del fixture en Aurora. |
| TMS-QA-007 | LISTO PARA RETEST | Corrector | 2026-11-27 18:08:35 -04:00 | Consulta corregida y verificada en PostgreSQL. | Repetir inicio y replay del flujo V2 en el entorno aislado del probador. |
| MOB-QA-001 | LISTO PARA RETEST | Corrector | 2026-11-27 18:16:03 -04:00 | Contrato de confirmación antes de autorizar otra subida. | Retest coordinado con Tracking, en entorno aislado. |

El retest y la aprobación humana permanecen pendientes.

## TMS-QA-001 — diagnóstico del 2026-11-27 17:22:40 -04:00

- Consulta con `rtk proxy python -`, Aurora en transacción `BEGIN READ ONLY` y cierre con `ROLLBACK`, salida 0. Los dos usuarios QA siguen activos y asociados a sus credenciales. Existen dos credenciales y el chofer QA está vinculado a uno de esos usuarios.
- Una devolución coincide con el pedido, la guía y una de las líneas publicadas. Coincidencias en esa fila por ruta directa: 0. El probador confirmó en 2321bec que tbl_returns carece de route_id. El helper omite el DELETE al buscar esa columna. La devolución recibida 954aed29-67ce-439d-9f3d-03f01610f846 conserva la referencia a la línea. El error previo de `tbl_returns_order_item_id_fkey` consta en HALLAZGOS.
- Persisten tres referencias de evidencia. Las claves coinciden con el marcador, el pedido, la guía y la ruta del fixture. `aws s3api head-object` devolvió salida 253 para foto de factura, foto de devolución y firma por falta de credenciales disponibles en esta sesión. La existencia de los objetos sigue sin verificar.
- Cambios: solo `QA_CAMBIOS/ESTADO_AGENTE.md`. Sin cambios de código, datos ni objetos. El generador no se ejecutó.
- El probador debe confirmar el fin de uso de ambas cuentas. Jean debe coordinar el retiro por los IDs publicados y verificar que queden inactivas y sin sesiones utilizables.
- El probador debe compartir el helper original y su error sanitizado. El corrector preparará la regresión en BD aislada. Antes de operar sobre S3, el helper debe validar el manifiesto y descubrir dependencias por línea, guía y ruta. El retiro en BD debe respetar restricciones e historial. Tras confirmar y verificar la transacción SQL, puede ejecutarse el retiro autorizado en S3 por clave. Registrar el resultado por objeto para reintentar errores de S3 sin repetir el retiro SQL.
- Retest independiente: verificar estado de las cuentas y sesiones por ID. Reproducir en BD aislada una devolución por guía y línea omitida por ruta directa y confirmar que una dependencia bloqueante impide tocar S3. Comprobar las tres claves de evidencia con el acceso autorizado.
- Mobile: pendiente lectura y acuse en `origin/QA`. `git ls-remote` salió con 128 al pedir autenticación en TRACKING_TMS. La base `db3fc68` no está en el clon local.

## TMS-QA-001 — reanudación 2026-11-27 17:38:30 -04:00

El probador confirmó en 913c3e0 que las dos cuentas QA ya no se usan y entregó el helper sanitizado. Su consulta S3 del commit 7fed04a verificó que no quedan versiones ni marcadores de borrado para las tres claves exactas. Se retoma el retiro de acceso por los IDs publicados, la inspección de dependencias y la corrección local del helper. No se recreará el fixture ni se intervendrá la cola histórica de Tracking.

## TMS-QA-001 — listo para retest 2026-11-27 17:45:59 -04:00

- Causa: el helper omitía tbl_returns porque no tiene route_id. La devolución referenciaba la línea del pedido y la FK rechazaba el borrado. El helper ya había eliminado las tres claves S3 cuando SQL revirtió. El probador confirmó cero versiones y marcadores en 7fed04a.
- Acceso QA: desactivamos las dos cuentas exactas y revocamos una sesión móvil en una transacción, con salida 0. La verificación posterior dio 2 cuentas inactivas y 0 refresh vigentes. La consulta de auditoría registró 2 eventos de la baja. La comprobación independiente del probador en 36b37d6 confirmó además 0 credenciales y 0 scopes. Se conservan las cuentas y el historial.
- Corrección local: scripts/sandbox/tms_qa_001_cleanup.sql verifica propiedad, conteos y FKs entrantes por línea, guía, ruta y otros IDs propios. Rechaza dependencias fuera del manifiesto, incluso CASCADE o SET NULL. Retira las filas en orden explícito con los triggers normales. La transacción queda abierta para revisión y rollback o confirmación explícita por Jean. No contiene operaciones S3.
- Comprobaciones: probes de solo lectura con rtk proxy python -, salida 0. Se inspeccionaron 41 FKs hacia entidades raíz y los 10 selectores del manifiesto dieron los conteos esperados, 15 filas. Regresión con rtk proxy node $env:TEMP/tms-qa-001-isolated-pg/cleanup-regression.cjs, salida 0 en PostgreSQL en memoria. Reprodujo la FK, el aborto con un hijo adicional, el rollback y el commit de prueba de 15 filas, conservando un pedido ajeno y las dos cuentas, con trigger de auditoría.
- Retest: en PostgreSQL aislado, repetir la regresión y comprobar la dependencia bloqueante, ROLLBACK y las 15 filas. Antes de decidir sobre Aurora, Jean debe revalidar el inventario y que las tres claves exactas sigan ausentes. Si autoriza el ensayo en Aurora, usar una sesión dedicada y terminar con ROLLBACK hasta revisar todos los conteos. Confirmar solo tras esa revisión y volver a consultar los IDs, cuentas y auditoría en solo lectura. Si hubiera objetos reaparecidos, detenerse y reconciliar el manifiesto por clave antes de decidir sobre S3.
- El SQL y la regresión están en el equipo del corrector. La limpieza de filas en Aurora y el retest independiente siguen pendientes. El generador del fixture no se ejecutó. Este commit publica solo el estado.

## Ajuste de saldos de Liquidaciones y Proformas — listo para retest

El formateador común presentaba subtotales de monedas históricas junto al saldo operativo. El cambio local suma solo los registros en la moneda operativa y muestra un total. Venezuela usa USD y Costa Rica CRC. Los comprobantes conservan la moneda original. Suite focal de Vitest: 148 pruebas, salida 0. npm run type-check: salida 0. Retest: usar registros USD y VES para Venezuela y verificar que el saldo muestre solo USD y que el detalle histórico siga intacto. Revisar CRC en Costa Rica. Código local, sin publicación.

## TMS-QA-007 — inicio 2026-11-27 18:08:35 -04:00

Sesión del corrector en Windows, copia de código TMS josef en 2f47c06 y canal documental origin/dylan-tarifas en 73fd183. Se retoma el inicio de viaje antes de MOB-QA-001 porque el hallazgo bloquea el recorrido V2. El contenedor y la cola del probador quedan a su cargo.

## TMS-QA-007 — listo para retest 2026-11-27 18:11:34 -04:00

- Causa: UNFINISHED_ROUTE_SQL consultaba la tabla física de asignaciones, que no tiene route_id. PostgreSQL rechaza la consulta incluso sin asignaciones, antes de que start_trip pueda crear una ruta.
- Corrección local en backend/mobile/src/mobile_api/sql.py, base 2f47c06. La subconsulta de recolecta usa vw_return_collection_assignments, igual que las consultas hermanas. Se conservan los filtros de organización, chofer, estados del plan y mercancía pendiente de entrega. La corrección no requiere migración.
- Reproducción y prueba: rtk proxy node .test/tms-qa-007-retest/check-start-contract.cjs . --expect-original comprobó 42703 antes del cambio y devolvió salida 0 al detectar el error esperado. La ejecución sin esa opción pasó 12 comprobaciones de rutas y estados en PostgreSQL aislado con datos sintéticos, salida 0. rtk proxy python -m pytest backend/mobile/tests -q dio 172 aprobadas y 23 omitidas, salida 0. La consulta corregida también compiló en Aurora con UUID cero, transacción READ ONLY y ROLLBACK, salida 0, sin iniciar viajes ni tocar datos.
- Retest del probador: en la constante indicada, usar la vista vw_return_collection_assignments como origen del alias a, conservando el resto de la consulta. Confirmar la compilación y volver a probar inicio sin recolecta, inicio con recolecta asignada, bloqueo cuando un viaje anterior lleva mercancía pendiente y replay que devuelve la misma ruta. Continuar la recogida, entrega y recepción de TMS-QA-004 en su entorno PostgreSQL/PostGIS aislado.
- El código y el paquete .test/tms-qa-007-retest.zip existen en el equipo del corrector. Git apply --check verificó que el parche aplica al árbol del canal documental. Este commit publica solo el estado. El flujo integral y la aprobación humana quedan pendientes.

## MOB-QA-001 — apoyo backend iniciado 2026-11-27 18:16:03 -04:00

Sesión del corrector en Windows, base local TMS 2f47c06, con corrección local de inicio V2. Tracking mantiene la tarea principal del mismo ID en origin/QA. Se trabajará con pruebas aisladas, sin acceder a la cola histórica ni desplegar.

TMS-QA-001 pasó el retest independiente con esquema completo en PostgreSQL 17/PostGIS según cc297e6. Las cinco comprobaciones se ejecutaron en aislado. Sigue pendiente la decisión de Jean sobre el residuo en Aurora.

## MOB-QA-001 — backend listo para retest 2026-11-27 18:25:17 -04:00

- El cambio local afecta backend/mobile/src/mobile_api/evidence.py, backend/mobile/src/mobile_api/sql.py y backend/mobile/local/dev_evidence.py. Al recapturar, el endpoint busca la evidencia por organización, parada, tipo y client_id. Si ya está confirmada, verifica el objeto existente y evita firmar otra subida. Si la fila existe pero falta el objeto, rechaza sin firmar. La confirmación normal conserva su contrato y no se requiere migración.
- La suite rtk proxy python -m pytest backend/mobile/tests -q dio 174 aprobadas y 23 omitidas, salida 0. backend/mobile/tests/test_driver_api.py prueba el alcance de la consulta y los casos confirmado, no confirmado y objeto faltante. git diff --check dio salida 0.
- Retest aislado con Tracking: verificar que una recaptura sin confirmación obtiene autorización para la misma llave, que una evidencia ya confirmada no obtiene otra autorización y que un registro confirmado sin objeto falla sin otra subida.
- Código y paquete .test/mob-qa-001-retest.zip locales. Este commit publica el estado documental. No se desplegó ni se usaron datos, objetos ni cola compartidos.


## Entrega de continuidad para otro corrector ? 2026-12-02T17:37:46.157Z

Usuario autoriza ramas NUEVAS entrega/cierre-qa-20261202 en ambos origin. No se modifican ramas de coordinaci?n ni producto. Entrada vigente: ENTREGA_CIERRE_2026-12-02.md y CIERRE_2026-12-02/estado-verificado.json.

Liquidaciones USD125.50/VES246.75/CRC50000: PAS? retest UI independiente, Historial, desglose/reapertura y SQL; una emisi?n por ruta. Proformas003: PAS? aprobar por rolLiquidador/rechazar por usuario, sin edit, actor/auditor?a/reclamo y reapertura. Alertas008: PAS? loginHTTPreal del rol limitado a un pa?s y campana; anterior l?mite queda resuelto en QAaislado.

Mensaje reparto: RETEST DE ESTADOS PENDIENTE; MISSING conserva fallbackBASE y no representa requisitos faltantes, no modificarlo. Cierre formal: BLOQUEADO; motor p?blico NO APTO64 con5hallazgos a reconciliar (incluye autocoincidencia y archivos de test/local),tracker sin active-intent v?lido y firma humana pendiente. No recalcular motor ni conceder aprobaci?n humana AI-DLC.

Se conserva la evidencia anterior y los fixtures consumidos, incluidos UPDATEleg?timoCRC/autoasignaci?n. La cadena heredada anular403 del reporteHTTP es incorrecta: no se ejecut? esa acci?n; la revisi?nautom?tica rechaz? el helperoriginal y se retir?. No reemitir/reliquidar/reenviar decisiones, no resume/limpieza ni8081. Sin despliegues o cambios compartidos.


## Seguimiento del corrector — 2026-12-02T14:17:37.5855977-04:00

- **Para el probador:** continuar solo el retest integrado de TMS-QA-006 / EXT-LIQ-03. [Guía de retest](CIERRE_2026-12-02/seguimiento-corrector/RETEST_DYLAN.md). El tercero TENDERING sin adjudicación produjo el bloqueo esperado en pruebas locales. El fixture nuevo se prepara en QA; conservar el MISSING original y los recorridos aprobados.
- **QA Gate bloqueado:** la candidata P2 del corrector pasa cuatro regresiones. El motor continúa en NO APTO PARA QA, 64%, con R1/R3/R6/P3 abiertos. [Acta y responsables](CIERRE_2026-12-02/seguimiento-corrector/ACTA_CIERRE_QA.md).
- **Evidencia:** verificar entrega Mobile desde cuenta autorizada y reconciliar el hash de schema.sql con el coordinador. [Comparación de hashes](CIERRE_2026-12-02/seguimiento-corrector/manifest-validado-tms.json). Firmas humanas e intent AI-DLC pendientes.


## Retest de reparto recibido de 21a21c0 ? 2026-12-02T18:39:56.811363+00:00

TMS-QA-006 / EXT-LIQ-03 pas? el retest t?cnico integrado en Chrome QA exclusivo sobre 3aa86378: carga sin falso vac?o, error de lectura 503, recuperaci?n 200, vac?o real, requisito TENDERING sin adjudicaci?n y caso v?lido coherente. Informe nuevo: [RESULTADO](RETEST_REPARTO_2026-12-02/RESULTADO.md). No cambia los informes originales del corrector ni concede aprobaci?n humana.

Carriles nuevos QA-REPARTO-20261202-9AE27FF2: TENDERING 55572b76-4537-4e01-a267-f706b3e1e00e y v?lido 7581216e-6388-45ab-87da-5ba130a25e31, conservados sin emitir. BASE_NO_DEFINIDA bloquea leg?timamente al primero con un pedido presente. Cero emisiones nuevas; ocho tablas previas cotejadas por hash. MISSING y EMPTY conservados. Sin operaci?n sobre 8081 ni repetici?n de recorridos aprobados. Sin cambios de producto, commits, push o despliegues.

Mobile verificado desde cuenta autorizada: entrega 5f5c4c7ea37518e4a121ac48c2ebea4420140508; PR #7 abierto en borrador, base main, head 8d61f8a9e460fb5fe761c5b24ed0972e89bd963a, sin merge. Cuatro documentos de cierre y manifiesto devueltos por blob. Fuente schema.sql SHA256 3b04a217? y blob 58779281?: igualdad exacta al normalizar los 548 CRLF de la fuente; ninguna diferencia textual adicional, sin ejecutar SQL ni modificar el esquema. Evidencia en schema-comparison.json.

QA Gate contin?a bloqueado conforme al acta recibida: NO APTO 64%, R1/R3/R6/P3 abiertos, candidata P2 por revisar; intent/trazabilidad y firmas humanas pendientes. No se recalcul? certificaci?n ni se modific? tracker/cursor. El otro corrector debe reconciliar estos resultados mediante una entrega adicional y conservar sus originales.


## Reconciliación del corrector — 2026-12-02T15:34:52.7461109-04:00

- TMS-QA-006 / EXT-LIQ-03 pasó el retest técnico independiente en 28be5a15, sin emisiones. Mobile y schema.sql quedan conciliados. [Evidencia y alcance](RECONCILIACION_RETEST_REPARTO_2026-12-02.md).
- QA Gate bloqueado por certificación y trazabilidad. Aceptación humana pendiente. Los fixtures y el paquete del probador quedan conservados.
