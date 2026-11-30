# Primer lote de retests cortos — 30/11/2026

Base revisada: `origin/dylan-tarifas`, `cf700b94c38400e43f770478bfd8066a1d651256`. Incluye los PR #50 (monedas/proformas) y #51 (backend mobile). Se exportó únicamente backend a una copia temporal. No hubo merge en la rama de trabajo, cambios de producto, BD, AWS, correos ni credenciales reales.

## Resultado y estado

| Caso | Prueba independiente | Estado |
|---|---|---|
| Alertas | 3 pruebas existentes aprobadas; 11 comprobaciones de montaje/HTTP del candidato | Candidato probado en memoria. Integración del corrector pendiente. |
| TMS-QA-008 | Original: 2 aprobadas/23 omitidas. Ruta corregida: 22 aprobadas/1 fallida/2 omitidas. Candidato completo: **25 aprobadas, 0 omitidas**, salida 0 | Parche de pruebas listo para integrar; no aplicado al producto. |
| MOB-QA-001 backend | 4 pruebas del código del PR #51 aprobadas, 68 no seleccionadas, salida 0 | Backend disponible y retest unitario focal aprobado; falta frontend y recorrido integrado. |
| Proformas backend | 77 pruebas aprobadas, salida 0 | Retest unitario aprobado. No certifica UI, rol Liquidador ni fase 2. |
| Accesibilidad visual | Control de navegador y nativo devuelven native pipe unavailable / os error 2 | Bloqueado por herramienta; no se repitieron ni certificaron consola/lector de pantalla. |

Conteo sin sumar fases repetidas: **84 pruebas del código entrante y 25 del candidato de contrato**. Las 11 comprobaciones de alertas son del arnés separado. Tres mutaciones del contrato fallaron como se esperaba; no se cuentan como pruebas aprobadas del producto.

## Alertas: causa completa y aceptación

El servidor de desarrollo no incluye alerts en STACKS. Agregarlo solo no basta: build_routes exige app.ROUTES y alerts no lo exporta. Se reprodujo AttributeError al agregar únicamente el stack.

El candidato exporta ROUTES desde alerts y lo registra en el cargador existente. Conserva las demás rutas y agrega una sola. En un servidor HTTP temporal ligado a 127.0.0.1 se obtuvo:

- Original: expirations devuelve 404.
- Candidato sin token: 401.
- Candidato con token rechazado por el authorizer de prueba: 403.
- Candidato autenticado: 200, solo la licencia del país permitido; contrato y país ajeno excluidos.
- Digest sin exposición HTTP: 404.

Filas, permisos y authorizer fueron dobles de prueba. Se utilizó el filtro real visible_to y el adaptador HTTP real. No se consultó BD ni se validó un token real. El servidor temporal se cerró al terminar. Los servicios antiguos 4000/8082 estaban apagados, por lo que esto no es un retest de esos procesos ni de una instalación desplegada.

**Acción del corrector:** integrar ambos cambios juntos, añadir la regresión de montaje al lugar adecuado y repetir el endpoint local con su sesión/alcance autorizados. No cambiar permisos ni hacer pública la ruta.

### Parche de alertas contra cf700b94

```diff
--- a/backend/local/serve.py
+++ b/backend/local/serve.py
@@ -38,0 +39 @@
+    "alerts": BACKEND / "alerts" / "src",
--- a/backend/alerts/src/app.py
+++ b/backend/alerts/src/app.py
@@ -26 +26,3 @@
-handler = tms_handler({"GET /api/v1/alerts/expirations": list_expirations})
+ROUTES = {"GET /api/v1/alerts/expirations": list_expirations}
+
+handler = tms_handler(ROUTES)
```

## TMS-QA-008: contrato explícito sin casos ocultos

La ruta original sigue duplicando el nombre del repositorio y omite 23 casos aunque la referencia existe. Al corregir solamente la ruta, aparece el fallo ya diagnosticado de EVIDENCE_KINDS.

El candidato exige exactamente los tres tipos de Tracking y exactamente la extensión mobile photo_return. El lector AST resuelve nombres previamente declarados, diccionarios, asignación de tuplas y sumas/multiplicaciones numéricas. No ejecuta ni importa la fuente web. Así se comparan también MAX_EVIDENCE_BYTES y GUIDE_STATUS_TEXT, antes omitidos. El resto de aserciones permanece.

Prueba de sensibilidad, en procesos separados y sin alterar archivos de producto: agregar photo_other, variar el límite un byte o cambiar el texto de pending produjo en cada caso **1 fallo esperado**, salida 1, sin omisiones. Esto demuestra que el candidato no acepta extensiones arbitrarias ni esconde las dos diferencias de constantes.

El consumidor separado de photo_return en Devoluciones ya está trazado en TMS_QA_008_RETEST.md. La prueba existente de resolución de photo_client_id también pasó dentro de las cuatro focales del backend mobile. No se modifica ese flujo funcional para satisfacer el contrato.

**Acción del corrector:** revisar e integrar el parche de pruebas, repetir 25 casos sin omisiones y mantener la revisión del consumidor. Su aprobación humana AI-DLC es independiente.

### Parche completo de contrato contra cf700b94

```diff
--- a/backend/mobile/tests/test_web_contract.py
+++ b/backend/mobile/tests/test_web_contract.py
@@ -15 +15 @@
-REFERENCE = Path(__file__).resolve().parents[3] / "TMS AHORA SI" / "backend" / "tracking" / "src"
+REFERENCE = Path(__file__).resolve().parents[3] / "backend" / "tracking" / "src"
@@ -20 +20 @@
-    """Asignaciones de nivel módulo evaluables como literal (strings, números, tuplas, dicts, sumas simples)."""
+    """Lee literales, nombres previos y aritmetica numerica sin ejecutar la fuente."""
@@ -22,0 +23,13 @@
+
+    def literal(node):
+        if isinstance(node, ast.Name) and node.id in found:
+            return found[node.id]
+        if isinstance(node, ast.Dict):
+            return {literal(key): literal(value) for key, value in zip(node.keys, node.values)}
+        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mult)):
+            left, right = literal(node.left), literal(node.right)
+            if type(left) not in (int, float) or type(right) not in (int, float):
+                raise ValueError("La aritmetica debe ser numerica")
+            return left + right if isinstance(node.op, ast.Add) else left * right
+        return ast.literal_eval(node)
+
@@ -24,5 +37,12 @@
-        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
-            try:
-                found[node.targets[0].id] = ast.literal_eval(node.value)
-            except (ValueError, SyntaxError):
-                pass
+        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
+            continue
+        target = node.targets[0]
+        try:
+            value = literal(node.value)
+            if isinstance(target, ast.Name):
+                found[target.id] = value
+            elif isinstance(target, ast.Tuple) and isinstance(value, tuple) and len(target.elts) == len(value):
+                if all(isinstance(name, ast.Name) for name in target.elts):
+                    found.update((name.id, item) for name, item in zip(target.elts, value))
+        except (ValueError, SyntaxError, TypeError):
+            pass
@@ -30 +49,0 @@
-
@@ -40 +59,5 @@
-    assert getattr(logic, name) == web[name], name
+    if name == "EVIDENCE_KINDS":
+        assert web[name] == ("photo_invoice", "signature", "photo_product")
+        assert logic.EVIDENCE_KINDS == (*web[name], "photo_return")
+    else:
+        assert getattr(logic, name) == web[name], name
```

Ambos diffs se entregan sin contexto para evitar espacios finales dentro del Markdown. Se verificaron con git apply --check --unidiff-zero de alertas y git apply --reverse --check --unidiff-zero del contrato en la copia donde estaba aplicado, salida 0. Aplicar con --unidiff-zero sobre la base indicada, tras revisar los archivos. Los originales de la rama de trabajo permanecen intactos.

## MOB-QA-001: nueva entrega backend y bloqueo frontend actualizado

PR #51 ya aporta evidence.py, sql.py, dev_evidence.py y tests compatibles. Las cuatro pruebas ejecutadas cubren resolución de foto de devolución, llave estable por client_id y recuperación con/sin evidencia confirmada; el caso confirmado sin objeto rechaza sin firmar otra subida. Usan BD/S3 falsos, no AWS.

Se consultó origin/main de mobile: sigue en db3fc6807cfda2ac09e65fa2656adf1fb7cf29a2. El canal origin/QA tampoco contiene una entrega frontend nueva de recaptura. Por tanto, el bloqueo ya no es falta del backend: **falta el diff frontend reproducible** y después el recorrido navegador/outbox aislado. No intervenir la cola histórica ni deducir una entrega frontend desde un ZIP ajeno.

## Reproductor completo de alertas

Ejecutar sobre una exportación limpia de backend de cf700b94, antes de aplicar los parches. Adaptar solo root y la ruta al site-packages del entorno existente. No carga .env. El código candidato se evalúa únicamente en memoria.

```python
import pathlib,sys,importlib.util,json,types,threading
from urllib.request import Request,urlopen
from urllib.error import HTTPError
root=pathlib.Path(r'C:\Users\dsosa\AppData\Local\Temp\qa-easy-20261130')
sys.path.insert(0,r'C:\Users\dsosa\Documents\Dylan\OLO\PROYECTO_TMS\TMS AHORA SI\backend\.venv\Lib\site-packages')
spec=importlib.util.spec_from_file_location('qa_local_serve',root/'backend/local/serve.py')
serve=importlib.util.module_from_spec(spec);spec.loader.exec_module(serve)
report={'base':json.loads((root/'base.json').read_text('utf-8'))['base'],'checks':[],'limits':['Rows, caller permissions and authorizer are test doubles','No DB, AWS, mail or real credentials','Candidate changes only in memory; product files unchanged']}
def check(name,condition,**details):
 report['checks'].append(dict(name=name,passed=bool(condition),**details));assert condition,name
baseline=serve.build_routes()
target='/api/v1/alerts/expirations'
check('baseline_no_alerts_stack','alerts' not in serve.STACKS)
check('baseline_no_expirations_route',not any(key=='GET '+target for _,_,key,_,_ in baseline))
real_loader=serve.load_module
serve.STACKS['alerts']=root/'backend/alerts/src'
try:serve.build_routes()
except AttributeError as e:
 check('stack_only_reproduces_missing_ROUTES','ROUTES' in str(e),error_type=type(e).__name__)
else:raise AssertionError('Expected missing ROUTES')
source=(root/'backend/alerts/src/app.py').read_text('utf-8')
old='handler = tms_handler({"GET /api/v1/alerts/expirations": list_expirations})'
assert source.count(old)==1
candidate=source.replace(old,'ROUTES = {"GET /api/v1/alerts/expirations": list_expirations}\n\nhandler = tms_handler(ROUTES)')
app=types.ModuleType('qa_alerts_candidate');app.__file__=str(root/'backend/alerts/src/app.py')
exec(compile(candidate,app.__file__,'exec'),app.__dict__)
serve.load_module=lambda name,path: app if name=='alerts_app' else real_loader(name,path)
routes=serve.build_routes()
old_keys={r[2] for r in baseline};new_keys={r[2] for r in routes}
check('candidate_keeps_other_routes_and_adds_one',new_keys-old_keys=={'GET '+target} and old_keys<=new_keys)
route=next(r for r in routes if r[2]=='GET '+target)
check('candidate_endpoint_stays_private',route[4] is False)
check('digest_is_not_exposed',all('digest' not in r[2] for r in routes if '/alerts/' in r[2]))
from tms_common import pg,permissions
pg.query=lambda *a,**k:(_ for _ in ()).throw(AssertionError('Unexpected DB call'))
rows=[dict(type='driver_license',country_id='cr',name='QA CR'),dict(type='driver_license',country_id='ve',name='QA VE'),dict(type='carrier_contract',country_id='cr',name='QA contract')]
app.all_alerts=lambda:rows
class Caller:
 country_filter=('cr',)
 def can(self,module,action):return module=='conductores' and action=='view'
permissions.for_event=lambda event:Caller()
class Authorizer:
 @staticmethod
 def handler(event,_):
  return {'isAuthorized':event['headers'].get('authorization')=='Bearer qa-isolated','context':{'sub':'qa-synthetic'}}
class Handler(serve.ApiHandler):
 authorizer=Authorizer
 def log_message(self,*a):pass
Handler.routes=baseline
server=serve.ThreadingHTTPServer(('127.0.0.1',0),Handler)
thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
port=server.server_address[1]
def get(headers=None,path=target):
 try:r=urlopen(Request('http://127.0.0.1:'+str(port)+path,headers=headers or {}),timeout=5)
 except HTTPError as e:r=e
 with r:return r.status,json.load(r)
try:
 status,_=get();check('baseline_HTTP_404',status==404,status=status)
 Handler.routes=routes
 status,_=get();check('candidate_no_token_401',status==401,status=status)
 status,_=get({'Authorization':'Bearer deny'});check('candidate_rejected_token_403',status==403,status=status)
 status,body=get({'Authorization':'Bearer qa-isolated'})
 check('candidate_authorized_filtered_200',status==200 and [r['name'] for r in body['data']]==['QA CR'],status=status,names=[r['name'] for r in body.get('data',[])])
 status,_=get({'Authorization':'Bearer qa-isolated'},'/api/v1/alerts/digest')
 check('candidate_no_digest_http',status==404,status=status)
finally:
 server.shutdown();server.server_close();thread.join(3)
 (root/'alerts-retest.json').write_text(json.dumps(report,indent=2),'utf-8')
 print(json.dumps(report))
```

## Evidencia y continuidad

Comandos focales equivalentes con pytest y las dependencias existentes del proyecto:

```text
backend/tests/test_alerts.py -q -k "classify or api_" -p no:cacheprovider
backend/mobile/tests/test_driver_api.py -q -k "upload_url_recovers or upload_url_with_client_id or return_photo_is_resolved" -p no:cacheprovider
backend/mobile/tests/test_web_contract.py -q -ra -p no:cacheprovider
backend/tests/test_tarifas_proforma_content.py backend/tests/test_tarifas_proformas.py -q -p no:cacheprovider
```

La ejecución real reutilizó Python 3.12 y backend/.venv/Lib/site-packages mediante pytest.main; no instaló dependencias. Registros de fases y mutaciones en Temp/qa-easy-20261130. No quedan listeners del arnés de alertas ni datos de negocio creados.

Orden siguiente: integración/retest de estos candidatos; consola aria-hidden y lector de pantalla cuando vuelva Computer Use; consultas de configuración cuando haya conexión; después frontend de recaptura, flujos completos UI/outbox, fase 2 de proformas y limpieza compartida coordinada con Jean. Pruebas físicas Android continúan excluidas por el usuario.
