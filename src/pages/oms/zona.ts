// Zona que muestra la Cola de Priorización.
//
// Manda la zona del TMS: `orders.tms_zone_id` → `zones` (sql/64), la que calcula
// Planificación por geocerca del punto de entrega. El campo de eFlow
// (`orders.delivery_zone`, la RUTA de EXPEDICIONESCABECERA) ya no se usa: la
// ingesta lo deja vacío a propósito (backend/planning/src/ingest_orders.py).
//
// Se muestra igual que en la Bandeja: "código · nombre" (p. ej. "04 · Z4 · Alajuela").

export const SIN_ZONA = '(sin zona)';

export interface ZonaTms {
  code?: string | null;
  name?: string | null;
}

export function etiquetaZonaTms(zona: ZonaTms | null | undefined): string {
  const code = zona?.code?.trim() || '';
  const name = zona?.name?.trim() || '';
  if (code && name && name !== code) return `${code} · ${name}`;
  return code || name || SIN_ZONA;
}
