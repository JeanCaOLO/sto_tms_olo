<<<<<<< HEAD
# Inventario AWS del TMS y arquitectura

> **Documento vivo.** Todo recurso de AWS que se cree, cambie o borre para el TMS se registra aquí **en el mismo
> cambio**, con fecha, en la [bitácora de cambios](#bitácora-de-cambios). Si algo existe en AWS y no está aquí, está
> mal. Relevado contra la cuenta real el 2026-09-24.

- **Cuenta:** `758837481569` — **sandbox** para probar apps. Intelix toma de aquí y despliega a producción
  (ver [`../guides/despliegue-sandbox.md`](../guides/despliegue-sandbox.md)).
- **Región:** `us-east-2` (Ohio).
- **Ambiente:** `dev` (prefijo de todo lo del TMS: `dev-tms-*` y `/dev/tms/*`).

## Diagrama de arquitectura

```mermaid
flowchart LR
  user["Usuario (navegador)"] --> amplify["Amplify Hosting<br/>dev-tms-frontend / sandbox<br/>SPA React"]
  user -->|"HTTPS + JWT"| apigw["API Gateway HTTP<br/>dev-tms-common-services-http-api<br/>stage dev"]
  apigw -->|"valida token"| authz["Lambda jwt-authorizer<br/>fuera de VPC"]
  apigw --> lambdas["Lambdas por módulo<br/>auth, data, context, eflow,<br/>admin, planning, oms, tarifas"]
  sched["EventBridge Scheduler<br/>días hábiles 06:00 CR"] --> maint["Lambda audit-maintenance"]
  horarios["EventBridge Scheduler<br/>dev-tms-horarios<br/>L-V 04:45 enciende / 17:00 apaga"] -.->|"start/stop"| aurora
  horarios -.->|"start/stop"| bastion
  subgraph vpc["VPC vpc-0a8252dbb12741364 - subnets privadas, sin NAT"]
    lambdas
    maint
    vpce["Endpoint VPC<br/>Secrets Manager"]
    aurora[("Aurora PostgreSQL 17<br/>db-tms-olo / BD tms_olo<br/>esquemas public y audit")]
    bastion["EC2 OLO_TMS<br/>bastión del túnel SSM"]
  end
  lambdas -->|"5432 como tms_app"| aurora
  maint -->|"ensure_partitions"| aurora
  lambdas --> vpce --> secrets["Secrets Manager<br/>/dev/tms/db-app, jwt, eflow"]
  authz --> secrets
  dev["Desarrollo local<br/>npm run dev + api:local"] -->|"túnel SSM localhost:15432"| bastion --> aurora
  deploy["scripts/sandbox/*.py"] -->|"cloudformation package/deploy"| s3art["S3 tms-sandbox-artifacts"]
  lambdas -.->|"Layer vigente vía SSM"| ssm["SSM /dev/tms/common-layer-arn"]
```

**Versión en texto** (por si el diagrama no se ve):

1. El usuario abre el frontend (SPA React) servido por **Amplify**.
2. El frontend llama al **API Gateway HTTP** con el JWT de sesión. El **authorizer** (Lambda fuera de VPC) valida el
   token leyendo `/dev/tms/jwt`.
3. API Gateway enruta a la **Lambda del módulo** (`auth`, `data`, `context`, `eflow`, `admin`, `planning`, `oms`, `tarifas`). Estas
   Lambdas están **dentro de la VPC** de Aurora, en subnets privadas y **sin NAT**: salen a AWS solo por endpoints VPC
   (Secrets Manager para sus credenciales, S3 gateway).
4. Las Lambdas se conectan a **Aurora** (`db-tms-olo`, BD `tms_olo`) como el rol **`tms_app`**: lee y escribe datos,
   pero no puede alterar la bitácora de auditoría (`audit.events`) ni la estructura.
5. Cada escritura queda en `audit.events` (trigger de BD). El **Scheduler** dispara cada día hábil la Lambda
   `audit-maintenance`, que crea las particiones mensuales siguientes.
6. En desarrollo local, el backend corre en la máquina y llega a Aurora por el **túnel SSM** a través del bastión
   `OLO_TMS`. Las migraciones se aplican con el dueño (`olo_db`) mediante `scripts/run-migration.mjs`.
7. **Horario de servidores:** Aurora y el bastión están encendidos **lunes a viernes de 04:45 a 17:00 hora de Costa Rica** (stack `dev-tms-horarios`); fuera de ese horario el sandbox y el desarrollo local no tienen base de datos.

## 1. Lo que EXISTE hoy (2026-09-24)

### Base de datos

| Recurso | Identificador | Detalle |
|---|---|---|
| Cluster Aurora | `db-tms-olo` | Aurora PostgreSQL **17.7**, aprovisionado, cifrado, backups 7 días, puerto 5432. Creado 2026-09-14. |
| Instancia escritora | `db-tms-olo-instance-1` | `db.t3.medium`, `us-east-2c` |
| Instancia lectora | `db-tms-olo-instance-1-reader` | `db.t3.medium`, `us-east-2a` |
| Endpoint escritura | `db-tms-olo.cluster-cjo2ss6io0lb.us-east-2.rds.amazonaws.com` | |
| Endpoint lectura | `db-tms-olo.cluster-ro-cjo2ss6io0lb.us-east-2.rds.amazonaws.com` | Todavía no lo usa nadie |
| Base | `tms_olo` | Esquemas `public` (negocio) y `audit` (bitácora, particionada por mes, `sql/16`–`17`). Migraciones registradas en `public.schema_migrations`. |
| Rol dueño | `olo_db` | Dueño de las tablas. **Solo** migraciones/DDL (`TMS_DB_ADMIN_*` en `.env.local`). Lo usan también otras ramas del equipo. |
| Rol de la app | `tms_app` | `sql/18`. Lee/escribe datos, solo lee/inserta en `audit.events`, sin DDL. Credencial en `/dev/tms/db-app`. |

### Red

| Recurso | Identificador | Detalle |
|---|---|---|
| VPC | `vpc-0a8252dbb12741364` | `172.31.0.0/16`, **VPC por defecto de la cuenta, compartida** con otros proyectos (ver §3). Sin NAT gateway. |
| Subnets de Aurora | `subnet-0bb5505fe97ac8064` (2a), `subnet-0f1b05bea67e94ebe` (2b), `subnet-0394ed09a2cdb0520` (2c) | Privadas (grupo `rds-ec2-db-subnet-group-1`). Aquí van también las Lambdas. |
| Subnet del bastión | `subnet-0ec6329b88ede025c` | |
| SG `default` | `sg-06b3986a1f95d2f19` | En Aurora. Entrada 5432 desde `0.0.0.0/0` y todo el tráfico interno del mismo SG. Lo usarán las Lambdas. |
| SG `rds-ec2-1` | `sg-076beb3665b4542b0` | En Aurora. 5432 desde `sg-07f9acfc826f9e908`. Creado por la consola al conectar EC2↔RDS. |
| SG `ec2-rds-1` | `sg-07f9acfc826f9e908` | En el bastión. "No modificar: se pierde la conexión". |
| SG `launch-wizard-1` | `sg-0da061854d7171bd4` | En el bastión (creado con la instancia). |
| Endpoint VPC S3 | `vpce-097cbc5b345d0e899` | Gateway. Ya existía; compartido. |

### Acceso y operación

| Recurso | Identificador | Detalle |
|---|---|---|
| Bastión | `i-062fc98e8e26c0f79` (`OLO_TMS`) | `t2.micro`, encendido. Solo para el túnel SSM a Aurora (`scripts/tunel-aurora.ps1`, `localhost:15432`). |
| Secreto | `/dev/tms/db-app` | Credencial de `tms_app` (host, puerto, usuario, clave, BD). Creado 2026-09-24 por `backend/local/activar_rol_tms_app.py`. |
| Secreto | `/dev/tms/jwt` | Clave de firma de sesiones del sandbox (aleatoria). Creado 2026-09-24 por `deploy_backend.py`. |
| Secreto | `/dev/tms/eflow` | Placeholder `{"cr":{},"ve":{}}`: EFLOW en modo mock. Creado 2026-09-24 por `deploy_backend.py`. |
| Parámetros SSM | `/dev/tms/network/subnets`, `/dev/tms/network/lambda-sg` | Subnets de Aurora y `sg-06b3986a1f95d2f19` para las Lambdas. Creados 2026-09-24. |
| Endpoint VPC | `vpce-0b54105ec48f87b0a` (`dev-tms-secretsmanager`) | Interface a Secrets Manager en las 3 subnets de Aurora, SG default, DNS privado. Aprox. USD 22/mes. Creado 2026-09-24. |
| Bucket S3 | `tms-sandbox-artifacts-758837481569` | Código empaquetado de las Lambdas. Creado 2026-09-24. |
| Usuario IAM | `ext.claude` | Grupo `CP-Mayoreo-Sandbox-Devs` (`ReadOnlyAccess`) + `AmazonS3FullAccess` + inline `AllowSSMTunnelToTMSBastion`, `SSM-SessionAccess-ExtClaude`, `claude-secrets-policy.json` (secretos `/dev/tms/*`). Para desplegar necesita además `infra/iam/ext-claude-sandbox-deploy-policy.json`. |

## 2. Aplicación desplegada en el sandbox (2026-09-24)

Lo crea y actualiza `npm run deploy:sandbox` (idempotente; redesplegar sin cambios no toca nada).

**URLs**
- **Frontend:** https://sandbox.d1q6tzcx0ew3rk.amplifyapp.com
- **API:** https://pmc95jqekl.execute-api.us-east-2.amazonaws.com/dev (el frontend llama a `…/dev/api/...`)

| Recurso | Identificador | Detalle |
|---|---|---|
| Stack | `dev-tms-common-services` | API Gateway HTTP `dev-tms-common-services-http-api` (`pmc95jqekl`, stage `dev`, CORS `*` con GET/POST/PUT/PATCH/DELETE y headers `Authorization`, `Content-Type`, `X-Warehouse-Id`, `X-Customer-Id`), authorizer JWT, Layer, rol de las Lambdas. |
| Lambda | `dev-tms-common-services-jwt-authorizer` | 256 MB, 5 s, **fuera de VPC**. Valida el Bearer token con `/dev/tms/jwt`. |
| Layer | `dev-tms-common-services-tms-common` | Versión vigente **5** (las anteriores se borraron). Su ARN se publica en el parámetro SSM `/dev/tms/common-layer-arn`, que leen los módulos. |
| Stack + Lambda | `dev-tms-auth` / `dev-tms-auth-auth-api` | 512 MB, 15 s. Login, signup, sesión, logout. |
| Stack + Lambda | `dev-tms-data` / `dev-tms-data-data-api` | 512 MB, 29 s. API genérica con permisos y auditoría. |
| Stack + Lambda | `dev-tms-context` / `dev-tms-context-context-api` | 512 MB, 15 s. Jerarquía país→almacén→cliente y puntos de entrega. |
| Stack + Lambda | `dev-tms-eflow` / `dev-tms-eflow-eflow-api` | 512 MB, 29 s. EFLOW en **mock**. |
| Stack + Lambda | `dev-tms-admin` / `dev-tms-admin-admin-api` | 512 MB, 15 s. Usuarios, roles, permisos, auditoría. |
| Lambda + schedule | `dev-tms-admin-audit-maintenance` | 256 MB, 30 s. Schedule `dev-tms-admin-audit-maintenance` (ENABLED): lunes a viernes 06:00 hora de Costa Rica (idempotente; no el día 1 porque puede caer en fin de semana con Aurora apagada). Probado a mano: OK. |
| Stack + Lambda | `dev-tms-planning` / `dev-tms-planning-planning-api` | 512 MB, 30 s. Planificador automático (código de `backend/planning/src`, `app.handler`): bandeja, pedidos, planes (armar/replanificar) y artículos por pedido; 7 rutas `/api/v1/planificacion/*`. (Antes desplegaba `backend-planif/`, eliminado el 2026-11-02.) |
| Stack + Lambda | `dev-tms-oms` / `dev-tms-oms-oms-api` | Motor de reglas del OMS (esqueleto) en **mock** (`OMS_SOURCE=mock`: no escribe en Aurora ni en el WMS). Rutas `GET /api/v1/oms/health`, `POST /api/v1/oms/corridas`. |
| Stack + Lambda | `dev-tms-tarifas` / `dev-tms-tarifas-tarifas-api` | Tarifador / liquidador sobre Aurora (tablas `tarifas_*`, migraciones `sql/19`–`25`). Rutas `/api/tarifas/{table}` (GET/POST/PATCH/DELETE), `POST /api/tarifas/tx`, `POST /api/tarifas/batch` y `POST /api/tarifas/{table}/find`; caché de permisos 30 s y topes `statement_timeout` 10 s / `lock_timeout` 5 s por conexión; valida contra `src/schema_manifest.json`. |
| Stack | `dev-tms-realtime` | Avisos en vivo. **API Gateway WebSocket** `dev-tms-realtime-ws` (`wss://8f3g64dx4a.execute-api.us-east-2.amazonaws.com/dev`), tabla DynamoDB `dev-tms-realtime-connections` (conexiones, TTL 2 h, on-demand), Lambda `dev-tms-realtime-realtime-api` (256 MB, 10 s, **fuera de VPC**, rol propio) y ruta `POST /api/v1/realtime/pedidos-nuevos` en el API HTTP (con el authorizer JWT). `$connect` exige el JWT de sesión en `?token=`. |
| Stack | `dev-tms-documents` | Archivos de catálogos. **Bucket S3 `dev-tms-documents-758837481569`**: privado (bloqueo de acceso público, `BucketOwnerEnforced`), cifrado AES256, **versionado** (versiones viejas expiran a 365 días), solo HTTPS (política), CORS GET/POST solo desde el dominio de Amplify y `localhost:3000`. `DeletionPolicy: Retain` (borrar el stack NO borra el bucket). Lambda `dev-tms-documents-documents-api` (256 MB, 15 s, en VPC, **rol propio** `dev-tms-documents-DocumentsApiRole-*`: secreto de BD + leer/escribir solo en ese bucket). Rutas `POST /api/v1/carriers/{id}/contract/upload`, `PUT`/`GET`/`DELETE /api/v1/carriers/{id}/contract`: el navegador sube/baja el PDF directo a S3 con URL firmada de 5 min (solo PDF ≤ 10 MB). Llega a S3 por el endpoint gateway de S3 de la VPC (ya existía). |
| Stack | `dev-tms-alerts` | Vencimientos de contratos y licencias. Lambdas `dev-tms-alerts-alerts-api` (ruta `GET /api/v1/alerts/expirations`, en VPC, rol compartido) y `dev-tms-alerts-alerts-digest` (en VPC, sin ruta: solo la invoca el mailer); `dev-tms-alerts-alerts-mailer` (128 MB, 60 s, **fuera de VPC**, rol propio: invocar el digest + `ses:SendEmail` solo desde el remitente configurado). Schedule **`dev-tms-alerts-correo-vencimientos`**: L-V 07:00 hora CR. Correo de `jalvarez@ologistics.com` a `jbonilla@ologistics.com` con copia a `rperez@ologistics.com`. **SES está en modo sandbox**: solo entrega a direcciones verificadas (hoy solo `jalvarez@`), ver bitácora 2026-10-12. Sin vencimientos no envía nada. |
| Stack | `dev-tms-mobile` | **API de la app del chofer** (código en `backend/mobile`, traído de `TRACKING_TMS/backend`). HTTP API **propio** `dev-tms-mobile` (`g5hlbyw7b5`, stage `$default`, rutas `ANY /api/mobile/v1/{proxy+}`, throttling 25 req/s, ráfaga 50) → **ApiUrl `https://g5hlbyw7b5.execute-api.us-east-2.amazonaws.com`** (la usa la app Expo como `EXPO_PUBLIC_API_BASE`). Lambda `dev-tms-mobile-mobile-api` (Python 3.13 **arm64**, 256 MB, 20 s, concurrencia reservada 20, en VPC, rol propio `dev-tms-mobile-MobileApiRole-*`: secretos `/dev/tms/db-app` y `/dev/tms/mobile-jwt` + leer/escribir `dev-tms-mobile-evidencias-758837481569/pedidos/*`). **Bucket S3 `dev-tms-mobile-evidencias-758837481569`** (fotos de factura y firmas de la app): privado, AES256, solo HTTPS, sin versionado, a Standard-IA a los 90 días, no expira, `DeletionPolicy: Retain`, CORS POST solo `localhost:8081/3000`; llaves `pedidos/<número>/<id del pedido>/<tipo>-<uuid>.<ext>` con metadatos `pedido`, `pedido-id`, `parada-id`, `tipo`. Autenticación propia (JWT de la app, no el authorizer del TMS). Log group `/aws/lambda/dev-tms-mobile-mobile-api` (7 días). |
| Secreto | `/dev/tms/mobile-jwt` | `{ "jwt_secret": … }` propio de la app del chofer (lo crea el script si falta). |
| Parámetro SSM | `/dev/tms/common-layer-arn` | ARN de la versión vigente de la Layer (lo mantiene el script). |
| App Amplify | `dev-tms-frontend` (`d1q6tzcx0ew3rk`), rama `sandbox` | Deploy manual por zip, regla SPA (toda ruta → `index.html`). |

Todas las Lambdas de módulo corren en las 3 subnets privadas de Aurora con el SG `sg-06b3986a1f95d2f19`, leen
`/dev/tms/db-app` por el endpoint VPC y entran a Aurora como `tms_app`. Probado: login contra Aurora, bitácora
registrando el origen (`dev-tms-auth-auth-api POST /api/auth/login`) y la IP, CORS desde el dominio de Amplify.

## 2b. Horario de encendido (ahorro de costos, 2026-09-24)

Decisión del usuario: los servidores del TMS funcionan **lunes a viernes de 05:00 a 17:00 hora de Costa Rica**.
Stack `dev-tms-horarios` (`infra/horarios/template.yaml`, se despliega con `deploy_backend.py horarios`).

| Schedule | Cuándo (America/Costa_Rica) | Qué hace |
|---|---|---|
| `dev-tms-horarios-encender-aurora` | L-V 04:45 | `rds:StartDBCluster db-tms-olo` (tarda unos minutos: lista a las 05:00) |
| `dev-tms-horarios-encender-bastion` | L-V 04:45 | `ec2:StartInstances i-062fc98e8e26c0f79` |
| `dev-tms-horarios-apagar-aurora` | L-V 17:00 | `rds:StopDBCluster db-tms-olo` (escritora y lectora) |
| `dev-tms-horarios-apagar-bastion` | L-V 17:00 | `ec2:StopInstances i-062fc98e8e26c0f79` |

- Rol `dev-tms-horarios-SchedulerRole-ZQvdSz2CG4Fb`: solo puede encender/apagar **ese** cluster y **ese** bastión
  (verificado: sobre `mayoreo-sac` le da denegado).
- **No se apagan** (cobran por uso, no por hora): Lambdas, API Gateway, Amplify, Secrets Manager. El endpoint VPC de
  Secrets Manager cobra por hora pero no se puede apagar (solo borrar).
- **Ahorro estimado:** Aurora 2 × `db.t3.medium` pasa de ~730 h/mes a ~265 h/mes → de ~USD 120 a ~USD 44 al mes
  (el almacenamiento se sigue cobrando). Bastión `t2.micro`: ~USD 5 menos al mes.
- **Fuera de horario** Aurora está apagada: el sandbox, `npm run api:local`, el túnel y las migraciones no funcionan.
  Para trabajar fuera de horario hay que encenderla a mano (consola RDS → `db-tms-olo` → Start, o
  `aws rds start-db-cluster --db-cluster-identifier db-tms-olo --region us-east-2`) y el bastión (EC2 → Start). Se
  vuelve a apagar sola a las 17:00 del siguiente día hábil. `ext.claude` hoy no tiene permiso para encenderla a mano.

## 2c. OSRM propio: motor de calles para Planificación (2026-11-13)

Stack `dev-tms-osrm` (`infra/osrm/template.yaml`, se despliega con `python scripts/sandbox/deploy_backend.py osrm`).
Da distancias y tiempos reales por carretera al motor de ruteo de Planificación, con un mapa por país.

| Recurso | Identificador | Detalle |
|---|---|---|
| Instancia EC2 | `i-08c1c00ca6a64bc99` (`dev-tms-osrm`) | `t3.medium` + 6 GB de swap, Amazon Linux 2023 (`ami-0df8a753693e6366d`, fija en la plantilla), disco 24 GB gp3 cifrado. Docker con dos contenedores `osrm/osrm-backend`: `osrm-costa-rica` (:5000) y `osrm-venezuela` (:5001), mapas de Geofabrik ya procesados en `/data/<país>`. Sin llave SSH ni perfil de instancia; IMDSv2 obligatorio. Reemplazó a `i-062c1072f4217a10c` (solo Costa Rica, terminada el 2026-11-13). |
| Subnet | `subnet-0ec6329b88ede025c` (us-east-2c, pública) | Solo para tener salida a internet en el primer arranque (imagen y mapas). IP pública efímera; nadie la usa. |
| IP privada / URL | `172.31.45.147` → `CR=http://172.31.45.147:5000;VN=http://172.31.45.147:5001` | Se conserva al apagar y encender. Es el output `OsrmUrl` del stack; `deploy_backend.py` lo pasa a `dev-tms-planning` como `OSRM_URL`. |
| Security group | `sg-0d436b25f50487ffe` (`dev-tms-osrm`) | Entrada: solo TCP 5000-5001 desde el SG de las Lambdas (`sg-06b3986a1f95d2f19`). Nada desde internet. |
| Schedules | `dev-tms-osrm-encender`, `dev-tms-osrm-apagar` | L-V 04:45 y 17:00 hora de Costa Rica (igual que Aurora; 06:45 y 19:00 en Venezuela). |
| Rol | `dev-tms-osrm-SchedulerRole-643O5voZRIbX` | Solo puede encender y apagar esa instancia. |

- **Quién lo usa:** la Lambda `dev-tms-planning-planning-api` (`matriz_distancias.py`), que elige el mapa por el país
  del almacén. Si no responde, el backend cae a línea recta; nada se detiene. El **frontend no lo usa** (no es
  alcanzable desde el navegador): sigue con `VITE_OSRM_URL` o el servidor público.
- **Comprobar:** `aws lambda invoke --function-name dev-tms-planning-planning-api --cli-binary-format raw-in-base64-out --payload '{"accion":"estado_ruteo"}' salida.json`
  → `regiones.CR.fuente` y `regiones.VN.fuente` = `osrm`. Registro del arranque:
  `aws ec2 get-console-output --instance-id i-08c1c00ca6a64bc99 --latest`.
- **Cuidado:** cambiar `ImageId`, la subnet o el `UserData` de la plantilla **reemplaza** la instancia (el `UserData`
  solo corre en el primer arranque: para que un cambio aplique se renombra el recurso lógico). Reprocesa los mapas
  (Costa Rica unos minutos, Venezuela más) y cambia la IP → redesplegar `planning` después.
- **Costo estimado (no medido):** ~265 h/mes de `t3.medium` ≈ USD 11, disco 24 GB ≈ USD 2, IPv4 pública ≈ USD 1,3 →
  unos USD 15 al mes.

## 3. En la cuenta pero NO son del TMS (no tocar)

| Recurso | Nota |
|---|---|
| Clusters Aurora `mayoreo-sac`, `mayoreo-servicio-cliente` | Otros proyectos. Comparten la VPC. |
| Secretos `sandbox_sac`, `rds-db-credentials/cluster-HGXNVPRWCVMH3B3Y5GYMW4IE24/postgres/...` | De `mayoreo-sac`. |
| Buckets `homologador-input/-maestro/-output-758837481569` | Otro proyecto. |
| Endpoints VPC `vpce-0b7151e661da6d3ee`, `vpce-00bd9859297ce5d8e` | Interface a servicios de Amazon (`vpce-svc-…`); origen no identificado. No los creó el TMS. |

## 4. Cómo funciona (resumen operativo)

- **Deploy:** `npm run deploy:sandbox` (backend y después frontend). Solo cuando el usuario lo indica.
- **Migraciones:** `node --env-file=.env.local scripts/run-migration.mjs sql/NN.sql` y luego `--execute` (usa el dueño).
  La BD es **la misma** para local y sandbox.
- **Credenciales:** la app usa `tms_app`; rotar con `python backend/local/activar_rol_tms_app.py`.
- **Auditoría:** `audit.events`, solo inserción, particionada por mes; ADR `docs/decisions/0003-bitacora-auditoria.md`.
- **Permisos de la app:** matriz por rol (`sql/15`), aplicada en el backend.

## Bitácora de cambios

| Fecha | Cambio | Quién |
|---|---|---|
| 2026-09-14 | Cluster `db-tms-olo`, bastión `OLO_TMS` y sus security groups (creados en consola). | Equipo |
| 2026-09-24 | Rol de BD `tms_app` (`sql/18`) y secreto `/dev/tms/db-app`. | Claude |
| 2026-09-24 | Esquema `audit` y particiones mensuales hasta 2027-12 (`sql/16`–`17`). | Claude |
| 2026-09-24 | Documentado este inventario. Despliegue al sandbox preparado; pendiente de la política IAM. | Claude |
| 2026-09-24 | Política `ext-claude-sandbox-deploy-policy.json` adjunta a `ext.claude` (administrada). | Usuario |
| 2026-09-24 | Primer despliegue: creados `/dev/tms/jwt`, `/dev/tms/eflow`, parámetros SSM de red, endpoint `vpce-0b54105ec48f87b0a` y bucket de artefactos. `dev-tms-common-services` falló dos veces (el stage de API Gateway exige `apigateway:TagResource`, que la política no da); stack borrado, quedan 2 versiones de la Layer. | Claude |
| 2026-09-24 | Política: `ApiGatewayHttp` pasa a `apigateway:*` (el stage exige `apigateway:TagResource`). | Usuario |
| 2026-09-24 | **Backend y frontend desplegados en el sandbox** (§2). Cambios para lograrlo: schedule con nombre `dev-tms-*`; la Layer se publica por SSM (`/dev/tms/common-layer-arn`) en vez de export (un export en uso bloquea versiones nuevas); build determinista; CORS con `PUT`. | Claude |
| 2026-09-24 | Borradas las versiones 1–4 de la Layer (queda la 5, en uso). Horario de servidores: stack `dev-tms-horarios` (Aurora y bastión L-V 04:45–17:00 CR). Mantenimiento de la bitácora pasa a días hábiles 06:00. | Claude |
| 2026-10-05 | CORS del API: se permiten los headers `X-Warehouse-Id` y `X-Customer-Id` (el frontend los manda desde `aab65fa`; sin esto el preflight fallaba). `dev-tms-planning` pasa a correr el backend de Planificación 2 (`backend-planif/src`, 11 rutas, timeout 30 s). Nuevo stack `dev-tms-oms` (motor de reglas en mock). | Claude |
| 2026-10-06 | Política IAM `iam-deploy-policy` (creada hoy por otro equipo) adjunta a `ext.claude` con un deny `SoloRegionesDelProyecto` que solo permitía `us-east-1` y bloqueaba el sandbox; se agregó `us-east-2` a esa lista. | Usuario |
| 2026-10-06 | Nuevo stack `dev-tms-tarifas`. Redesplegados todos los módulos (cambió la Layer `tms_common`) y el frontend. | Claude |
| 2026-10-08 | `dev-tms-planning`: ruta nueva `GET /api/v1/planificacion/pedidos/{id}/articulos`. Frontend redesplegado (guías desde el plan, pedidos nuevos por polling: el WebSocket aún no existe en AWS). | Claude |
| 2026-10-08 | Nuevo stack `dev-tms-realtime` (WebSocket de pedidos nuevos para Planificación + DynamoDB de conexiones). El frontend se buildea con `VITE_WS_URL`. Probado: conexión sin token rechazada, aviso recibido por el cliente, trigger sin token = 401. | Claude |
| 2026-10-09 | `dev-tms-tarifas`: rutas nuevas `POST /api/tarifas/batch` y `POST /api/tarifas/{table}/find`, variables `TMS_PERMS_TTL_SECONDS`/`TMS_STATEMENT_TIMEOUT_MS`/`TMS_LOCK_TIMEOUT_MS` (merge de `dylan-tarifas`). Frontend redesplegado. Verificado: las rutas nuevas responden 401 sin token. | Claude |
| 2026-10-09 | Aurora `tms_olo`: aplicada `sql/30_tarifas_settlement_base_change.sql` (columna `tarifas_settlements.base_change`). La `31` (4 reglas base globales CR, resto desactivadas) ya la había aplicado Dylan; verificada. | Claude |
| 2026-10-12 | Aurora `tms_olo`: `sql/32`–`35` (clientes y almacenes de Venezuela; **PostGIS** + geocerca de zonas y zona automática de los puntos; columnas de contrato, forma de pago, contenedor y teléfono). | Claude |
| 2026-10-12 | Nuevo stack **`dev-tms-documents`** (bucket privado y versionado `dev-tms-documents-758837481569` + Lambda con rol propio) para el PDF del contrato del transportista. Probado punta a punta: formulario firmado → subida directa a S3 (204) → confirmar → descarga firmada (mismo PDF) → quitar; llave inventada = 400. El PDF de prueba se borró (bucket vacío). | Claude |
| 2026-10-12 | Nuevo stack **`dev-tms-alerts`** (API de vencimientos, digest y correo diario L-V 07:00 CR por SES). Probado: API 200, digest y mailer OK (hoy sin vencimientos → no envía). **Pendiente:** SES en sandbox → hay que **verificar `jbonilla@ologistics.com` y `rperez@ologistics.com` en SES** (o pedir acceso de producción de SES); `ext.claude` no tiene `ses:CreateEmailIdentity`. | Claude |
| 2026-10-27 | Nuevo stack **`dev-tms-mobile`** (backend de la app del chofer migrado de `TRACKING_TMS/backend` a `backend/mobile`, aditivo: no cambia ningún stack existente) + secreto `/dev/tms/mobile-jwt`. Migraciones móviles `m01`–`m03` ya estaban aplicadas (tabla `mobile_migrations`); sin cambios de BD. Probado: `GET salud` 200, login con credenciales malas = `invalid_credentials` (llega a Aurora), ruta privada sin token = `no_token`; logs sin errores. | Claude |
| 2026-10-27 | `dev-tms-mobile`: bucket propio **`dev-tms-mobile-evidencias-758837481569`** para fotos y firmas por pedido (ya no sube al de tracking). Aurora: `sql/54` (`tracking_evidences.order_id`/`order_number`/`storage_bucket`, rellenadas las 4 existentes). `dev-tms-tracking`: lee del bucket móvil (solo `s3:GetObject` en `pedidos/*`, variable `MOBILE_EVIDENCE_BUCKET`). Probado punta a punta con un chofer demo: upload-url → S3 204 → confirmar 201 → fila con pedido y bucket + metadatos del objeto; la prueba se borró. | Claude |
| 2026-11-13 | Nuevo stack **`dev-tms-osrm`** (§2c): EC2 `i-062c1072f4217a10c` con OSRM y el mapa de Costa Rica, SG `sg-0d436b25f50487ffe`, schedules de encendido/apagado y su rol. `dev-tms-planning` redesplegado con la variable `OSRM_URL` y la acción `estado_ruteo`. Probado desde la Lambda: `fuente: osrm`, también tras apagar y encender la instancia. | Claude |
| 2026-11-13 | `dev-tms-planning` redesplegado con OR-Tools 9.14 en el paquete (178 MB sin comprimir, 58 MB comprimido) y la variable `MOTOR_RUTEO=heuristico` (interruptor del motor de ruteo, apagado). Sin recursos nuevos. Probado: la acción `estado_ruteo` reporta el solver en buen estado y usando el OSRM. | Claude |
| 2026-11-13 | `dev-tms-planning` redesplegado (tres veces) con la comparación en sombra de motores de ruteo (acción `comparar_motores`, solo lectura) y dos correcciones del solver. Interruptor sigue en `heuristico`. Sin recursos nuevos. | Claude |
| 2026-11-13 | Aurora `tms_olo`: aplicada `sql/71_vehiculos_pais.sql` (`tbl_vehicles.country_id` + FK e índice; relleno: vehículos de transportista → país del transportista, flota propia → Costa Rica). | Claude |
| 2026-11-13 | `dev-tms-osrm`: instancia reemplazada por `i-08c1c00ca6a64bc99` con los mapas de **Costa Rica (:5000) y Venezuela (:5001)**; disco 24 GB, 6 GB de swap, SG abre 5000-5001. La anterior `i-062c1072f4217a10c` quedó terminada. `dev-tms-planning` redesplegado con `OSRM_URL` por región y **`MOTOR_RUTEO=ortools` (solver activo)**. | Claude |
| 2026-11-13 | **Despliegue completo** desde `main` (`14ab0bc`: motor de ruteo fases 1–4 + Venezuela, y devoluciones/tarifas del PR #45): todos los stacks del backend y el frontend. Verificado: frontend 200, API sin token 401, planning con `motor: ortools` y OSRM de Costa Rica y Venezuela. Aurora: migraciones 64–70 ya estaban aplicadas (67 con el mismo contenido; el checksum solo difiere por saltos de línea CRLF de Windows); `71_vehiculos_pais` re-registrada (sin cambios). | Claude |
| 2026-11-13 | Aurora `tms_olo`: aplicada `sql/72_routing_runs.sql` (`tbl_routing_runs`, registro de corridas del motor de ruteo; `tms_app` con SELECT/INSERT). `dev-tms-planning` redesplegado desde la rama `motor-ruteo-fase5` con las variables `TN_MODO=linea`, `TN_MIN_POR_DIA=135`, `COSTOS_MODO=fijo`, `USAR_TERCEROS=no` (fases 5 y 6 apagadas) y el registro de corridas activo. Sin recursos nuevos. | Claude |
| 2026-11-16 | Aurora `tms_olo`: aplicadas `sql/73` (coordenadas de los almacenes MICHELENA y SAN-DIEGO y de las tiendas 002–008 de EPA) y `sql/74` (`tms_app` puede borrar en `tbl_routing_runs`, retención de 90 días). `dev-tms-planning` redesplegado (rama `motor-ruteo-activacion`): ruta nueva **`GET /api/v1/planificacion/osrm/{proxy+}`** (puente al OSRM propio para el frontend, con authorizer), variables `TN_MODO=carretera`, `TN_MAX_DIAS=3`, `COSTOS_MODO=reales`, `USAR_TERCEROS=si`, `PROPIOS_UNA_VUELTA=si`, `ROUTING_RUNS_RETENCION_DIAS=90`; paquete sin numpy/pandas (178 → 76 MB). Frontend redesplegado (mapas por el OSRM propio). Verificado: el OSRM se encendió solo el lunes 04:45 (schedule). | Claude |
| 2026-11-16 | `dev-tms-planning` redesplegado con `TERCEROS_UNA_VUELTA=si` (un camión de tercero tampoco repite viaje en el día). | Claude |
| 2026-11-27 | Seguridad (us-east-2): revocada la regla de ingreso `tcp/22 0.0.0.0/0` del SG `launch-wizard-1` (`OLO_TMS`; acceso por SSM) y la regla `tcp/5432 0.0.0.0/0` del SG `default` (`sg-06b3986a1f95d2f19`; queda solo el ingreso desde el propio SG). `mayoreo-sac-instance-1` sigue con `PubliclyAccessible=true` pero ya sin ingreso público. Política MFA preparada en `infra/iam/exigir-mfa-politica.json` (guía `docs/guides/mfa-usuarios-iam.md`), pendiente de aplicar por un administrador de IAM. | Claude |
=======
# Inventario AWS del TMS y arquitectura

> **Documento vivo.** Todo recurso de AWS que se cree, cambie o borre para el TMS se registra aquí **en el mismo
> cambio**, con fecha, en la [bitácora de cambios](#bitácora-de-cambios). Si algo existe en AWS y no está aquí, está
> mal. Relevado contra la cuenta real el 2026-09-24.

- **Cuenta:** `758837481569` — **sandbox** para probar apps. Intelix toma de aquí y despliega a producción
  (ver [`../guides/despliegue-sandbox.md`](../guides/despliegue-sandbox.md)).
- **Región:** `us-east-2` (Ohio).
- **Ambiente:** `dev` (prefijo de todo lo del TMS: `dev-tms-*` y `/dev/tms/*`).

## Diagrama de arquitectura

```mermaid
flowchart LR
  user["Usuario (navegador)"] --> amplify["Amplify Hosting<br/>dev-tms-frontend / sandbox<br/>SPA React"]
  user -->|"HTTPS + JWT"| apigw["API Gateway HTTP<br/>dev-tms-common-services-http-api<br/>stage dev"]
  apigw -->|"valida token"| authz["Lambda jwt-authorizer<br/>fuera de VPC"]
  apigw --> lambdas["Lambdas por módulo<br/>auth, data, context, eflow,<br/>admin, planning, oms, tarifas"]
  sched["EventBridge Scheduler<br/>días hábiles 06:00 CR"] --> maint["Lambda audit-maintenance"]
  horarios["EventBridge Scheduler<br/>dev-tms-horarios<br/>L-V 04:45 enciende / 17:00 apaga"] -.->|"start/stop"| aurora
  horarios -.->|"start/stop"| bastion
  subgraph vpc["VPC vpc-0a8252dbb12741364 - subnets privadas, sin NAT"]
    lambdas
    maint
    vpce["Endpoint VPC<br/>Secrets Manager"]
    aurora[("Aurora PostgreSQL 17<br/>db-tms-olo / BD tms_olo<br/>esquemas public y audit")]
    bastion["EC2 OLO_TMS<br/>bastión del túnel SSM"]
  end
  lambdas -->|"5432 como tms_app"| aurora
  maint -->|"ensure_partitions"| aurora
  lambdas --> vpce --> secrets["Secrets Manager<br/>/dev/tms/db-app, jwt, eflow"]
  authz --> secrets
  dev["Desarrollo local<br/>npm run dev + api:local"] -->|"túnel SSM localhost:15432"| bastion --> aurora
  deploy["scripts/sandbox/*.py"] -->|"cloudformation package/deploy"| s3art["S3 tms-sandbox-artifacts"]
  lambdas -.->|"Layer vigente vía SSM"| ssm["SSM /dev/tms/common-layer-arn"]
```

**Versión en texto** (por si el diagrama no se ve):

1. El usuario abre el frontend (SPA React) servido por **Amplify**.
2. El frontend llama al **API Gateway HTTP** con el JWT de sesión. El **authorizer** (Lambda fuera de VPC) valida el
   token leyendo `/dev/tms/jwt`.
3. API Gateway enruta a la **Lambda del módulo** (`auth`, `data`, `context`, `eflow`, `admin`, `planning`, `oms`, `tarifas`). Estas
   Lambdas están **dentro de la VPC** de Aurora, en subnets privadas y **sin NAT**: salen a AWS solo por endpoints VPC
   (Secrets Manager para sus credenciales, S3 gateway).
4. Las Lambdas se conectan a **Aurora** (`db-tms-olo`, BD `tms_olo`) como el rol **`tms_app`**: lee y escribe datos,
   pero no puede alterar la bitácora de auditoría (`audit.events`) ni la estructura.
5. Cada escritura queda en `audit.events` (trigger de BD). El **Scheduler** dispara cada día hábil la Lambda
   `audit-maintenance`, que crea las particiones mensuales siguientes.
6. En desarrollo local, el backend corre en la máquina y llega a Aurora por el **túnel SSM** a través del bastión
   `OLO_TMS`. Las migraciones se aplican con el dueño (`olo_db`) mediante `scripts/run-migration.mjs`.
7. **Horario de servidores:** Aurora y el bastión están encendidos **lunes a viernes de 04:45 a 17:00 hora de Costa Rica** (stack `dev-tms-horarios`); fuera de ese horario el sandbox y el desarrollo local no tienen base de datos.

## 1. Lo que EXISTE hoy (2026-09-24)

### Base de datos

| Recurso | Identificador | Detalle |
|---|---|---|
| Cluster Aurora | `db-tms-olo` | Aurora PostgreSQL **17.7**, aprovisionado, cifrado, backups 7 días, puerto 5432. Creado 2026-09-14. |
| Instancia escritora | `db-tms-olo-instance-1` | `db.t3.medium`, `us-east-2c` |
| Instancia lectora | `db-tms-olo-instance-1-reader` | `db.t3.medium`, `us-east-2a` |
| Endpoint escritura | `db-tms-olo.cluster-cjo2ss6io0lb.us-east-2.rds.amazonaws.com` | |
| Endpoint lectura | `db-tms-olo.cluster-ro-cjo2ss6io0lb.us-east-2.rds.amazonaws.com` | Todavía no lo usa nadie |
| Base | `tms_olo` | Esquemas `public` (negocio) y `audit` (bitácora, particionada por mes, `sql/16`–`17`). Migraciones registradas en `public.schema_migrations`. |
| Rol dueño | `olo_db` | Dueño de las tablas. **Solo** migraciones/DDL (`TMS_DB_ADMIN_*` en `.env.local`). Lo usan también otras ramas del equipo. |
| Rol de la app | `tms_app` | `sql/18`. Lee/escribe datos, solo lee/inserta en `audit.events`, sin DDL. Credencial en `/dev/tms/db-app`. |

### Red

| Recurso | Identificador | Detalle |
|---|---|---|
| VPC | `vpc-0a8252dbb12741364` | `172.31.0.0/16`, **VPC por defecto de la cuenta, compartida** con otros proyectos (ver §3). Sin NAT gateway. |
| Subnets de Aurora | `subnet-0bb5505fe97ac8064` (2a), `subnet-0f1b05bea67e94ebe` (2b), `subnet-0394ed09a2cdb0520` (2c) | Privadas (grupo `rds-ec2-db-subnet-group-1`). Aquí van también las Lambdas. |
| Subnet del bastión | `subnet-0ec6329b88ede025c` | |
| SG `default` | `sg-06b3986a1f95d2f19` | En Aurora. Entrada 5432 desde `0.0.0.0/0` y todo el tráfico interno del mismo SG. Lo usarán las Lambdas. |
| SG `rds-ec2-1` | `sg-076beb3665b4542b0` | En Aurora. 5432 desde `sg-07f9acfc826f9e908`. Creado por la consola al conectar EC2↔RDS. |
| SG `ec2-rds-1` | `sg-07f9acfc826f9e908` | En el bastión. "No modificar: se pierde la conexión". |
| SG `launch-wizard-1` | `sg-0da061854d7171bd4` | En el bastión (creado con la instancia). |
| Endpoint VPC S3 | `vpce-097cbc5b345d0e899` | Gateway. Ya existía; compartido. |

### Acceso y operación

| Recurso | Identificador | Detalle |
|---|---|---|
| Bastión | `i-062fc98e8e26c0f79` (`OLO_TMS`) | `t2.micro`, encendido. Solo para el túnel SSM a Aurora (`scripts/tunel-aurora.ps1`, `localhost:15432`). |
| Secreto | `/dev/tms/db-app` | Credencial de `tms_app` (host, puerto, usuario, clave, BD). Creado 2026-09-24 por `backend/local/activar_rol_tms_app.py`. |
| Secreto | `/dev/tms/jwt` | Clave de firma de sesiones del sandbox (aleatoria). Creado 2026-09-24 por `deploy_backend.py`. |
| Secreto | `/dev/tms/eflow` | Placeholder `{"cr":{},"ve":{}}`: EFLOW en modo mock. Creado 2026-09-24 por `deploy_backend.py`. |
| Parámetros SSM | `/dev/tms/network/subnets`, `/dev/tms/network/lambda-sg` | Subnets de Aurora y `sg-06b3986a1f95d2f19` para las Lambdas. Creados 2026-09-24. |
| Endpoint VPC | `vpce-0b54105ec48f87b0a` (`dev-tms-secretsmanager`) | Interface a Secrets Manager en las 3 subnets de Aurora, SG default, DNS privado. Aprox. USD 22/mes. Creado 2026-09-24. |
| Bucket S3 | `tms-sandbox-artifacts-758837481569` | Código empaquetado de las Lambdas. Creado 2026-09-24. |
| Usuario IAM | `ext.claude` | Grupo `CP-Mayoreo-Sandbox-Devs` (`ReadOnlyAccess`) + `AmazonS3FullAccess` + inline `AllowSSMTunnelToTMSBastion`, `SSM-SessionAccess-ExtClaude`, `claude-secrets-policy.json` (secretos `/dev/tms/*`). Para desplegar necesita además `infra/iam/ext-claude-sandbox-deploy-policy.json`. |

## 2. Aplicación desplegada en el sandbox (2026-09-24)

Lo crea y actualiza `npm run deploy:sandbox` (idempotente; redesplegar sin cambios no toca nada).

**URLs**
- **Frontend:** https://sandbox.d1q6tzcx0ew3rk.amplifyapp.com
- **API:** https://pmc95jqekl.execute-api.us-east-2.amazonaws.com/dev (el frontend llama a `…/dev/api/...`)

| Recurso | Identificador | Detalle |
|---|---|---|
| Stack | `dev-tms-common-services` | API Gateway HTTP `dev-tms-common-services-http-api` (`pmc95jqekl`, stage `dev`, CORS `*` con GET/POST/PUT/PATCH/DELETE y headers `Authorization`, `Content-Type`, `X-Warehouse-Id`, `X-Customer-Id`), authorizer JWT, Layer, rol de las Lambdas. |
| Lambda | `dev-tms-common-services-jwt-authorizer` | 256 MB, 5 s, **fuera de VPC**. Valida el Bearer token con `/dev/tms/jwt`. |
| Layer | `dev-tms-common-services-tms-common` | Versión vigente **5** (las anteriores se borraron). Su ARN se publica en el parámetro SSM `/dev/tms/common-layer-arn`, que leen los módulos. |
| Stack + Lambda | `dev-tms-auth` / `dev-tms-auth-auth-api` | 512 MB, 15 s. Login, signup, sesión, logout. |
| Stack + Lambda | `dev-tms-data` / `dev-tms-data-data-api` | 512 MB, 29 s. API genérica con permisos y auditoría. |
| Stack + Lambda | `dev-tms-context` / `dev-tms-context-context-api` | 512 MB, 15 s. Jerarquía país→almacén→cliente y puntos de entrega. |
| Stack + Lambda | `dev-tms-eflow` / `dev-tms-eflow-eflow-api` | 512 MB, 29 s. EFLOW en **mock**. |
| Stack + Lambda | `dev-tms-admin` / `dev-tms-admin-admin-api` | 512 MB, 15 s. Usuarios, roles, permisos, auditoría. |
| Lambda + schedule | `dev-tms-admin-audit-maintenance` | 256 MB, 30 s. Schedule `dev-tms-admin-audit-maintenance` (ENABLED): lunes a viernes 06:00 hora de Costa Rica (idempotente; no el día 1 porque puede caer en fin de semana con Aurora apagada). Probado a mano: OK. |
| Stack + Lambda | `dev-tms-planning` / `dev-tms-planning-planning-api` | 512 MB, 30 s. Planificador automático (código de `backend/planning/src`, `app.handler`): bandeja, pedidos, planes (armar/replanificar) y artículos por pedido; 7 rutas `/api/v1/planificacion/*`. (Antes desplegaba `backend-planif/`, eliminado el 2026-11-02.) |
| Stack + Lambda | `dev-tms-oms` / `dev-tms-oms-oms-api` | Motor de reglas del OMS (esqueleto) en **mock** (`OMS_SOURCE=mock`: no escribe en Aurora ni en el WMS). Rutas `GET /api/v1/oms/health`, `POST /api/v1/oms/corridas`. |
| Stack + Lambda | `dev-tms-tarifas` / `dev-tms-tarifas-tarifas-api` | Tarifador / liquidador sobre Aurora (tablas `tarifas_*`, migraciones `sql/19`–`25`). Rutas `/api/tarifas/{table}` (GET/POST/PATCH/DELETE), `POST /api/tarifas/tx`, `POST /api/tarifas/batch` y `POST /api/tarifas/{table}/find`; caché de permisos 30 s y topes `statement_timeout` 10 s / `lock_timeout` 5 s por conexión; valida contra `src/schema_manifest.json`. |
| Stack | `dev-tms-tarifas-mail` | Correspondencia de Proformas en dev. Lambda fuera de la VPC con acceso a Tarifas y al secreto `/dev/tms/tarifas/smtp`. Envío por `smtp.gmail.com:465` con TLS. Scheduler `dev-tms-tarifas-mail-proformas` ejecuta cada minuto. |
| Stack | `dev-tms-realtime` | Avisos en vivo. **API Gateway WebSocket** `dev-tms-realtime-ws` (`wss://8f3g64dx4a.execute-api.us-east-2.amazonaws.com/dev`), tabla DynamoDB `dev-tms-realtime-connections` (conexiones, TTL 2 h, on-demand), Lambda `dev-tms-realtime-realtime-api` (256 MB, 10 s, **fuera de VPC**, rol propio) y ruta `POST /api/v1/realtime/pedidos-nuevos` en el API HTTP (con el authorizer JWT). `$connect` exige el JWT de sesión en `?token=`. |
| Stack | `dev-tms-documents` | Archivos de catálogos. **Bucket S3 `dev-tms-documents-758837481569`**: privado (bloqueo de acceso público, `BucketOwnerEnforced`), cifrado AES256, **versionado** (versiones viejas expiran a 365 días), solo HTTPS (política), CORS GET/POST solo desde el dominio de Amplify y `localhost:3000`. `DeletionPolicy: Retain` (borrar el stack NO borra el bucket). Lambda `dev-tms-documents-documents-api` (256 MB, 15 s, en VPC, **rol propio** `dev-tms-documents-DocumentsApiRole-*`: secreto de BD + leer/escribir solo en ese bucket). Rutas `POST /api/v1/carriers/{id}/contract/upload`, `PUT`/`GET`/`DELETE /api/v1/carriers/{id}/contract`: el navegador sube/baja el PDF directo a S3 con URL firmada de 5 min (solo PDF ≤ 10 MB). Llega a S3 por el endpoint gateway de S3 de la VPC (ya existía). |
| Stack | `dev-tms-alerts` | Vencimientos de contratos y licencias. Lambdas `dev-tms-alerts-alerts-api` (ruta `GET /api/v1/alerts/expirations`, en VPC, rol compartido) y `dev-tms-alerts-alerts-digest` (en VPC, sin ruta: solo la invoca el mailer); `dev-tms-alerts-alerts-mailer` (128 MB, 60 s, **fuera de VPC**, rol propio: invocar el digest + `ses:SendEmail` solo desde el remitente configurado). Schedule **`dev-tms-alerts-correo-vencimientos`**: L-V 07:00 hora CR. Correo de `jalvarez@ologistics.com` a `jbonilla@ologistics.com` con copia a `rperez@ologistics.com`. **SES está en modo sandbox**: solo entrega a direcciones verificadas (hoy solo `jalvarez@`), ver bitácora 2026-10-12. Sin vencimientos no envía nada. |
| Stack | `dev-tms-mobile` | **API de la app del chofer** (código en `backend/mobile`, traído de `TRACKING_TMS/backend`). HTTP API **propio** `dev-tms-mobile` (`g5hlbyw7b5`, stage `$default`, rutas `ANY /api/mobile/v1/{proxy+}`, throttling 25 req/s, ráfaga 50) → **ApiUrl `https://g5hlbyw7b5.execute-api.us-east-2.amazonaws.com`** (la usa la app Expo como `EXPO_PUBLIC_API_BASE`). Lambda `dev-tms-mobile-mobile-api` (Python 3.13 **arm64**, 256 MB, 20 s, concurrencia reservada 20, en VPC, rol propio `dev-tms-mobile-MobileApiRole-*`: secretos `/dev/tms/db-app` y `/dev/tms/mobile-jwt` + leer/escribir `dev-tms-mobile-evidencias-758837481569/pedidos/*`). **Bucket S3 `dev-tms-mobile-evidencias-758837481569`** (fotos de factura y firmas de la app): privado, AES256, solo HTTPS, sin versionado, a Standard-IA a los 90 días, no expira, `DeletionPolicy: Retain`, CORS POST solo `localhost:8081/3000`; llaves `pedidos/<número>/<id del pedido>/<tipo>-<uuid>.<ext>` con metadatos `pedido`, `pedido-id`, `parada-id`, `tipo`. Autenticación propia (JWT de la app, no el authorizer del TMS). Log group `/aws/lambda/dev-tms-mobile-mobile-api` (7 días). |
| Secreto | `/dev/tms/mobile-jwt` | `{ "jwt_secret": … }` propio de la app del chofer (lo crea el script si falta). |
| Parámetro SSM | `/dev/tms/common-layer-arn` | ARN de la versión vigente de la Layer (lo mantiene el script). |
| App Amplify | `dev-tms-frontend` (`d1q6tzcx0ew3rk`), rama `sandbox` | Deploy manual por zip, regla SPA (toda ruta → `index.html`). |

Todas las Lambdas de módulo corren en las 3 subnets privadas de Aurora con el SG `sg-06b3986a1f95d2f19`, leen
`/dev/tms/db-app` por el endpoint VPC y entran a Aurora como `tms_app`. Probado: login contra Aurora, bitácora
registrando el origen (`dev-tms-auth-auth-api POST /api/auth/login`) y la IP, CORS desde el dominio de Amplify.

## 2b. Horario de encendido (ahorro de costos, 2026-09-24)

Decisión del usuario: los servidores del TMS funcionan **lunes a viernes de 05:00 a 17:00 hora de Costa Rica**.
Stack `dev-tms-horarios` (`infra/horarios/template.yaml`, se despliega con `deploy_backend.py horarios`).

| Schedule | Cuándo (America/Costa_Rica) | Qué hace |
|---|---|---|
| `dev-tms-horarios-encender-aurora` | L-V 04:45 | `rds:StartDBCluster db-tms-olo` (tarda unos minutos: lista a las 05:00) |
| `dev-tms-horarios-encender-bastion` | L-V 04:45 | `ec2:StartInstances i-062fc98e8e26c0f79` |
| `dev-tms-horarios-apagar-aurora` | L-V 17:00 | `rds:StopDBCluster db-tms-olo` (escritora y lectora) |
| `dev-tms-horarios-apagar-bastion` | L-V 17:00 | `ec2:StopInstances i-062fc98e8e26c0f79` |

- Rol `dev-tms-horarios-SchedulerRole-ZQvdSz2CG4Fb`: solo puede encender/apagar **ese** cluster y **ese** bastión
  (verificado: sobre `mayoreo-sac` le da denegado).
- **No se apagan** (cobran por uso, no por hora): Lambdas, API Gateway, Amplify, Secrets Manager. El endpoint VPC de
  Secrets Manager cobra por hora pero no se puede apagar (solo borrar).
- **Ahorro estimado:** Aurora 2 × `db.t3.medium` pasa de ~730 h/mes a ~265 h/mes → de ~USD 120 a ~USD 44 al mes
  (el almacenamiento se sigue cobrando). Bastión `t2.micro`: ~USD 5 menos al mes.
- **Fuera de horario** Aurora está apagada: el sandbox, `npm run api:local`, el túnel y las migraciones no funcionan.
  Para trabajar fuera de horario hay que encenderla a mano (consola RDS → `db-tms-olo` → Start, o
  `aws rds start-db-cluster --db-cluster-identifier db-tms-olo --region us-east-2`) y el bastión (EC2 → Start). Se
  vuelve a apagar sola a las 17:00 del siguiente día hábil. `ext.claude` hoy no tiene permiso para encenderla a mano.

## 2c. OSRM propio: motor de calles para Planificación (2026-11-13)

Stack `dev-tms-osrm` (`infra/osrm/template.yaml`, se despliega con `python scripts/sandbox/deploy_backend.py osrm`).
Da distancias y tiempos reales por carretera al motor de ruteo de Planificación, con un mapa por país.

| Recurso | Identificador | Detalle |
|---|---|---|
| Instancia EC2 | `i-08c1c00ca6a64bc99` (`dev-tms-osrm`) | `t3.medium` + 6 GB de swap, Amazon Linux 2023 (`ami-0df8a753693e6366d`, fija en la plantilla), disco 24 GB gp3 cifrado. Docker con dos contenedores `osrm/osrm-backend`: `osrm-costa-rica` (:5000) y `osrm-venezuela` (:5001), mapas de Geofabrik ya procesados en `/data/<país>`. Sin llave SSH ni perfil de instancia; IMDSv2 obligatorio. Reemplazó a `i-062c1072f4217a10c` (solo Costa Rica, terminada el 2026-11-13). |
| Subnet | `subnet-0ec6329b88ede025c` (us-east-2c, pública) | Solo para tener salida a internet en el primer arranque (imagen y mapas). IP pública efímera; nadie la usa. |
| IP privada / URL | `172.31.45.147` → `CR=http://172.31.45.147:5000;VN=http://172.31.45.147:5001` | Se conserva al apagar y encender. Es el output `OsrmUrl` del stack; `deploy_backend.py` lo pasa a `dev-tms-planning` como `OSRM_URL`. |
| Security group | `sg-0d436b25f50487ffe` (`dev-tms-osrm`) | Entrada: solo TCP 5000-5001 desde el SG de las Lambdas (`sg-06b3986a1f95d2f19`). Nada desde internet. |
| Schedules | `dev-tms-osrm-encender`, `dev-tms-osrm-apagar` | L-V 04:45 y 17:00 hora de Costa Rica (igual que Aurora; 06:45 y 19:00 en Venezuela). |
| Rol | `dev-tms-osrm-SchedulerRole-643O5voZRIbX` | Solo puede encender y apagar esa instancia. |

- **Quién lo usa:** la Lambda `dev-tms-planning-planning-api` (`matriz_distancias.py`), que elige el mapa por el país
  del almacén. Si no responde, el backend cae a línea recta; nada se detiene. El **frontend no lo usa** (no es
  alcanzable desde el navegador): sigue con `VITE_OSRM_URL` o el servidor público.
- **Comprobar:** `aws lambda invoke --function-name dev-tms-planning-planning-api --cli-binary-format raw-in-base64-out --payload '{"accion":"estado_ruteo"}' salida.json`
  → `regiones.CR.fuente` y `regiones.VN.fuente` = `osrm`. Registro del arranque:
  `aws ec2 get-console-output --instance-id i-08c1c00ca6a64bc99 --latest`.
- **Cuidado:** cambiar `ImageId`, la subnet o el `UserData` de la plantilla **reemplaza** la instancia (el `UserData`
  solo corre en el primer arranque: para que un cambio aplique se renombra el recurso lógico). Reprocesa los mapas
  (Costa Rica unos minutos, Venezuela más) y cambia la IP → redesplegar `planning` después.
- **Costo estimado (no medido):** ~265 h/mes de `t3.medium` ≈ USD 11, disco 24 GB ≈ USD 2, IPv4 pública ≈ USD 1,3 →
  unos USD 15 al mes.

## 3. En la cuenta pero NO son del TMS (no tocar)

| Recurso | Nota |
|---|---|
| Clusters Aurora `mayoreo-sac`, `mayoreo-servicio-cliente` | Otros proyectos. Comparten la VPC. |
| Secretos `sandbox_sac`, `rds-db-credentials/cluster-HGXNVPRWCVMH3B3Y5GYMW4IE24/postgres/...` | De `mayoreo-sac`. |
| Buckets `homologador-input/-maestro/-output-758837481569` | Otro proyecto. |
| Endpoints VPC `vpce-0b7151e661da6d3ee`, `vpce-00bd9859297ce5d8e` | Interface a servicios de Amazon (`vpce-svc-…`); origen no identificado. No los creó el TMS. |

## 4. Cómo funciona (resumen operativo)

- **Deploy:** `npm run deploy:sandbox` (backend y después frontend). Solo cuando el usuario lo indica.
- **Migraciones:** `node --env-file=.env.local scripts/run-migration.mjs sql/NN.sql` y luego `--execute` (usa el dueño).
  La BD es **la misma** para local y sandbox.
- **Credenciales:** la app usa `tms_app`; rotar con `python backend/local/activar_rol_tms_app.py`.
- **Auditoría:** `audit.events`, solo inserción, particionada por mes; ADR `docs/decisions/0003-bitacora-auditoria.md`.
- **Permisos de la app:** matriz por rol (`sql/15`), aplicada en el backend.

## Bitácora de cambios

| Fecha | Cambio | Quién |
|---|---|---|
| 2026-09-14 | Cluster `db-tms-olo`, bastión `OLO_TMS` y sus security groups (creados en consola). | Equipo |
| 2026-09-24 | Rol de BD `tms_app` (`sql/18`) y secreto `/dev/tms/db-app`. | Claude |
| 2026-09-24 | Esquema `audit` y particiones mensuales hasta 2027-12 (`sql/16`–`17`). | Claude |
| 2026-09-24 | Documentado este inventario. Despliegue al sandbox preparado; pendiente de la política IAM. | Claude |
| 2026-09-24 | Política `ext-claude-sandbox-deploy-policy.json` adjunta a `ext.claude` (administrada). | Usuario |
| 2026-09-24 | Primer despliegue: creados `/dev/tms/jwt`, `/dev/tms/eflow`, parámetros SSM de red, endpoint `vpce-0b54105ec48f87b0a` y bucket de artefactos. `dev-tms-common-services` falló dos veces (el stage de API Gateway exige `apigateway:TagResource`, que la política no da); stack borrado, quedan 2 versiones de la Layer. | Claude |
| 2026-09-24 | Política: `ApiGatewayHttp` pasa a `apigateway:*` (el stage exige `apigateway:TagResource`). | Usuario |
| 2026-09-24 | **Backend y frontend desplegados en el sandbox** (§2). Cambios para lograrlo: schedule con nombre `dev-tms-*`; la Layer se publica por SSM (`/dev/tms/common-layer-arn`) en vez de export (un export en uso bloquea versiones nuevas); build determinista; CORS con `PUT`. | Claude |
| 2026-09-24 | Borradas las versiones 1–4 de la Layer (queda la 5, en uso). Horario de servidores: stack `dev-tms-horarios` (Aurora y bastión L-V 04:45–17:00 CR). Mantenimiento de la bitácora pasa a días hábiles 06:00. | Claude |
| 2026-10-05 | CORS del API: se permiten los headers `X-Warehouse-Id` y `X-Customer-Id` (el frontend los manda desde `aab65fa`; sin esto el preflight fallaba). `dev-tms-planning` pasa a correr el backend de Planificación 2 (`backend-planif/src`, 11 rutas, timeout 30 s). Nuevo stack `dev-tms-oms` (motor de reglas en mock). | Claude |
| 2026-10-06 | Política IAM `iam-deploy-policy` (creada hoy por otro equipo) adjunta a `ext.claude` con un deny `SoloRegionesDelProyecto` que solo permitía `us-east-1` y bloqueaba el sandbox; se agregó `us-east-2` a esa lista. | Usuario |
| 2026-10-06 | Nuevo stack `dev-tms-tarifas`. Redesplegados todos los módulos (cambió la Layer `tms_common`) y el frontend. | Claude |
| 2026-10-08 | `dev-tms-planning`: ruta nueva `GET /api/v1/planificacion/pedidos/{id}/articulos`. Frontend redesplegado (guías desde el plan, pedidos nuevos por polling: el WebSocket aún no existe en AWS). | Claude |
| 2026-10-08 | Nuevo stack `dev-tms-realtime` (WebSocket de pedidos nuevos para Planificación + DynamoDB de conexiones). El frontend se buildea con `VITE_WS_URL`. Probado: conexión sin token rechazada, aviso recibido por el cliente, trigger sin token = 401. | Claude |
| 2026-10-09 | `dev-tms-tarifas`: rutas nuevas `POST /api/tarifas/batch` y `POST /api/tarifas/{table}/find`, variables `TMS_PERMS_TTL_SECONDS`/`TMS_STATEMENT_TIMEOUT_MS`/`TMS_LOCK_TIMEOUT_MS` (merge de `dylan-tarifas`). Frontend redesplegado. Verificado: las rutas nuevas responden 401 sin token. | Claude |
| 2026-10-09 | Aurora `tms_olo`: aplicada `sql/30_tarifas_settlement_base_change.sql` (columna `tarifas_settlements.base_change`). La `31` (4 reglas base globales CR, resto desactivadas) ya la había aplicado Dylan; verificada. | Claude |
| 2026-10-12 | Aurora `tms_olo`: `sql/32`–`35` (clientes y almacenes de Venezuela; **PostGIS** + geocerca de zonas y zona automática de los puntos; columnas de contrato, forma de pago, contenedor y teléfono). | Claude |
| 2026-10-12 | Nuevo stack **`dev-tms-documents`** (bucket privado y versionado `dev-tms-documents-758837481569` + Lambda con rol propio) para el PDF del contrato del transportista. Probado punta a punta: formulario firmado → subida directa a S3 (204) → confirmar → descarga firmada (mismo PDF) → quitar; llave inventada = 400. El PDF de prueba se borró (bucket vacío). | Claude |
| 2026-10-12 | Nuevo stack **`dev-tms-alerts`** (API de vencimientos, digest y correo diario L-V 07:00 CR por SES). Probado: API 200, digest y mailer OK (hoy sin vencimientos → no envía). **Pendiente:** SES en sandbox → hay que **verificar `jbonilla@ologistics.com` y `rperez@ologistics.com` en SES** (o pedir acceso de producción de SES); `ext.claude` no tiene `ses:CreateEmailIdentity`. | Claude |
| 2026-10-27 | Nuevo stack **`dev-tms-mobile`** (backend de la app del chofer migrado de `TRACKING_TMS/backend` a `backend/mobile`, aditivo: no cambia ningún stack existente) + secreto `/dev/tms/mobile-jwt`. Migraciones móviles `m01`–`m03` ya estaban aplicadas (tabla `mobile_migrations`); sin cambios de BD. Probado: `GET salud` 200, login con credenciales malas = `invalid_credentials` (llega a Aurora), ruta privada sin token = `no_token`; logs sin errores. | Claude |
| 2026-10-27 | `dev-tms-mobile`: bucket propio **`dev-tms-mobile-evidencias-758837481569`** para fotos y firmas por pedido (ya no sube al de tracking). Aurora: `sql/54` (`tracking_evidences.order_id`/`order_number`/`storage_bucket`, rellenadas las 4 existentes). `dev-tms-tracking`: lee del bucket móvil (solo `s3:GetObject` en `pedidos/*`, variable `MOBILE_EVIDENCE_BUCKET`). Probado punta a punta con un chofer demo: upload-url → S3 204 → confirmar 201 → fila con pedido y bucket + metadatos del objeto; la prueba se borró. | Claude |
| 2026-11-13 | Nuevo stack **`dev-tms-osrm`** (§2c): EC2 `i-062c1072f4217a10c` con OSRM y el mapa de Costa Rica, SG `sg-0d436b25f50487ffe`, schedules de encendido/apagado y su rol. `dev-tms-planning` redesplegado con la variable `OSRM_URL` y la acción `estado_ruteo`. Probado desde la Lambda: `fuente: osrm`, también tras apagar y encender la instancia. | Claude |
| 2026-11-13 | `dev-tms-planning` redesplegado con OR-Tools 9.14 en el paquete (178 MB sin comprimir, 58 MB comprimido) y la variable `MOTOR_RUTEO=heuristico` (interruptor del motor de ruteo, apagado). Sin recursos nuevos. Probado: la acción `estado_ruteo` reporta el solver en buen estado y usando el OSRM. | Claude |
| 2026-11-13 | `dev-tms-planning` redesplegado (tres veces) con la comparación en sombra de motores de ruteo (acción `comparar_motores`, solo lectura) y dos correcciones del solver. Interruptor sigue en `heuristico`. Sin recursos nuevos. | Claude |
| 2026-11-13 | Aurora `tms_olo`: aplicada `sql/71_vehiculos_pais.sql` (`tbl_vehicles.country_id` + FK e índice; relleno: vehículos de transportista → país del transportista, flota propia → Costa Rica). | Claude |
| 2026-11-13 | `dev-tms-osrm`: instancia reemplazada por `i-08c1c00ca6a64bc99` con los mapas de **Costa Rica (:5000) y Venezuela (:5001)**; disco 24 GB, 6 GB de swap, SG abre 5000-5001. La anterior `i-062c1072f4217a10c` quedó terminada. `dev-tms-planning` redesplegado con `OSRM_URL` por región y **`MOTOR_RUTEO=ortools` (solver activo)**. | Claude |
| 2026-11-13 | **Despliegue completo** desde `main` (`14ab0bc`: motor de ruteo fases 1–4 + Venezuela, y devoluciones/tarifas del PR #45): todos los stacks del backend y el frontend. Verificado: frontend 200, API sin token 401, planning con `motor: ortools` y OSRM de Costa Rica y Venezuela. Aurora: migraciones 64–70 ya estaban aplicadas (67 con el mismo contenido; el checksum solo difiere por saltos de línea CRLF de Windows); `71_vehiculos_pais` re-registrada (sin cambios). | Claude |
| 2026-11-13 | Aurora `tms_olo`: aplicada `sql/72_routing_runs.sql` (`tbl_routing_runs`, registro de corridas del motor de ruteo; `tms_app` con SELECT/INSERT). `dev-tms-planning` redesplegado desde la rama `motor-ruteo-fase5` con las variables `TN_MODO=linea`, `TN_MIN_POR_DIA=135`, `COSTOS_MODO=fijo`, `USAR_TERCEROS=no` (fases 5 y 6 apagadas) y el registro de corridas activo. Sin recursos nuevos. | Claude |
| 2026-11-16 | Aurora `tms_olo`: aplicadas `sql/73` (coordenadas de los almacenes MICHELENA y SAN-DIEGO y de las tiendas 002–008 de EPA) y `sql/74` (`tms_app` puede borrar en `tbl_routing_runs`, retención de 90 días). `dev-tms-planning` redesplegado (rama `motor-ruteo-activacion`): ruta nueva **`GET /api/v1/planificacion/osrm/{proxy+}`** (puente al OSRM propio para el frontend, con authorizer), variables `TN_MODO=carretera`, `TN_MAX_DIAS=3`, `COSTOS_MODO=reales`, `USAR_TERCEROS=si`, `PROPIOS_UNA_VUELTA=si`, `ROUTING_RUNS_RETENCION_DIAS=90`; paquete sin numpy/pandas (178 → 76 MB). Frontend redesplegado (mapas por el OSRM propio). Verificado: el OSRM se encendió solo el lunes 04:45 (schedule). | Claude |
| 2026-11-16 | `dev-tms-planning` redesplegado con `TERCEROS_UNA_VUELTA=si` (un camión de tercero tampoco repite viaje en el día). | Claude |
| 2026-11-27 | Seguridad (us-east-2): revocada la regla de ingreso `tcp/22 0.0.0.0/0` del SG `launch-wizard-1` (`OLO_TMS`; acceso por SSM) y la regla `tcp/5432 0.0.0.0/0` del SG `default` (`sg-06b3986a1f95d2f19`; queda solo el ingreso desde el propio SG). `mayoreo-sac-instance-1` sigue con `PubliclyAccessible=true` pero ya sin ingreso público. Política MFA preparada en `infra/iam/exigir-mfa-politica.json` (guía `docs/guides/mfa-usuarios-iam.md`), pendiente de aplicar por un administrador de IAM. | Claude |
>>>>>>> github/main
| 2026-12-16 | Frontend del sandbox (`dev-tms-frontend`, rama `sandbox`) redesplegado desde `main` (`d2fd299e`, PR #55: totales de viajes y pedidos con viaje por día en Planificación). El anterior era del 2026-11-30. Sin recursos nuevos. | Claude |

| 2026-12-16 | Desde `main` (PR #56): `dev-tms-common-services` (Layer `tms_common` v17, eFlow solo por API ePRAC) y `dev-tms-planning` redesplegados (bandeja solo con entregas a más de 3 días, viaje sin camión); frontend redesplegado (zona en rojo en la vista Tabla con viajes sin camión). Las demás Lambdas siguen en la Layer v16. Verificado: `estado_ruteo` con `motor: ortools` y OSRM CR/VN. | Claude |
| 2026-12-17 | Desde `main` (PR #57): `dev-tms-common-services` (CORS acepta `X-Country-Id`; Layer `tms_common` nueva versión) y `dev-tms-planning` (rutas `GET /planificacion/alertas/sin-camion`, `GET /planificacion/viajes/{id}/camiones`, `POST /planificacion/viajes/{id}/camion`; chofer automático en la planificación) redesplegados; frontend redesplegado (asignar camión, alertas, filtro de país). Aurora: `sql/82` aplicada. Verificado: `estado_ruteo` ok, ruta nueva responde 401 sin token y el preflight CORS permite `x-country-id`. | Claude |
| 2026-12-17 | Desde `main` (PR #58): `dev-tms-planning` y frontend redesplegados; la alerta de Planificación suma los viajes sin chofer. Verificado: `estado_ruteo` ok y la ruta de alertas responde 401 sin token. | Claude |
| 2026-12-17 | Desde `main` (PR #59): frontend redesplegado (badge amarillo para viajes con camión y sin chofer). | Claude |
| 2026-12-17 | Desde `main` (PR #60): frontend redesplegado (la alerta abre el detalle del viaje en Planificación). | Claude || 2026-12-17 | Desde `main` (PR #61): `dev-tms-planning` (rutas GET/POST de choferes del viaje) y frontend redesplegados: asignar chofer a mano y detalle Chofer · Transportista · Camión. Verificado: `estado_ruteo` ok, rutas nuevas responden 401 sin token. | Claude |
| 2026-12-17 | Desde `main` (PR #62): `dev-tms-planning` (ruta GET /api/v1/planificacion/viajes/buscar) y frontend redesplegados: buscador de viajes en Planificación. Verificado: `estado_ruteo` ok, ruta nueva responde 401 sin token. | Claude |
| 2026-12-18 | Desde `main` (PR #63): `dev-tms-planning` redesplegado (la salida de un viaje no queda antes del día en que se planifica). Verificado: `estado_ruteo` ok. | Claude |
<<<<<<< HEAD
| 2026-12-21 | Desde `main` (PR #65): `dev-tms-planning` redesplegado (ventana de planificación y bandeja en días de trabajo, con `tbl_holidays`; parámetro `DiasCorrida` = MON-FRI en dev). Verificado: `estado_ruteo` ok, bandeja responde 401 sin token, schedules con MON-FRI. | Claude |
| 2026-12-21 | Desde `main` (hasta PR #65, incluye #64 del OMS): frontend redesplegado. Verificado: job Amplify SUCCEED, sitio responde 200. | Claude |
| 2026-12-22 | Desde `main` (PR #66 del OMS + #67): `dev-tms-oms` y frontend redesplegados (liberación en días de trabajo, ruta GET /api/v1/oms/por-liberar, barrido con ScheduleV2 `OmsApiFunctionBarridoHorario`). El evento se renombró en #67 porque CloudFormation no deja cambiar Schedule→ScheduleV2 con el mismo nombre. Verificado: ruta nueva 401 sin token, job Amplify SUCCEED. | Claude |
=======
| 2026-12-21 | Sandbox: migración 83 aplicada por SSM. Tarifas, Amplify y Scheduler actualizados. Se verificó SMTP y se aceptó el correo manual de prueba. | Codex |
| 2026-12-22 | Sandbox: Correspondencia restaurada en Amplify (job 48). El servidor SMTP aceptó la prueba automática. Se retiró la regla temporal y se restauró la pausa inicial. | Codex |
| 2026-12-22 | Sandbox: panel de Correspondencia publicado en Amplify (job 49) y API de Tarifas actualizada para plantillas reutilizables y pruebas con un destinatario explícito. Se verificaron el formulario publicado y la respuesta HTTP 401 de la API sin sesión. | Codex |
| 2026-12-22 | Sandbox: PDF de Proformas publicado en `dev-tms-tarifas`, `dev-tms-tarifas-mail` y Amplify `sandbox` (job 52). Se verificaron los paquetes de Lambda, el contenido servido por Amplify y el HTTP 401 de la vista previa sin sesión. Se conservó el remitente SMTP `aplicacionesolo@ologistics.com`. | Codex |
>>>>>>> github/main
