# Entrega al corrector — ronda 02 y fase MOB-QA-005

Documento de traslado manual. No consta acuse de recepción, inicio ni finalización del corrector. Este documento complementa SOLICITUD_CORRECTOR_COORDINACION_2026-11-30.md de ambos proyectos, no reemplaza ESTADO_AGENTE ni cambia propietarios. El usuario solicitó commit y push exclusivamente de QA_CAMBIOS tras esta ronda; la restricción general previa de no publicar no bloquea esta autorización específica. No se autoriza publicar producto.

## Evidencia que debe leer primero

1. TMS `QA_CAMBIOS/extensionNavegador/RETEST_EXTENSION_RONDA_02_2026-11-30.md`, copia íntegra también en Mobile.
2. Mobile `QA_CAMBIOS/RESULTADO_MOB_QA_005_503_2026-11-30.md` y tres JSON de evidencias: ACTIVACION, RESULTADO y 200_COMPROBACION. La fase está terminada: **control restaurado y GET 200 comprobado**, no volver a activar por el título histórico FASE_ACTIVA.
3. COORDINACION_QA y SOLICITUD_CORRECTOR_COORDINACION de ambos proyectos, ENTREGA_ALERTAS_Y_CONTRATO TMS, RETEST_CORTOS Mobile y retests del 28/11 y 30/11. Los ZIP con plantillas antiguas no sustituyen estas evidencias.

## Trabajo priorizado y aceptación

### 1. TMS-QA-006 / EXT-LIQ-03 — P3 de corrección, propietario corrector TMS

**Problema confirmado en representación:** con un pedido ya visible, el reparto dice «El viaje no tiene pedidos cargados». Fixture histórico QAFL-20261127-HTTP-590570, ruta 2e345292-5315-4e2b-a37d-d156dc4bf288; solo consulta. Ronda 02 observó tabla 0 durante carga y luego 1 coincidente con listado; no hay divergencia estable ni defecto de asociaciones demostrado.

**Base/rutas comprobadas:** árbol TMS HEAD 2f47c06775bfef382bf6a32b2c3b55c58b6f9525, con cambios ajenos. tripSettlement.ts conserva orders y puede devolver allocation=null por requisitos faltantes; CalculationSidebar.tsx entrega ese valor a AllocationBlock.tsx, que lo interpreta como ausencia de pedidos. Detalle de rutas/líneas en solicitud TMS. La versión exacta del bundle de la extensión no fue acreditada por SHA.

**Corregir:** distinguir cálculo/reparto no disponible, lectura fallida, carga y ausencia real; corregir la capa responsable sin inventar pedidos/importes. No cambiar consultas por la lectura transitoria de cero ni modificar el fixture para desbloquearlo. Preservar total no confiable y emisión deshabilitada cuando faltan zona/forma de cobro.

**Aceptar:** regresión con pedido existente y zona ausente; forma de cobro ausente; viaje vacío; error de lectura; cálculo válido; reapertura y carga. Cinco suites existentes pasaron 33 pruebas en memoria previamente: su verde no sustituye estas combinaciones ni el retest UI independiente.

### 2. MOB-QA-005 — P2 de verificación, propietario corrector Mobile/CLI QA

**Recibido:** A-1 seleccionada antes/durante/después de la fase 503, confirmación visual tras Volver; unidades no visibles. No hubo envío. Error de herramienta `Chrome API tabs.update contains an unsupported property` impidió el cambio de pestaña previsto; no atribuirlo al producto.

**Técnico:** copia temporal db3fc6807cfda2ac09e65fa2656adf1fb7cf29a2 más parche acumulado SHA256 fcb951c58354fcc35bcaaa1cf970fd9a1730c4fde6aa85268611ac99692383b5, no código integrado. useStopItems en src/api/stop-items.ts sigue activo con el modal abierto; loadStopItems absorbe 5xx con caché; src/components/return-form.tsx mantiene la consulta también en details. Hubo dos GET 503 adicionales a probes CLI y dos GET 200 adicionales tras restaurar; logs sin timestamp/cliente, atribución exacta pendiente. Estado APROBADO PARCIAL, sin defecto nuevo confirmado.

**Trabajo:** revisar el flujo de cantidad en esta versión y cómo acreditar sus unidades sin cambiar el borrador ni enviar negocio; no asumir pérdida o cantidad 1 por el número de líneas. Reutilizar pruebas/herramientas existentes para una secuencia atribuible de refetch y conservación. Solo si falta soporte, entregar un disparador/evidencia reproducibles compatibles con la extensión; no hace falta otra inyección, mock-control.json ya funcionó. La CLI no programará ese soporte. No convertir una limitación del visor en requisito de interfaz nuevo sin validar el contrato.

**Aceptar:** misma selección y cantidades antes/después de 5xx y recuperación 200, petición atribuible a la misma sesión, sin enqueue ni duplicados; conservar agotados deshabilitados y distinguir 422 de error reintentable. Cache fallback puede no mostrar banner. Retest independiente antes de cambiar estado; mock sigue sin aprobar integración real.

### 3. TMS-QA-006 emisión y monedas — P2 de preparación, propietario corrector TMS

Entregar preparación persistente aislada, real y reproducible de backend web/tarifas y BD, con viaje/guía/pedido, base tarifaria completa, usuarios QA previstos y dataset USD/VES/CRC. No usar el fixture histórico bloqueado, mocks de modal ni test Aurora transaccional compartido como preparación UI. Entregar IDs, importes/cálculo esperado, identidad de BD, URLs/base, conservación/retiro existentes. CLI valida y extensión emite una sola vez, consulta desglose/Historial y reabre; CLI comprueba registro único, cálculos y persistencia. No aplicar migraciones compartidas.

### 4. MOB-QA-003/004 integrados y 409 — P2 de preparación, propietario corrector Mobile/backend TMS

Entregar backend y BD aislados reales con artículos/saldo y reserva controlada; outbox nueva con IDs exclusivos, rechazo 409 y recuperación definidos. Preservar order_item_id, saldos definitivos, IDs estables y ausencia de duplicados. CLI comprobará persistencia/rechazo y extensión realizará UI. La API simulada rechaza negocio y no sustituye esta cadena.

### 5. TMS-QA-004 / MOB-QA-002 V2 — P2 de preparación, propietario corrector TMS con frontend Mobile

Preparar solicitud completa, asignación collection, evidencias sintéticas, almacén/recepción administrativa y bloqueo/liberación sobre la misma BD QA aislada. qa_v2_ui anterior fue retirado: no ejecutar preparadores destructivos o resume sin identidad validada. Entregar manifiesto, comandos y retiro/conservación. HTTP/handlers aprobados no sustituyen UI hasta recepción.

### 6. MOB-QA-001 / TMS-QA-005 recaptura — P2, propietario corrector Mobile

Entregar frontend reproducible contra base identificable, diff completo y archivos nuevos, indicando acumulación de 003/004/005. Backend PR #51 ya llegó; no repetir esa solicitud. Preservar client_id/acción original, bytes web, cadena y filas ajenas, una confirmación y ninguna nueva subida de evidencia ya confirmada. Retest en cola nueva aislada; jamás 8081.

### 7. MOB-QA-006 alertas y TMS-QA-008 contrato — propietario corrector TMS

Integrar candidatos completos solo desde la sesión correctora. En árbol inspeccionado faltan montaje alerts/ROUTES y el servicio 4000 devuelve 404; el contrato local modificado solo corrige REFERENCE, conserva literal_eval/skips/comparación exacta de EVIDENCE_KINDS. No atribuir integración real al candidato. Entregar diff/base/tests de autenticación, permiso/país, digest no público y contrato de 25 pruebas sin omisiones, conservando photo_return y consumidores. Ver ENTREGA_ALERTAS_Y_CONTRATO y solicitud TMS para aceptación completa.

### 8. MOB-QA-007 accesibilidad — P3, propietario corrector Mobile

Diagnosticar lifecycle/foco del modal antes de aria-hidden; corregir sin silenciar consola ni eliminar semántica accesible. Regresión de apertura/cierre, foco inicial interno, Tab/Shift+Tab, fondo no interactuable y retorno al disparador. Enter de ronda 02 no cierra este hallazgo. Lector de pantalla por separado.

## Dependencias que no corresponden al corrector resolver sin Jean

TMS-QA-001 residuo compartido; TMS-QA-002 retención compatible con historial inmutable; TMS-QA-003 autorización real Liquidador; TMS-QA-005 destino del lote histórico tras recaptura. No cambiar permisos/triggers, ejecutar migraciones, borrar datos reales ni desplegar. Proformas sigue dependiendo de autorización real; SuperAdministrador/vista visual Liquidador no la sustituyen. Android físico excluido.

## Entrega exigida por cada ID

Confirmar recepción con documento/commit verificable; indicar propietario, problema, prioridad, esperado/observado, causa confirmada o hipótesis, base exacta y rutas responsables verificadas contra el código actual. Entregar diff completo, archivos nuevos íntegros, dependencias/comandos/resultados/códigos de salida, invariantes, regresiones, criterios de aceptación y pasos reproducibles del retest. Si la preparación ya existe, entregarla y reutilizarla en lugar de programar otra. No aplicar candidatos como si estuvieran integrados, debilitar tests ni escribir ESTADO_AGENTE desde QA coordinador.

Antes de cualquier recorrido integrado, CLI entregará PREPARACION_UI con URL/versión, fixture/IDs, estado/esperado, acciones permitidas/prohibidas, contraste persistente y retiro/conservación. LISTO PARA RETEST no equivale a aprobado: exige retest independiente y no concede aprobación humana AI-DLC. Conservar cambios ajenos y publicar desde esta autorización solamente QA_CAMBIOS en TMS dylan-tarifas y Mobile QA.
