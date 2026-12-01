# PREPARACION_UI — entorno integrado R02

Fecha UTC 2026-12-01T14:04:39.664Z. Preparación del corrector; QA CLI contrasta persistencia y otra sesión hace retest independiente. Estado: PREPARADO, recorridos de negocio UI todavía no aprobados. No sustituye informes recibidos ni autoriza aprobación AI-DLC.

## Destino, versión e identidad

- Web http://localhost:3005/liquidaciones; API TMS real http://127.0.0.1:4105.
- Mobile http://localhost:8085; API real http://127.0.0.1:4106. Recaptura usa http://127.0.0.1:8085 para otra outbox/origen.
- PostgreSQL 17/PostGIS exclusivo en 127.0.0.1:15435; BD qa_r02_v2; contenedor qa-corrector-r02-20261201, ID 6f2c1dfceaa8326d7102916f461947ae18e16589f0256aa592e59615bdc76f00, etiqueta qa.owner=corrector-r02-20261201. No usa --rm ni transacción revertida: los datos persisten.
- Una organización sintética a454966f-cb0b-546e-99ca-52c9d6d19afa. Manifiestos environment.json, fixture.json, preparation-verified.json, tarifas-fixture.json, recapture-fixture.json y environment-runtime.json bajo corrector-r02-20261201/.
- Backend completo recibido cf700b94c38400e43f770478bfd8066a1d651256 más overlays declarados. Web base local 2f47c067 con cambios ajenos conservados y corrección de reparto; Mobile db3fc68 más acumulado y cambios nuevos. No son ramas publicadas. Hashes y bundle real en manifests/frontends-probe.json.
- Login real comprobado, con usuarios QA previstos de roles existentes: qa-v2-admin@example.invalid y qa-v2-driver@example.invalid; recaptura qa-r02-recapture@example.invalid. Contraseña solo en .test/corrector-r02-20261201/qa-access.local.json. No publicarla. No se modifican permisos de roles.

Las copias nuevas cargaron login, Liquidaciones y colección V2 en navegador automatizado; worker SQLite 200 y 0 pageerror. No acredita el recorrido visual completo. Se corrigió el aislamiento de dependencias: expo-sqlite necesita ruta física propia; una junction completa a otra copia produjo worker 404. Una instalación propia desde lockfile evita ese problema.

## TMS-QA-006 — emisión, desglose, Historial y monedas

Carriles UI exclusivos, sin emitir al entregar:

| Moneda | Total esperado | País QA | Ruta UI | Guía UI |
|---|---|---|---|---|
| USD | 125.50 | 1dae9d56-f1d5-5ae1-be48-0a3cb4c60648 | e8d44d8d-3c13-51a0-9d44-fda2bec8cb88 | 684e521c-992e-5209-baf4-552319e7a7df |
| VES | 246.75 | 44bcc1a4-8f49-5393-bdcc-23b567fa28aa | 90a45a41-092a-5fda-9394-4bba10a9447f | 519923d8-9883-5a2d-a13a-00450503cd89 |
| CRC | 50000.00 | c1a2e8d3-1b10-53a0-aec5-88290d893fd0 | 5c9ecc8c-4276-50ba-893d-c1a8b6471831 | 1f3401f5-e425-55cc-8b40-8f72daf263b3 |

Cada viaje tiene pedido/línea, guía entregada, zona, transportista tercero FIXED con monto, perfil activo, regla BASE, redondeo y política de margen completos. Son países QA QU/QV/QC; no alteran VE/USD ni históricos VES. Pedido por valor 100000, una casa comercial: reparto completo del total a esa casa. Otros IDs íntegros en tarifas-fixture.json.

CLI ya emitió en tres carriles CLI distintos: USD 125.50, VES 246.75 y CRC 50000.00. Por HTTP real calculó, emitió una vez, rechazó duplicado, leyó historial y reabrió el mismo registro. Tres pruebas, salida 0, tarifas-http-results.json. No consumir esos carriles para el primer recorrido UI ni confundirlos con sus gemelos UI.

Pasos permitidos: elegir país QA, buscar QA-R02-USD-UI/VES-UI/CRC-UI; abrir modal, contrastar pedido y reparto, emitir una sola vez, abrir Historial y reabrir. Sin reliquidar, anular, pagar, crear proforma ni enviar correo. El administrador QA no certifica la autorización real Liquidador.

CLI después: consultar tbl_tarifas_settlements por cada trip_id UI: exactamente una vigente, moneda/total esperados, orders/allocation/trace conservados; volver a leer por id y comprobar Historial. Antes había cero, comprobado en preparation-verified.json. verify_preparation.py es un check de ESTADO INICIAL: después de emitir, que rechace el cero esperado es correcto; usar las consultas por ID para el resultado final. Nunca modificar fixtures históricos para desbloquearlos.

## MOB-QA-003/004 — artículos, saldo y 409/outbox nueva

Ruta 172afeb3-b56d-4ad2-ab9a-5b9b87fda5f8; parada delivery 5c9a434c-f654-450d-b50a-4138447d2379; pedido db3f1bc1-5e70-55ef-8d95-5ed3b99ac8d1. URL http://localhost:8085/parada/5c9a434c-f654-450d-b50a-4138447d2379?trip=172afeb3-b56d-4ad2-ab9a-5b9b87fda5f8. Usuario QA driver. API sirvió kind=route, phase=por_salir; iniciar ruta por la UI cuando lo requiera.

Catálogo inicial real comprobado:

| Código | order_item_id | Pedido | Saldo |
|---|---|---|---|
| QA-SKU | 7956d171-f2a1-557f-a401-0a50dee70c72 | 2 | 1 |
| QA-AGOTADO | 6686c321-dd5a-5795-b70e-00815af2e0b9 | 1 | 0 |
| QA-RECUPERACION | 4c4d33ee-d168-5a7f-bf79-9f7176bd3601 | 3 | 3 |
| QA-D1 / QA-D2 | ver http-probe.json | 2 cada uno | 2 cada uno |

D1/D2 comparten nombre QA Duplicado para la prueba ambigua. El agotado está reservado por solicitud QA 9256e3c9-c419-53c8-8e64-553450ebcea3. No retirar esa historia por fila.

1. Abrir formulario nuevo; búsqueda inexistente/ambigua no habilita envío; código único conserva order_item_id; agotado deshabilitado.
2. Seleccionar QA-SKU cantidad 1 y mantener borrador abierto. CLI registra saldo/IDs; todavía NO ejecutar reserva.
3. Solo al recibir LISTO de esa sesión, CLI ejecuta backend/.venv/Scripts/python.exe QA_CAMBIOS/corrector-r02-20261201/balance_fixture.py reserve. Destino/organización comprobados; crea una solicitud idempotente para reservar la unidad restante. No está activada al entregar. Guardar balance-reserved.json.
4. Si el catálogo se refresca antes de enviar, debe bloquear preventivamente. Para la variante 409, coordinar catálogo obsoleto y outbox nueva: registro de foto sintética y devolución con client_id estable, sin otro refetch previo. Si la UI ya bloquea por saldo actualizado, no manipular estado para fingir un 409: preparar otra secuencia propia y documentar.
5. Al rechazo 409, mensaje útil y sin Reintentar incorrecto; conservar IDs y cotejar ausencia de devolución insertada. La evidencia confirmada propia puede existir antes del rechazo: no es un duplicado de devolución. Recuperación: abrir otro borrador sobre QA-RECUPERACION libre, una unidad, con IDs nuevos exclusivos; no transformar la operación rechazada en otra línea con el mismo client_id.

CLI contrasta tbl_returns por guía/order_item_id y eventos/client_id; rejected no debe insertar devolución; accepted debe persistir una sola; replay conserva IDs. Registrar la outbox de ese origen antes/después. No hay ejecución UI ni 409 desde su outbox atribuidos a esta sesión: es preparación real, no cierre. Los tests/HTTP históricos conservan su alcance.

## TMS-QA-004 / MOB-QA-002 — V2 hasta recepción

Misma ruta/pedido que artículos, para la cadena integrada. Ejecutar en serie, sin dos sesiones escribiendo el mismo fixture. Solicitud fecc9e6a-dca3-5e43-9a5a-98d3ed7c3a13; snapshot capacity_complete, una asignación d5f9c012-00e7-44e9-89ca-5cf9d039b2c6; intento 4a9bafa7-4103-4ef0-9038-5ad08f8ceee4; guía collection dbcc9912-64d6-48ab-92bc-51f1c27d5aa6. Asignación actual executing y vinculada a ruta/guía, comprobada en preparation-verified.json; el snapshot de fixture.json se obtuvo antes de iniciar y no reemplaza esa lectura posterior.

El plan base es sintético y la asignación collection se ejecutó con el planificador real de recolectas; no se ejecutó el optimizador completo.

Estado inicial: dos guías pendientes, 0 collection_results, 0 devoluciones físicas y 0 evidencias. El bloqueo de liquidación previo fue comprobado. La solicitud reservó una unidad QA-SKU. Navegador vio Recolección y destinatario en la misma BD real.

Pasos: iniciar ruta propia; completar entrega/collection V2, cantidades/motivos y fotos/firma sintéticas; recargar y volver a entrar (sesión web en memoria por contrato), comprobar IDs; entregar mercancía a almacén; recepción administrativa en http://localhost:3005/devoluciones; verificar bloqueo hasta recibir todas las devoluciones propias y liberación final. Evidencia synthetic-qa.png; firma ficticia. Ubicación de prueba, si la UI la exige: 9.93,-84.08 en perfil QA con sensores simulados coordinados; no usar GPS físico ni ampliar permisos de roles. No afirmar probado ese tramo por los handlers.

Almacén físico y recepción administrativa son etapas distintas. CLI lee tbl_return_collection_results por attempt_id, tbl_returns y su status/received_quantity, guía/ruta y bloqueo returns_gate antes/después. Repetir entrega/recepción debe devolver los mismos IDs y no duplicar resultados. Si el carril 003/004 crea una devolución, también debe recibirse antes de liberar. No modificar snapshots, triggers ni asignaciones históricas.

Las evidencias usan el adaptador LOCAL existente de subida HMAC y archivos, con confirmación/SQL reales. No hay S3 real. La foto administrativa es accesoria y su URL firmada puede ser None sin bucket; no se debilita el consumidor para aparentar S3. Si QA exige previsualización S3 desplegada, es dependencia de entorno/Jean, no autorizada aquí.

## Recaptura, prohibiciones y conservación

Recaptura tiene otro usuario/ruta y origen 127.0.0.1:8085; ver Mobile ENTREGA_CORRECTOR_03_RECAPTURA_2026-12-01.md. No mezcla su cola con V2. El lote histórico 8081 permanece protegido.

Prohibido datos compartidos, migraciones compartidas, permisos, credenciales reales, triggers, proformas/correos/pagos, Android físico, commit/push y despliegue. Jean conserva TMS-QA-001/002/003/005 históricos.

Conservar por defecto el contenedor, archivos sintéticos, manifiestos e historia. Para detener, verificar primero ID/qa.owner y PID/command line de environment-runtime.json; detener solo los procesos propios y, si procede, docker stop del contenedor identificado. Eso conserva BD. No ejecutar rm/drop ni helpers históricos, --resume o limpiezas por prefijo. El fallo inicial de initdb dejó qa_r02 parcial conservada; qa_r02_v2 es el único destino activo. Retiro definitivo requiere informe y decisión del propietario, no borrar historial por filas.

Reproducción completa desde snapshots y comandos en corrector-r02-20261201/README_REPRODUCIR.md. Todos los IDs son QA locales y no acreditan registros compartidos.
