# Tracking — pendiente por implementar

Todo lo de esta carpeta está **pendiente por implementar** (o por verificar). Cada archivo es una sola cosa, con qué falta, por qué y cómo hacerla. Para verificar contra Aurora, consulta la [guía de conexión por SSM](../../guides/tunel-ssm-a-rds.md).

> **Regla para todas las sesiones de Claude:** al alterar un módulo, lo que quede sin hacer y los planes posibles se anotan en `docs/{módulo}/pendientes/*.md` (un archivo por tema). Ver [`.claude/rules/pendientes-por-modulo.md`](../../../.claude/rules/pendientes-por-modulo.md).

Última actualización: 2026-11-05 (cambios: permisos en cadena al primer uso (11) y auditoría de fricción del chofer con los arreglos rápidos hechos (10); devolución contracamión en la app (09); nombre de parada, tiempos por parada, vista del cliente, mock del cliente y nota de la empresa en la app del chofer).

Ya resueltos y quitados de aquí: modo mock de la vista del cliente y nota de la empresa en la app del chofer.

| # | Pendiente | Estado |
|---|---|---|
| 01 | [Correo de aviso a la siguiente parada](./01-correo-aviso-siguiente-parada.md) | Pendiente por implementar (hoy solo aviso en pantalla) |
| 02 | [Aplicar migraciones m06/m07 y prueba de punta a punta](./02-aplicar-migraciones-y-prueba-e2e.md) | Pendiente por verificar (requiere Intelix y Aurora) |
| 03 | [Vínculo usuario Cliente → punto de entrega](./03-vinculo-cliente-punto-entrega.md) | Pendiente por implementar (hoy solo por SQL) |
| 04 | [Datos del punto de entrega en los pedidos](./04-datos-punto-entrega-en-pedidos.md) | Pendiente por verificar / implementar |
| 07 | [Registro en el task tracker](./07-registro-task-tracker.md) | Pendiente (el skill no está en el repo) |
| 08 | [Mejoras posibles](./08-mejoras-posibles.md) | Ideas / planes posibles |
| 09 | [App del chofer: verificar la devolución contracamión](./09-app-devolucion-contracamion.md) | Pendiente por verificar |
| 10 | [Auditoría de fricción de la app del chofer](./10-auditoria-friccion-app-chofer.md) | Parcial: rápidos hechos, resto pendiente por implementar |
| 11 | [Permisos en cadena al primer uso: verificar en teléfono](./11-permisos-primer-uso-verificar.md) | Pendiente por verificar |

## Verificación y datos pendientes

- Verificar que el cierre móvil se refleje en Tracking, Planificación y Liquidaciones en el entorno desplegado. El flujo implementado está descrito en [Módulo Tracking](../MODULO_TRACKING.md).
- Confirmar las coordenadas de la sede de Costa Rica con quien administra el catálogo. Validar también dónde se configuran las sedes por empresa antes de retirar las referencias de prueba.
- Confirmar la política de retención de posiciones de Tracking con el responsable de datos.
