import { useEffect, useState } from 'react';
import Button from '../../../components/base/Button';
import Modal from '../../../components/base/Modal';
import { useAuth } from '../../../hooks/useAuth';
import {
  correspondenceAdmin, previewGlobalProforma, queueGlobalProforma, splitAddresses, stateLabels,
  type MailPreview,
} from '../../../lib/tarifas/correspondencia';
import type { ProformaDetail } from '../../../lib/tarifas/proformas';

interface Props {
  detail: ProformaDetail;
  onClose: () => void;
  onSent: () => void;
}

const field = 'mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500';

export default function EnviarProformaGlobal({ detail, onClose, onSent }: Props) {
  const { appUser } = useAuth();
  const id = detail.proforma.id;
  const [preview, setPreview] = useState<MailPreview | null>(null);
  const [to, setTo] = useState('');
  const [cc, setCc] = useState('');
  const [bcc, setBcc] = useState('');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    void previewGlobalProforma(id).then((value) => {
      if (!active) return;
      setPreview(value);
      setTo(value.message?.to.join(', ') ?? '');
      setCc(value.message?.cc.join(', ') ?? '');
      setBcc(value.message?.bcc.join(', ') ?? '');
      setSubject(value.message?.subject ?? '');
      setMessage(value.message?.body ?? '');
    }).catch((err: Error) => {
      if (active) setError(err.message);
    }).finally(() => { if (active) setBusy(false); });
    return () => { active = false; };
  }, [id]);

  const existing = preview?.resendJob ?? preview?.job;
  const alreadySent = preview?.alreadySent || preview?.job?.state === 'sent';
  const resend = Boolean(alreadySent && appUser?.email?.toLowerCase() === correspondenceAdmin);
  const resendPending = !!preview?.resendJob && !['sent', 'blocked'].includes(preview.resendJob.state);
  const canEdit = Boolean(preview && (
    alreadySent ? resend && !resendPending : !existing || existing.state === 'blocked' || preview.canTakeOver
  ));

  async function refresh() {
    setBusy(true);
    setError('');
    try {
      const value = await previewGlobalProforma(id);
      if (!value.resendJob && (value.alreadySent || value.job?.state === 'sent')) onSent();
      else setPreview(value);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function queue() {
    if (preview?.localPreview) return;
    setBusy(true);
    setError('');
    try {
      const job = await queueGlobalProforma(id, {
        to: splitAddresses(to), cc: splitAddresses(cc), bcc: splitAddresses(bcc), subject, body: message,
        format: preview?.message?.format ?? 'text', version: preview?.version, resend, reason,
      });
      if (job.state === 'sent' && !resend) onSent();
      else setPreview((old) => old && (resend ? { ...old, resendJob: job } : { ...old, job, canTakeOver: false }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal isOpen title={`Enviar proforma ${detail.proforma.number}`} onClose={() => { if (!busy) onClose(); }}
      widthClass="max-w-2xl" zClass="z-[60]" closeOnBackdrop={false}>
      <form className="space-y-4 p-6" aria-busy={busy} onSubmit={(event) => { event.preventDefault(); void queue(); }}>
        {error && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800" role="alert">{error}</p>}
        {preview && <p className="break-words text-sm text-slate-700"><strong>De</strong> {preview.from ?? 'Remitente sin configurar'}</p>}
        {preview?.localPreview && <p className="text-sm text-slate-600">Vista previa local. El envío está deshabilitado.</p>}
        {preview?.warning && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{preview.warning}</p>}
        {existing && <section className="rounded-lg bg-slate-100 p-3 text-sm" aria-label="Estado del envío">
          <strong>{stateLabels[existing.state]}</strong>
          {existing.reason && <p>{existing.reason}</p>}
        </section>}
        {alreadySent && !existing && <p className="text-sm text-slate-700">Esta proforma ya tiene un envío registrado.</p>}
        {canEdit && <fieldset disabled={busy} className="space-y-3">
          <label className="block text-sm">Para<input required className={field} value={to} onChange={(event) => setTo(event.target.value)} /></label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm">CC<input className={field} value={cc} onChange={(event) => setCc(event.target.value)} /></label>
            <label className="block text-sm">CCO<input className={field} value={bcc} onChange={(event) => setBcc(event.target.value)} /></label>
          </div>
          <label className="block text-sm">Asunto<input required className={field} value={subject}
            onChange={(event) => setSubject(event.target.value)} maxLength={400} /></label>
          <label className="block text-sm">Mensaje{preview?.message?.format === 'html' && ' (HTML)'}
            <textarea required className={field} rows={6} value={message} onChange={(event) => setMessage(event.target.value)} />
          </label>
          <p className="text-sm text-slate-600">Adjunto · {preview?.message?.fileName ?? 'PDF de la proforma'}</p>
          {resend && <label className="block text-sm">Motivo del reenvío
            <input required className={field} maxLength={400} value={reason} onChange={(event) => setReason(event.target.value)} />
          </label>}
        </fieldset>}
        <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-4">
          <Button type="button" variant="secondary" disabled={busy} onClick={onClose}>Cerrar</Button>
          {existing && existing.state !== 'sent' &&
            <Button type="button" variant="secondary" disabled={busy} onClick={() => void refresh()}>Actualizar estado</Button>}
          {canEdit && <Button type="submit" disabled={busy || !!preview?.localPreview || !splitAddresses(to).length || !subject.trim() || (resend && !reason.trim())}>
            {resend ? 'Encolar reenvío' : 'Encolar envío'}
          </Button>}
        </div>
      </form>
    </Modal>
  );
}
