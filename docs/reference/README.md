# Reference — Contexto de negocio y técnico

Documentos de referencia de larga vida: contexto del proyecto, planes de módulo, análisis del sistema y datos base. No son historias ni requerimientos (esos van en `../stories/` y `../requirements/`); son el material que un dev lee para entender el dominio antes de construir.

| Documento | Qué es |
|-----------|--------|
| [`contexto-proyecto-tms.md`](contexto-proyecto-tms.md) | **Contexto de negocio del proyecto** (kickoff): módulos, equipo, reglas de negocio, diferencias CR/VE. El resto de documentos de esta carpeta lo citan como base. |
| [`analisis-sistema-tms.md`](analisis-sistema-tms.md) | **Fuente de verdad del estado actual del sistema** (2026-09-21): arquitectura real (Express + AWS Aurora, `api-client.ts` como shim), mapa de módulos por ruta, alcance de integración WMS/EFLOW y ERP/EPRAC, roturas de flujo conocidas. |
| [`aws-inventario-tms.md`](aws-inventario-tms.md) | **Inventario vivo de AWS del TMS** + diagrama de arquitectura: qué existe (Aurora, red, bastión, secretos, IAM), qué se crea al desplegar al sandbox y qué hay en la cuenta que NO es del TMS. Todo recurso nuevo se registra ahí. |
| [`alcance-despliegue-cicd.md`](alcance-despliegue-cicd.md) | **Qué se despliega y qué no en el CI/CD**, según los repos oficiales de GitLab (TMS-Backend y TMS-Frontend): módulos que se despliegan (en orden) y cuáles no, ajustes al pipeline del backend y el bloqueo de URL única entre frontend y backend. Resumen para el equipo de despliegue. |
| [`diccionario-datos-tms-olo.md`](diccionario-datos-tms-olo.md) | **Diccionario de datos de la base real** `tms_olo` (Aurora): cada tabla con columnas, tipos, llaves, índices, triggers, conteo de filas y diagramas ER por dominio. Generado con `scripts/diccionario-datos.py`; no se edita a mano. |
| [`mapeo-pedidos-eflow-orders.md`](mapeo-pedidos-eflow-orders.md) | Mapeo campo por campo de los pedidos: `EXPEDICIONESCABECERA` (EFLOW) → `orders` (Aurora) → columnas de la Cola del OMS, con lo que ya existe, lo que hay que ajustar y lo que falta agregar. |
| [`plan-modulo-oms.md`](plan-modulo-oms.md) | Plan de construcción del módulo OMS (priorización de pedidos, no FIFO). Fase Levantamiento + Discovery. Dueño: Eduardo. |
| [`agentes-ia-kiro.md`](agentes-ia-kiro.md) | Cómo se montan los "agentes" propuestos en las reuniones usando features reales de Kiro (Steering, Skills, Hooks, Specs, MCP). |
| [`estructura-costos-transporte.md`](estructura-costos-transporte.md) | Estudio de costeo de última milla (Costa Rica): costos fijos, 40 componentes variables, depreciación. Versión legible; la ejecutable es [`../../sql/04_costeo_base_costa_rica.sql`](../../sql/04_costeo_base_costa_rica.sql). |

> **Citas históricas:** algunos documentos citan `CONTEXTO_PROYECTO_TMS.md` (el nombre viejo en la
> raíz). El archivo ahora vive aquí como [`contexto-proyecto-tms.md`](contexto-proyecto-tms.md).
