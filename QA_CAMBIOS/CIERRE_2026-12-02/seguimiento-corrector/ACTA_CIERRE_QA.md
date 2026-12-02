# Acta de cierre QA de TMS y Mobile — 2 de diciembre de 2026

**QA Gate bloqueado.** El retest integrado de reparto sigue pendiente. El motor mantiene cuatro hallazgos críticos en la candidata. El responsable del flujo debe identificar el intent. Las firmas de desarrollo y funcional quedan pendientes.

## Versiones y fuentes

| Fuente | Versión y verificación |
| --- | --- |
| Entrega TMS | origin/entrega/cierre-qa-20261202 en a14e46d3298212192c27851f529cdadfcc3e430e, confirmado por Git. No se encontraron entregas TMS posteriores bajo origin/entrega/*. |
| TMS probado | 3aa86378f7ec17d3923603f14bf5b7220c318859, padre de la entrega y HEAD de origin/dylan-tarifas. origin/main estaba en 0da565de6782212e3187c4e4eb9cf81c9365a6c0. |
| Entrega Mobile | 5f5c4c7ea37518e4a121ac48c2ebea4420140508, según la entrega TMS. Este host no pudo verificar el ref ni leer sus cuatro archivos de cierre: Git requirió credencial, el acceso no autenticado a GitHub respondió 404 y el objeto no existe en el clon. |
| Mobile publicado | 8d61f8a9e460fb5fe761c5b24ed0972e89bd963a y PR #7 en borrador hacia main, según el cierre recibido. Merge y despliegue sin acreditar. |

El manifiesto TMS declara 12 archivos. Seis coinciden por bytes y cinco tras restaurar CRLF. El blob publicado de soporte/qa/schema.sql difiere aun normalizando CRLF/LF. El JSON manifest-validado-tms.json conserva los dos hashes. QA coordinador debe aportar el hash de la fuente conservada y explicar la diferencia. Se preservó el manifiesto original y no se usó ese SQL. Los informes privados originales, incluidos los del revisor, siguen en la otra máquina.

## Aceptación funcional por recorrido

Los resultados recibidos se atribuyen a QA y al revisor independiente del cierre. La entrega identifica a /root/retest_mobile_independiente para las tres monedas, Proformas y Alertas. Las rondas anteriores se citan por la entrega TMS y el traspaso del usuario. La copia Mobile del dictamen detallado sigue pendiente de reconciliación.

| ID o recorrido | Criterio | Evidencia y estado |
| --- | --- | --- |
| MOB-QA-003/004 | Artículos, cantidades y saldos correctos. Conflicto 409 desde outbox, persistencia y replay sin duplicados. | Aprobación independiente previa, según la entrega. No repetido. |
| TMS-QA-004 / MOB-QA-002 | Cadena V2 hasta almacén, dos recepciones y bloqueo/liberación. | Aprobación independiente previa. No repetido. |
| MOB-QA-001 / TMS-QA-005 recaptura | IDs y client_id originales, vínculos, bytes e idempotencia. | Aprobación independiente previa en fixture aislado. Lote histórico fuera del cierre. |
| MOB-QA-005 | HTTP 200/503/200 atribuible, selección y dos unidades conservadas. | Aprobación independiente previa. |
| MOB-QA-007 | Foco inicial, contención de teclado y retorno al disparador. | Aprobación web independiente previa. Lector de pantalla y dispositivos físicos quedan fuera de esa evidencia. |
| TMS-QA-006, emisión | USD 125.50, VES 246.75, CRC 50000.00. Historial, desglose congelado, reapertura y SQL. | Aprobado por el revisor. Una emisión por ruta en este entorno. VES corresponde al país QA QV. |
| TMS-QA-003 | Liquidador con view y sin edit. Aprueba por rol, rechaza por usuario asignado. Persistencia, auditoría y reclamo. | Aprobado por el revisor aislado. Sin JWT 401, fuera de turno o sin asignación 403, país ajeno 404. El UPDATE de autoasignación de LIQ-QC-001 es legítimo. La anulación no se ejecutó. |
| TMS-QA-008 / MOB-QA-006 | Login HTTP real, alcance por país, licencia permitida, contratos y país ajeno excluidos. | Aprobado por el revisor. Evidencia del rol y campana en QA aislado. |
| TMS-QA-006 / EXT-LIQ-03, reparto | Carga sin falso vacío, error distinguible, vacío real, requisito con bloqueo legítimo y caso válido coherente. | 13 pruebas propias pasaron. Kiro y Codex comprobaron el contrato en 3aa86378. Retest integrado independiente pendiente en la máquina de QA. No hubo defecto nuevo confirmado ni cambios de producto. |

No se reabren el residuo compartido TMS-QA-001, la retención de TMS-QA-002 ni el lote histórico TMS-QA-005. Jean conserva el control del despliegue y de esas decisiones de datos.

## Certificación pública con login

El original publicado queda en ../certificacion-publica.json. Dictamen NO APTO PARA QA, 64%, R1/R3/R6/P2/P3. El traspaso registra salida 1. El comando directo del motor de la misma base devolvió salida 2, que es el código documentado para NO APTO. Se conserva la discrepancia sin reinterpretar ni corregir el registro previo.

| Control | Diagnóstico y siguiente acción |
| --- | --- |
| R1 | El regex detecta sufijos como continue_token y materiales de tests JWT, cuyo contexto no clasifica. Las referencias publicadas no prueban fuga real. El responsable de Intelix/DevSecOps debe comprobar el ciclo de vida de las referencias señaladas y ajustar la precisión del detector. La regresión debe incluir un token efímero o un valor deliberadamente generado por test, y comprobar que un secreto literal realista colocado incluso bajo tests o herramientas sigue siendo reportado. No publicar valores. |
| R3 | El endpoint Google callback está público por diseño. Antes de guardar, app.py verifica state firmado y usa el usuario validado. Pasaron 25 pruebas de tarifas-mail, incluidas alteración, vencimiento, callback inválido y callback válido. DevSecOps debe revisar el contrato puntual y cómo se acredita en el motor. La regresión debe mantener el hallazgo para cualquier otra ruta protegida sin auth y para un callback que carezca de la validación. |
| R6/P3 | ws-local.mjs responde con origen abierto. En la base probada package.json lo registra como ws:local, Amplify empaqueta out, y SAM Realtime usa CodeUri src/ y API WebSocket. El CORS del demo no acredita CORS efectivo de un despliegue. DevSecOps debe verificar el inventario y configuración efectiva de las superficies públicas y cómo delimitarlas en el motor. Regresión propuesta: demo sustentado por evidencia fuera de los empaquetados y detectores activos para CORS abierto/CSP desactivada en rutas empaquetadas. |
| P2 | El verificador coincidía con su propio texto diagnóstico. La candidata cambia ese texto y conserva el detector. Cuatro pruebas confirman la corrección y que las configuraciones inseguras y la ausencia de evidencia TLS siguen fallando. Aplica y revierte en limpio. Responsable de Intelix/DevSecOps debe revisar la candidata antes de incorporarla. |

Las salidas completas de la reproducción local se conservan en el equipo del corrector. Ambos obtuvieron 64% y salida 2. P2 dejó de ser crítico abierto, pero la candidata mantiene los otros cuatro. El resultado pertenece a la exportación de prueba. No prueba HTTPS, cookies ni CORS de producción.

## Comandos propios ejecutados

Comandos sobre exportaciones del commit TMS indicado, salvo tracker en el clon local. Los cambios temporales se limitan al diagnóstico P2 y su prueba.

| Comando | Salida y evidencia |
| --- | --- |
| node node_modules/vitest/vitest.mjs run src/lib/tarifas/__tests__/tripSettlement.base.test.ts src/lib/tarifas/__tests__/tripSettlement.contrato.test.ts src/pages/liquidaciones/components/CalculationSidebar.allocation.test.tsx | 0. Tres archivos, 13 pruebas. |
| python -m pytest backend/tests/test_tarifas_mail.py -q | 0. 25 pruebas. |
| node --test scripts/verificacion/tests/seguridad-p2.test.mjs | Antes 1, tres pruebas pasan y falla la autocoincidencia. Candidata 0, cuatro pasan. |
| git apply --check, git apply y git apply --reverse --check p2-intelix.patch | 0, 0 y 0 sobre exportación limpia. Diff limitado al texto diagnóstico y una prueba nueva. |
| node scripts/verificacion/lib/linter-incremental.js --proyecto EXPORT scripts/verificacion/verificadores/seguridad.js scripts/verificacion/tests/seguridad-p2.test.mjs --json | 0. Dos archivos, cero hallazgos y cero HARD-STOP en este diff. |
| node scripts/verificacion/analizador.js --proyecto EXPORT --salida EVIDENCIA --formato json --exposicion publica --alcance estandares --idioma es | 2 en ambas ejecuciones. La candidata conserva cuatro críticos. |
| python .kiro/skills/intelix-task-tracker/check_drift.py | 1. Tres intents en default y sin active-intent válido. |
| kiro-cli.exe chat --no-interactive --trust-tools=fs_read | 0. El primer intento informó EISDIR por falta de rutas exactas. El segundo leyó los tres archivos exportados y diagnosticó el requisito, sin cambios. |
| docker ps --filter name=qa-cierre-20261202 y consulta TCP 3007/4111/4112/15437 | Docker 1 por motor local no disponible. Cero listeners de QA. Sin acceso a la BD ni al navegador QA. |

Los hashes de evidencia independiente están en ../estado-verificado.json. Los archivos privados para cotejarlos están en la máquina de QA.

## QA Gate y conservación

- Criterios de aceptación de unidad pendientes por reparto UI. Las pruebas automatizadas acotan el diagnóstico.
- R1, R3 y R6 no se cierran por observación manual. R5, R7 y R8 requieren la evidencia respectiva de pipeline, sanitización del recorrido y STRIDE para completar la DoD. El linter focal no sustituye esos controles. R2 y R4 siguen el análisis de la base y requieren evidencia acorde a la unidad.
- R9–R12 de Pre-Deploy se mantienen sin autorización. El dictamen negativo y la DoD abierta bloquean R11. DevSecOps debe aportar verificación efectiva y su registro de controles diferidos cuando corresponda.
- El responsable AI-DLC debe identificar el intent correcto por su unidad y plan. Cursor, tracker e índices quedaron conservados.
- Se preservaron el índice y los cambios locales. Ningún comando de esta intervención operó 8081, credenciales, datos, fixtures consumidos, triggers o despliegue. En QA, conservar la evidencia original, la autoasignación CRC y el lote histórico.
- Firma de desarrollo **pendiente**. Firma funcional **pendiente**. Ambas se recaban después del retest y de levantar los bloqueos normativos y de trazabilidad.
