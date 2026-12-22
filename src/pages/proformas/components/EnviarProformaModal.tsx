// Enviar la proforma al transportista. Nada se envía solo: el usuario revisa y edita destinatarios,
// asunto y mensaje antes. "Enviar" sale por Gmail desde la cuenta de Google conectada; mientras no haya cuenta
// conectada, "Abrir en Gmail" arma el correo y lo envía la persona.

import { useTranslation } from 'react-i18next';
import { useState } from 'react';
import Modal from '../../../components/base/Modal';
import Button from '../../../components/base/Button';
import { useAuth } from '../../../hooks/useAuth';
import type { GoogleStatus, ProformaDetail } from '../../../lib/tarifas/proformas';
import GoogleConnection from '../config/GoogleConnection';
import { useEnviarProforma } from '../hooks/useEnviarProforma';
import { globalMailEnabled } from '../../../lib/tarifas/correspondencia';
import EnviarProformaGlobal from './EnviarProformaGlobal';

const FIELD = 'mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500';

interface Props {
  detail: ProformaDetail;
  onClose: () => void;
  onSent: () => void;
}

export default function EnviarProformaModal(props: Props) {
  return globalMailEnabled ? <EnviarProformaGlobal {...props} /> : <EnviarProformaLegacy {...props} />;
}

function EnviarProformaLegacy({ detail, onClose, onSent }: Props) {
  const { t } = useTranslation();
  const { appUser } = useAuth();
  const m = useEnviarProforma(detail, onSent, appUser?.organization_id);
  const [google, setGoogle] = useState<GoogleStatus | null>(null);
  const noEmail = m.config?.includeCarrierEmail && !m.carrierEmail;
  const ready = !m.busy && m.recipients.length > 0 && !!m.subject.trim();
  // Con un envío en curso no se cierra (ni con Esc): el usuario no vería cómo termina.
  const close = () => { if (!m.busy) onClose(); };

  return (
    <Modal isOpen title={t('proformas.sendDialog')} onClose={close} widthClass="max-w-2xl" zClass="z-[60]" closeOnBackdrop={false}>
      <div className="space-y-4 p-6">
        <h2 className="text-xl font-semibold text-slate-800">{t('proformas.sendNumber', { number: detail.proforma.number })}</h2>
        {m.error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{m.error}</div>}
        {noEmail && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
            {t('proformas.carrierMissingEmail', { carrier: detail.proforma.carrierName })}
          </div>
        )}

        <label className="block text-sm font-medium text-slate-700">
          {t('proformas.recipientField')}
          <input className={FIELD} value={m.to} onChange={(e) => m.setTo(e.target.value)} />
          {m.carrierEmail && (
            <span className="mt-1 block text-xs font-normal text-slate-500">
              {t('proformas.emailFromCarrier', { carrier: detail.proforma.carrierName, email: m.carrierEmail })}
            </span>
          )}
        </label>
        <label className="block text-sm font-medium text-slate-700">
          {t('proformas.subject')}
          <input className={FIELD} value={m.subject} onChange={(e) => m.setSubject(e.target.value)} />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          {t('proformas.message')}
          <textarea className={FIELD} rows={7} value={m.body} onChange={(e) => m.setBody(e.target.value)} />
        </label>

        {m.step === 'edit' && <GoogleConnection onStatus={setGoogle} />}

        {m.step === 'opened' ? (
          <div className="space-y-3 rounded-lg border border-teal-200 bg-teal-50 px-4 py-3 text-sm text-teal-900">
            <p>{t('proformas.gmailOpened', { file: m.fileName })}</p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={close} disabled={m.busy}>{t('proformas.notSentYet')}</Button>
              <Button variant="success" disabled={m.busy} onClick={() => void m.confirmSent()}>{t('proformas.alreadySent')}</Button>
            </div>
          </div>
        ) : m.sent ? (
          <div className="space-y-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
            <p>
              {t('proformas.sentNotRecorded')}{' '}<strong>{t('proformas.noDuplicateEmail')}</strong>
            </p>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={close} disabled={m.busy}>{t('proformas.closeUnrecorded')}</Button>
              <Button variant="success" disabled={m.busy} onClick={() => void m.confirmSent()}>
                {m.busy ? t('proformas.recording') : t('proformas.retryRecording')}
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-3">
            <Button variant="secondary" onClick={close} disabled={m.busy}>{t('proformas.cancel')}</Button>
            <Button
              variant="secondary" disabled={!ready} icon={<i className="ri-mail-line" />}
              title={t('proformas.openGmailHint')}
              onClick={() => void m.openInGmail()}
            >
              {t('proformas.openGmail')}
            </Button>
            <Button disabled={!ready || !google?.connected} icon={<i className="ri-send-plane-fill" />}
              title={google?.connected ? undefined : t('proformas.connectBeforeSend')}
              onClick={() => void m.sendDirect()}>
              {m.busy ? t('proformas.sending') : t('proformas.send')}
            </Button>
          </div>
        )}
      </div>
    </Modal>
  );
}
