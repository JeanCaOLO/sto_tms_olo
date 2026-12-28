// Acciones sobre la proforma según quién mira y en qué punto va. El servidor vuelve a validar todo.

import { useTranslation } from 'react-i18next';
import Button from '../../../components/base/Button';
import { requiresCarrierInvoice } from '../../../lib/tarifas/proformas/isCarrierRole';
import {
  canApprove, currentPhase,
  type PhaseActor, type ProformaDetail,
} from '../../../lib/tarifas/proformas';

export type Ask = 'approve' | 'reject' | 'annul' | 'resubmit';

interface Props {
  detail: ProformaDetail;
  actor: PhaseActor | null;
  canEdit: boolean;
  busy: boolean;
  onAsk: (kind: Ask) => void;
}

export default function DecisionPanel({ detail, actor, canEdit, busy, onAsk }: Props) {
  const { t } = useTranslation();
  const { proforma, phases } = detail;
  const current = currentPhase(phases);
  // Solo se decide mientras la proforma está en revisión (una anulada o aprobada ya no tiene turno).
  const myTurn = proforma.status === 'En Revisión' && !!actor && !!current && canApprove(actor, current, phases, proforma.carrierId);
  // Una proforma rechazada es un reclamo: el liquidador la gestiona en la sección Reclamos (reiniciar o apelar).
  const rejected = proforma.status === 'Borrador' && phases.some((p) => p.state === 'rechazada');
  const open = proforma.status !== 'Anulado' && proforma.status !== 'Pagado';

  return (
    <div className="flex flex-wrap items-center justify-end gap-2">
      {!myTurn && proforma.status === 'En Revisión' && current && (
        <span className="mr-auto text-xs text-slate-500">{t('proformas.waitingFor', {
          approver: requiresCarrierInvoice(current) ? proforma.carrierName || t('proformas.assignedCarrier') : current.approverLabel,
        })}</span>
      )}
      {myTurn && (
        <>
          <Button variant="danger" disabled={busy} icon={<i className="ri-close-line" />} onClick={() => onAsk('reject')}>{t('proformas.reject')}</Button>
          <Button variant="success" disabled={busy} icon={<i className="ri-check-line" />} onClick={() => onAsk('approve')}>{t(requiresCarrierInvoice(current) ? 'proformas.acceptWithInvoice' : 'proformas.approvePhase')}</Button>
        </>
      )}
      {rejected && (
        <span className="mr-auto text-xs text-red-600">{t('proformas.rejectedHelp')}</span>
      )}
      {open && canEdit && (
        <Button variant="secondary" disabled={busy} onClick={() => onAsk('annul')}>{t('proformas.annulProforma')}</Button>
      )}
    </div>
  );
}
