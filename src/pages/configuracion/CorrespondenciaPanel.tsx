import { useCallback, useEffect, useState } from 'react';
import Button from '../../components/base/Button';
import {
  correspondence, splitAddresses, stateLabels,
  type ConfigResponse, type Connection, type MailJob, type MailMessage, type MailRule, type Settings,
} from '../../lib/tarifas/correspondencia';

const input = 'mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500';
const panel = 'rounded-xl border border-slate-200 bg-white p-4 sm:p-6';
const emptyRule = (language: MailRule['language']): MailRule => ({
  name: '', enabled: false, priority: 100, countryId: '', carrierId: '', includeCarrier: true,
  to: [], cc: [], bcc: [], language, format: 'text', signature: '', fileName: '{number}.pdf',
  subject: language === 'en' ? 'Pro forma {number} – {carrier}' : 'Proforma {number} – {carrier}',
  body: language === 'en' ? 'Dear {carrier},\n\nPlease find attached pro forma {number} for {total}.'
    : 'Estimados {carrier}:\n\nAdjuntamos la proforma {number} por {total}.',
});
const displayDate = (date?: string) => date ? new Date(date).toLocaleString() : '—';

export default function CorrespondenciaPanel() {
  const [record, setRecord] = useState<ConfigResponse | null>(null);
  const [draft, setDraft] = useState<Settings | null>(null);
  const [connection, setConnection] = useState<Connection | null>(null);
  const [jobs, setJobs] = useState<MailJob[]>([]);
  const [selected, setSelected] = useState(0);
  const [editorRevision, setEditorRevision] = useState(0);
  const [preview, setPreview] = useState<MailMessage | null>(null);
  const [testEmail, setTestEmail] = useState('');
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [warnings, setWarnings] = useState<string[]>([]);

  const load = useCallback(async () => {
    const [config, mailbox, history] = await Promise.all([
      correspondence<ConfigResponse>('settings'),
      correspondence<Connection>('connection'),
      correspondence<MailJob[]>('history'),
    ]);
    setRecord(config);
    setDraft(config.settings);
    setConnection(mailbox);
    setJobs(history);
    setSelected(0);
    setEditorRevision((value) => value + 1);
    setPreview(null);
  }, []);

  useEffect(() => {
    load().catch((err: Error) => setError(err.message)).finally(() => setBusy(false));
  }, [load]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function refreshHistory() {
    setJobs(await correspondence<MailJob[]>('history'));
  }

  const rule = draft?.rules[selected];

  function editRule(values: Partial<MailRule>) {
    setDraft((old) => old && ({ ...old, rules: old.rules.map((item, index) => index === selected ? { ...item, ...values } : item) }));
    setPreview(null);
  }

  async function publish() {
    if (!draft || !record) return;
    const result = await correspondence<{ warnings: string[] }>('publish', { ...draft, version: record.version });
    await load();
    setWarnings(result.warnings);
    setNotice('Configuración publicada.');
  }

  return (
    <section className="space-y-5" aria-label="Correspondencia" aria-busy={busy}>
      {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p>}
      {notice && <p className="rounded-lg bg-teal-50 px-4 py-3 text-sm text-teal-900" role="status">{notice}</p>}
      {!!warnings.length && <ul className="list-disc rounded-lg bg-amber-50 py-3 pl-8 pr-4 text-sm text-amber-900">
        {warnings.map((message) => <li key={message}>{message}</li>)}
      </ul>}
      {!draft && (busy ? <p role="status">Cargando Correspondencia…</p>
        : <Button onClick={() => void run(load)}>Volver a cargar</Button>)}
      {draft && record && (
        <>
          <div className={panel}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Buzón global</h2>
                <p className="break-all text-sm text-slate-600">{connection?.email}</p>
                <p className="mt-1 text-sm text-slate-600">
                  {connection?.connected ? `SMTP configurado · ${connection.host}:${connection.port} (${connection.security?.toUpperCase()})` : 'Configuración SMTP pendiente en AWS'}
                  {connection?.verifiedAt && ` · Verificado ${displayDate(connection.verifiedAt)}`}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" disabled={busy || !connection?.connected} onClick={() => void run(async () => {
                  setConnection(await correspondence<Connection>('verify'));
                  setNotice('El servidor SMTP aceptó las credenciales.');
                })}>Verificar conexión</Button>
              </div>
            </div>
          </div>
          <form className={panel + ' space-y-5'} onSubmit={(event) => {
            event.preventDefault();
            void run(publish);
          }}>
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Reglas y plantillas</h2>
                <p className="text-sm text-slate-600">Evento automático: proforma aprobada. Versión publicada {record.version}.</p>
              </div>
              <Button type="submit" disabled={busy}>Publicar configuración</Button>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={draft.paused} onChange={(event) => setDraft({ ...draft, paused: event.target.checked })} />
                Pausar envíos automáticos
              </label>
              <label className="block text-sm text-slate-700">Idioma de respaldo
                <select className={input} value={draft.fallbackLanguage} onChange={(event) => setDraft({
                  ...draft, fallbackLanguage: event.target.value as Settings['fallbackLanguage'],
                })}><option value="es">Español</option><option value="en">English</option></select>
              </label>
            </div>
            <div className="flex flex-wrap items-end gap-2 border-t border-slate-200 pt-4">
              <label className="min-w-40 flex-1 text-sm text-slate-700">Regla
                <select className={input} disabled={!draft.rules.length} value={selected} onChange={(event) => {
                  setSelected(Number(event.target.value)); setPreview(null);
                }}>
                  {!draft.rules.length && <option value={0}>Sin reglas</option>}
                  {draft.rules.map((item, index) => <option key={index} value={index}>{item.name || 'Nueva regla'}{item.enabled ? ' · Activa' : ''}</option>)}
                </select>
              </label>
              <Button type="button" variant="secondary" disabled={busy || draft.rules.length >= 100} onClick={() => {
                setSelected(draft.rules.length);
                setDraft({ ...draft, rules: [...draft.rules, emptyRule(draft.fallbackLanguage)] });
                setPreview(null);
              }}>Añadir regla</Button>
              <Button type="button" variant="secondary" disabled={busy || !rule} onClick={() => {
                setDraft({ ...draft, rules: draft.rules.filter((_, index) => index !== selected) });
                setSelected(0); setPreview(null);
              }}>Quitar del borrador</Button>
            </div>
            {rule && <>
              <div className="grid gap-4 md:grid-cols-2">
                <label className="text-sm">Nombre<input required maxLength={100} className={input} value={rule.name}
                  onChange={(event) => editRule({ name: event.target.value })} /></label>
                <label className="text-sm">Prioridad <span className="text-slate-500">(menor número primero)</span>
                  <input className={input} type="number" min={0} max={10000} required value={rule.priority}
                    onChange={(event) => editRule({ priority: Number(event.target.value) })} /></label>
                <label className="text-sm">País
                  <select className={input} value={rule.countryId} onChange={(event) => editRule({ countryId: event.target.value, carrierId: '' })}>
                    <option value="">Todos los países</option>
                    {record.countries.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                  </select>
                </label>
                <label className="text-sm">Transportista
                  <select className={input} value={rule.carrierId} onChange={(event) => editRule({ carrierId: event.target.value })}>
                    <option value="">Todos los transportistas</option>
                    {record.carriers.filter(({ country_id }) => !rule.countryId || country_id === rule.countryId)
                      .map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                  </select>
                </label>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={rule.enabled}
                  onChange={(event) => editRule({ enabled: event.target.checked })} />Activar envío al aprobar</label>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={rule.includeCarrier}
                  onChange={(event) => editRule({ includeCarrier: event.target.checked })} />Sugerir el transportista en envío manual</label>
                {([['to', 'Destinatarios adicionales del envío manual'], ['cc', 'Copias (CC)'], ['bcc', 'Copias ocultas (CCO)']] as const)
                  .map(([key, label]) => <AddressField key={`${selected}-${editorRevision}-${key}`} label={label}
                    addresses={rule[key]} onChange={(values) => editRule({ [key]: values })} />)}
                <label className="text-sm">Idioma de la plantilla
                  <select className={input} value={rule.language} onChange={(event) => editRule({ language: event.target.value as MailRule['language'] })}>
                    <option value="es">Español</option><option value="en">English</option>
                  </select>
                </label>
                <label className="text-sm">Formato
                  <select className={input} value={rule.format} onChange={(event) => editRule({ format: event.target.value as MailRule['format'] })}>
                    <option value="text">Texto</option><option value="html">HTML básico</option>
                  </select>
                </label>
                <label className="text-sm">Nombre del PDF
                  <input className={input} required value={rule.fileName} onChange={(event) => editRule({ fileName: event.target.value })} />
                </label>
              </div>
              <p className="text-sm text-slate-600">Variables: {'{number}, {carrier}, {total}, {currency}, {country}'}</p>
              <label className="block text-sm">Asunto
                <input required className={input} value={rule.subject} onChange={(event) => editRule({ subject: event.target.value })} />
              </label>
              <label className="block text-sm">Mensaje
                <textarea required className={input} rows={6} value={rule.body} onChange={(event) => editRule({ body: event.target.value })} />
              </label>
              <label className="block text-sm">Firma o aviso
                <textarea className={input} rows={2} value={rule.signature} onChange={(event) => editRule({ signature: event.target.value })} />
              </label>
              <div className="flex flex-wrap items-end gap-2">
                <Button type="button" variant="secondary" disabled={busy} onClick={() => void run(async () => {
                  setPreview(await correspondence<MailMessage>('preview', { rule, fallbackLanguage: draft.fallbackLanguage }));
                })}>Vista previa</Button>
                <label className="min-w-56 flex-1 text-sm">Destino de prueba
                  <input type="email" className={input} value={testEmail} onChange={(event) => setTestEmail(event.target.value)} />
                </label>
                <Button type="button" variant="secondary" disabled={busy || !connection?.connected || !testEmail.trim()}
                  onClick={() => void run(async () => {
                    await correspondence('test', { rule, to: [testEmail.trim()], fallbackLanguage: draft.fallbackLanguage });
                    await refreshHistory(); setNotice('Envío de prueba en cola con datos sintéticos.');
                  })}>Enviar prueba</Button>
              </div>
              {preview && <Preview message={preview} />}
            </>}
          </form>
          <div className={panel + ' space-y-3'}>
            <h2 className="text-lg font-semibold text-slate-900">Versiones publicadas</h2>
            <ul className="divide-y divide-slate-100 text-sm">
              {record.versions.map(({ version, created_at }) => <li key={version} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>Versión {version} · {displayDate(created_at)}</span>
                <Button variant="secondary" disabled={busy || version === record.version} onClick={() => void run(async () => {
                  setDraft(await correspondence<Settings>('version', { version }));
                  setSelected(0); setPreview(null); setEditorRevision((value) => value + 1);
                  setNotice('Versión recuperada en el borrador. Publica para aplicarla.');
                })}>Restaurar al borrador</Button>
              </li>)}
            </ul>
          </div>
          <div className={panel + ' space-y-3'}>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-semibold text-slate-900">Historial de envíos</h2>
              <Button variant="secondary" disabled={busy} onClick={() => void run(refreshHistory)}>Actualizar</Button>
            </div>
            {!jobs.length ? <p className="text-sm text-slate-600">Aún no hay envíos.</p> : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead><tr className="border-b border-slate-200"><th className="p-2">Fecha</th><th className="p-2">Origen</th>
                    <th className="p-2">Proforma</th><th className="p-2">Estado</th><th className="p-2">Regla / versión</th></tr></thead>
                  <tbody>{jobs.map((job) => <tr className="border-b border-slate-100" key={job.id}>
                    <td className="whitespace-nowrap p-2">{displayDate(job.created_at)}</td>
                    <td className="p-2">{job.origin === 'automatic' ? 'Automático' : job.origin === 'test' ? 'Prueba' : job.origin === 'resend' ? 'Reenvío' : 'Manual'}</td>
                    <td className="p-2">{job.proforma_id ?? '—'}</td>
                    <td className="p-2">
                      {job.state === 'sent' && job.reviewed_by ? 'Confirmado en revisión' : stateLabels[job.state]}
                      {job.reason && <small className="block text-slate-600">{job.reason}</small>}
                      {job.request_reason && <small className="block text-slate-600">Motivo: {job.request_reason}</small>}
                      {job.review_note && <small className="block text-slate-600">Revisión: {job.review_note}</small>}
                      {job.state === 'unknown' && <details className="mt-2">
                        <summary className="cursor-pointer text-teal-700">Registrar revisión</summary>
                        <form className="space-y-2 pt-2" onSubmit={(event) => {
                          event.preventDefault();
                          const data = new FormData(event.currentTarget);
                          void run(async () => {
                            await correspondence('resolve', {
                              id: job.id, accepted: data.get('review') === 'accepted', note: data.get('note'),
                            });
                            await refreshHistory();
                            setNotice('Revisión registrada.');
                          });
                        }}>
                          <label className="block text-xs">Resultado comprobado
                            <select name="review" required className={input} defaultValue="">
                              <option value="" disabled>Selecciona el resultado</option>
                              <option value="accepted">El servidor SMTP aceptó el correo</option>
                              <option value="rejected">El servidor SMTP no aceptó el correo</option>
                            </select>
                          </label>
                          <label className="block text-xs">Evidencia consultada
                            <input required name="note" maxLength={400} className={input} />
                          </label>
                          <Button type="submit" variant="secondary" disabled={busy}>Guardar revisión</Button>
                        </form>
                      </details>}
                    </td>
                    <td className="p-2">{job.rule_name ?? '—'} ({job.config_version ?? '—'})</td>
                  </tr>)}</tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}

function AddressField({ label, addresses, onChange }: { label: string; addresses: string[]; onChange: (values: string[]) => void }) {
  const [raw, setRaw] = useState(addresses.join(', '));
  return <label className="text-sm">{label}
    <input className={input} value={raw} placeholder="correo@ejemplo.com" onChange={(event) => {
      setRaw(event.target.value); onChange(splitAddresses(event.target.value));
    }} />
  </label>;
}

function Preview({ message }: { message: MailMessage }) {
  return <section className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm" aria-label="Vista previa">
    <p><strong>Para</strong> {message.to.join(', ')}</p>
    <p><strong>CC</strong> {message.cc.join(', ') || '—'} · <strong>CCO</strong> {message.bcc.join(', ') || '—'}</p>
    <p><strong>Asunto</strong> {message.subject}</p>
    {message.format === 'html'
      ? <iframe className="h-40 w-full rounded border border-slate-200 bg-white" title="Vista previa HTML" sandbox="" srcDoc={message.body} />
      : <p className="whitespace-pre-wrap break-words">{message.body}</p>}
    <p><strong>Adjunto</strong> {message.fileName}</p>
  </section>;
}
