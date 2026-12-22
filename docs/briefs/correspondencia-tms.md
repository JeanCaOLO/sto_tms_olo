# Correspondencia del TMS

En AWS dev, el TMS envía las proformas por SMTP con TLS desde un buzón global. El módulo Configuración incorporará una sección de Correspondencia para administrar cómo se preparan, validan y envían los correos.

El usuario aprobó la implementación con entrega limitada a AWS `dev`.

## Alcance acordado

- Usar `aplicacionesolo@ologistics.com` como remitente global de Proformas, con configuración y credenciales disponibles únicamente en el backend. Alojar en AWS las credenciales que necesite el servicio desplegado. La primera entrega se limita a AWS `dev`.
- Habilitar envío manual y automático en Proformas desde el lanzamiento. El envío automático se activa cuando una proforma pasa a Aprobada y coincide con una regla activa. Las aprobaciones anteriores quedan disponibles para envío manual.
- En el envío automático, dirigir la proforma al correo del transportista y usar las copias definidas por la regla activa.
- Incorporar Correspondencia dentro de Configuración. Al inicio, solo la cuenta autenticada `admin@ologistics.com` podrá consultar y cambiar esta configuración. El servidor debe aplicar el mismo permiso a cada operación de administración.
- Permitir configurar disparadores, reglas, formatos, plantillas, validación de direcciones y adjuntos o contenido adicional. Mantener una sola configuración por comportamiento y definir qué se comparte entre módulos.

## Transporte y control en dev

- La Lambda de correo usa `smtp.gmail.com:465` con TLS implícito. El remitente y usuario SMTP corresponden a `aplicacionesolo@ologistics.com`.
- El secreto `/dev/tms/tarifas/smtp` en `us-east-2` contiene `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` y `SMTP_SECURITY`. La Lambda usa permisos de solo lectura para ese secreto.
- Correspondencia permite verificar la conexión SMTP. El transporte se configura en AWS y no requiere que un operador conecte su cuenta de Google.
- Tarifas exige una proforma aprobada y valida los permisos de envío. El registro persistente coordina las vías manual y automática.

## Diseño aprobado

### Correspondencia en Configuración

- **Reglas.** Seleccionar el evento de aprobación, activar o pausar reglas y filtrar por país y transportista. Cada regla usa una plantilla publicada y puede añadir copias. Una prioridad explícita resuelve reglas superpuestas. La publicación advierte sobre cruces y rechaza empates. En ejecución, una configuración incompatible bloquea el envío y deja el motivo en el historial.
- **Plantillas y formatos.** Editar asunto, texto, HTML saneado, idioma y nombre de archivo. Usar un catálogo común de variables permitidas. Previsualizar con datos sintéticos y publicar versiones con historial y restauración. Usar el idioma de la regla o del país y un idioma de respaldo configurado. Adjuntar el PDF de la proforma como opción base y permitir contenido adicional controlado, como firma o aviso. Los adjuntos adicionales requieren una fuente aprobada del TMS, límites de tamaño y tipos admitidos.
- **Destinatarios.** Validar formato, eliminar duplicados entre Para, CC y CCO y mostrar la lista resuelta en la vista previa. Si la dirección requerida o una copia configurada es inválida, dejar el envío pendiente de revisión sin transmitir el PDF. Conservar la revisión manual del mensaje para usuarios con permiso de envío y validar en el servidor cualquier edición según la misma política. En `dev` solo se puede enviar a direcciones de prueba autorizadas. No enviar a direcciones reales por sustitución silenciosa.
- **Conexión y control.** Mostrar buzón esperado, conexión, última verificación, pausa automática y un envío de prueba con datos sintéticos. La pantalla y la API de administración, prueba y auditoría requieren la identidad verificada de `admin@ologistics.com`. Resolver el permiso con la identidad autenticada y su cuenta TMS activa. Los operadores autorizados conservan el botón de envío dentro de Proformas.
- **Historial.** Mostrar origen manual o automático, proforma, regla, versión de plantilla, estado, hora y resultado. Registrar altas, cambios, publicaciones, pausas y reintentos con actor. Aplicar límites de retención y evitar credenciales, cuerpos y adjuntos en los logs.

### Envío compartido

1. Al confirmar la aprobación, guardar el trabajo automático de forma persistente y coordinada con la transición. No hacer depender la aprobación de la respuesta de Gmail. Un envío manual encola la misma operación después de validar los permisos existentes.
2. Resolver una sola regla para el evento y registrar la versión y los destinatarios del envío. El backend valida que la proforma siga siendo elegible. La ruta actual obtiene el PDF del navegador, así que hace falta generación de servidor desde los datos de la proforma. Verificar equivalencia de folio, ítems, moneda y total con el PDF actual.
3. Reservar de forma atómica el envío inicial compartido por ambos orígenes. Si coincide un clic manual con el trabajo automático, mostrar el envío existente y su estado. Usar `email_sent_at` como proyección de la confirmación del backend. Un reenvío requiere una acción explícita, un motivo y un registro independiente.
4. Enviar por SMTP con TLS desde el buzón global. Registrar el identificador del mensaje y mostrar **Aceptado por el servidor SMTP** cuando se recibe confirmación. Reintentar con límite los rechazos temporales confirmados. Si se pierde la conexión después de transmitir el mensaje sin obtener confirmación, marcar **Resultado por verificar** y esperar revisión. Una credencial inválida mantiene los trabajos en cola.
5. Migrar plantillas y preferencias vigentes por país a una única configuración administrada en Correspondencia. Conservar los datos y revisar la equivalencia de valores antes de activar reglas. Sustituir la configuración duplicada de Proformas por un enlace autorizado a Correspondencia. Retirar el inicio de sesión de Google por operador, el borrador externo y el marcado manual de enviado cuando esté habilitado el envío global.

### Entrega en AWS dev

| Paso | Resultado verificable |
| --- | --- |
| Confirmar el buzón | Autenticar SMTP con la cuenta `aplicacionesolo@ologistics.com` y verificar que el remitente configurado coincida. |
| Preparar el secreto | Verificar la cuenta, región y stack de `dev`. Cargar los parámetros SMTP autorizados en AWS Secrets Manager. El runtime recibe la referencia y lee solo el secreto requerido. Mantener credenciales y tokens fuera del frontend, repositorio, parámetros visibles y logs. Ajustar SAM y permisos mínimos con el flujo de infraestructura del proyecto. |
| Entregar Correspondencia y Proformas | Aplicar cambios de datos con migración revisada. Probar vista previa, validación, versionado, auditoría y acceso permitido o denegado desde interfaz y API. Probar activación, pausa y resolución de reglas, envíos simultáneos, credenciales SMTP inválidas y respuesta incierta del servidor. |
| Activar en dev | Usar una regla habilitada, proformas sintéticas y destinos de prueba autorizados. Confirmar envío manual y automático, remitente recibido, copias, PDF, persistencia y ausencia de duplicados. Validar que pausar detenga la automatización y que un destinatario fuera de la lista quede bloqueado. |

La puesta en marcha depende del consentimiento del buzón, la revisión de los permisos AWS y las puertas de seguridad y despliegue del repositorio. Las credenciales locales existentes no demuestran que el buzón ya esté autorizado.

## Evidencia en AWS dev

- La migración 83 se aplicó en el bastión por SSM. Se verificaron el registro, los permisos y el índice de deduplicación. Tarifas, el Scheduler y la interfaz de Amplify están activos.
- Correspondencia desapareció después del job 47 de Amplify. El script habitual omitía `VITE_TMS_GLOBAL_MAIL`. Se añadió la variable al script exclusivo del sandbox y se publicó el job 48. Se confirmó que la sección apareció con la cuenta administradora.
- **Manual:** `SMTPQA-3640778-MANUAL`, aceptado por SMTP el 21 de diciembre. El envío se inició con **Enviar por correo** desde una proforma sintética aprobada.
- **Automática:** `SMTPQA-3640778-AUTO`, aceptado por SMTP el 22 de diciembre. El trabajo se creó al aprobar una proforma sintética que coincidía con una regla activa dedicada a su transportista.
- Los dos envíos se dirigieron a `jrodriguezm@ologistics.com` desde `aplicacionesolo@ologistics.com`. El servidor SMTP aceptó ambos y el destinatario confirmó su recepción.
- Después de comprobar ambas pruebas, se retiró la regla de QA y se restauró la pausa inicial de automatización en la versión 34. El historial permanece como evidencia. No se usó localhost para las pruebas.
- Se retiraron del stack dev la ruta y los recursos OAuth que había creado para el envío global. Los secretos OAuth quedaron retenidos para recuperación. Se retiró el directorio efímero de QA en el bastión. La última verificación confirmó la autenticación SMTP y el Scheduler activo.
