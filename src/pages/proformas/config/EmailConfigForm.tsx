// Correo de la proforma al transportista: destinatarios, plantilla y forma de envío, por país.

import { useTranslation } from 'react-i18next';
import { useEffect, useState } from 'react';
import Button from '../../../components/base/Button';
import Card from '../../../components/base/Card';
import { tr } from '../../../i18n/tr';
import { getEmailConfig, saveEmailConfig, type EmailConfig } from '../../../lib/tarifas/proformas';
import GoogleConnection from './GoogleConnection';

const FIELD = 'mt-1.5 w-full rounded-lg border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500';
const splitEmails = (text: string) => text.split(/[\s,;]+/).map((e) => e.trim()).filter(Boolean);

export default function EmailConfigForm({ countryId }: { countryId: string }) {
  const { t } = useTranslation();
  const [config, setConfig] = useState<EmailConfig | null>(null);
  const [recipients, setRecipients] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getEmailConfig(countryId)
      .then((c) => { setConfig(c); setRecipients(c.recipients.join('\n')); })
      .catch((e) => setError(e instanceof Error ? e.message : tr('proformas.emailLoadFailed')));
  }, [countryId]);

  if (!config) return <Card>{error ? <p className="text-sm text-red-700">{error}</p> : <i className="ri-loader-4-line animate-spin" />}</Card>;
  const patch = (change: Partial<EmailConfig>) => setConfig({ ...config, ...change });

  async function save() {
    if (!config) return;
    setSaving(true); setError(null); setNotice(null);
    const result = await saveEmailConfig({ ...config, recipients: splitEmails(recipients) });
    setSaving(false);
    if (result.error) { setError(result.error); return; }
    setNotice(t('proformas.emailSaved'));
    setConfig(await getEmailConfig(countryId));
  }

  return (
    <Card>
      <div className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-800">{t('proformas.carrierEmail')}</h2>
          <p className="text-sm text-slate-500">
            {t('proformas.emailConfigIntro')}
          </p>
        </div>
        {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
        {notice && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{notice}</div>}

        <label className="block text-sm font-medium text-slate-700">
          {t('proformas.fixedRecipients')}
          <textarea className={FIELD} rows={3} value={recipients} onChange={(e) => setRecipients(e.target.value)} placeholder="contabilidad@empresa.com" />
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input type="checkbox" checked={config.includeCarrierEmail} onChange={(e) => patch({ includeCarrierEmail: e.target.checked })} />
          {t('proformas.includeCarrierEmail')}
        </label>
        <label className="block text-sm font-medium text-slate-700">
          {t('proformas.subject')}
          <input className={FIELD} value={config.subjectTemplate} onChange={(e) => patch({ subjectTemplate: e.target.value })} />
        </label>
        <label className="block text-sm font-medium text-slate-700">
          {t('proformas.message')}
          <textarea className={FIELD} rows={6} value={config.bodyTemplate} onChange={(e) => patch({ bodyTemplate: e.target.value })} />
        </label>
        <GoogleConnection />
        <div className="flex justify-end">
          <Button disabled={saving} onClick={() => void save()}>{saving ? t('proformas.saving') : t('proformas.saveEmail')}</Button>
        </div>
      </div>
    </Card>
  );
}
