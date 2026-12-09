# 2026-12-07 — Guías: nombres de conductor desde Aurora

## Contexto
- Acuerdo de la reunión del equipo: Guías no debe depender del módulo de eFlow de prueba para la lista
  de conductores.
- Guías tomaba los nombres del catálogo `/api/catalogos/conductores` (módulo eFlow), cuyos ids son los
  del lado eFlow. El `driver_id` de los viajes (`tbl_plan_trips`) apunta a `tbl_drivers` en Aurora, así
  que esos ids no coincidían.

## Cambio
- Nuevo `src/pages/guias/use-conductores-nombre.ts`: lee `drivers` (id, full_name) de Aurora con el mismo
  cliente que usa la página de Conductores.
- `src/pages/guias/page.tsx` usa ese hook en vez de `useCatalogos`.

## Verificación
- `tsc --noEmit`: 0 errores. `eslint src/pages/guias`: limpio.
- No ejecutado en el navegador (no hay backend local levantado).
