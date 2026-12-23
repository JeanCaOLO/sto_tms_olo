// El usuario Transportista pertenece a una empresa: solo aprueba o rechaza lo suyo. No liquida, no edita
// liquidaciones ni envía correos. Espejo de `CARRIER_ROLE` del backend (admin_payload.py): el servidor
// filtra por empresa, esto solo oculta lo que no le corresponde.

export const CARRIER_ROLE = 'Transportista';
const CARRIER_PHASE_PREFIX = 'carrier-acceptance:';

export function isCarrierRole(roleName: string | null | undefined): boolean {
  return (roleName ?? '').trim().toLowerCase() === CARRIER_ROLE.toLowerCase();
}

export function carrierPhaseId(proformaId: string): string {
  return CARRIER_PHASE_PREFIX + proformaId;
}

export function requiresCarrierInvoice(phaseId: string | null | undefined): boolean {
  return phaseId?.startsWith(CARRIER_PHASE_PREFIX) ?? false;
}
