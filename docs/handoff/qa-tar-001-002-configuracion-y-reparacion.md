# Entrega QA-TAR-001 y QA-TAR-002

## Alcance

Se corrige la selección de zonas en Tracking web y API móvil y se añade un aviso de configuración pendiente a terceros en Transportistas. Se conserva el comportamiento de S/R, los acuerdos comerciales existentes y el motor de tarifas. QA-TAR-003 y QA-DEV-001 pertenecen a sus responsables y no se modifican.

El agente no crea commits, no hace push ni despliega. Jean debe desplegar ambos backends y el frontend antes de verificar el cambio en el ambiente publicado.

## Cambios de código

- `backend/mobile/src/mobile_api/sql.py` y `backend/tracking/src/tracking_sql.py`: selección por organización, país del plan y estado `active`; código exacto tiene prioridad sobre nombre. Devuelve hasta dos mejores coincidencias para poder rechazar ambigüedad.
- `backend/mobile/src/mobile_api/start.py` y `backend/tracking/src/app.py`: pasan el país correcto y devuelven HTTP 409 con `zone_ambiguous` si hay dos coincidencias válidas. La validación sucede antes de crear ruta, guías o evento. Una ejecución ya existente sigue siendo idempotente y no se reescribe.
- `src/pages/transportistas/page.tsx`: aviso «Sin forma de cobro» para terceros sin `rate_type`, visible también en los filtros del listado. No se muestra como incidencia de flota propia.
- `src/pages/transportistas/components/CarrierModal.tsx`: aviso no bloqueante en edición y textos de orientación localizados. Se sigue permitiendo guardar un catálogo incompleto; no se asigna una modalidad ni un monto por defecto y se conserva el payload comercial anterior.

## Modalidades y valores de QA

| Término del usuario | Identificador existente | Datos necesarios |
|---|---|---|
| Tarifa plana | `FIXED` | Monto por viaje, o regla fija configurada para ese transportista |
| Por kilómetro | `PER_KM` | Regla de precio por km del país/perfil; no se crea una columna nueva en el transportista |
| Por unidad | `PER_UNIT` | Unidad que se cobra —por ejemplo parada— y tarifa por esa unidad |
| Tendering | `TENDERING` | Adjudicación del viaje, monto y transportista adjudicado |

Se conserva `VOLUME`, ya soportado por el sistema: retirar una modalidad existente no forma parte del pedido.

El usuario autorizó elegir valores ficticios durante la fase de pruebas. El escenario adicional es:

- Viaje 001, David / Pedro Hernández Castro: `PER_KM`, **1 CRC/km**.
- Viaje 002, Luis Carlos / Luis Carlos Martín Mora Castillo: `FIXED`, **20.000 CRC/viaje**.
- Alajuela CR se utiliza temporalmente como zona de ambos para aislar los cálculos, sin resolver permanentemente S/R.

La moneda configurada de Costa Rica es CRC. El ejemplo verbal de 1 dólar/km no se convierte ni se guarda como si fuera 1 CRC: los fixtures se identifican explícitamente como **1 CRC/km**. Los contratos de producción los determinará la empresa transportista.

Los fixtures temporales se ejecutan con rollback obligatorio. No se publican esos valores como acuerdos comerciales permanentes ni se modifican permisos para eludir bloqueos.

## Reparación acotada del vínculo de zona del 001

El arreglo de código evita nuevos casos; no repara rutas existentes porque el inicio es idempotente.

Datos del caso verificado en QA:

| Dato | Valor |
|---|---|
| Planificación | `20261204-0109-001` |
| Ruta de ejecución | `3844da69-1365-4382-a5fb-14bc858413b7` |
| País del plan y de la sede | `22222222-2222-2222-2222-222222222221` |
| Organización | `11111111-1111-1111-1111-111111111111` |
| Zona incompatible anterior | `c541d329-5d03-40a9-8eba-c970eb19f221` |
| Código correcto | `04`, activo en el país del plan |

Jean puede usar el siguiente procedimiento. Es un **ensayo con ROLLBACK**, no una migración ni una corrección masiva. Antes de cualquier aplicación, comprobar el ambiente, guardar la fila original y revisar el resultado. Si la ruta fue corregida por otra persona o cambió su identidad/estado, abortar y conservar esos cambios.

```sql
BEGIN;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '15s';

-- Guardar este resultado como respaldo antes de aplicar cualquier cambio definitivo.
SELECT id, plan_trip_id, driver_id, vehicle_id, carrier_id,
       route_type_id, status, updated_at
FROM tbl_routes
WHERE id = '3844da69-1365-4382-a5fb-14bc858413b7'
FOR UPDATE;

DO $$
DECLARE
    previous_zone uuid;
    valid_zones uuid[];
BEGIN
    SELECT r.route_type_id INTO previous_zone
    FROM tbl_routes r
    JOIN tbl_plan_trips t ON t.id = r.plan_trip_id
    JOIN tbl_route_plans p ON p.id = t.plan_id
    JOIN tbl_stores s ON s.id = r.store_id
    WHERE r.id = '3844da69-1365-4382-a5fb-14bc858413b7'
      AND t.numero_viaje = '20261204-0109-001'
      AND r.organization_id = '11111111-1111-1111-1111-111111111111'
      AND p.country_id = '22222222-2222-2222-2222-222222222221'
      AND s.country_id = p.country_id
      AND r.driver_id = 'b4c666b9-f6ae-41e8-8742-7bc1f92706b2'
      AND r.status = 'Completada'
    FOR UPDATE OF r;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'El viaje ya no coincide con el caso de QA; no se modifica';
    END IF;

    SELECT array_agg(id) INTO valid_zones FROM tbl_zones
    WHERE organization_id = '11111111-1111-1111-1111-111111111111'
      AND country_id = '22222222-2222-2222-2222-222222222221'
      AND code = '04' AND status = 'active';

    IF coalesce(cardinality(valid_zones), 0) <> 1 THEN
        RAISE EXCEPTION 'La zona CR 04 no es única y activa';
    END IF;
    IF previous_zone = valid_zones[1] THEN
        RAISE NOTICE 'El vínculo ya es correcto; no hay cambios';
        RETURN;
    END IF;
    IF previous_zone IS DISTINCT FROM 'c541d329-5d03-40a9-8eba-c970eb19f221'::uuid THEN
        RAISE EXCEPTION 'La zona cambió desde QA; se conserva el valor ajeno';
    END IF;

    UPDATE tbl_routes SET route_type_id = valid_zones[1], updated_at = now()
    WHERE id = '3844da69-1365-4382-a5fb-14bc858413b7';
END $$;

SELECT r.id, r.route_type_id, z.code, z.country_id, r.updated_at
FROM tbl_routes r JOIN tbl_zones z ON z.id = r.route_type_id
WHERE r.id = '3844da69-1365-4382-a5fb-14bc858413b7';

ROLLBACK;
```

Para aplicar definitivamente, Jean debe revisar el respaldo y el ensayo y sustituir únicamente el `ROLLBACK` final por `COMMIT`. Debe guardar el `updated_at` retornado junto a los valores anterior y nuevo de zona.

Rollback de una aplicación definitiva: en una transacción, bloquear esa ruta y restaurar únicamente `route_type_id` del respaldo, con una condición que exija tanto la zona recién corregida como el `updated_at` exacto guardado tras aplicar. Si cualquiera cambió, no revertir automáticamente: hay una edición posterior que debe preservarse. No restaurar choferes, estados, pedidos ni campos no modificados por esta reparación.

No ejecutar la reparación sobre el 002. Su zona `S/R` requiere la decisión de QA-TAR-003.

## Validación y cierre

Las regresiones SQL se ejecutan en PostgreSQL local aislado, con países/organizaciones distintos y códigos repetidos. Los handlers se prueban por separado debido a los `conftest.py` independientes de ambos backends.

La evidencia de esta implementación queda bajo `.test/qa-tar-fix/`: fallos previos, resultados finales, tipos, lint, revisión y prueba de integración temporal. Los resultados históricos de `.test/qa-viajes-20261204/` se conservan.

Después del despliegue de Jean, probar el inicio web y móvil con fixtures de QA nuevos identificables. No reabrir ni replanificar los 25 pedidos ya completados. Confirmar país de la zona, HTTP 409 ante duplicados válidos, ausencia de escrituras parciales e idempotencia. El aviso de Transportistas debe orientar sin impedir guardar incompletos; sin precio real la liquidación debe seguir bloqueándose.

Los acuerdos comerciales de producción y los puntos QA-TAR-003/QA-DEV-001 quedan pendientes de sus responsables. La configuración de prueba no constituye una resolución de esas decisiones.
