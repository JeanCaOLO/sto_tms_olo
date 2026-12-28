# Pendientes — OMS

| # | Pendiente | Estado |
|---|---|---|
| 01 | Días de anticipo por zona: SQL **aplicado 2026-11-10**; falta poblar VE y refrescar metadata | en progreso |
| 02 | Auditar pedidos vencidos sin `dispatch_date` (no liberan por barrido) | pendiente por verificar |
| 03 | Cola solo planificados (`getQueue` filtra `planning_run_id`) + Planificación pisa `wms_situation` desde eFlow | OMS hecho; Planif. pendiente |
| 04 | Integración con API REST de eFlow QA (única vía a eFlow desde 2026-12-15; en AWS falta red): verificada en QA el 2026-11-23; protección contra liberar dos veces hecha 2026-12-11 (falta verificar en QA); faltan número de viaje (WMH), bajada y decisión sobre Cross Docking | pendiente por verificar / por implementar |
| 05 | Liberación manual por llave EFLOW completa y sin tope de 100 (hecho 2026-12-18): falta desplegar backend y frontend juntos y probar en QA | pendiente por verificar |
| 06 | Liberar saltando domingos y feriados de CR: `tbl_holidays` y `oms_release_reason` aplicadas 2026-12-21; cálculo en días de trabajo, motivo, barrido horario (05:15–16:15 CR), Cola/Panel y pruebas hechos en el repo; falta desplegar (Intelix) y probar en QA | pendiente por verificar |
| 07 | Cola con la zona del TMS y Cola/Bandeja con la moneda en el monto (₡ / Bs.) (en el repo, sin desplegar); `delivery_zone` y `total_amount` de los pedidos de prueba llenados en Aurora QA el 2026-12-22 para una presentación: revertir `delivery_zone` después del despliegue | pendiente por implementar |
| 08 | Rol Coordinador y permiso `oms.liberar` (solo Coordinador y administradores liberan a mano): sql/89 aplicada en QA el 2026-12-23; backend OMS y botón de la Cola en el repo, sin desplegar; falta desplegar OMS + frontend, asignar el rol y probar | pendiente por implementar |
