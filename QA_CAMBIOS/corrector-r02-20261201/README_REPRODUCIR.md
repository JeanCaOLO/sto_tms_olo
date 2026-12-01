# Reproducción y alcance del paquete R02

El código está local y en los artefactos, sin commit, push, migración compartida ni despliegue. Solo Jean despliega. No ejecutar estos preparadores sobre un entorno existente para comprobar una entrega.

## Artefactos y bases

- tms-corrector.patch: nueve archivos contra 2f47c06775bfef382bf6a32b2c3b55c58b6f9525. Incluye REFERENCE ya corregido por terceros antes de esta sesión. tms-final/ contiene sus fuentes íntegras.
- backend-runtime-cf700b94.zip: backend completo recibido cf700b94c38400e43f770478bfd8066a1d651256, con overlays de alerts/app.py, local/serve.py y contrato. No contiene .env real, credenciales, venv ni filas de BD.
- tms-web-final.zip y tms-web-final/: snapshot completo del frontend local con cambios ajenos conservados, dependencias declaradas y pnpm-lock.yaml; no contiene node_modules/.env real.
- En Mobile QA_CAMBIOS/corrector-r02-20261201/: mobile-cumulative.patch (21 archivos contra db3fc6807cfda2ac09e65fa2656adf1fb7cf29a2), mobile-final.zip y mobile-final/frontend/ (121 archivos). Acumula 003/004/005, Field/ref preexistente, recaptura y accesibilidad. No aplicar sobre otro acumulado a ciegas. No cambia dependencias de producto; package.json agrega test:web y separación del arnés de host.
- schema.sql: solo esquema PostgreSQL/PostGIS, 0 COPY y 0 INSERT de datos. schema_sha256 en environment.json.
- simulator/: inyector existente copiado, único ajuste de código puerto 4102 a 4107; control independiente. Nunca sustituir el control histórico.
- manifests/hash-manifest.json y patch-roundtrip.json: hashes y aplicación real de ambos parches sobre exportaciones limpias; 0 diferencias en 121 archivos Mobile y 9 archivos TMS, normalizando CRLF/LF. Ambos git apply --check y git apply terminaron 0.

El ZIP backend reproduce el PR #51 ya recibido; no se vuelve a solicitar ni se declara integrado en el árbol antiguo. La rama Mobile original permanece intacta para proteger 8081. Las candidatas se sirven desde copias nuevas.

## Entorno disponible ahora

Ver environment.json, environment-runtime.json y PREPARACION_UI_INTEGRADA_R02_2026-12-01.md. El contenedor/BD se conservan; no repetir prepare_database.py ni seed_v2.py, seed_tarifas.py o seed_recapture.py en este destino. balance_fixture.py reserve sigue sin activar y requiere coordinación con UI. verify_preparation.py es solo para el estado inicial entregado, no para después de consumir UI.

Conexión de scripts siempre local, sin carga de .env: qa_env.py verifica ID/owner/binding antes de conectar. La única clave es aleatoria y exclusiva del contenedor; no se imprime. Los usuarios/contraseñas QA están solo en .test/corrector-r02-20261201/qa-access.local.json; el paquete público no los incorpora. El secreto JWT aislado se deriva del secreto local del contenedor y nunca usa credenciales reales.

## Reproducción en máquina limpia

1. Comprobar Docker Desktop, Node 24 compatible con node:sqlite y Chrome instalado. Usar las dependencias Python del proyecto (pg8000, bcrypt, PyJWT, boto3 y pytest); Python usado aquí 3.13. Mobile Expo 58.0.21, React 19.3.0, React Native 0.88.1. No actualizar versiones para ejecutar QA.
2. Trabajar en otra copia limpia, sin servicios/colas del usuario. Extraer backend-runtime-cf700b94.zip en WORKSPACE/.test/corrector-r02-20261201/tms/; el ZIP contiene backend/. Extraer tms-web-final.zip en una carpeta propia y mobile-final.zip en otra (contiene frontend/). Instalar desde los locks con el gestor disponible si faltan dependencias; no copiar .env compartidos.
3. Para crear una corrida nueva, copiar SOLO archivos .py/.mjs/.js/.ts de esta carpeta y schema.sql a TMS/QA_CAMBIOS/corrector-r02-run/. No copiar environment.json ni los reportes/fixtures resultantes: son evidencia de esta corrida. Así los scripts rechazan cualquier contenedor/manifiesto preexistente. Los scripts calculan TMS desde dos padres; conservar ese nivel bajo QA_CAMBIOS. El destino de backend SOURCE sigue siendo la ruta aislada indicada en el paso 2.
4. Desde TMS, con Python del proyecto: ejecutar en orden corrector-r02-run/prepare_database.py, seed_v2.py, seed_tarifas.py, seed_recapture.py. No hay --resume, DROP o reutilización de BD; si algo falla, conservar reporte y diagnosticar. El arranque espera TCP definitivo de PostgreSQL, no el servidor temporal por socket de initdb.
5. Ejecutar serve_isolated.py en proceso propio: 4105 web y 4106 Mobile, ambos 127.0.0.1, handlers/SQL/login/authorizer reales. Usa el almacén local de evidencias existente, HMAC y archivos; no S3. No llama load_env_files ni load_env compartidos. Mantener su candado común porque comparten conexión. Con las APIs arriba, ejecutar balance_fixture.py prepare para añadir catálogo agotado/libre/ambiguo; no ejecutar reserve todavía.
6. Iniciar Vite de la copia web en 127.0.0.1:3005 con EFLOW_API_URL=http://127.0.0.1:4105; --strictPort. Iniciar Expo de la copia Mobile en localhost:8085 con MOBILE_API_TARGET=http://127.0.0.1:4106. No definir EXPO_PUBLIC_API_BASE hacia otro destino. Para pruebas simuladas usar otra copia/origen 8086 y simulator/mock-api.py en 4107. No abrir 8081.
7. En esta máquina se reutilizaron dependencias instaladas. Cada paquete se enlazó y expo-sqlite se copió físicamente a cada copia; una junction global de node_modules a otra raíz produce worker.bundle 404. Una instalación propia desde lockfile evita ese problema. No aplicar --clear global ni cambiar permisos para resolverlo.
8. Ejecutar primero el test tarifas-http.test.ts con la configuración copiada en la carpeta de esa corrida: emite SOLO carriles CLI y deja UI sin emitir. Después ejecutar probe_http.py, verify_preparation.py y probe_frontends.mjs antes de habilitar UI. La configuración calcula su ruta de test desde su propia ubicación; todos los scripts deben leer los reportes de esa corrida como HERE. Ver los comandos exactos abajo.

Scripts .mjs requieren @playwright/test del TMS y Chrome instalado (channel chrome), no el headless_shell ausente. Crean contextos propios y los cierran; nunca adjuntan el perfil existente ni la pestaña 8081. prepare-recapture.browser.js solo admite 127.0.0.1:8085, identidad sintética y outbox exclusiva; depende del bundle Metro identificado y aborta en otro contexto.

## Comandos ejecutados y pruebas

Desde TMS:

- node node_modules/vitest/vitest.mjs run src/pages/liquidaciones/components/CalculationSidebar.allocation.test.tsx src/components/tarifas/CalcBreakdownPanel.test.tsx src/lib/tarifas/__tests__/tripSettlement.base.test.ts src/lib/tarifas/__tests__/tripOrders.test.ts src/pages/liquidaciones/components/TripOrdersPanel.test.tsx src/pages/liquidaciones/components/TripOrdersPanel.error.test.tsx --reporter=json --outputFile=QA_CAMBIOS/corrector-r02-20261201/liquidaciones-tests.json
- node node_modules/vitest/vitest.mjs run --config QA_CAMBIOS/corrector-r02-20261201/vitest.integration.config.ts
- node node_modules/typescript/bin/tsc --noEmit --project tsconfig.app.json
- node node_modules/eslint/bin/eslint.js src/lib/tarifas/tripSettlement.ts src/components/tarifas/breakdown/AllocationBlock.tsx src/pages/liquidaciones/components/CalculationSidebar.tsx src/pages/liquidaciones/components/CalculationSidebar.allocation.test.tsx src/components/tarifas/CalcBreakdownPanel.test.tsx
- backend/.venv/Scripts/python.exe -m pytest backend/tests/test_local_alerts.py backend/tests/test_alerts.py -q -p no:cacheprovider
- backend/.venv/Scripts/python.exe -m pytest backend/mobile/tests/test_web_contract.py -q -ra -p no:cacheprovider
- node QA_CAMBIOS/corrector-r02-20261201/browser-mobile.mjs
- node QA_CAMBIOS/corrector-r02-20261201/probe_recapture_setup.mjs

Desde frontend Mobile aislado:

- node node_modules/jest/bin/jest.js --runInBand --silent --json --outputFile=qa-native-tests.json
- node node_modules/jest/bin/jest.js --config jest.web.config.cjs --runInBand --silent --json --outputFile=qa-web-tests.json
- node node_modules/typescript/bin/tsc --noEmit
- node node_modules/eslint/bin/eslint.js src qa-tests jest.web.config.cjs --no-cache --max-warnings 0

Resultados/códigos finales en ENTREGA_CORRECTOR_RONDA_02_RESULTADO_2026-12-01.md. En sandbox, Git dio dubious ownership y esbuild/venv dieron acceso denegado; se repitieron con usuario propietario sin safe.directory, permisos ni configuración modificados. Los conftest homónimos requieren procesos pytest separados.

## Conservación y errores registrados

El primer restore perdió conexión durante reinicio de initdb. Se conservó qa_r02 parcial y su reporte environment-initialization-failed.json; recovery puntual verificó contenedor y creó qa_r02_v2 sin DROP. No reejecutar ese recovery ahora. Dos intentos de tarifa se revirtieron por código de país demasiado largo y relaciones/dirección obligatorias; se corrigió el fixture y se comprobó esquema completo antes del verde. Un intento de reserva omitía código/nombre y recibió 400; se completó con los campos del contrato e IDs idempotentes. Ningún fallo se convirtió en skip.

Otros intentos fallidos fueron de arnés: preset nativo mezclado con jsdom, selector de pantalla anterior/consentimiento, cwd incorrecto de git apply --check y shell headless ausente. Se corrigieron y se repitieron sin tocar producto ajeno. Se retiró solo la clave de snapshot añadida por renombrar el test; el snapshot original se conserva. Lint de raíz incluyó .expo generado y tests JS sin imports: se corrigieron imports y se verifica código fuente/arnés, sin lint de artefactos generados.

No retirar datos por filas ni desactivar triggers. Conservar por defecto. Tras retest, verificar ID/owner del contenedor y command/PID de servicios propios antes de detenerlos; detener el contenedor conserva la BD. No detener el daemon Docker ni procesos ajenos. No ejecutar despliegues, commits o push.

El contraste con git archive cf700b94 confirmó exactamente los tres overlays declarados. El snapshot backend excluye intencionalmente tres imágenes DEMO preexistentes de mobile/local/_evidencias y bytecode/cachés; no omite código fuente. Lista y prueba en backend-base-proof.json. El almacén QA activo es synthetic-evidence/, separado de esos DEMO y vacío al preparar.
