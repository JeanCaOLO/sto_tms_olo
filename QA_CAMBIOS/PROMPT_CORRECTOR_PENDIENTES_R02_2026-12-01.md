# Continuación del corrector TMS/Mobile — pendientes R02

Continúa como agente corrector sobre la entrega R02 publicada en TMS `origin/dylan-tarifas` y Mobile `origin/QA`. Primero verifica los SHA remotos y lee `QA_CAMBIOS/PUBLICACION_R02_2026-12-01.md`. No confundas la publicación de los paquetes con integración del código en la raíz de producto ni con aprobación independiente.

## Lectura y reconciliación

Workspace: `C:\Users\dsosa\Documents\Dylan\OLO\PROYECTO_TMS`. TMS: `TMS AHORA SI`; Mobile: `mobile`; backend móvil activo: `TMS AHORA SI/backend/mobile`.

Lee AGENTS.md aplicables, RTK.md y reglas del repositorio. Después, en ambos proyectos, lee `QA_CAMBIOS/ESTADO_AGENTE.md`, `ENTREGA_CORRECTOR_RONDA_02_RESULTADO_2026-12-01.md`, los informes originales del 30/11, coordinaciones y retests posteriores. Lee las entregas 01/04 de TMS y 02/03 de Mobile, `PREPARACION_UI_INTEGRADA_R02_2026-12-01.md` y ambos `corrector-r02-20261201/README_REPRODUCIR.md`.

Registra acuse real y clasifica cada ID por evidencia: pendiente, implementado sin retest, bloqueado externamente o aprobado independientemente. Consulta remotos en solo lectura y conserva árboles e índices ajenos. Consulta Graphify existente sin regenerarlo y confirma el código vigente.

## Lo ya entregado: reutilizar

- Reparto TMS-QA-006/EXT-LIQ-03: distingue carga, error, requisitos faltantes y vacío real. No hay defecto de asociaciones demostrado.
- MOB-QA-005: GET 200/503/200 atribuible en simulador exclusivo; A-1 conserva dos unidades. Control restaurado. No crear otro inyector ni reactivar la fase histórica.
- MOB-QA-007: foco antes de aria-hidden, contención Tab/Shift+Tab y retorno al disparador; pruebas propias disponibles.
- Recaptura: frontend completo, parche acumulado, bytes durables, reparación atómica de cadena, identidad y vínculos conservados. Backend PR #51 ya recibido, base `cf700b94c38400e43f770478bfd8066a1d651256`; no solicitarlo de nuevo.
- Alertas/contrato: montaje privado, permisos/país, digest no público y photo_return; 25 pruebas de contrato sin skips.
- Backend PostgreSQL aislado y fixtures de monedas, artículos, V2 y recaptura preparados. Tres carriles CLI emitidos; gemelos UI sin emitir al cierre técnico.

Bases de los parches: TMS `2f47c06775bfef382bf6a32b2c3b55c58b6f9525`; Mobile `db3fc6807cfda2ac09e65fa2656adf1fb7cf29a2`. Ambos parches se aplicaron sobre exportaciones limpias sin diferencias normalizando finales de línea. No aplicarlos a ciegas sobre otra versión o acumulado.

## Trabajo que falta

1. Comprobar qué código de las candidatas sigue fuera de la rama de producto. Preparar integración revisable y aislada contra la base vigente, con diff limitado y pruebas pertinentes. No sobrescribir correcciones posteriores ni afirmar que los ZIP ya están integrados.
2. Obtener retest independiente de reparto: carga, error, vacío, requisitos, bloqueos legítimos y reapertura. Conservar fixture y snapshot históricos.
3. Coordinar emisión UI USD/VES/CRC: emisión, desglose, Historial y reapertura sobre carriles UI exclusivos. HTTP/SQL ya comprobados no sustituyen ese recorrido.
4. MOB-QA-003/004: completar 409 mediante outbox nueva, aceptación y replay; preservar IDs y demostrar persistencia y ausencia de duplicados. La reserva controlada NO estaba activada: activarla solo tras LISTO explícito de la sesión UI y verificación del destino.
5. V2: completar recogida collection, evidencias sintéticas, almacén, recepción administrativa y bloqueo/liberación. 003/004 y V2 comparten fixture: ejecutar en serie. Plan base sintético; optimizador completo no probado.
6. Recaptura: completar envío integrado por UI desde el origen exclusivo y comprobar bytes, acción/client_id originales, vínculos e idempotencia. Solo se prepararon y verificaron tres filas fallidas persistentes tras recarga; eso no acredita envío completo.
7. Obtener retest independiente de MOB-QA-005, alertas/TMS-QA-008 y MOB-QA-007. Lector de pantalla permanece aparte. No tratar tabs.update de la extensión como defecto del producto ni ausencia de cantidad visible como defecto sin revisar contrato.
8. Si una prueba revela un defecto reproducible, corregir su causa y entregar evidencia y preparación de QA por ID. Si el producto ya cumple, no añadir código innecesario.

La CLI coordinadora valida contratos, HTTP y persistencia; otra sesión con extensión Chrome realiza inspección visual. Solicita/recibe sus informes; no atribuyas acciones o aprobaciones sin ellos. LISTO PARA RETEST solo pasa a aprobado con informe independiente identificado. No concedas aprobación humana AI-DLC.

## Entorno, conservación y límites

Verifica procesos y owner antes de usar los servicios: web 3005, API TMS 4105, API Mobile 4106, Mobile real 8085; simulación exclusiva 8086/4107. El runtime entregado usaba contenedor `qa-corrector-r02-20261201`, PostgreSQL local 15435, BD `qa_r02_v2`. Conserva `qa_r02` parcial; no ejecutar recovery, seeders, DROP ni --resume sobre el destino preparado.

Las credenciales QA están solo en `.test/corrector-r02-20261201/qa-access.local.json`; no publicarlas. Nunca usar credenciales compartidas para sustituirlas. El almacén de evidencias es local con HMAC/archivos, sin S3 real; preview firmada desplegada requiere entorno de Jean si se exige.

Para cada recorrido, actualiza PREPARACION_UI con URL/base comprobadas, IDs exclusivos, estado inicial, expectativas, acciones permitidas/prohibidas, consultas de persistencia y conservación segura. Revalida el estado: los fixtures pueden haber sido consumidos después de esta entrega.

Protege localhost:8081, su sesión y cola histórica: no abrir, recargar, reintentar, descartar ni borrar almacenamiento. Conserva también 8082/4102 históricos y procesos ajenos. Android físico excluido. No modificar datos reales, permisos, credenciales, triggers, historial inmutable ni aplicar migraciones compartidas. Solo Jean despliega. Este prompt no autoriza nuevos commits ni push de producto.

## Dependencias externas de Jean

- TMS-QA-001: decisión sobre residuo compartido.
- TMS-QA-002: retención compatible con historial inmutable; conservar `tr_return_origin_76`.
- TMS-QA-003: autorización real de Liquidador; un administrador QA no la sustituye.
- TMS-QA-005: destino del lote histórico después de recaptura.

AI-DLC: el último drift terminó 1 por tres intents en default sin active-intent válido. El responsable del flujo debe elegir el intent; no cambiar cursor/tracker ni aprobar gates para ocultarlo.

Entrega por ID: problema, prioridad, propietario, estado, base exacta, reproducción, causa o hipótesis explícita, rutas, diff y archivos nuevos, comandos/códigos, invariantes, criterios/retest y bloqueo con responsable. Conserva los informes originales del coordinador/extensión. Avanza lo independiente sin detener todo por Jean; detente cuando se agote el trabajo corrector autorizado y queden únicamente dependencias externas documentadas.
