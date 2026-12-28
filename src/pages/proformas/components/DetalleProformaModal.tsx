// Detalle de una proforma: liquidaciones, fases y decisión. Todo cambio pasa por useProformaDetail.

import { useTranslation } from 'react-i18next';
import { useMemo, useState } from 'react';
import Modal from '../../../components/base/Modal';
import Badge from '../../../components/base/Badge';
import Button from '../../../components/base/Button';
import { formatMoney } from '../../../lib/tarifas/format';
import { downloadCarrierInvoice, readCarrierInvoice } from '../../../lib/tarifas/proformas/decideProforma';
import { requiresCarrierInvoice } from '../../../lib/tarifas/proformas/isCarrierRole';
import { canEditItems, currentPhase, getProformaDocumentDetail, isCarrierRole, isSuperAdmin, phaseLabel, type PhaseActor, type ProformaDetail, type ProformaPhase } from '../../../lib/tarifas/proformas';
import DetalleLiquidacionModal from '../../liquidaciones/components/DetalleLiquidacionModal';
import { useIrregularities } from '../hooks/useIrregularities';
import { useProformaDetail } from '../hooks/useProformaDetail';
import { useSettlementDetail } from '../hooks/useSettlementDetail';
import { downloadBlob, renderProformaPdf } from '../lib/proformaPdf';
import DecisionPanel, { type Ask } from './DecisionPanel';
import EnviarProformaModal from './EnviarProformaModal';
import PhaseTimeline from './PhaseTimeline';
import ProformaBitacora from './ProformaBitacora';
import ProformaItemsTable from './ProformaItemsTable';
import ReasonModal from './ReasonModal';

type Pending =
  | { kind: Ask }
  | { kind: 'skip'; phase: ProformaPhase }
  | { kind: 'exclude'; settlementId: string };

const TEXTS: Record<Pending['kind'], { title: string; label: string; confirm: string; required: boolean; danger?: boolean }> = {
  approve: { title: 'proformas.approvePhase', label: 'proformas.optionalComment', confirm: 'proformas.approve', required: false },
  reject: { title: 'proformas.rejectProforma', label: 'proformas.rejectReason', confirm: 'proformas.reject', required: true, danger: true },
  annul: { title: 'proformas.annulProforma', label: 'proformas.voidReason', confirm: 'proformas.void', required: true, danger: true },
  resubmit: { title: 'proformas.resubmit', label: 'proformas.optionalComment', confirm: 'proformas.resend', required: false },
  skip: { title: 'proformas.skipPhase', label: 'proformas.skipReason', confirm: 'proformas.skipPhase', required: true },
  exclude: { title: 'proformas.excludeSettlement', label: 'proformas.excludeReason', confirm: 'proformas.exclude', required: true },
};

const historyKey = ({ proforma, phases, items }: ProformaDetail) =>
  `${proforma.status}-${phases.filter((p) => p.state !== 'pendiente').length}-${items.filter((i) => i.included).length}`;

interface Props {
  proformaId: string;
  actor: PhaseActor | null;
  canEdit: boolean;
  onClose: () => void;
  onChanged: () => void;
}

export default function DetalleProformaModal({ proformaId, actor, canEdit, onClose, onChanged }: Props) {
  const { t } = useTranslation();
  const { detail, error, busy, decide, toggleItem, refresh } = useProformaDetail(proformaId, onChanged);
  const [pending, setPending] = useState<Pending | null>(null);
  const [sending, setSending] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [downloadNotice, setDownloadNotice] = useState<'failed' | 'withoutRecipient' | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [invoiceError, setInvoiceError] = useState<string | null>(null);
  const [readingInvoice, setReadingInvoice] = useState(false);
  const line = useSettlementDetail();
  const { alerts } = useIrregularities(useMemo(() => [proformaId], [proformaId]));
  const flags = useMemo(
    () => new Map((alerts.get(proformaId)?.settlements ?? []).map((a) => [a.settlement.id, a.flags])),
    [alerts, proformaId],
  );

  async function confirm(text: string, invoice?: File) {
    if (!pending || readingInvoice) return;
    setInvoiceError(null);
    const phaseId = currentPhase(detail?.phases ?? [])?.id;
    let invoicePdf: string | undefined;
    if (invoice) {
      setReadingInvoice(true);
      try {
        invoicePdf = await readCarrierInvoice(invoice);
      } catch {
        setInvoiceError(t('proformas.invalidInvoice'));
        return;
      } finally {
        setReadingInvoice(false);
      }
    }
    const comment = text || undefined;
    const ok = pending.kind === 'exclude'
      ? await toggleItem(pending.settlementId, false, text)
      : await decide(
        pending.kind === 'skip' ? { action: 'skip', phaseId: pending.phase.id, comment }
          : pending.kind === 'approve' || pending.kind === 'reject'
            ? { action: pending.kind, phaseId, comment, invoicePdf }
            : { action: pending.kind, comment },
      );
    if (ok) setPending(null);
  }

  const proforma = detail?.proforma;
  const editable = !!detail && canEdit && !isCarrierRole(actor?.roleName) && canEditItems(detail.proforma, detail.phases);
  const texts = pending ? TEXTS[pending.kind] : null;
  const needsInvoice = pending?.kind === 'approve' && requiresCarrierInvoice(currentPhase(detail?.phases ?? []));
  const hasInvoice = detail?.phases.some((phase) => requiresCarrierInvoice(phase) && phase.state === 'aprobada');

  async function downloadProforma() {
    if (!proforma || downloading) return;
    setDownloading(true);
    setDownloadNotice(null);
    try {
      const document = await getProformaDocumentDetail(proforma.id);
      if (!document) throw new Error('Proforma no disponible');
      downloadBlob(await renderProformaPdf(document), `Proforma-${proforma.number}.pdf`);
      if (document.recipientUnavailable) setDownloadNotice('withoutRecipient');
    } catch {
      setDownloadNotice('failed');
    } finally {
      setDownloading(false);
    }
  }

  return (
    <>
    {/* Con un motivo, el envío o el desglose de una línea abiertos, Esc no cierra el detalle. */}
    <Modal isOpen title={t('proformas.detail')} onClose={() => { if (!pending && !sending && !line.settlement) onClose(); }} widthClass="max-w-4xl">
      <div className="space-y-5 p-6">
        {!detail && !error && <div className="py-10 text-center text-slate-500"><i className="ri-loader-4-line animate-spin text-2xl" /></div>}
        {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
        {detail && proforma && (
          <>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <h2 className="break-words text-xl font-semibold text-slate-800">{proforma.number} · {proforma.carrierName}</h2>
                <div className="mt-1 flex flex-col items-start gap-1 text-sm text-slate-500 sm:flex-row sm:flex-wrap sm:items-center sm:gap-2">
                  <Badge variant="info" size="sm">{phaseLabel(proforma.status, detail.phases)}</Badge>
                  <span>{t('proformas.createdBy', { user: proforma.createdBy })}</span>
                </div>
              </div>
              <div className="text-left sm:text-right">
                <div className="text-xs text-slate-500">{t('proformas.totalIncluded')}</div>
                <div className="text-2xl font-semibold text-slate-900">{formatMoney(String(proforma.totalAmount), proforma.currency)}</div>
              </div>
            </div>

            <section>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">{t('proformas.settlements')}</h3>
              <ProformaItemsTable
                detail={detail} canToggle={editable} busy={busy} flags={flags}
                onInclude={(id) => void toggleItem(id, true, null)}
                onExclude={(id) => setPending({ kind: 'exclude', settlementId: id })}
                onOpen={(id) => void line.open(id)}
              />
              {line.error && <p className="mt-2 text-sm text-red-700">{line.error}</p>}
            </section>

            <section>
              <h3 className="mb-2 text-sm font-semibold text-slate-700">{t('proformas.approvalPhases')}</h3>
              <PhaseTimeline
                phases={detail.phases}
                carrierName={proforma.carrierName}
                reviewing={proforma.status === 'En Revisión'}
                onSkip={isSuperAdmin(actor?.roleName) && proforma.status === 'En Revisión' ? (phase) => setPending({ kind: 'skip', phase }) : undefined}
              />
              {hasInvoice && <Button variant="secondary" onClick={() => {
                setInvoiceError(null);
                void downloadCarrierInvoice(proforma.id, proforma.number).catch((err: Error) => setInvoiceError(err.message));
              }}>{t('proformas.downloadInvoice')}</Button>}
              {!pending && invoiceError && <p role="alert" className="text-sm text-red-700">{invoiceError}</p>}
            </section>

            <DecisionPanel detail={detail} actor={actor} canEdit={canEdit && !isCarrierRole(actor?.roleName)} busy={busy} onAsk={(kind) => setPending({ kind })} />

            <section>
              <button type="button" aria-expanded={showHistory} className="cursor-pointer text-sm font-semibold text-slate-700" onClick={() => setShowHistory((v) => !v)}>
                <i className={`${showHistory ? 'ri-arrow-down-s-line' : 'ri-arrow-right-s-line'} mr-1`} />{t('proformas.history')}
              </button>
              {showHistory && (
                <div className="mt-2">
                  {/* La clave cambia con cada decisión o exclusión: el historial se vuelve a leer. */}
                  <ProformaBitacora key={historyKey(detail)} proformaId={proforma.id} />
                </div>
              )}
            </section>
          </>
        )}
        {downloadNotice === 'failed' && <p role="alert" className="text-sm text-red-700">{t('proformas.generatePdfError')}</p>}
        {downloadNotice === 'withoutRecipient' && <p role="status" className="text-sm text-amber-800">{t('proformas.downloadWithoutRecipient')}</p>}
        <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
          {proforma && (
            <Button variant="secondary" disabled={downloading} icon={<i className={downloading ? 'ri-loader-4-line animate-spin' : 'ri-download-2-line'} />} onClick={() => void downloadProforma()}>
              {t(downloading ? 'proformas.downloadingPdf' : 'proformas.downloadPdf')}
            </Button>
          )}
          {proforma?.status === 'Aprobado' && canEdit && !isCarrierRole(actor?.roleName) && (
            <Button icon={<i className="ri-mail-send-line" />} onClick={() => setSending(true)}>
              {proforma.emailSentAt ? t('proformas.sendAgain') : t('proformas.sendEmail')}
            </Button>
          )}
          <Button variant="secondary" onClick={onClose}>{t('proformas.close')}</Button>
        </div>
      </div>
    </Modal>
    {sending && detail && (
      <EnviarProformaModal detail={detail} onClose={() => setSending(false)} onSent={() => { setSending(false); void refresh(); }} />
    )}
    <DetalleLiquidacionModal settlement={line.settlement} onClose={line.close} />
    {pending && texts && (
      <ReasonModal
        title={t(needsInvoice ? 'proformas.acceptWithInvoice' : texts.title)}
        label={t(texts.label)} confirmLabel={t(needsInvoice ? 'proformas.acceptWithInvoice' : texts.confirm)}
        required={texts.required} danger={texts.danger} busy={busy || readingInvoice} requireInvoice={needsInvoice}
        error={invoiceError || error}
        onConfirm={(text, invoice) => void confirm(text, invoice)}
        onClose={() => { if (!busy && !readingInvoice) { setInvoiceError(null); setPending(null); } }}
      />
    )}
    </>
  );
}
