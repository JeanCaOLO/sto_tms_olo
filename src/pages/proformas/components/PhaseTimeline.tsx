// Línea de tiempo de las fases: quién aprobó cuándo, quién falta y qué fases se quitaron.

import { useTranslation } from 'react-i18next';
import Badge from '../../../components/base/Badge';
import { formatLocalDateTime } from '../../../lib/tarifas/localDate';
import { currentPhase, type PhaseState, type ProformaPhase } from '../../../lib/tarifas/proformas';
import { requiresCarrierInvoice } from '../../../lib/tarifas/proformas/isCarrierRole';

const STATE: Record<PhaseState, { label: string; variant: 'default' | 'success' | 'danger' | 'warning'; icon: string }> = {
  pendiente: { label: 'proformas.phasePending', variant: 'default', icon: 'ri-time-line' },
  aprobada: { label: 'proformas.phaseApproved', variant: 'success', icon: 'ri-checkbox-circle-line' },
  rechazada: { label: 'proformas.phaseRejected', variant: 'danger', icon: 'ri-close-circle-line' },
  omitida: { label: 'proformas.phaseRemoved', variant: 'warning', icon: 'ri-skip-forward-line' },
};

interface Props {
  phases: ProformaPhase[];
  carrierName?: string | null;
  /** Solo superadministrador: botón para quitar una fase pendiente. */
  onSkip?: (phase: ProformaPhase) => void;
  /** false = la proforma ya no está en revisión (anulada, aprobada…): ninguna fase va "en curso". */
  reviewing?: boolean;
}

export default function PhaseTimeline({ phases, carrierName, onSkip, reviewing = true }: Props) {
  const { t } = useTranslation();
  const current = reviewing ? currentPhase(phases) : null;
  const orderedPhases = [...phases].sort((a, b) => a.position - b.position);
  const carrierFlow = orderedPhases.some((phase) => requiresCarrierInvoice(phase));
  return (
    <ol className="space-y-2">
      {orderedPhases.map((p) => {
        const meta = STATE[p.state];
        const isCurrent = current?.id === p.id;
        const carrierPhase = requiresCarrierInvoice(p);
        return (
          <li key={p.id} className={`flex items-start gap-3 rounded-lg border px-3 py-2 ${isCurrent ? 'border-teal-300 bg-teal-50' : 'border-slate-200'}`}>
            <i className={`${meta.icon} mt-0.5 text-lg text-slate-500`} />
            <div className="min-w-0 flex-1 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium text-slate-800">{p.position}. {p.name}</span>
                <Badge variant={meta.variant} size="sm">{t(meta.label)}</Badge>
                {isCurrent && <span className="text-xs text-teal-700">{t('proformas.inProgress')}</span>}
              </div>
              <div className="text-xs text-slate-500">
                {t('proformas.approver', { name: carrierPhase ? carrierName || t('proformas.assignedCarrier') : p.approverLabel })} {' '}
                {!carrierPhase && t(p.approverType === 'role' ? 'proformas.anyInRole' : 'proformas.specificUser')}
              </div>
              {p.decidedBy && (
                <div className="text-xs text-slate-500">
                  {t(p.state === 'omitida' ? 'proformas.removedBy' : 'proformas.decidedBy', { name: p.decidedBy })}
                  {p.decidedAt ? ` · ${formatLocalDateTime(p.decidedAt)}` : ''}
                </div>
              )}
              {p.comment && <div className="text-xs text-slate-600">“{p.comment}”</div>}
            </div>
            {onSkip && p.state === 'pendiente' && !requiresCarrierInvoice(p) &&
              !(carrierFlow && p.approverType === 'role' && p.roleName?.trim().toLowerCase() === 'gerente') && (
              <button type="button" className="text-xs text-amber-700 hover:underline cursor-pointer" onClick={() => onSkip(p)}>
                {t('proformas.skipPhase')}
              </button>
            )}
          </li>
        );
      })}
    </ol>
  );
}
