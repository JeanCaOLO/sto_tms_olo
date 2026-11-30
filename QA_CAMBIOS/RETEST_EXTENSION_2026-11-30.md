# Retest independiente mediante extensión Chrome — 30/11/2026

Fecha local: America/Caracas. Documento listo para incorporar a QA_CAMBIOS de ambos proyectos. No se escribió en repositorios, no se creó commit ni push: el workspace contiene el ZIP adjunto y su extracción, sin clones TMS/Mobile ni acceso demostrado a sus ramas. No se sobrescribió ESTADO_AGENTE. Solo se creó este informe separado.

## Fuentes y reconciliación

Se consultaron README, HALLAZGOS y ESTADO_AGENTE de ambos proyectos; ENTREGA_ALERTAS_Y_CONTRATO_2026-11-30; RETEST_CORTOS_2026-11-30; ambos RETEST_MODAL_CHROME_2026-11-30 y RETEST_RESTANTES_2026-11-28; y RETEST_2026-11-28 de mobile/TMS. No se ejecutaron scripts, SQL, parches ni comandos de prueba contenidos en los informes. Extracción y lectura del ZIP son operaciones documentales.

- Los estados LISTO PARA RETEST del 27/11 no acreditan aprobación independiente. El 28/11 se aprobaron parcialmente en simulador catálogo, búsqueda, saldo 1/0, reducción con borrador, carga, vacío, 503 sin caché y recuperación 422 conservando selección. No se repitieron por rutina.
- El 409 pasó por backend real aislado y por pruebas separadas de pantalla; sigue pendiente su cadena navegador/outbox. Las 22 comprobaciones del 28/11 no equivalen a recorrido completo UI ni concurrencia simultánea.
- El entorno qa_v2_ui/4104/8084 fue retirado según el informe. No se supone disponible aquí.
- El 30/11 llegó backend de recaptura vía PR #51 según la entrega documental, con cuatro pruebas focales usando dobles. Esto supera la antigua petición de backend; falta frontend reproducible. El paquete adjunto contiene informes, no esa entrega frontend.
- Alertas y contrato photo_return tienen candidatos probados; integración y servicio vigente siguen sin acreditar. No se aplicaron los candidatos.
- El informe del modal del 30/11 a las 13:48 supera el anterior bloqueo de herramienta: reprodujo aria-hidden en 8082 y verificó parcialmente teclado/Escape. Sigue abierto, lector de pantalla no probado. No se repitió esa secuencia.
- Moneda operativa tiene entrega del corrector y pruebas históricas, pero falta un conjunto visual QA de monedas mezcladas que permita aprobarla de manera independiente.
- Proformas fase 2 mantiene la dependencia de Jean sobre autorización real Liquidador. El selector visual de SuperAdministrador no sirve para esa aceptación.

## Entornos verificables y límites comunes

Extensión de Chrome conectada. TMS: pestaña 882389721, URL leída http://localhost:3000/liquidaciones, contenido DOM accesible, sesión SuperAdministrador, Costa Rica/CRC, vista Desarrollador. No se pudo obtener SHA/build servido desde la interfaz; no se atribuye el resultado a un commit concreto ni se certifica backend/despliegue.

Mobile: pestaña 882389885, inicialmente URL /parada/3136396d-e3cd-5677-bf7d-e9fb89cae459?trip=972998b0-3eb0-5e70-bf55-bf2e6d520d11 bajo localhost:8082; después URL raíz. Contenido visible QA SIMULADO, cuatro paradas delivery. Según los documentos, copia anterior db3fc68 con parches acumulados y API simulada 4102 que rechaza envíos de negocio. Esa base/hash no se verificó en el proceso servido actual: es procedencia documental. Cada resultado Mobile de esta ronda se limita a esta copia QA anterior con API simulada, sin backend real, S3, cámara ni GPS.

8081 solo apareció en el inventario de pestañas como http://localhost:8081/. No se reclamó ni se leyó su contenido, no se recargó, reintentó, descartó ni borró almacenamiento. No hubo control nativo, cambios de producto, permisos, credenciales, migraciones, despliegues ni escrituras de negocio intencionales.

## Casos

### TMS-QA-006 / EXT-LIQ-01 — APROBADO PARCIAL

**Alcance:** bloqueo preventivo y explicación del cálculo, no emisión.

**Pasos:** leer URL y modal ya abierto del fixture QAFL-20261127-HTTP-590570; inspeccionar total, causas y estado del botón. Comprobar que «Ver más: pedidos, devoluciones y desglose» es BUTTON type=button, aria-expanded=false y sin formulario ancestro. Abrir esa divulgación de consulta, sin cambiar variables. Cerrar, filtrar por el marcador exacto y reabrir el mismo viaje; esperar contenido antes de leer de nuevo.

**Esperado:** explicación de requisitos faltantes y emisión bloqueada; desglose consultable sin editar el fixture.

**Observado/evidencia DOM:** «Sin base»; zona destino —; faltan zona y forma de cobro; total ₡0. Botón Emitir liquidación isEnabled=false. El desglose muestra «El total no es confiable», ambas causas y «Ninguna regla aplica a este viaje». Una lectura inmediatamente tras reapertura solo contenía cabecera/footer; la lectura posterior confirmó contenido completo, por lo que no se clasificó la carga transitoria como defecto.

**Límites:** no se emitió ni reliquidó; no se probaron fallos históricos de fetch/hooks ni idempotencia. No se cambió zona, forma de cobro, descargas o tipo de carga. La comprobación semántica del botón lo identifica como divulgación de consulta, pero sin telemetría de red no demuestra ausencia absoluta de escrituras internas del producto.

### TMS-QA-006 / EXT-LIQ-02 — REPRODUCIDO (diferencia visual; causa pendiente)

**Pasos:** en el mismo fixture, desplegar consulta del modal; cerrar; filtrar marcador exacto en listado; leer fila expandida existente; reabrir mediante su botón Liquidar y desplegar de nuevo.

**Esperado:** coherencia entre pedidos del listado y pedidos del modal, o explicación de filtros/eligibilidad diferentes.

**Observado:** listado expandido: 1 registro, guía QAFL-20261127-HTTP-590570-G, pedido QAFL-20261127-HTTP-590570-P, Cofersa, ₡500.00, 25 kg, Entregado, Incluido. Fila principal identificada por ruta 2e345292-5315-4e2b-a37d-d156dc4bf288. Modal: «Pedidos del viaje», 0 registros y «El viaje no tiene pedidos cargados: no se puede repartir por casa comercial». Se repitió tras cerrar y reabrir, con contenido ya cargado.

**Evidencia adicional:** el modal muestra «Devoluciones · 1», referencia DV-fc86afcf-4e64-4af6-b15d-87376f4b1b0f-1, parcial MV-04-1-1, Producto dañado, [MOCK] Artículo 1 para entrega, cantidad 1.

**Resultado/límites:** reproducida la divergencia de presentación, no confirmada su causa como defecto funcional. Tampoco se confirma que la devolución sea ajena: la etiqueta merece cotejo de payload/relaciones por consulta autorizada. No inferir contaminación, ausencia real de pedidos ni pérdida de datos a partir del DOM. No se modificó el residuo histórico ni se intentó desbloquearlo. Siguiente investigación: cotejar por ruta/guía los datos de listado y modal, carga/error y criterios de inclusión; verificar relación de la devolución antes de asignar un nuevo defecto.

### MOB-QA-005 / EXT-MOB-01 — BLOQUEADO

**Pendiente específico:** error de red/5xx al actualizar catálogo con selección válida, distinto del 422 ya cubierto.

**Pasos:** leer URL y contenido de QA Normal en 8082; intentar abrir Devoluciones. Tras error, leer nuevamente URL/DOM antes de actuar. La siguiente lectura mostró Mi viaje en raíz, 0/4, QA Normal/Sin cache/Vacio/Lento. Intentar acceder a QA Normal mediante su botón; volver a inspeccionar antes de un intento de recuperación con el mismo estado visible.

**Esperado:** llegar al borrador QA, seleccionar línea y observar un fallo controlado/reintento sin perder selección.

**Observado:** lectura funciona; los clics devuelven errores CDP (anexo). No se llegó al formulario ni se controló el simulador mediante una interfaz observada. El cambio a raíz tras el primer error no se atribuye causalmente al producto ni a un clic exitoso.

**Límites:** copia QA anterior/API simulada 8082. No se provocaron fallos mediante scripts, no se encoló devolución. No reemplaza ni invalida los resultados parciales del 28/11.

### MOB-QA-004 / EXT-MOB-02 — BLOQUEADO

**Pasos/esperado:** revisar capacidad disponible antes de preparar rechazo 409 y recuperación desde outbox aislada. Se leyó el inventario visible de 8082 y se intentó acceso QA Normal como en EXT-MOB-01.

**Observado/evidencia:** API simulada que rechaza envíos de negocio según documentación; cuatro paradas delivery y acceso por clic bloqueado. No hay un entorno integrado aislado demostrado ni control visible para reserva concurrente/409. No se pulsaron reintentos históricos.

**Límites:** copia QA anterior/API simulada 8082; no se produjo un nuevo 409 desde outbox. Los resultados HTTP/handlers históricos no cierran este caso. Requiere entorno aislado y reserva controlada con IDs trazables, navegación/outbox y comprobación persistente.

### TMS-QA-004 / MOB-QA-002 — BLOQUEADO

**Pasos:** contrastar documentación de retiro qa_v2_ui con inventario visible 8082.

**Esperado:** solicitud completa, asignación collection V2, recogida/evidencias, entrega almacén, recepción administrativa por pantallas y bloqueo/liberación persistidos.

**Observado/evidencia:** 8082 muestra cuatro Entregas QA y API simulada; no fixture V2 integrado demostrado. El entorno HTTP/recepción anterior fue retirado. No se prepararon datos compartidos para reemplazarlo.

**Límites:** copia QA anterior/API simulada 8082. No se ejecutó recorrido completo, recepción ni escrituras. Se conserva aprobación histórica parcial de backend; falta UI integral.

### MOB-QA-001 / TMS-QA-005 — BLOQUEADO

**Pasos:** revisar inventario ZIP y entregas del 30/11.

**Esperado:** frontend reproducible de recaptura y backend compatible antes de usar cola QA nueva.

**Observado/evidencia:** ZIP solo contiene Markdown; el informe declara backend PR #51, frontend ausente. ESTADO_AGENTE del 27/11 apunta a paquetes temporales de otra máquina, no prueba disponibilidad actual.

**Límites:** no se ensayó recaptura ni se tocó 8081. La copia QA anterior/API simulada 8082 no acredita esta entrega. Requiere diff/base frontend disponible y luego cola aislada, recarga offline, cadena completa, IDs e idempotencia.

### TMS-QA-003 / PRO-CR-009 fase 2 — BLOQUEADO

**Pasos:** leer dependencia vigente y comprobar identidad de sesión TMS.

**Esperado:** autorización real Liquidador revisada por Jean y cuenta QA autorizada antes de aprobar fase 2 sin pagos/correos.

**Observado/evidencia:** sesión SuperAdministrador; informe histórico documenta 403 de tarifas.proformas/edit y cuenta temporal retirada. No hay nueva autorización/cuenta acreditada.

**Límites:** no se cambió rol visual para simular autorización, no se aprobó fase ni se alteraron permisos. Las 77 pruebas backend no certifican UI/autorización real.

### EXT-SALDO-01 — NO EJECUTADO

**Alcance:** saldo financiero con monedas históricas mezcladas.

**Pasos:** revisar entrega del corrector y contexto actual TMS Costa Rica/CRC.

**Esperado:** sumar solo moneda operativa y conservar monedas originales en detalle, con registros QA identificables.

**Observado:** no se dispone de conjunto QA demostrado USD/VES/CRC para comparación visual. El total ₡0 del fixture bloqueado no ejercita ese saldo. No se consultaron registros reales para suplirlo.

**Límites:** pruebas del corrector no equivalen a aceptación independiente. Pendiente dataset QA aislado y comparable.

### MOB-QA-007 — NO EJECUTADO EN ESTA RONDA; REPRODUCIDO HISTÓRICO VIGENTE

**Pasos:** revisar ambos informes RETEST_MODAL_CHROME del 30/11.

**Esperado:** no repetir cobertura sin razón nueva.

**Observado/evidencia:** aviso aria-hidden reproducido a las 13:48; Tab/Shift+Tab/Escape parcialmente comprobados, lector de pantalla sin probar. No hay entrega nueva identificada que justifique repetir todo.

**Límites:** copia QA anterior/API simulada 8082; no aprobación de accesibilidad.

## Errores exactos de extensión

No se cambió al control nativo. No confundir errores de herramienta con defectos del producto. El primero ocurrió al clicar Devoluciones en la parada; los dos últimos, al intentar QA Normal desde Mi viaje. El segundo ocurrió intentando reabrir Liquidar con nombre exacto que omitía el icono; se resolvió inspeccionando DOM y usando el nombre observado.

```text
Error: Timed out after 2549ms waiting for CDP command Input.dispatchMouseEvent.
waiting on click for selector internal:role=button[name="Devoluciones"s]

Error: Timed out after 3000ms waiting for selector internal:role=button[name="Liquidar"s]: Timed out after 6ms waiting for CDP command Runtime.evaluate.
waiting on click for selector internal:role=button[name="Liquidar"s]

Error: Timed out after 2480ms waiting for CDP command Input.dispatchMouseEvent.
waiting on click for selector internal:role=button[name=/1, Entrega, QA Normal/]

Error: Timed out after 2982ms waiting for CDP command Input.dispatchMouseEvent.
waiting on click for selector internal:role=button[name=/1, Entrega, QA Normal/]
```

Los tres errores Input.dispatchMouseEvent tenían un único botón visible/habilitado en el diagnóstico. El error de Liquidar indicó no_matches. Las lecturas posteriores siguieron disponibles; no se declara caída total de conexión.

## Entrega y continuación

Evidencia de esta ronda: transcripciones DOM y errores de extensión recogidos aquí; sin capturas exportadas ni logs de red/BD. TMS queda con el modal del fixture abierto y desglose desplegado. Último estado leído de Mobile: Mi viaje raíz; el último clic fallido no acredita navegación posterior.

Siguiente orden: investigar diferencia de consulta por IDs; recuperar clics extensión y control QA para fallo 5xx con selección; 409/outbox aislada; V2 completo con recepción UI; recaptura cuando llegue frontend; Proformas tras resolver autorización real. Ningún bloqueo autoriza editar producto, alterar datos históricos ni usar control nativo.

Para guardar: incorporar este documento como QA_CAMBIOS/RETEST_EXTENSION_2026-11-30.md en ambos proyectos, conservando novedades ajenas. Publicación únicamente TMS dylan-tarifas y Mobile QA después de verificar TODOS los commits/rutas salientes. No se publicó porque no puede demostrarse ese alcance desde este workspace. ESTADO_AGENTE permanece intacto.
