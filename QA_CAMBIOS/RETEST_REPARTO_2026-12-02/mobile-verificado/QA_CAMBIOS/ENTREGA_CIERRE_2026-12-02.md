# CONTINUAR AQUÍ — entrega al siguiente corrector

Fecha: 02/12/2026. Entrega por instrucción expresa del usuario antes de agotar su ventana de uso. Este archivo y CIERRE_2026-12-02/ son el estado vigente de esta ronda; no usar plantillas antiguas como pendientes actuales. Se publica en ramas NUEVAS entrega/cierre-qa-20261202 de ambos origin. No se modifica ninguna rama de coordinación existente.

## Resultado real y trabajo pendiente

| Recorrido | Estado al entregar | Acción siguiente |
|---|---|---|
| Liquidaciones USD/VES/CRC | PASÓ UI independiente, Historial, desglose congelado, reapertura y SQL | No repetir emisiones ni crear versiones nuevas. |
| Proformas TMS-QA-003 | PASÓ aprobar por rol Liquidador y rechazar por usuario asignado, login real, sin edición general, reapertura y SQL | Conservar decisiones y reclamo. No reanular, reaprobar o regenerar. |
| Alertas TMS-QA-008, país | PASÓ login HTTP real del Liquidador restringido: solo licencia de su país; campana concordante | La limitación anterior del perfil restringido quedó resuelta en esta BD QA, no en permisos productivos. |
| Mensaje reparto TMS-QA-006 / EXT-LIQ-03 | RETEST DE ESTADOS INCOMPLETO | Completar requisitos faltantes, error de lectura, vacío real y carga sin inventar bloqueos. |
| Cierre formal | BLOQUEADO por motor normativo y aceptación humana | Resolver/reconciliar hallazgos del motor, seleccionar intent y preparar firma; nunca autoaprobar. |

El revisor separado /root/retest_mobile_independiente ejecutó personalmente los recorridos aprobados. Su sesión agotó créditos antes de completar el retest de reparto y el consolidado nuevo. No atribuir un dictamen final global o aprobación humana que no existe. Los resultados recibidos y los artefactos son verificables.

## Bases y entorno conservado

- TMS probado: 3aa86378f7ec17d3923603f14bf5b7220c318859, origin/dylan-tarifas, worktree local TMS AHORA SI/.test/cierre-20261202. Incluye la corrección de decisiones dinámicas de Proformas. No usar el runtime antiguo cf700b94 para certificar TMS-QA-003.
- Mobile publicado: 8d61f8a9e460fb5fe761c5b24ed0972e89bd963a, PR borrador https://github.com/DylanOLO5/TRACKING_TMS/pull/7 hacia main. TMS conserva su PR #52. No hay merge/despliegue acreditado por esta entrega.
- Nuevo contenedor exclusivo qa-cierre-20261202, ID 3f2cf72c6a9fef352d06e23c7394f5ea30fce6ff4c4867d1161c16998751d006, owner cierre-20261202. BD qa_cierre, binding 127.0.0.1:15437.
- Web http://localhost:3007; API TMS 4111; API Mobile 4112. PIDs conservados al último inventario: web24556, APIs5828. Verificar otra vez PID/commandline y contenedor antes de operar.
- Manifiestos locales: TMS AHORA SI/QA_CAMBIOS/cierre-20261202/{environment,fixture,tarifas-fixture,closure-fixture}.json. El campo base_backend del primer fixture heredó una constante del preparador: la versión real es el Git HEAD anterior, declarada en preparation.json y closure-fixture.json.
- Credenciales QA SOLO en WORKSPACE/.test/cierre-20261202/qa-access.local.json; no se publican. browser.mjs y probe_scope_safe.py las consumen internamente. No imprimirlas ni copiar .env compartidos.

Antes de usar el entorno, qa_env.identity/connect valida ID, owner, binding y nombre real de BD. No asumir que sigue disponible por tener un manifiesto. Los servicios previos y 8081 se conservaron.

## Evidencia aprobada e invariantes

Emisiones UI nuevas, una por ruta y sin superseded_by:

| Moneda | Total | Liquidación | Ruta |
|---|---:|---|---|
| USD | 125.50 | stl_mx68c7ai_fmbha0 / LIQ-QU-001 | 0ebfb1f9-06c5-5a47-9e66-cebe38b45184 |
| VES | 246.75 | stl_mx68di4t_4eo284 / LIQ-QV-001 | a618197c-2b72-5170-abc4-1ed45d491026 |
| CRC | 50000.00 | stl_mx68dlzp_bcwt51 / LIQ-QC-001 | 7bb85bbe-c59b-5897-abbb-6819d9148426 |

Una guía/pedido y una casa por liquidación; orders y allocation persistidos, suma exacta del reparto y moneda correctas. Carriles CLI quedaron sin emitir. VES es país QA QV, NO Venezuela; preservar VE/DVE→USD y no introducir conversiones.

Proformas: QA-CIERRE-003-APPROVE terminó Aprobado; QA-CIERRE-003-REJECT terminó Borrador con fase rechazada y reclamo abierto. Actor qa-cierre-liquidador@example.invalid, rol Liquidador, permiso view sin edit. Una auditoría de decisión por caso. Las fases previas sintéticas aprobadas no cambiaron. Login/negativos reales: sin JWT401; fuera de turno403; no asignado403; país ajeno404.

ATENCIÓN: reviewer-scope-http.json contiene en checks la cadena heredada incorrecta «anular403». Esa llamada fue retirada y NO se ejecutó. Las operaciones efectivas están en negative_decisions. Auto-review rechazó el primer helper porque contenía anular aunque esperara403; el original se conserva local, la variante segura publicada no llama anulación. No intentar eludir esa prohibición.

La emisión CRC creó legítimamente un UPDATE de auditoría en QA-CIERRE-003-NOT-TURN: actor administrador/SuperAdministrador, motivo «Liquidación agregada automáticamente», after.added=['LIQ-QC-001']. No es una decisión del intento403. final_proof.py exige exactamente ese evento y mantiene fase pendiente, sin decided_by/decided_at y sin approve/reject; otros negativos no tienen auditoría. No eliminar este vínculo o su historial.

Evidencia local .test/cierre-20261202/: reviewer-usd-report.json; reviewer-ves-crc-report.json; reviewer-proformas-decisions4-report.json y capturas; reviewer-proformas-reopen-report.json; reviewer-rejected-reopen-report.json; reviewer-scope-http.json; reviewer-final-proof.json. Este último terminó0 después de corregir la expectativa excesiva de auditoría vacía. Los fallos previos de selectores/encoding se conservaron y no son defectos de producto confirmados.

Pruebas actuales sobre base publicada: 4 suites/46 frontend focales,57 backend Proformas y TypeScript, salidas0. Primer comando Vitest rechazó minWorkers; repetir sin esa opción produjo46 reales. No se suman como pruebas ejecutadas los comandos que fallaron antes de arrancar. Rondas anteriores independientes 003/004/V2/recaptura/503/modal y25contrato/11alertas/4consumidores siguen en DICTAMEN_FINAL_INDEPENDIENTE_2026-12-02.md.

## Pendiente 1 — retest del mensaje de reparto

Código responsable: src/pages/liquidaciones/components/CalculationSidebar.tsx, src/components/tarifas/breakdown/AllocationBlock.tsx y src/lib/tarifas/tripSettlement.ts. Regresiones focales ya verdes; falta completar la prueba independiente de estados UI.

El fixture MISSING 8a28d77f-36a5-528b-9b39-39bb20e2f43c NO reproduce requisitos faltantes: conserva una regla BASE por país y la UI calculó125.50 con reparto válido y emisión habilitada. No se emitió. Conservarlo sin modificar y crear OTRO fixture exclusivo, primero confirmando en calculateTrip que produce blockingIssues; no asumir que flat_rate_amount=null necesariamente bloquea. Revisar carrierBaseForCarrier y reglas de fallback en la versión realmente servida.

EMPTY 52de1d8d-ed74-5102-a82e-d0d13e6aba79 no tiene pedidos/guías. La ausencia de pedidos no implica por sí sola un bloqueo de emisión en el contrato actual; no inventar uno. Comprobar mensaje de vacío real sin pulsar Emitir.

El arnés de carga esperó un texto específico antes de que existiera la sidebar: timeout30s en reviewer-reparto-delay-report.json. En la carga inicial puede mostrarse skeleton global. Verificar petición retenida en ese contexto, ausencia del falso vacío, y que al terminar tabla/listado/reparto coincidan en1pedido. No exigir texto fuera de su lifecycle ni atribuir defecto de asociaciones al0→1 de carga. Error de lectura debe distinguirse de vacío real; simular solo en contexto QA propio, conservar respuesta/URL y restaurar rutas del navegador.

## Pendiente 2 — cierre normativo y humano

Usuario confirmó «Internet, con login». Se ejecutó el motor existente sobre la base exacta con --exposicion publica --alcance estandares --idioma es. Resultado ORIGINAL: NO APTO PARA QA,64%, salida1; cinco críticosR1/R3/R6/P2/P3. No se modificó ni recalculó puntuación. Resumen íntegro de hallazgos sin valores secretos en CIERRE_2026-12-02/certificacion-publica.json; reportes originales JSON/MD/HTML en .test/cierre-20261202/certificacion-publica/.

Triage confirmado, sin resolver el motor:

- R1 señala continue_token en .claude/.kiro/tools/aidlc-directive.ts y secretos artificiales de tests JWT en backend/mobile/tests/test_auth.py y backend/tests/test_realtime.py. No hay fuga real confirmada por esas referencias. No imprimir valores ni borrar pruebas de seguridad para ocultarlos.
- R3 señala GET /api/tarifas-mail/google/callback con AuthorizationType:NONE. El callback es intencionalmente público y app.py llama google_oauth.verify_state firmado. Verificar esa frontera y sus regresiones; añadir JWT ciegamente rompería OAuth. No debilitar otras rutas privadas.
- R6/P3 señalan ws-local.mjs, servidor de demo local; comprobar qué artefacto se despliega realmente antes de atribuir CORS productivo. No modificar permisos/proveedores para silenciar el motor.
- P2 coincide con la propia cadena de error COOKIE_SECURE=false del verificador scripts/verificacion/verificadores/seguridad.js:141; la búsqueda delimitada detectó esa autocoincidencia. Corregir la clasificación en la capa responsable con regresiones, sin simplemente quitar controles o cambiar el score a mano.

El linter incremental de7rutas terminó0, sin HARD-STOP; aviso heurísticoR2 en backend/local/serve.py, donde la inspección no encontró SQL ejecutable. No sustituye al motor ni cierra la certificación.

check_drift.py terminó1: tres intents válidos en default sin active-intent. No editar índices/cursor ni adivinar qué intent cerrar. Responsable del flujo debe seleccionar el intent correcto. QA_GATE exige sign-off humano de desarrollo y funcional: preparar acta verificable solo después de resolver criterios/HARD-STOP. No marcar✅, no conceder aprobación humana AI-DLC y no autorizar despliegue.

## Cómo continuar sin perder evidencia

En ESTA máquina usar los helpers existentes bajo .test/cierre-20261202 y QA_CAMBIOS/cierre-20261202. No repetir seeders, prepare_database, emisiones o decisiones consumidas. final_proof.py es READ ONLY y valida el estado final conocido; hacerlo fallar no autoriza cambiar datos para acomodarlo.

CIERRE_2026-12-02/soporte/qa contiene fuentes íntegras de los preparadores y esquema sin filas. soporte/cli contiene browser.mjs, probe_scope_safe.py y final_proof.py. Para reproducir en otra copia NUEVA, materializarlos respectivamente en TMS/QA_CAMBIOS/cierre-20261202 y WORKSPACE/.test/cierre-20261202 conservando nivel de directorios. Crear worktree de TMS en TMS/.test/cierre-20261202 desde3aa, instalar/reutilizar dependencias sin actualizar, verificar Docker/puertos/libre/owner, y solo entonces crear otro destino QA exclusivo con namespace, nombre y puertos propios. No copiar environment.json o credenciales de esta corrida. No usar resume ni borrar destinos existentes.

Prohibiciones vigentes: 8081 y cola histórica intocables; no datos/roles/permisos/credenciales/triggers reales, migraciones compartidas, limpieza histórica, pagos, correos, despliegues o Android físico. TMS-QA-001 pospuesto;002 conserva historial;005 conserva lote histórico. No reabrir esos asuntos por una plantilla anterior. Conservar contenedores, perfiles, archivos y auditorías. Jean sigue siendo responsable de desplegar.

## Prompt para el siguiente corrector

Continúa desde origin/entrega/cierre-qa-20261202 de TMS y Mobile. Lee este handoff y estado-verificado.json antes de operar. Conserva lo aprobado: tres monedas, decisionesLiquidador y filtroHTTPporpaís ya pasaron. Completa únicamente el retest de estados de reparto con un fixture NUEVO realmente bloqueante; después resuelve la clasificación normativa en su capa responsable sin skips/bypass ni cambios manuales del dictamen. Consulta Graphify existente y confirma código actual. No regeneres grafos. Preserva índices y árboles sucios y usa aislamiento. Ejecuta pruebas, actualiza ESTADO_AGENTE y entrega acta de cierre para aceptación humana, con dependencias explícitas si el gate sigue bloqueado. No repitas emisiones/decisiones/seeders ni operes8081. No atribuyas aprobaciones a sesiones sin informe recibido. No hagas merge o despliegue.
