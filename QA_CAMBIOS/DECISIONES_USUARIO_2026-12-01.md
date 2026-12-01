# Decisiones del usuario sobre dependencias externas

Registro: 2026-12-01T18:27:35Z. Fuente: instrucciones expresas del usuario en esta conversación. Este registro no concede aprobación humana de tareas o gates AI-DLC, ni autoriza despliegues, migraciones compartidas o cambios de permisos.

| ID | Decisión | Estado y consecuencia |
|---|---|---|
| TMS-QA-001 | Posponer la decisión sobre el residuo compartido. | DECISIÓN POSPUESTA. Conservar registros y evidencia; no ejecutar limpieza ni repetir el retiro de acceso. No bloquea pruebas nuevas en aislamiento. |
| TMS-QA-002 | Conservar el historial existente y realizar las nuevas pruebas en BD aislada. | RETENCIÓN DECIDIDA. Conservar historia, relaciones y trigger inmutable. La eliminación compartida no forma parte del cierre autorizado; documentar conservación y validar que las pruebas nuevas permanezcan aisladas. |
| TMS-QA-003 | Confirmación posterior: el rol o usuario elegido para una fase debe poder aprobar/rechazar; incluye al Liquidador. | POLÍTICA CONFIRMADA. Corregir la autorización de la decisión sin conceder edición general ni modificar permisos compartidos. Conservar autenticación, acceso al módulo, país, empresa, turno y asignación. |
| TMS-QA-005 | Conservar ahora el lote histórico y validar primero recaptura en una cola nueva aislada. | CONSERVACIÓN ACTUAL DECIDIDA. No intervenir en 8081 ni su almacenamiento/cola. El destino final histórico se revisará después de la validación aislada. |

Estas decisiones actualizan las descripciones anteriores que agrupaban los cuatro IDs como decisiones íntegramente pendientes de Jean. No acreditan ejecución de limpieza, configuración de permisos, recuperación histórica ni aprobación independiente.

## Aclaración de Proformas

Las fases no tienen un reparto universal fijo entre roles. Se configuran por país y cada proforma conserva una copia de las fases activas al crearse. Cada fase se asigna a un rol o a un usuario concreto; solo la primera fase pendiente puede decidirse. El backend exige además permiso edit en tarifas.proformas y alcance válido sobre la proforma. Un administrador no sustituye al aprobador de otra fase; puede omitir una fase pendiente con motivo según las reglas existentes.

El caso TMS-QA-003 prueba dos controles distintos: acceso general al módulo y asignación/turno de la fase. El 403 histórico ocurrió porque se exigía edición general antes de comprobar la asignación. A las 2026-12-01T20:20:31Z se registra la política confirmada por el usuario y la corrección en candidata: aprobar/rechazar admite acceso de lectura y exige la asignación/turno reales; las demás operaciones mantienen edición. El acceso de lectura al módulo sigue siendo necesario para el recorrido UI y no se concede automáticamente por esta corrección. No se modificaron roles compartidos.

Referencias: QA_CAMBIOS/HALLAZGOS.md; backend/tarifas/src/proformas_api.py; backend/tarifas/src/proformas_flow.py; src/lib/tarifas/proformas/createProforma.ts; docs/work/2026-10/2026-10-20-proformas-tarifador.md; docs/work/2026-10/2026-10-26-proformas-secciones-reclamos.md.
