# Estado del agente corrector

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

Inicio de sesión **EN CURSO** desde 2026-11-27 17:26:33 -04:00.
Sesión 01a21ec4-ada0-7780-bbb5-07bf97c52427. Entorno Windows / PowerShell.
Rama documental origin/QA, base 2abf1f4793e9509176c772af4e6ad2b870cb5fb0. Código local aislado de origin/main db3fc6807cfda2ac09e65fa2656adf1fb7cf29a2.

| ID | Estado | Responsable | Cambios y pruebas | Siguiente paso |
|---|---|---|---|---|
| MOB-QA-004 | LISTO PARA RETEST | Corrector | El selector respeta el saldo disponible. Jest, lint y tipos pasaron. | Retest independiente en navegador aislado. |
| MOB-QA-003 | LISTO PARA RETEST | Corrector | La búsqueda exige una línea real y con saldo. Jest, lint y tipos pasaron. | Retest independiente en navegador aislado. |
| MOB-QA-005 | LISTO PARA RETEST | Corrector | El formulario separa carga, fallo y catálogo vacío y conserva la selección. | Retest independiente con respuestas simuladas. |
| MOB-QA-001 | LISTO PARA RETEST | Corrector | Foto persistente y recaptura por ID. | Retest de navegador aislado con el backend compatible. |

Retest independiente y aprobación humana pendientes.

## MOB-QA-004 — listo para retest 2026-11-27 17:51:23 -04:00

- Causa: la UI tomaba quantity (pedido original) como tope, aunque el catálogo devolvía remaining (saldo disponible). El probador reprodujo cantidad 2 con saldo 1.
- Cambios locales: frontend/src/components/return-form.tsx y frontend/src/lib/return-form.ts usan remaining, bloquean una fila sin saldo y exigen ajustar el borrador si el saldo baja. Las copias offline antiguas que aún no traen remaining conservan su tope anterior. El servidor sigue validando al sincronizar.
- frontend/src/app/parada/[id].tsx y frontend/src/i18n/{es,en}.ts muestran una explicación específica ante el rechazo de saldo de contracamión. El intento rechazado conserva la opción de descarte manual. No se modificó la cola histórica de QA.
- frontend/src/__tests__/trip-stop.test.tsx añade dos regresiones de UI. Antes del cambio ambas fallaron. Después, npm test -- --runInBand --silent --runTestsByPath src/__tests__/trip-stop.test.tsx src/__tests__/return-form.test.ts src/__tests__/outbox.test.ts pasó con 41 pruebas, salida 0. npm run lint -- --no-cache, npm run typecheck y git diff --check dieron salida 0.
- Retest del probador: en navegador aislado con catálogo simulado o una guía QA sin envío, verificar pedido 2/saldo 1, saldo 0 y una reserva que reduce el saldo tras entrar a Foto y motivo. En esta última situación debe bloquear Guardar y permitir corregir la cantidad al volver. Para el conflicto concurrente, simular la respuesta 409 de contracamión, verificar el mensaje y que no se ofrezca reenviar el mismo intento. No reenviar acciones históricas.
- Código local en la rama codex/mob-qa-004, base db3fc68, carpeta temporal tracking-mob-qa-004-s01a21ec4 en este equipo. Solo se publica este documento. Retest independiente pendiente.

## MOB-QA-003 — inicio 2026-11-27 17:53:24 -04:00

Sesión 01a21ec4-ada0-7780-bbb5-07bf97c52427. Entorno Windows, copia local codex/mob-qa-003 basada en origin/main db3fc68 y la corrección local de saldo de MOB-QA-004. Se conserva la copia separada de MOB-QA-004 para retest.

## MOB-QA-003 — listo para retest 2026-11-27 17:56:37 -04:00

- Causa: el formulario convertía texto libre en un artículo sin comprobar si existía una línea única del pedido. El backend rechaza ese caso con 422.
- Cambios locales: frontend/src/components/return-form.tsx usa la búsqueda por nombre o código para seleccionar una línea del catálogo. frontend/src/lib/return-form.ts exige coincidencia única y conserva el order_item_id de la línea seleccionada. La búsqueda comparte las cantidades de la lista, sin duplicar líneas y respetando el saldo de MOB-QA-004. frontend/src/i18n/{es,en}.ts añade mensajes para coincidencia inexistente o ambigua y saldo cero.
- Pruebas: frontend/src/__tests__/trip-stop.test.tsx y frontend/src/__tests__/return-form.test.ts cubren artículos inexistentes, coincidencias múltiples, saldo cero, selección por código y payload con order_item_id. npm test -- --runInBand --silent --runTestsByPath src/__tests__/trip-stop.test.tsx src/__tests__/return-form.test.ts src/__tests__/outbox.test.ts dio 42 aprobadas, salida 0. npm run typecheck, npm run lint -- --no-cache y git diff --check dieron salida 0.
- Retest del probador: en catálogo simulado o guía QA sin envío, escribir el nombre ficticio de af81dd6 y verificar que Continuar quede bloqueado. Probar un nombre ambiguo, una línea agotada y un código único con saldo. Comprobar que el código válido marque la misma línea que el selector y que la cantidad se gestione en esa fila. Verificar el payload solo en entorno aislado.
- Rama local codex/mob-qa-003, base db3fc68 y corrección de MOB-QA-004, carpeta temporal tracking-mob-qa-003-s01a21ec4. La copia anterior queda disponible para el retest separado de MOB-QA-004. Este commit publica solo el estado. No se modificó el backend ni la cola histórica.

## MOB-QA-005 — inicio 2026-11-27 18:01:03 -04:00

Sesión 01a21ec4-ada0-7780-bbb5-07bf97c52427. Windows, copia local codex/mob-qa-005 desde origin/main db3fc68 con las correcciones locales anteriores. Las tres regresiones nuevas fallaron con el código original: la consulta devolvía una lista vacía y el formulario no mostraba el error. Jest, salida 1.

## MOB-QA-005 — listo para retest 2026-11-27 18:05:16 -04:00

- Causa: frontend/src/api/stop-items.ts convertía errores reintentables sin caché en []; frontend/src/components/return-form.tsx interpretaba la ausencia de datos como un catálogo vacío.
- Corrección local: la consulta usa el catálogo guardado cuando existe y propaga el error en caso contrario. El formulario distingue carga, fallo y resultado vacío. Ofrece Reintentar y conserva tanto los artículos disponibles como la selección si falla una actualización. Sin líneas válidas, Continuar y Guardar permanecen bloqueados. Mensajes en frontend/src/i18n/{es,en}.ts.
- Pruebas: frontend/src/__tests__/stop-items.test.ts y frontend/src/__tests__/trip-stop.test.tsx. La reproducción aislada falló en tres casos antes del cambio. La suite focal pasó con 47 pruebas. npm test -- --runInBand --silent pasó con 21 suites y 196 pruebas. npm run typecheck, npm run lint -- --no-cache y git diff --check dieron salida 0.
- Retest del probador: simular fallo de red y 503 sin caché, carga en curso y 200 con items vacío. Verificar mensajes distintos. Con un artículo seleccionado, simular fallo al actualizar y recuperación que devuelva la misma línea. Confirmar que Reintentar no borre la selección ni encole operaciones. No utilizar la cola histórica.
- Código local en codex/mob-qa-005 desde db3fc68, con MOB-QA-003 y MOB-QA-004 acumuladas, en la carpeta temporal tracking-mob-qa-005-s01a21ec4. Este commit publica solo el estado. Retest independiente pendiente.

## MOB-QA-001 — inicio 2026-11-27 18:16:06 -04:00

Sesión del corrector en Windows. Base mobile db3fc68, copia codex/mob-qa-001 sobre las correcciones locales previas. Canal origin/QA. La recaptura mantendrá los identificadores y comprobará la confirmación existente en el backend TMS antes de subir. Eso no autoriza intervenir el navegador del probador.

## MOB-QA-001 — listo para retest 2026-11-27 18:25:25 -04:00

- Causas: una foto web se guardaba en la cola como URL blob, que deja de ser válida al recargar. El reintento solo reactivaba hijos directos. La interfaz ocultaba la pérdida de la foto y ofrecía reintentar la misma URI.
- Corrección local: frontend/src/sync/evidence.ts conserva los bytes web antes de encolar y distingue la pérdida de archivo. frontend/src/db/outbox.ts y frontend/src/sync/outbox.ts reactivan toda la cadena bloqueada de la parada en una sola escritura, preservando identificadores y vínculos. Los bytes se retiran de la fila después de confirmar. La pantalla frontend/src/app/parada/[id].tsx ofrece Volver a tomar foto para esa acción, con mensajes en es/en. El backend compatible verifica la confirmación y el objeto antes de autorizar otra subida. Con backend anterior se conserva la acción pendiente y se evita la subida de recaptura.
- Pruebas: npm test -- --runInBand --silent dio 21 suites y 204 pruebas aprobadas, salida 0. npm run typecheck, npm run lint -- --no-cache y git diff --check dieron salida 0. La consulta real se ejecutó en SQLite aislado con cinco filas sintéticas y reactivó tres filas de la cadena, conservando las dos ajenas y sus errores. Se probaron la foto persistida, el backend anterior, la evidencia ya confirmada y la subida con el ID original.
- Retest del probador: en navegador y cola aislados, guardar una foto sin red, recargar y restaurar red. Debe sincronizarse una sola vez con el mismo client_id. Preparar también una URI blob vencida con dos dependencias, recapturar por la acción original y comprobar los mismos IDs y una confirmación de cada acción. Simular evidencia ya confirmada y verificar que no haya otro POST de archivo. Comprobar que con backend anterior o un registro confirmado sin objeto no se reenvíe.
- Código local en codex/mob-qa-001, base db3fc68. Paquete local .test/mob-qa-001-retest.zip en TMS con ambos parches. El retest de navegador y servidor es independiente y está pendiente. La cola histórica conserva sus acciones y nunca se usó en estas pruebas.


## Entrega de continuidad para otro corrector ? 2026-12-02T17:37:46.157Z

Usuario autoriza ramas NUEVAS entrega/cierre-qa-20261202 en ambos origin. No se modifican ramas de coordinaci?n ni producto. Entrada vigente: ENTREGA_CIERRE_2026-12-02.md y CIERRE_2026-12-02/estado-verificado.json.

Liquidaciones USD125.50/VES246.75/CRC50000: PAS? retest UI independiente, Historial, desglose/reapertura y SQL; una emisi?n por ruta. Proformas003: PAS? aprobar por rolLiquidador/rechazar por usuario, sin edit, actor/auditor?a/reclamo y reapertura. Alertas008: PAS? loginHTTPreal del rol limitado a un pa?s y campana; anterior l?mite queda resuelto en QAaislado.

Mensaje reparto: RETEST DE ESTADOS PENDIENTE; MISSING conserva fallbackBASE y no representa requisitos faltantes, no modificarlo. Cierre formal: BLOQUEADO; motor p?blico NO APTO64 con5hallazgos a reconciliar (incluye autocoincidencia y archivos de test/local),tracker sin active-intent v?lido y firma humana pendiente. No recalcular motor ni conceder aprobaci?n humana AI-DLC.

Se conserva la evidencia anterior y los fixtures consumidos, incluidos UPDATEleg?timoCRC/autoasignaci?n. La cadena heredada anular403 del reporteHTTP es incorrecta: no se ejecut? esa acci?n; la revisi?nautom?tica rechaz? el helperoriginal y se retir?. No reemitir/reliquidar/reenviar decisiones, no resume/limpieza ni8081. Sin despliegues o cambios compartidos.
