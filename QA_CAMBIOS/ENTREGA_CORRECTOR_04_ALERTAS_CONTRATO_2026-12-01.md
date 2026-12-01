# Entrega 04 — MOB-QA-006 alertas / TMS-QA-008

Fecha UTC 2026-12-01T14:04:39.659Z. Propietario corrector TMS. Alertas P3 histórico; contrato P2. LISTO PARA RETEST independiente.

Base local 2f47c06775bfef382bf6a32b2c3b55c58b6f9525. Se integraron los candidatos en backend/local/serve.py y backend/alerts/src/app.py: registro de alerts y exportación de ROUTES usada por handler. No cambian PUBLIC_STACKS/PUBLIC_ROUTES, authorizer, permisos ni digest_handler. El servicio antiguo 4000 no se reinició: no se afirma que haya cargado la corrección. Runtime QA nuevo 4105 usa backend cf700b94c38400e43f770478bfd8066a1d651256 recibido y estos overlays.

Regresión nueva backend/tests/test_local_alerts.py usa build_routes y servidor HTTP reales: ruta única privada; 401 sin token; 403 con token rechazado; 200 con filtro real de módulo/país; sin permisos devuelve lista vacía; digest no expuesto. Identidad y filas sintéticas en esa prueba. Antes del cambio: fallo esperado porque había cero rutas de alertas. Después: 11 pruebas focales aprobadas, salida 0.

Además se comprobó el proceso QA real con login, bcrypt/JWT y PostgreSQL aislados, sin authorizer falso: login 200, alertas 401/403/200 y digest 404. Evidencia corrector-r02-20261201/http-probe.json. No acredita permisos de un Liquidador real ni ningún despliegue.

El contrato conserva la ruta REFERENCE corregida por terceros y completa el lector AST sin ejecutar fuentes. Resuelve nombres previos, diccionarios, tuplas y aritmética numérica. Se eliminan omisiones: si falta la referencia o una constante, falla. Tracking exige exactamente photo_invoice/signature/photo_product y Mobile exactamente esa lista más photo_return. No se amplía el conjunto arbitrariamente ni se retira photo_return.

Antes: 22 aprobadas, 1 fallo EVIDENCE_KINDS, 2 omitidas. Después: 25 aprobadas, 0 omitidas, salida 0. Consumidores de recuperación/photo_return del backend recibido: 4 aprobadas, 68 no seleccionadas, salida 0. Las tres mutaciones del informe previo son evidencia histórica; no se suman como ejecución nueva.

Comandos desde TMS:

- backend/.venv/Scripts/python.exe -m pytest backend/tests/test_local_alerts.py backend/tests/test_alerts.py -q -p no:cacheprovider
- backend/.venv/Scripts/python.exe -m pytest backend/mobile/tests/test_web_contract.py -q -ra -p no:cacheprovider
- backend/.venv/Scripts/python.exe -m pytest ../.test/corrector-r02-20261201/tms/backend/mobile/tests/test_driver_api.py -q -p no:cacheprovider -k "upload_url_recovers or upload_url_with_client_id or return_photo_is_resolved"

Las suites con conftest homónimos se ejecutan en procesos separados. El primer intento conjunto falló en colección; no era evidencia de producto. Otro intento detectó decoradores restantes y se corrigió antes del verde. No hay skips nuevos.

Diff completo: corrector-r02-20261201/tms-corrector.patch; archivos finales íntegros en tms-final/. Incluye REFERENCE preexistente como acumulación contra la base exacta. Aplicación limpia comprobada sobre exportación de esa base, salida 0. No hay commit/push.

PREPARACION_UI: http://localhost:3005 con API 4105 y usuario QA administrador del manifiesto integrado. Solo lectura de alertas; no enviar digest/correo ni modificar permisos/configuración para obtener resultados. Fixture local no tiene vencimientos reales; pruebas de filtrado usan filas sintéticas. CLI puede repetir probe_http.py, sin exponer tokens. La extensión comprueba representación por separado. No usar ese administrador como sustituto de TMS-QA-003.

MOB-QA-006 de zona horaria, GPS e inventarios compartidos sigue histórico/no revalidado; no se cambió configuración. Las decisiones pendientes conservan su responsable. Retiro/conservación del entorno en PREPARACION_UI_INTEGRADA_R02_2026-12-01.md.
