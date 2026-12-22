# ADR 001 — Correspondencia y envío de proformas

## Estado

Diseño funcional y ADR aprobados para Construction en `dev`. La puesta en marcha en AWS sigue el flujo de infraestructura del proyecto. El [plan de Correspondencia](../briefs/correspondencia-tms.md) define el alcance y los criterios de aceptación.

## Decisión

- **Domain.** Proformas aprobadas, reglas con prioridad, plantillas versionadas, destinatarios y estados de envío. El intento inicial tiene una identidad única por proforma. El reenvío explícito requiere motivo y queda auditado por separado.
- **Application.** La aprobación captura una intención de envío en la misma transacción. La acción manual usa el mismo registro de trabajos. El procesador toma un trabajo en forma atómica, confirma elegibilidad, genera el PDF y registra el resultado. Los reintentos excluyen los resultados inciertos hasta su revisión.
- **Infrastructure.** Conservar React para la administración y AWS Lambda para la API, el procesamiento de trabajos y Gmail. El volumen esperado es por eventos de aprobación y acciones puntuales. Lambda reutiliza las dos fronteras de red existentes y evita operar un servicio ECS o Fargate permanente. La Lambda de Tarifas accede a Aurora. La Lambda de correo, fuera de la VPC, accede a Google y usa llamadas internas de alcance limitado para consultar y actualizar trabajos.
- **Ambientes.** La plantilla SAM conserva la parametrización `dev/qa/prod`. Activar solo `dev` en esta entrega, con destinatarios autorizados de prueba, trabajos sintéticos y activación automática controlada. Los otros ambientes quedan sin cambios.
- **Secretos.** El cliente OAuth y la autorización del buzón global se guardan en AWS Secrets Manager. Las variables de entorno del runtime solo contienen referencias y opciones no sensibles. Usar IAM de mínimo privilegio para el secreto de cada ambiente y para invocar únicamente la función del módulo requerida.
- **Exposición.** Correspondencia es una interfaz de acceso interno para la operación corporativa. API Gateway reutiliza su authorizer de sesión. La API valida la identidad TMS activa de `admin@ologistics.com` para administración, vista previa, prueba e historial. Los operadores usan permisos de Proformas. OAuth de Google autentica el buzón de servicio. Si se usa callback, solo esa ruta es pública y verifica su estado de sesión firmado, vencimiento e identidad del buzón antes de guardar tokens.
- **Datos.** Aurora PostgreSQL, base de datos OLTP, conserva configuración, versiones, auditoría y trabajos de envío. Una migración versionada respeta la nomenclatura existente y preserva preferencias por país antes de activar reglas. El historial histórico de proformas no se reenvía ni se reescribe al habilitar el módulo.

## Verificación

Comprobar que dos solicitudes concurrentes producen un solo intento inicial. Probar fallo definitivo, límite temporal, revocación OAuth y respuesta de Gmail incierta. Revisar que la vista previa nunca envíe correo, y que el PDF automático reproduzca ítems, moneda y total del PDF manual. Verificar permisos de interfaz y API y activar solo con la lista de prueba de `dev`.
