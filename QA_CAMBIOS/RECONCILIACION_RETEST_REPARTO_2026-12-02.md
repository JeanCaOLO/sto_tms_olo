# Reconciliación del retest de reparto — 2026-12-02

Esta actualización complementa el [acta original](CIERRE_2026-12-02/seguimiento-corrector/ACTA_CIERRE_QA.md) y el [informe original del probador](RETEST_REPARTO_2026-12-02/RESULTADO.md). Los informes se conservan como registro de cada momento.

## Resultado funcional

**TMS-QA-006 / EXT-LIQ-03 pasó el retest técnico integrado** en la sesión independiente de Dylan. La evidencia está en el commit 28be5a15a1e0e4d5d0937994e4b49d8807e88015. La base de desarrollo servida fue 3aa86378f7ec17d3923603f14bf5b7220c318859, distinta del commit documental recibido por el probador. El alcance probado fue reparto sobre esa base, con adaptador QA y BD aislada.

El probador comprobó caso válido, carga sin falso vacío, HTTP 503 con mensaje diferenciado, recuperación, vacío real y bloqueo por falta de adjudicación TENDERING. El cotejo final acredita una fila de pedido entregado e incluido y una casa al 100% por USD 125.50. El 503 y el error de lectura son el fallo inducido del recorrido. El fixture TENDERING conserva un pedido y devuelve BASE_NO_DEFINIDA con Emitir deshabilitado. La ausencia o el error de la mercancía tienen el comportamiento observado que recoge el contrato.

Codex cotejó los seis resultados, el reporte de red, el cotejo final, los hashes de las tres fuentes servidas, los 46 archivos del manifiesto y los 47 archivos del ZIP, incluido el manifiesto. Comprobó CRC, identidad entre ZIP y blobs y que los dos snapshots de persistencia coinciden. Kiro revisó en solo lectura cuatro reportes acotados. Codex contrastó las observaciones con los reportes adicionales. La comprobación de integridad es propia del corrector; la ejecución del navegador y las lecturas de BD corresponden al probador.

**Cero emisiones nuevas.** Los dos carriles quedan conservados, MISSING y EMPTY siguen intactos y se conservan las tres liquidaciones anteriores. Ocho tablas tienen evidencia de igualdad excluyendo los diez IDs nuevos. No se amplía esta conclusión a otras tablas ni se altera la evidencia de navegación. No se requiere cambio de producto para los casos probados. Los recorridos aprobados previamente mantienen su alcance y atribución.

## Mobile y schema.sql

- Entrega Mobile 5f5c4c7ea37518e4a121ac48c2ebea4420140508 confirmada mediante acceso autenticado. Las cinco copias de documentos aportadas por el probador coinciden byte por byte con las descargadas de Mobile. El PR #7 está abierto en borrador hacia main, head 8d61f8a9e460fb5fe761c5b24ed0972e89bd963a, sin merge. El head del PR es la versión de producto y el otro SHA corresponde a la entrega de evidencia. Ver [datos de Mobile](RETEST_REPARTO_2026-12-02/mobile-remote.json).
- El probador tuvo acceso al SQL fuente de QA y verificó su SHA256 contra el manifiesto. La copia fuente tiene 311672 bytes y 548 secuencias CRLF. El blob común publicado por TMS y Mobile tiene 311124 bytes y cero CRLF. Al cambiar los 548 CRLF de la fuente por LF, el probador obtuvo identidad de bytes. Codex verificó que el hash y tamaño del blob, el hash declarado y los conteos publicados son coherentes. El cotejo directo de la fuente QA lo hizo el probador. Esto resuelve la discrepancia documental anterior. Se conservan los hashes originales y no se ejecutó el esquema. Ver [comparación](RETEST_REPARTO_2026-12-02/schema-comparison.json).

## Cierre formal pendiente

El dictamen original del motor permanece **NO APTO PARA QA, 64%**. La prueba local de la candidata P2 quitó la autocoincidencia con cuatro regresiones verdes. La revisión e incorporación corresponden al propietario de Intelix/DevSecOps. En esa candidata siguen abiertos R1, R3, R6 y P3. Este retest funcional no ejecutó ni cambió el motor.

En la base probada, common-services declara CorsAllowOrigin=* en dev, QA y prod y lo aplica por referencia en la configuración CORS de su API HTTP. La revisión local reprodujo que el motor omite ese par template.yaml/samconfig.toml y atribuye R6/P3 al demo ws-local.mjs al agregarlo. Jean y DevSecOps deben comprobar los orígenes efectivos de AWS y confirmar las listas autorizadas. Intelix debe revisar la detección del CORS declarado en IaC. El resultado no acredita la configuración efectiva de un despliegue.

El responsable AI-DLC debe identificar el intent y resolver la trazabilidad. Las firmas de desarrollo y funcional quedan pendientes. Se conserva el entorno, las decisiones de datos y el historial. Jean decide sobre los recursos compartidos y el despliegue.
