# QA visual TMS/Mobile — ronda 02 — 30/11/2026

Zona: America/Caracas. Informe nuevo para traslado manual a CLI/corrector. No reemplaza informes anteriores ni ESTADO_AGENTE. No se escribió en repositorios ni se publicó; se entrega Markdown listo para QA_CAMBIOS.

## Reconciliación documental

Se leyó RETEST_EXTENSION_2026-11-30(1).md completo y README/HALLAZGOS/ESTADO_AGENTE del nuevo QA_CAMBIOS.zip. Este ZIP solo contiene el corte TMS del 27/11, MASTER_PROMPT y plantilla de corrector NO INICIADO; no incluye informes Mobile ni preparación CLI. No reemplaza los informes de ambos proyectos del paquete QA_PARA_EXTENSION_20261130_150727.zip, leídos en esta misma conversación: README, HALLAZGOS, ESTADO_AGENTE, ambos RETEST_MODAL_CHROME_2026-11-30 y RETEST_RESTANTES_2026-11-28, RETEST_CORTOS Mobile y ENTREGA_ALERTAS_Y_CONTRATO TMS. No se ejecutó material histórico.

Los avances independientes del 28/11 y 30/11 prevalecen sobre las plantillas y estados LISTO PARA RETEST. Siguen sin certificarse UI/outbox integrada, V2 hasta recepción por pantallas, recaptura frontend y autorización real Liquidador. El backend de recaptura fue entregado según el informe PR #51; los paquetes temporales de otra máquina no se presumen disponibles. MOB-QA-007 sigue reproducido históricamente, sin nueva corrección identificada; no se repitió consola/foco/teclado como prueba de accesibilidad. No se utilizó lector de pantalla.

El informe anterior declaraba reproducida la diferencia 1/0 del listado/modal. La nueva observación limita esa conclusión: se observó 0 seguido de 1 en el mismo modal abierto, sin edición. No queda demostrado que el cero sea estable. La causa del retraso y el estado del reparto siguen pendientes de análisis CLI/corrector.

## Entorno y coordinación

Solo extensión Chrome. URL y contenido leídos antes de actuar. TMS pestaña 882389721, http://localhost:3000/liquidaciones, Costa Rica/CRC, sesión SuperAdministrador, vista Desarrollador. SHA/build servido no visible ni preparado por CLI; no se atribuyen resultados a una versión concreta.

Mobile pestaña 882389885, http://localhost:8082/, luego parada 3136396d-e3cd-5677-bf7d-e9fb89cae459 y trip 972998b0-3eb0-5e70-bf55-bf2e6d520d11. Identidad visible QA SIMULADO. Copia QA anterior con API simulada según documentación, procedencia db3fc68/parches acumulados no revalidada contra proceso servido. Todos los resultados Mobile se limitan a esa copia/API simulada: no backend real, persistencia de negocio ni despliegue.

8081 protegida: solo presente en inventario; no reclamada ni abierta, sin recarga, reintentos, descartes ni borrado. Sin control nativo, código de producto, SQL, parches, permisos, credenciales, configuración compartida, migraciones o despliegues. No se emitió liquidación ni se modificó el fixture histórico.

No se recibió informe de preparación integrada CLI. Se solicitó al usuario; respondió «hazlo», sin aportar versión/mecanismo de fallo. La autorización para continuar permite consultas seguras; no demuestra qué control del simulador existe ni permite inventar resultados. No hay comunicación automática con otras sesiones. No se ejecutaron casos integrados ni se prepararon entornos/programación desde esta sesión visual.

## TMS-QA-006 / EXT-LIQ-02 — APROBADO PARCIAL

**Objetivo:** revalidar coherencia pedido listado/modal y revisar evolución de la diferencia anterior.

**Precondiciones/IDs:** fixture QAFL-20261127-HTTP-590570, ruta 2e345292-5315-4e2b-a37d-d156dc4bf288. Guía visual QAFL-20261127-HTTP-590570-G y pedido QAFL-20261127-HTTP-590570-P. Según inventario histórico: guía dc64a19b-4a0f-4184-9330-45b11bd8ce74, pedido c0a25168-0fb4-4c52-b5c9-b942bbd25957; esos UUID no se verificaron por backend en esta ronda.

**Pasos:**

1. Leer URL y modal ya abierto/desplegado.
2. Registrar tabla de pedidos y mensaje de reparto.
3. Cerrar mediante Enter sobre Cerrar; leer fila expandida del listado filtrado por marcador.
4. Reabrir mediante Enter en Liquidar. Leer cabecera/footer, luego esperar heading El viaje visible (límite 10 s), sin recargar ni editar.
5. Desplegar «Ver más: pedidos, devoluciones y desglose» mediante Enter.
6. Leer detalle inmediatamente y volver a leer posteriormente durante la misma consulta.

**Esperado:** mismo pedido y guía en listado/modal una vez cargados; estados de carga diferenciables de ausencia de datos.

**Observado/evidencia DOM, en orden:**

- Al iniciar esta ronda, modal ya desplegado mostraba 1 registro: guía/pedido del marcador, Cofersa, ₡500.00, 25 kg, Entregado, Incluido.
- Listado expandido mostraba el mismo registro.
- Tras reapertura, hubo lecturas solo con cabecera/footer; después cargó El viaje.
- Al desplegar, Pedidos del viaje mostró 0 registros.
- En la siguiente lectura de ese mismo modal abierto apareció 1 registro con los mismos datos. No se cambió filtro, fixture, zona ni forma de cobro.

**Resultado:** APROBADO PARCIAL exclusivamente para coincidencia final del pedido consultado. La diferencia 1/0 del informe anterior no acredita por sí sola ausencia persistente de pedidos ni defecto confirmado de asociaciones. Se observó transición 0→1, sin medir latencia exacta ni capturar peticiones.

**Límites/siguiente acción:** CLI debe cotejar carga/errores y payload de listado/modal por ruta/guía, sin escribir el residuo. No atribuir el cambio a una corrección, caché, backend o modificación concurrente sin evidencia de versión y tráfico. No se certifica el reparto ni una emisión.

## TMS-QA-006 / EXT-LIQ-01 — APROBADO PARCIAL

**Objetivo/precondiciones:** consulta de desglose del mismo fixture histórico, sin emitir.

**Pasos:** leer cálculo, bloqueos y devoluciones; comprobar isEnabled del botón Emitir liquidación al inicio y tras reapertura/despliegue.

**Esperado:** explicación de datos faltantes y bloqueo preventivo coherente.

**Observado/evidencia:** Sin base; zona destino —; falta zona de destino y forma de cobro; «El total no es confiable», «Ninguna regla aplica a este viaje», total ₡0, Emitir liquidación isEnabled=false. Se mantiene Devoluciones · 1, referencia DV-fc86afcf-4e64-4af6-b15d-87376f4b1b0f-1, MV-04-1-1, Producto dañado, [MOCK] Artículo 1 para entrega, cantidad 1.

**Resultado/límites:** APROBADO PARCIAL para consulta y bloqueo. No se emitió, anuló, difirió, reliquidó ni alteró configuración del transportista. La pertenencia de esa devolución no se confirma ni se descarta desde su etiqueta; requiere cotejo CLI de relaciones/payload. No se probaron fetch/hooks ni idempotencia.

## TMS-QA-006 / EXT-LIQ-03 — REPRODUCIDO (mensaje visual, causa pendiente)

**Precondiciones/IDs:** mismo modal y fixture; tabla Pedidos del viaje ya con 1 registro.

**Pasos:** comparar tabla cargada con sección Reparto por casa comercial al inicio y después de cerrar/reabrir, dejando cargar la tabla.

**Esperado:** mensaje de reparto coherente con los pedidos o explicación explícita de su falta de elegibilidad/requisitos.

**Observado/evidencia:** tabla con pedido del marcador y casa Cofersa; simultáneamente Reparto por casa comercial dice «El viaje no tiene pedidos cargados: no se puede repartir por casa comercial». Persistió también cuando la tabla pasó de 0 a 1. Total sigue ₡0 por causas declaradas de zona y forma de cobro.

**Resultado:** REPRODUCIDO el mensaje visual potencialmente contradictorio. No se confirma error de cálculo, pérdida de relaciones ni causa en código. El pedido podría no ser elegible bajo requisitos adicionales; la interfaz no lo explica en ese mensaje.

**Solicitud al corrector, previa revisión CLI:** investigar condición/origen del mensaje y distinguir carga, error, ausencia de pedidos y falta de requisitos de reparto. Si se confirma inconsistencia, implementar la corrección identificable en su sesión. No alterar el fixture para hacer pasar el retest.

**Aceptación propuesta:** en fixture QA preparado, no afirmar que faltan pedidos durante carga o cuando existen pedidos cargados; si el reparto no aplica, explicar su causa. Mantener bloqueo por zona/forma de cobro. Verificar tras reapertura y carga lenta/error; contrastar payload y persistencia con CLI antes de cerrar. No se implementó esta solicitud.

## MOB-QA-005 / EXT-MOB-01 — BLOQUEADO en variante 5xx; navegación APROBADA PARCIAL

**Precondiciones/IDs:** copia QA anterior con API simulada en 8082; Mi viaje 0/4, QA SIMULADO. QA Normal, parada y trip indicados arriba. Catálogo A-1, B-0, D-1, D-2; UUID de línea no disponible desde UI.

**Pasos:**

1. Leer URL, DOM y captura de Mi viaje. QA Normal visible/habilitado y sin modal bloqueante observado.
2. Intentar clic en QA Normal: error de extensión, registrado abajo.
3. Volver a leer URL/DOM: permaneció Mi viaje raíz.
4. Activar el mismo botón mediante Enter: abrió Parada 1 de 4, QA Normal.
5. Leer URL y activar Devoluciones mediante Enter: abrió Registrar devolución, paso 1 de 2, foco DOM en Volver.
6. Sobre checkbox A-1, Space dejó el DOM sin selección. Tras observarlo, Enter marcó la fila. No se avanzó ni guardó.
7. Comprobar aria-checked=true y Continuar habilitado.

**Esperado:** recuperar navegación, preparar una selección y, con control CLI, provocar red/5xx al actualizar catálogo; conservar selección durante fallo y recuperación.

**Observado/evidencia:** navegación por Enter funciona. A-1 seleccionado; B-0 deshabilitado; Continuar habilitado. Captura interna observada de Mi viaje; evidencia durable: esta transcripción y DOM. No hubo control observado para provocar/quitar un fallo del simulador ni preparación CLI recibida.

**Resultado:** APROBADO PARCIAL para acceso por teclado y selección local. BLOQUEADO para conservación ante red/5xx: no se produjo tal fallo ni se comprobó recuperación. No atribuir al saldo o backend una selección únicamente visual.

**Límites:** copia QA anterior/API simulada 8082, sin backend real ni validación de cola/persistencia. No Guardar, Continuar, fotos, POST de negocio ni envío. Space sin efecto es observación no investigada como defecto independiente; no equivale a retest de MOB-QA-007. No se inspeccionó consola ni lector de pantalla.

**Siguiente acción CLI:** entregar versión exacta servida, URL/fixture/IDs, control existente para alternar red/5xx y restauración, secuencia permitida y esperado, sin compartir secretos. Confirmar propiedad exclusiva del caso y que no se toca 8081. Entonces esta sesión puede ejecutar y devolver pasos/evidencia para contraste backend.

## Otros casos sin preparación — BLOQUEADOS / NO EJECUTADOS

No se intentaron escrituras ni recorridos integrados para suplir los requisitos ausentes.

| ID | Resultado | Preparación/esperado pendiente | Evidencia y límite |
|---|---|---|---|
| TMS-QA-006, emisión nueva/historial/reapertura | BLOQUEADO | Versión, fixture nuevo válido/retirable, IDs, acciones permitidas, emisión esperada y comprobación CLI | No hay preparación; fixture histórico solo consulta |
| MOB-QA-003/004, backend real | BLOQUEADO | API real aislada, catálogo/UUID líneas/saldos, versión y persistencia esperada | 8082 es copia anterior con API simulada; no certifica backend |
| MOB-QA-004 / EXT-MOB-02, 409 outbox | BLOQUEADO | Outbox nueva aislada, reserva controlada y 409 esperado, IDs y recuperación permitida | No se encoló ni provocó 409; copia QA anterior/API simulada 8082 |
| TMS-QA-004 / MOB-QA-002, V2/recepción | BLOQUEADO | Solicitud/plan/ruta collection nuevos aislados, evidencias, recepción UI y bloqueo/liberación esperados | Entorno qa_v2_ui fue retirado según informes; copia QA anterior/API simulada 8082 no lo sustituye |
| MOB-QA-001 / TMS-QA-005, recaptura | BLOQUEADO | Frontend reproducible identificado y backend compatible, cola nueva aislada, IDs/dependencias y aceptación | Entrega frontend no recibida; no se intervino 8081 ni se presume disponible ZIP de otra máquina |
| TMS-QA-003, Proformas | BLOQUEADO | Decisión Jean y cuenta QA con autorización real Liquidador | SuperAdministrador no la acredita; no se aprobaron fases |
| EXT-SALDO-01, monedas | NO EJECUTADO | Dataset QA preparado USD/VES/CRC, IDs y totales esperados | No se consultaron registros reales para suplirlo; ₡0 del fixture no ejercita saldo mixto |
| MOB-QA-007 | NO EJECUTADO en esta ronda | Corrección identificada o razón nueva para repetir accesibilidad | Sigue REPRODUCIDO histórico en copia QA anterior/API simulada 8082; no lector de pantalla |

## Error exacto de extensión de esta ronda

```text
Error: Timed out after 2691ms waiting for CDP command Input.dispatchMouseEvent.
waiting on click for selector internal:role=button[name="1, Entrega, QA Normal, Direccion ficticia de QA, Ciudad QA, Pendiente"s]
```

Diagnóstico: action_failed, matchCount=1, visibleCount=1, disabled=false. Tras observar nuevamente, Enter funcionó. No se atribuye a producto ni se declara caída total de extensión: lectura y teclado permanecieron disponibles. No hubo segundo clic de ratón a ciegas ni fallback nativo.

## Estado al entregar

TMS: modal histórico abierto/desplegado, tabla final con 1 pedido, reparto con mensaje citado, emisión bloqueada. Mobile: Registrar devolución paso 1, A-1 seleccionado, Continuar habilitado; borrador local sin guardar, conservado para coordinación. No se modificó simultáneamente un fixture con la CLI; no se recibió preparación ni se supone que otra sesión conozca este estado.

Entregar este archivo a CLI para consolidar y cotejar payload/relaciones; trasladar EXT-LIQ-03 al corrector como solicitud de investigación/corrección condicionada a diagnóstico. Antes del próximo caso integrado, la CLI debe entregar su preparación. Este informe no acredita cambios de producto, despliegue, persistencia de negocio ni aprobación humana.
