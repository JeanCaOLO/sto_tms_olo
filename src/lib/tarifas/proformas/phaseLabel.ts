// Etiqueta de seguimiento para el monitor: en qué fase va la proforma y quién tiene que decidir.

import { tr } from '../../../i18n/tr';
import type { SettlementStatus } from '../types';
import { currentPhase } from './currentPhase';
import type { ProformaPhase } from './types';

const STATUS_LABEL: Record<SettlementStatus, string> = {
  'Borrador': 'proformas.statusDraft',
  'En Revisión': 'proformas.statusInreview',
  'Aprobado': 'proformas.statusApproved',
  'Pagado': 'proformas.statusPaid',
  'Anulado': 'proformas.statusVoided',
};

export function proformaStatusLabel(status: SettlementStatus): string {
  return tr(STATUS_LABEL[status]);
}

export function phaseLabel(status: SettlementStatus, phases: ProformaPhase[]): string {
  if (status !== 'En Revisión') return proformaStatusLabel(status);
  const current = currentPhase(phases);
  if (!current) return proformaStatusLabel(status);
  const active = phases.filter((p) => p.state !== 'omitida');
  const index = active.findIndex((p) => p.id === current.id) + 1;
  return tr('proformas.phaseStatus', { index, total: active.length, approver: current.approverLabel });
}
