# Unificación de correcciones R02 para revisión

## Alcance y base

Por instrucción del usuario se publica una sola candidata `dylan-tarifas` hacia `main`, sin merge de aprobación ni despliegue. Se trabajó en un worktree aislado; el árbol local, su índice y la rama local `josef` se conservaron.

Base remota verificada: `main` en `0da565de6782212e3187c4e4eb9cf81c9365a6c0`. Origen de la candidata: `dylan-tarifas` en `210316a1a2ab458f3ef8018a5ef96be9b69a3ecb`, combinado con main antes de aplicar las correcciones locales por ruta y mediante combinación de tres vías. No se trasladó ningún commit local de `josef`: todos sus commits ya son ancestros de main. No se publicaron configuraciones personales, archivos de entorno, permisos, infraestructura ni cambios de TRACKING_TMS.

## Correcciones ya integradas en el destino

- PR #50, `4e19213488abaae0fb23699977371b75ce927ce2`: un único saldo en la moneda operativa del país, sin conversión; Venezuela usa USD. Incluye regresiones en settlementInput, liquidación de punta a punta, autoAssign y Proformas backend. Main contiene este cambio mediante `89edda8a`.
- PR #51, inicio V2 `e67124d4` y recuperación de evidencias `1b322c38`: main contiene el PR mediante `cf700b94`. UNFINISHED_ROUTE_SQL consulta la vista que expone route_id y conserva cantidad positiva sin evento de entrega. No se duplica ni revierte esta corrección.
- GitHub confirmó ambos PRs cerrados y fusionados el 30/11/2026. No había PRs abiertos que cerrar al iniciar la unificación.

## Correcciones pendientes incluidas

- TMS-QA-006/EXT-LIQ-03: distingue carga, fallo de lectura, requisitos faltantes y vacío real en el reparto. Conserva bloqueos de emisión y asociaciones.
- Liquidaciones: restablece las columnas guardadas al alternar vista simple/extendida, presentación adaptable y nombres accesibles de acciones/estado. Mantiene moneda operativa y totales del destino.
- Saldo 409: backend devuelve RETURN_BALANCE_EXCEEDED; el cliente invalida el intento agotado solo para ese código. Otros 409 conservan su tratamiento e identidad. Pruebas de API, formulario y backend incluidas.
- Alertas: integra ROUTES en el servidor local privado; conserva autorización, filtros por país/permiso y digest fuera de HTTP.
- TMS-QA-008: contrato web/mobile ejecutable sin skips; constantes leídas por AST sin ejecutar código, extensión photo_return explícita.
- Regresiones de elegibilidad relacional de orígenes y firma de evidencias; no cambian los criterios de producto. tzdata se limita al entorno de desarrollo Windows.

No se incluyó la modificación local de db-connectivity: corresponde a otra verificación de conectividad y no es dependencia de estas correcciones. Graphify y sus cachés quedan fuera. Algunos fuentes históricos tenían finales de línea CRLF en el objeto Git; el staging aplica los atributos vigentes del repositorio. La revisión funcional puede consultarse con `git diff -w main...dylan-tarifas`.

## Verificación sobre la candidata consolidada

Todos los siguientes comandos terminaron con salida 0:

- Vitest, 213 pruebas aprobadas, 0 fallos: `node node_modules/vitest/vitest.mjs run src/lib/tarifas/__tests__/settlementInput.test.ts src/lib/tarifas/__tests__/format.test.ts src/lib/tarifas/__tests__/liquidacionDePuntaAPunta.test.ts src/lib/tarifas/proformas/__tests__/autoAssign.test.ts src/pages/liquidaciones src/components/tarifas/CalcBreakdownPanel.test.tsx src/lib/tarifas/__tests__/tripSettlement.base.test.ts src/lib/tarifas/__tests__/tripOrders.test.ts src/pages/mis-devoluciones/api/solicitudesApi.test.ts src/pages/mis-devoluciones/page.test.tsx src/pages/togglesConAriaPressed.test.ts`.
- Backend, 189 aprobadas: `python -m pytest backend/tests/test_local_alerts.py backend/tests/test_alerts.py backend/tests/test_return_request_origin.py backend/tests/test_return_origins_relational.py backend/tests/test_returns.py backend/tests/test_tarifas_proforma_content.py backend/tests/test_tarifas_proformas.py -q -p no:cacheprovider`.
- Backend móvil, 48 aprobadas: `python -m pytest backend/mobile/tests/test_start_trip.py backend/mobile/tests/test_collections.py backend/mobile/tests/test_web_contract.py backend/mobile/tests/test_dev_evidence.py -q -ra -p no:cacheprovider`. Incluye 25 comprobaciones del contrato sin skips.
- `node node_modules/typescript/bin/tsc --noEmit --project tsconfig.app.json`.
- ESLint sobre los 16 archivos TypeScript/TSX afectados, con `--max-warnings 0`.
- Comprobación adicional PostgreSQL QA local: la consulta candidata completa resuelve tablas/vista/columnas reales sin 42703 dentro de `SET TRANSACTION READ ONLY`, con UUID cero y sin devolver datos de negocio. CTEs sintéticas en el mismo PostgreSQL verificaron: mercancía pendiente bloquea; cantidad cero libera; mercancía entregada libera; guía pendiente bloquea; plan completado no bloquea. Sin INSERT/UPDATE/DELETE ni consumo de fixtures UI.

Los primeros intentos fallidos fueron del arnés: una ruta de suite inexistente, un import relativo al ejecutar logic.py suelto y un parche minimizado sin blobs completos. Se corrigieron y repitieron. El parche completo aplicó limpiamente mediante tres vías. No se introdujeron skips para alcanzar estos resultados.

Revisión estática adicional del diff de 26 archivos backend/src: sin hallazgos confirmados. El revisor no repitió las pruebas ni otorgó aceptación QA; las ejecuciones anteriores corresponden al agente corrector.

## Artefactos y dependencias externas

El paquete reproducible QA con fuentes duplicadas, ZIPs, logs, capturas y fixtures queda conservado en el commit publicado `210316a1a2ab458f3ef8018a5ef96be9b69a3ecb`, ruta QA_CAMBIOS/corrector-r02-20261201. Se excluye del árbol final de esta candidata para que no entre en el diff del PR de producto. Los informes de coordinación/extensión se mantienen. El SQL operativo de limpieza de TMS-QA-001 sigue en su entrega QA histórica, pendiente de Jean; no se traslada a código ni se ejecuta.

LISTO PARA RETEST independiente. Faltan recorridos UI de reparto, emisión/desglose/Historial/reapertura, conflicto 409 desde outbox nueva, V2 hasta almacén/recepción/bloqueo-liberación, recaptura y alertas. HTTP, SQL y pruebas propias no son aprobación independiente. No se concede aprobación humana AI-DLC.

Dependencias de Jean: residuo compartido TMS-QA-001, retención inmutable TMS-QA-002, autorización real Liquidador TMS-QA-003 y destino del lote histórico TMS-QA-005. Drift AI-DLC sigue bloqueado por tres intents sin cursor activo válido; no se alteraron índices ni gates. No hubo migraciones compartidas, despliegues, cambios de permisos/credenciales ni interacción con localhost:8081 y su cola histórica.
