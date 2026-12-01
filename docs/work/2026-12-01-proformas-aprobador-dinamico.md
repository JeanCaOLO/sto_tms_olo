# TMS-QA-003: autorización del aprobador dinámico

Registro UTC: 2026-12-01T20:20:31Z. Prioridad P2. Propietario del código: corrector TMS. Estado: CORREGIDO EN CANDIDATA, pendiente de retest independiente. Base exacta: dylan-tarifas 3355582ec7a5738fafd57178bb3a46d32abb2e6f, PR #52 hacia main. La política del aprobador quedó confirmada por el usuario; ya no se espera una decisión de Jean sobre quién debe poder decidir su fase.

## Causa y comportamiento

El frontend mostraba Aprobar/Rechazar según la asignación y el turno, independientemente de canEdit. El backend exigía edit en tarifas.proformas antes de consultar esas reglas. Así, un Liquidador con view, correctamente asignado a fase 2, recibía 403. La regresión reprodujo el fallo antes de editar producto: 11 fallos, 8 aprobadas, 38 no seleccionadas; salida 1.

La operación decide en backend/tarifas/src/proformas_api.py ahora permite que approve/reject llegue a la validación de fase con acceso view al módulo. Conserva compatibilidad con quien ya tenía edit. La asignación dinámica no concede edición general: _load verifica país/empresa y _plan verifica el rol o usuario y el turno, antes y después del bloqueo de la proforma. Anular, omitir, reenviar, apelar, reiniciar, envío y API genérica conservan sus permisos y reglas previos. Las decisiones siguen escribiendo fase, estado, liquidaciones, reclamo y auditoría en transacción.

No se cambian tablas de permisos, roles compartidos, plantillas ni snapshots de proformas históricas. El acceso de lectura al módulo continúa siendo requisito de navegación/consulta; esta corrección no concede visibilidad nueva por sí sola. Aprobar una fase no habilita otra fase, otro país o empresa, ni sustituye al aprobador configurado.

## Regresiones y resultados

- Backend: 195 aprobadas, salida 0. Comando: `python -m pytest backend/tests/test_tarifas.py backend/tests/test_tarifas_proformas.py backend/tests/test_tarifas_proforma_content.py backend/tests/test_permissions_cache.py backend/tests/test_permissions.py -q -p no:cacheprovider`.
- Incluye 19 casos nuevos en test_tarifas_proformas.py: Liquidador y Auditor; asignación por rol y usuario; aprobar/rechazar con view sin edit; restricciones de gestión, turno, otro usuario, país/empresa y reasignación tras bloqueo.
- Frontend: 64 pruebas de Proformas y flujo, 15 archivos, salida 0. Comando: `node node_modules/vitest/vitest.mjs run src/pages/proformas src/lib/tarifas/proformas/__tests__/proformaWorkflow.test.ts src/lib/tarifas/proformas/__tests__/pendingForActor.test.ts`.
- Nueva DecisionPanel.test.tsx verifica botones sin edición, asignación por usuario, falta de turno y que edición general no permita aprobar fases ajenas. Se reutiliza el componente existente sin modificar su comportamiento.
- TypeScript y ESLint salida 0. La nueva prueba recibió el campo settlements requerido por ProformaDetail tras el primer control de tipos; se repitieron tipos/lint y sus cuatro casos con salida 0. Un intento de suite backend usó un nombre inexistente; se corrigió al archivo test_permissions_cache.py. Ningún fallo se convirtió en skip.

## HTTP y PostgreSQL reales aislados

Probe local con el esquema existente en qa_r02_v2, contenedor QA owner/ID/binding comprobados antes de conectar. Sin .env compartidos, servicios históricos o datos reales. Servidor HTTP candidato efímero en 127.0.0.1:50760, detenido al terminar. JWT validado por el authorizer real; usuario y rol QA nuevos con únicamente view y un país permitido. No se añadieron credenciales de login a ese usuario.

Marcador QA003-7381a06312. Proformas exclusivas QA003-7381a06312-approve y QA003-7381a06312-reject. Rol 92388e4a-bb55-4917-a93b-1015855d6d5e; usuario 7df21e93-5036-4a0f-a2ea-5983d108b320. Ambas tenían fase 1 aprobada y fase 2 por rol o por usuario respectivamente. No contienen liquidaciones de negocio; la sincronización de liquidaciones está cubierta por regresiones backend.

Resultados, salida 0: sin JWT 401; anular sin edit 403; aprobar y rechazar 200; estado/actor persistidos, fase previa conservada, una entrada de auditoría por decisión y un reclamo al rechazar. Repetir cada decisión devolvió 403 sin duplicar auditoría ni reclamo. SQL confirmó que el rol QA solo tenía view. Se conservan exclusivamente las filas QA nuevas; no hay limpieza automática ni triggers desactivados. El módulo tarifas.proformas no estaba en los metadatos de este contenedor aislado y se añadió allí para la FK del permiso QA; no se modificó configuración compartida.

Script/reporte locales fuera de Git: WORKSPACE/.test/corrector-qa003-20261201/tms-qa003-http.py y .json. No reejecutar como preparación UI: crea otra corrida QA y consume sus propias fases. Las filas conservadas son evidencia final, no fixtures pendientes de aprobación. No se publican credenciales, tokens, logs, capturas ni fixtures.

## Retest y dependencias

QA independiente debe usar un backend con esta corrección y proformas nuevas aisladas. Preparar identidad de solo lectura para Proformas, con país definido, y fase asignada a su rol o usuario; comprobar por UI aprobación y rechazo con motivo. CLI debe verificar estado, actor, auditoría, reclamo y ausencia de duplicados. Contrastar que otro usuario/fase/país/empresa se rechaza y que gestión/envío siguen requiriendo sus permisos. El servidor efímero del probe ya está detenido y el usuario sin credenciales no se entrega como sesión UI lista.

La política está resuelta; el retest independiente y cualquier despliegue autorizado por Jean siguen pendientes. No usar la proforma histórica ni la cola 8081. TMS-QA-001: decisión pospuesta; 002: conservar historia y probar aislado; 005: conservar lote y validar primero recaptura en cola nueva. Sin aprobación humana AI-DLC, migraciones compartidas ni despliegues.
