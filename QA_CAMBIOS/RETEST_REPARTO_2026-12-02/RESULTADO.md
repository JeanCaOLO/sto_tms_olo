# Retest de reparto TMS-QA-006 / EXT-LIQ-03

Fecha: 2 de diciembre de 2026. Responsable: sesión probadora de Dylan, independiente de la entrega del corrector. Prioridad: pendiente funcional del cierre. **Resultado: pasó el retest técnico integrado de los cinco estados y la recuperación.** No constituye firma humana ni aprobación global AI-DLC.

## Acuse, alcance y base

Se recibió y leyó la entrega TMS `21a21c0fb0810b4469f2ce544621265e0507de1f`, rama `entrega/cierre-qa-20261202`, comenzando por `QA_CAMBIOS/ESTADO_AGENTE.md`. Se cotejaron `RETEST_DYLAN.md`, `ACTA_CIERRE_QA.md` y `manifest-validado-tms.json` del directorio `CIERRE_2026-12-02/seguimiento-corrector`. El fetch corresponde a esta continuidad y no reemplazó las copias locales.

Se ejecutó únicamente reparto. No se repitieron emisiones, Proformas, Alertas ni recorridos Mobile aprobados. No se modificó código de producto, el motor de certificación, sus conclusiones o informes ajenos.

Base del runtime: `3aa86378f7ec17d3923603f14bf5b7220c318859`, worktree `TMS AHORA SI/.test/cierre-20261202`. `served-version.json` acredita por HTTP `?raw` que los tres archivos responsables coinciden con los blobs de esa base, normalizando solo finales de línea:

- `src/pages/liquidaciones/components/CalculationSidebar.tsx`.
- `src/components/tarifas/breakdown/AllocationBlock.tsx`.
- `src/lib/tarifas/tripSettlement.ts`.

`git diff --exit-code HEAD -- backend` y esas tres rutas devolvió 0. El worktree conserva dos diferencias generadas anteriores: `auto-imports.d.ts` y un snapshot de CalcBreakdownPanel. No se atribuye identidad de una compilación publicada: se comprobó la fuente de desarrollo realmente servida para este alcance y el código backend del adaptador.

## Identidad del entorno y recuperación

| Superficie | Identidad comprobada |
| --- | --- |
| Web | `http://localhost:3007`, Vite, PID 24556 |
| API TMS / Mobile | `127.0.0.1:4111` / `127.0.0.1:4112`, adaptador `QA_CAMBIOS/cierre-20261202/serve_isolated.py`, nuevo PID 31932 |
| PostgreSQL | `127.0.0.1:15437`, BD `qa_cierre` |
| Contenedor | `qa-cierre-20261202`, ID `3f2cf72c6a9fef352d06e23c7394f5ea30fce6ff4c4867d1161c16998751d006` |
| Propietario | label `qa.owner=cierre-20261202` |
| Usuario de prueba | login HTTP real de `qa-cierre-admin@example.invalid`, SuperAdministrador QA |

`qa_env.connect()` verificó identidad, binding, BD y organización sintética antes de cualquier inserción. El contenedor estaba detenido: se inició el mismo contenedor, sin recrearlo ni restaurar esquema. El proceso API anterior conservaba una conexión inválida; el primer login dio 500, con reconexión que intentaba SSL contra PostgreSQL QA sin SSL. Se conservó ese fallo de infraestructura y se reinició solo el adaptador identificado, de PID 5828 a 31932. El login del retest final devolvió 200. No se cambió código de conexión de producto.

El `browser.mjs` local contiene literalmente un cuerpo elidido. Se extrajo el helper íntegro publicado a un archivo nuevo `browser-retest.mjs`; no se reemplazó el local ni se publicaron credenciales o perfiles Chrome.

## Fixtures y reproducción mínima

Marcador exclusivo: `QA-REPARTO-20261202-9AE27FF2`. IDs completos en `fixture.json`. Se insertaron diez filas nuevas: transportista, perfil y dos conjuntos de pedido/artículo/ruta/guía. Solo se reutilizaron referencias sintéticas del país USD de este entorno.

| Caso | Ruta | Característica |
| --- | --- | --- |
| TENDERING | `55572b76-4537-4e01-a267-f706b3e1e00e` | Tercero exclusivo, `is_flota_propia=false`, perfil activo, forma TENDERING, sin adjudicación; completada, pedido y guía entregada, no liquidada |
| Válido | `7581216e-6388-45ab-87da-5ba130a25e31` | Tercero FIXED USD 125.50, ruta nueva completada, un pedido y guía entregada, no liquidada |
| EMPTY conservado | `52de1d8d-ed74-5102-a82e-d0d13e6aba79` | Lectura exitosa sin pedidos |
| MISSING protegido | `8a28d77f-36a5-528b-9b39-39bb20e2f43c` | No abierto ni modificado; su fallback BASE válido no representa falta de requisitos |

En Chrome con perfil exclusivo, iniciar sesión por el helper privado, seleccionar país **QA R02 USD**, abrir únicamente la acción **Liquidar** de la fila indicada. Esta acción abre el cálculo; **no pulsar Emitir liquidación**. Los pasos de lectura y las interceptaciones exactas están íntegros en `soporte/`.

## Resultados por caso

| Caso | Comprobación y resultado | Evidencia |
| --- | --- | --- |
| Válido | HTTP real 200, cálculo `status=ok`, un pedido, ninguna incidencia bloqueante. Reparto VALUE: QA casa USD, 100%, USD 125.50; mercancía USD 100000.00. Emitir habilitado, no pulsado. | `01-valido.png`, `ui-results.json` |
| Carga | Se observó primero el GET real y se retuvo solo `/api/tarifas/tarifas_v_viaje_pedidos` filtrado por la ruta nueva válida. Aparece skeleton global del modal, sin falso mensaje de cero pedidos. La sidebar todavía no está montada. Al liberar vuelve el reparto de una casa. | `02-carga.png`, `03-carga-recuperada.png` |
| Error | Solo ese GET recibió 503 sintético. Se mostró «No se pudieron leer los pedidos del viaje: el reparto no está disponible. Vuelve a cargar el cálculo.». Total USD 125.50 conservado. Emitir no queda bloqueado por mercancía: coincide con el contrato. | `04-error.png`, `network.json` |
| Recuperación | Se retiró la interceptación en `finally`, se recargó exclusivamente la sesión QA y la lectura volvió a 200. Cálculo de un pedido, reparto USD 125.50. | `05-recuperacion.png` |
| Vacío real | EMPTY tuvo HTTP 200, `orders=0`, sin error de lectura y reparto nulo. Texto «El viaje no tiene pedidos cargados: no se puede repartir por casa comercial.». Emitir habilitado según contrato; no se añadió bloqueo. | `06-vacio.png` |
| Requisito faltante | Fixture TENDERING: `status=ok`, `orders=1`, reparto nulo, `BASE_NO_DEFINIDA`. Motivo explícito: falta monto adjudicado. Texto «El reparto no está disponible: revisa los requisitos indicados para calcular el viaje.». Emitir inhabilitado. El panel de pedidos muestra la guía y pedido entregados; no hay devoluciones. | `07-requisito.png`, `08-requisito-pedidos.png` |
| Cotejo final | Listado 1/1, tabla con una fila de pedido entregado e incluido, reparto de una casa al 100% por USD 125.50. Sin devoluciones. No acredita defecto de asociaciones. | `09-cotejo-pedidos-reparto.png`, `crosscheck.json` |

La petición completa observada, sus filtros y la secuencia 200/503/200 están en `network.json`; no se almacenaron cabeceras ni cuerpos de login. Hubo tres respuestas 503 en la fase de error, por las lecturas del cliente, todas sobre el GET exclusivo interceptado. La consola conserva sus tres errores de recurso 503 esperados. Cero `pageerror`, cero escrituras inesperadas bloqueadas. El arnés permitió exclusivamente GET/HEAD/OPTIONS, el batch de lecturas y la auditoría de navegación después del login.

## Persistencia y cero emisiones

`before.json` y `persistence.json` cotejan conteo y SHA256 de las filas anteriores en ocho tablas: rutas, pedidos, artículos, guías, transportistas, perfiles, liquidaciones y adjudicaciones. Todas coinciden al excluir los diez IDs insertados por esta intervención. Esto incluye MISSING, EMPTY, carriles anteriores y liquidaciones históricas de este entorno. No es una afirmación sobre todas las tablas: la navegación genera auditoría legítima.

Las liquidaciones siguen siendo exactamente las tres existentes: `LIQ-QU-001`, `LIQ-QV-001` y `LIQ-QC-001`. Cero liquidaciones para ambos viajes nuevos, cero adjudicaciones y ninguna llamada de emisión en red. **No se pulsó Emitir.** No se cambiaron marcas de pedidos, tarifas, permisos, datos reales, triggers ni historial inmutable. No se operó `localhost:8081` ni su almacenamiento.

## Verificación Mobile y discrepancia del esquema

`git ls-remote` con la cuenta disponible confirmó `origin/entrega/cierre-qa-20261202` de Mobile en `5f5c4c7ea37518e4a121ac48c2ebea4420140508`. La consulta autenticada de GitHub confirmó [PR Mobile #7](https://github.com/DylanOLO5/TRACKING_TMS/pull/7), abierto, borrador, base `main`, head `8d61f8a9e460fb5fe761c5b24ed0972e89bd963a`, sin merge. Detalle en `mobile-remote.json`.

Se devuelven copias por blob de los cuatro documentos de cierre: `ENTREGA_CIERRE_2026-12-02.md`, `ESTADO_AGENTE.md`, `CIERRE_2026-12-02/estado-verificado.json` y `CIERRE_2026-12-02/certificacion-publica.json`; también su manifiesto, bajo `mobile-verificado/`. No se sustituyó ningún archivo Mobile local. Su índice conserva SHA256 `B05ED1F279A9133499477E845A99043FA0EB2A3E196CDFCCB5157C542D853187`.

Comparación de `schema.sql`, **sin ejecutarlo ni modificarlo**:

- Fuente QA conservada: 311672 bytes, SHA256 `3b04a217b382d2674fd459c5aaf307f833a41c69182d2a8a34fc81f69565e798`.
- Blob de la entrega: 311124 bytes, SHA256 `58779281caeaf09f9a9d29878084d723e43e8b528ca67d154b1f26a80f85a337`.
- Fuente: 548 CRLF; blob: cero CRLF. Reemplazar CRLF por LF en memoria produce igualdad exacta. La diferencia de 548 bytes queda explicada por finales de línea. No se halló una diferencia textual adicional.

`schema-comparison.json` permite al corrector reconciliar su «sin coincidencia» anterior por esta evidencia de bytes; el informe original se conserva. No se asegura identidad del esquema desplegado ni se aplican migraciones por esta comparación.

## Comandos y códigos

Ejecutados desde el workspace; las rutas con espacios requieren comillas en PowerShell. Las lecturas Git y Chrome requirieron ejecución con la cuenta propietaria por ownership. No se agregó `safe.directory` ni se cambiaron permisos.

| Comando / operación | Salida |
| --- | --- |
| `git fetch origin entrega/cierre-qa-20261202` en TMS y lecturas `git show 21a21c0:...` | 0; recibido 21a21c0 |
| `docker inspect` / `docker start qa-cierre-20261202` | 0 / 0; contenedor original conservado |
| `python .test/cierre-20261202/retest_reparto_db.py prepare` | 0; preparación única, diez IDs nuevos |
| `node .test/cierre-20261202/retest-reparto.mjs reparto-final-03` | 0; cinco estados y recuperación |
| `node .test/cierre-20261202/reparto-cotejo.mjs` | 0; listado/pedido/reparto coherentes |
| `python .test/cierre-20261202/retest_reparto_db.py verify` | 0 después de ambos recorridos; persistencia conservada |
| Diff de backend y tres rutas responsables contra HEAD del runtime | 0 |
| `git ls-remote` Mobile / consulta GET autenticada PR #7 | 0 / 0; SHAs coincidentes |
| Comparación fuente/blob SQL en memoria | 0; igualdad normalizada |

Se conservaron intentos fallidos como tales: primera lectura Git sin cuenta propietaria (dubious ownership), consulta exploratoria a una vista sin nombre físico correcto, login 500 por conexión caducada, selección inicial sin país, selector exacto que no contemplaba el glifo accesible del icono, carrera de retirada de interceptación y errores de ruta/quoting de comandos auxiliares. No son pruebas aprobadas ni defectos de producto. Los reportes de los perfiles previos permanecen en `.test/cierre-20261202`; solo el intento `reparto-final-03` acredita la suite final. Las incidencias empaquetadas se identifican en `incidentes/`.

## PREPARACION_UI y conservación

El entorno queda iniciado con las URLs y base anteriores, sin interceptaciones activas; todos los contextos de la ejecución final se cerraron. Ambos carriles nuevos siguen completados, no emitidos y disponibles para inspección humana. `fixture.json` contiene sus IDs exactos. No repetir `prepare`: tiene guardia de existencia.

Permitido: seleccionar QA R02 USD, abrir Liquidar de los dos viajes nuevos, ampliar pedidos y cerrar con Cancelar. Prohibido: Emitir, re-liquidar, cambiar marcas, editar tarifas/permisos, consumir otros carriles, repetir seeders originales, ejecutar `--resume`, anular o alterar 8081. La CLI puede ejecutar `verify` para repetir únicamente las lecturas de persistencia.

Se conservan fixtures y evidencia para el cierre. No se entrega un borrado automático. Si posteriormente se autoriza retirar los diez IDs, verificar primero ausencia de liquidaciones, adjudicaciones, referencias nuevas y el mismo contenedor/BD; retirar solo por IDs exclusivos en orden de dependencias. Conservar MISSING, EMPTY y todos los registros anteriores. Jean decide el retiro completo del entorno; no borrar el volumen como parte de este retest.

## Estado de cierre y devolución al corrector

TMS-QA-006 / EXT-LIQ-03: **PASÓ RETEST TÉCNICO INTEGRADO**, sin cambio de producto requerido. Esta evidencia pertenece a la sesión probadora actual; no se atribuye a la extensión, al revisor previo ni a una firma humana.

El corrector puede incorporar la referencia a este paquete y reconciliar Mobile/esquema en sus nuevos documentos, conservando sus originales. No debe repetir recorridos ya aprobados ni interpretar el paso funcional como cierre normativo.

**QA Gate permanece bloqueado** según el acta recibida: motor NO APTO PARA QA 64%, R1/R3/R6/P3 abiertos; candidata P2 pendiente de revisión/incorporación por su responsable. Intelix/DevSecOps debe aportar sus controles; el responsable AI-DLC debe identificar el intent y resolver la trazabilidad. Firmas de desarrollo y funcional pendientes de humanos. No se volvió a ejecutar el motor, no se alteró tracker/cursor y no se firmó en nombre de nadie.

Decisiones históricas conservadas: TMS-QA-001 pospuesto; TMS-QA-002 conserva historial y usa BD aislada; TMS-QA-005 conserva lote histórico. Solo Jean despliega y gestiona cambios compartidos. Esta entrega queda local y revisable, sin commit ni push en esta intervención.
