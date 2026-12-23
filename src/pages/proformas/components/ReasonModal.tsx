// Pide un texto (motivo o comentario) antes de una acción delicada. Reemplaza a window.prompt/confirm.

import { useTranslation } from 'react-i18next';
import { useState } from 'react';
import Modal from '../../../components/base/Modal';
import Button from '../../../components/base/Button';
import { invoiceMaxBytes } from '../../../lib/tarifas/proformas/decideProforma';

interface Props {
  title: string;
  label: string;
  confirmLabel: string;
  /** false = el texto es opcional (p. ej. un comentario al aprobar). */
  required?: boolean;
  danger?: boolean;
  busy?: boolean;
  /** Por qué falló la acción: se muestra dentro del modal (un aviso fuera de él queda tapado por el fondo). */
  error?: string | null;
  requireInvoice?: boolean;
  onConfirm: (reason: string, invoice?: File) => void;
  onClose: () => void;
}

export default function ReasonModal({ title, label, confirmLabel, required = true, danger = false, busy = false, error = null, requireInvoice = false, onConfirm, onClose }: Props) {
  const { t } = useTranslation();
  const [text, setText] = useState('');
  const [invoice, setInvoice] = useState<File>();
  const invalidInvoice = !!invoice && (invoice.size === 0 || invoice.size > invoiceMaxBytes ||
    !/\.pdf$/i.test(invoice.name) || (!!invoice.type && invoice.type !== 'application/pdf'));
  const missing = (required && !text.trim()) || (requireInvoice && (!invoice || invalidInvoice));
  return (
    <Modal isOpen title={title} onClose={onClose} widthClass="max-w-md" zClass="z-[60]" closeOnBackdrop={false}>
      <div className="space-y-4 p-5">
        <h3 className="text-lg font-semibold text-slate-800">{title}</h3>
        <label className="block text-sm font-medium text-slate-700">
          {label}
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={3}
            className="mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
        </label>
        {requireInvoice && <label className="block text-sm font-medium text-slate-700">
          {t('proformas.carrierInvoice')}
          <input className="mt-2 block w-full" type="file" accept="application/pdf,.pdf" disabled={busy}
            onChange={(event) => setInvoice(event.target.files?.[0])} />
        </label>}
        {(error || invalidInvoice) && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {invalidInvoice ? t('proformas.invalidInvoice') : error}
        </p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose} disabled={busy}>{t('proformas.cancel')}</Button>
          <Button variant={danger ? 'danger' : 'primary'} disabled={missing || busy}
            onClick={() => invoice ? onConfirm(text.trim(), invoice) : onConfirm(text.trim())}>
            {busy ? t('proformas.saving') : confirmLabel}
          </Button>
        </div>
      </div>
    </Modal>
  );
}
