import { useCallback, useEffect, useState } from 'react';
import Button from '../../components/base/Button';
import {
  correspondence, defaultContent, mailEvents, ruleDefaults, stateLabels, validMailAddress,
  type ConfigResponse, type Connection, type MailJob, type MailRule, type MailTemplate, type Settings,
} from '../../lib/tarifas/correspondencia';
import { fieldClass as input, primaryClass, RuleEditor, TemplateEditor } from './CorrespondenciaEditors';

const panel = 'rounded-xl border border-slate-200 bg-white p-4 sm:p-6';
const displayDate = (date?: string) => date ? new Date(date).toLocaleString() : '—';

function readSettings(settings: Settings): Settings {
  const templates = [...(settings.templates ?? [])];
  const rules = settings.rules.map((rule): MailRule => {
    if (!('language' in rule) || templates.length >= 100) return rule;
    const { language, format, subject, body, signature, fileName, ...routing } = rule;
    const content = { language, format, subject, body, signature, fileName };
    if (Object.entries(defaultContent(language)).every(([key, value]) => content[key as keyof typeof content] === value)) {
      return rule;
    }
    let name = rule.name;
    for (let suffix = 2; templates.some((item) => item.name.toLowerCase() === name.toLowerCase()); suffix++) {
      const ending = ` (${suffix})`;
      name = rule.name.slice(0, 100 - ending.length) + ending;
    }
    const id = crypto.randomUUID();
    templates.push({ id, name, ...content });
    return { ...routing, templateId: id };
  });
  return { ...settings, templates, rules };
}

export default function CorrespondenciaPanel() {
  const [record, setRecord] = useState<ConfigResponse | null>(null);
  const [draft, setDraft] = useState<Settings | null>(null);
  const [connection, setConnection] = useState<Connection | null>(null);
  const [jobs, setJobs] = useState<MailJob[]>([]);
  const [historyOrigin, setHistoryOrigin] = useState('');
  const [editor, setEditor] = useState<{ kind: 'rule'; index: number; rule: MailRule } |
    { kind: 'template'; template: MailTemplate; existing: boolean } | null>(null);
  const closeEditor = useCallback(() => setEditor(null), []);
  const [testEmail, setTestEmail] = useState('');
  const [testTemplateId, setTestTemplateId] = useState('');
  const [testJob, setTestJob] = useState<MailJob | null>(null);
  const [testError, setTestError] = useState('');
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [warnings, setWarnings] = useState<string[]>([]);

  const loadConfig = useCallback(async () => {
    const config = await correspondence<ConfigResponse>('settings');
    const settings = readSettings(config.settings);
    setRecord({ ...config, settings });
    setDraft(settings);
  }, []);

  const refreshHistory = useCallback(async () => {
    const history = await correspondence<MailJob[]>('history');
    setJobs(history);
    setTestJob((previous) => history.find((job) => job.id === previous?.id) ?? previous);
  }, []);

  const load = useCallback(async () => {
    const results = await Promise.allSettled([
      loadConfig(), correspondence<Connection>('connection').then(setConnection), refreshHistory(),
    ]);
    const failed = results.find((result) => result.status === 'rejected');
    if (failed) throw failed.reason;
  }, [loadConfig, refreshHistory]);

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

  async function publish() {
    if (!draft || !record) return;
    const result = await correspondence<{ warnings: string[]; version: number; settings: Settings }>(
      'publish', { ...draft, version: record.version },
    );
    const settings = readSettings(result.settings);
    setRecord({ ...record, version: result.version, settings });
    setDraft(settings);
    setWarnings(result.warnings);
    setNotice('Configuración publicada.');
    await loadConfig();
  }

  const templates = draft?.templates ?? [];
  const visibleJobs = jobs.filter((job) => !historyOrigin || job.origin === historyOrigin);
  const selectedTestTemplate = templates.find(({ id }) => id === testTemplateId);

  function sendTest() {
    if (!draft) return;
    const email = testEmail.trim();
    if (!validMailAddress(email)) {
      setTestError('Ingresa un correo válido.');
      return;
    }
    setTestError('');
    const rule = selectedTestTemplate ?? {
      ...defaultContent(draft.fallbackLanguage), name: 'Prueba SMTP', subject: 'Prueba SMTP · {number}',
    };
    void run(async () => {
      let job: MailJob;
      try {
        job = await correspondence<MailJob>('test', { rule, to: [email], fallbackLanguage: draft.fallbackLanguage });
      } catch (err) {
        setTestError(err instanceof Error ? err.message : String(err));
        return;
      }
      setTestJob(job);
      setJobs((previous) => [job, ...previous]);
      setHistoryOrigin('test');
      await refreshHistory();
    });
  }

  return (
    <section className="min-w-0 space-y-5" aria-label="Correspondencia" aria-busy={busy}>
      {error && <p className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p>}
      {notice && <p className="rounded-lg bg-teal-50 px-4 py-3 text-sm text-teal-900" role="status">{notice}</p>}
      {!!warnings.length && <ul className="list-disc rounded-lg bg-amber-50 py-3 pl-8 pr-4 text-sm text-amber-900">
        {warnings.map((message) => <li key={message}>{message}</li>)}
      </ul>}
      {!draft && (busy ? <p role="status">Cargando Correspondencia…</p>
        : <Button onClick={() => void run(load)}>Volver a cargar</Button>)}
      {draft && record && (
        <>
          <div className={panel + ' grid gap-6 lg:grid-cols-2'}>
            <section className="min-w-0 space-y-2" aria-labelledby="smtp-heading">
              <h2 id="smtp-heading" className="text-lg font-semibold text-slate-900">Remitente global</h2>
              <p className="break-all text-sm font-medium text-slate-800">{connection?.email ?? '—'}</p>
              <p className="break-words text-sm text-slate-600">
                {connection?.localPreview ? 'Modo local. Puedes editar borradores y previsualizar correos.'
                  : connection?.connected
                  ? `SMTP configurado · ${connection.host}:${connection.port} (${connection.security?.toUpperCase()})`
                  : connection ? 'Configuración SMTP pendiente en AWS' : 'Estado SMTP no disponible'}
              </p>
              {connection?.verifiedAt && <p className="text-sm text-slate-600">Verificado {displayDate(connection.verifiedAt)}</p>}
              <Button variant="secondary" disabled={busy} onClick={() => void run(async () => {
                const mailbox = await correspondence<Connection>(connection?.connected ? 'verify' : 'connection');
                setConnection(mailbox);
                if (mailbox.verifiedAt) setNotice('El servidor SMTP aceptó las credenciales.');
              })}>{connection?.connected ? 'Verificar conexión' : 'Consultar estado'}</Button>
            </section>
            <form className="min-w-0 space-y-3 border-t border-slate-200 pt-4 lg:border-l lg:border-t-0 lg:pl-6 lg:pt-0"
              onSubmit={(event) => { event.preventDefault(); sendTest(); }} aria-labelledby="test-mail-heading">
              <h2 id="test-mail-heading" className="text-lg font-semibold text-slate-900">Enviar correo de prueba</h2>
              <p className="text-sm text-slate-600">{connection?.localPreview
                ? 'El envío está deshabilitado en localhost.'
                : 'Incluye un PDF de ejemplo. En dev solo se permiten destinos autorizados.'}</p>
              <label className="block text-sm">Enviar correo de prueba a
                <input required type="email" maxLength={254} className={input} value={testEmail} placeholder="correo@ejemplo.com"
                  aria-invalid={!!testError} aria-describedby={testError ? 'smtp-test-error' : undefined}
                  onChange={(event) => { setTestEmail(event.target.value); setTestError(''); }} />
              </label>
              <label className="block text-sm">Plantilla de prueba
                <select className={input} value={selectedTestTemplate?.id ?? ''} onChange={(event) => setTestTemplateId(event.target.value)}>
                  <option value="">Prueba SMTP básica</option>
                  {templates.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
                </select>
              </label>
              {testError && <p className="text-sm text-red-800" id="smtp-test-error" role="alert">{testError}</p>}
              <div className="flex flex-wrap items-center gap-2">
                <Button type="submit" className={primaryClass} disabled={busy || !connection?.connected || !testEmail.trim()}>Enviar prueba</Button>
                {testJob && <Button type="button" variant="secondary" disabled={busy}
                  onClick={() => void run(refreshHistory)}>Consultar envío</Button>}
              </div>
              {testJob && <p role="status" className="text-sm text-slate-700">
                Última prueba · {stateLabels[testJob.state]}{testJob.reason && ` · ${testJob.reason}`}
              </p>}
            </form>
          </div>
          <div className={panel + ' space-y-5'}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Configuración de Proformas</h2>
                <p className="text-sm text-slate-600">Versión publicada {record.version} · {draft === record.settings ? 'Sin cambios pendientes' : 'Borrador con cambios'}</p>
              </div>
              <Button className={primaryClass} disabled={busy || !!connection?.localPreview || draft === record.settings}
                onClick={() => void run(publish)}>Publicar configuración</Button>
            </div>
            <div className="grid items-center gap-4 sm:grid-cols-2">
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input type="checkbox" checked={draft.paused} disabled={busy}
                  onChange={(event) => setDraft({ ...draft, paused: event.target.checked })} />
                Pausar envíos automáticos
              </label>
              <label className="block text-sm text-slate-700">Idioma de respaldo
                <select className={input} disabled={busy} value={draft.fallbackLanguage} onChange={(event) => setDraft({
                  ...draft, fallbackLanguage: event.target.value as Settings['fallbackLanguage'],
                })}><option value="es">Español</option><option value="en">English</option></select>
              </label>
            </div>
            <section className="space-y-3 border-t border-slate-200 pt-4" aria-labelledby="mail-rules-heading">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-slate-900" id="mail-rules-heading">Reglas</h3>
                </div>
                <Button variant="secondary" disabled={busy || draft.rules.length >= 100}
                  onClick={() => setEditor({ kind: 'rule', index: draft.rules.length,
                    rule: { name: '', ...ruleDefaults, ...defaultContent(draft.fallbackLanguage) } })}>Añadir regla</Button>
              </div>
              {!draft.rules.length && <p className="text-sm text-slate-600">Sin reglas.</p>}
              <ul className="divide-y divide-slate-100">
                {draft.rules.map((rule, index) => {
                  const country = record.countries.find(({ id }) => id === rule.countryId)?.name;
                  const carrier = record.carriers.find(({ id }) => id === rule.carrierId)?.name;
                  const templateName = templates.find(({ id }) => id === rule.templateId)?.name ?? 'Predeterminada';
                  return <li key={index} className="flex flex-wrap items-center justify-between gap-2 py-3">
                    <div className="min-w-0">
                      <p className="break-words text-sm font-semibold text-slate-800">{rule.name}</p>
                      <p className="break-words text-sm text-slate-600">{mailEvents[rule.event ?? 'proforma.approved']} · {rule.enabled ? 'Activa' : 'Inactiva'} · {country ?? 'Todos los países'} · {carrier ?? 'Todos los transportistas'} · {templateName}</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" disabled={busy} aria-label={`Editar regla ${rule.name}`}
                        onClick={() => setEditor({ kind: 'rule', index, rule })}>Editar</Button>
                      <Button variant="secondary" disabled={busy} aria-label={`Quitar regla ${rule.name} del borrador`}
                        onClick={() => setDraft({ ...draft, rules: draft.rules.filter((_, position) => position !== index) })}>Quitar</Button>
                    </div>
                  </li>;
                })}
              </ul>
            </section>
            <section className="space-y-3 border-t border-slate-200 pt-4" aria-labelledby="mail-templates-heading">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold text-slate-900" id="mail-templates-heading">Plantillas</h3>
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" disabled={busy || templates.length >= 100}
                    onClick={() => setEditor({ kind: 'template', existing: false,
                      template: { id: crypto.randomUUID(), name: '', ...defaultContent(draft.fallbackLanguage) } })}>Añadir plantilla</Button>
                  {([
                    ['proforma.created', 'Se generó la proforma {number} para {carrier} por {total}.'],
                    ['settlement.created', 'Se generó la liquidación {number} para {carrier} por {total}.'],
                  ] as const).map(([event, body]) => (
                    <Button key={event} variant="secondary" disabled={busy || templates.length >= 100}
                      onClick={() => setEditor({ kind: 'template', existing: false, template: {
                        ...defaultContent('es'), id: crypto.randomUUID(), name: mailEvents[event],
                        subject: mailEvents[event] + ' {number}', body,
                      } })}>Ejemplo de {event === 'proforma.created' ? 'proforma' : 'liquidación'}</Button>
                  ))}
                </div>
              </div>
              {!templates.length && <p className="text-sm text-slate-600">Sin plantillas personalizadas.</p>}
              <ul className="divide-y divide-slate-100">
                {templates.map((template) => {
                  const used = draft.rules.filter(({ templateId }) => templateId === template.id).length;
                  return <li key={template.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                    <div className="min-w-0">
                      <p className="break-words text-sm font-semibold text-slate-800">{template.name}</p>
                      <p className="text-sm text-slate-600">{template.language === 'es' ? 'Español' : 'English'} · {template.format === 'html' ? 'HTML básico' : 'Texto'} · {used === 1 ? '1 regla' : `${used} reglas`}</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" disabled={busy} aria-label={`Editar plantilla ${template.name}`}
                        onClick={() => setEditor({ kind: 'template', existing: true, template })}>Editar</Button>
                      <Button variant="secondary" disabled={busy || used > 0}
                        title={used ? 'Quita primero la plantilla de las reglas que la usan.' : undefined}
                        aria-label={`Quitar plantilla ${template.name} del borrador`}
                        onClick={() => {
                          setDraft({ ...draft, templates: templates.filter(({ id }) => id !== template.id) });
                          if (testTemplateId === template.id) setTestTemplateId('');
                        }}>Quitar</Button>
                    </div>
                  </li>;
                })}
              </ul>
            </section>
          </div>
          {editor?.kind === 'rule' && <RuleEditor initial={editor.rule} record={{ ...record, settings: draft }} templates={templates}
            close={closeEditor} save={(rule) => {
              if (draft.rules.some((other, index) => index !== editor.index && other.name.toLowerCase() === rule.name.toLowerCase())) {
                return 'Ya existe una regla con ese nombre.';
              }
              const rules = [...draft.rules];
              rules[editor.index] = rule;
              setDraft({ ...draft, rules });
              closeEditor();
            }} />}
          {editor?.kind === 'template' && <TemplateEditor initial={editor.template} existing={editor.existing}
            fallbackLanguage={draft.fallbackLanguage} close={closeEditor} save={(template) => {
              if (templates.some((other) => other.id !== template.id && other.name.toLowerCase() === template.name.toLowerCase())) {
                return 'Ya existe una plantilla con ese nombre.';
              }
              setDraft({ ...draft, templates: editor.existing
                ? templates.map((other) => other.id === template.id ? template : other) : [...templates, template] });
              closeEditor();
            }} />}
          <details className={panel + ' space-y-3'}>
            <summary className="cursor-pointer text-lg font-semibold text-slate-900">Versiones publicadas</summary>
            <ul className="divide-y divide-slate-100 text-sm">
              {record.versions.map(({ version, created_at }) => <li key={version} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>Versión {version} · {displayDate(created_at)}</span>
                <Button variant="secondary" disabled={busy || version === record.version} onClick={() => void run(async () => {
                  if (draft !== record.settings && !window.confirm('¿Reemplazar los cambios del borrador con esta versión?')) return;
                  setDraft(readSettings(await correspondence<Settings>('version', { version })));
                  setNotice('Versión recuperada en el borrador. Publica para aplicarla.');
                })}>Restaurar al borrador</Button>
              </li>)}
            </ul>
          </details>
          <div className={panel + ' space-y-3'}>
            <div className="flex flex-wrap items-end justify-between gap-3">
              <h2 className="text-lg font-semibold text-slate-900">Historial de envíos</h2>
              <div className="flex flex-wrap items-end gap-2">
                <label className="min-w-32 text-sm">Origen
                  <select className={input} value={historyOrigin} onChange={(event) => setHistoryOrigin(event.target.value)}>
                    <option value="">Todos</option><option value="test">Prueba</option><option value="manual">Manual</option>
                    <option value="automatic">Automático</option><option value="resend">Reenvío</option>
                  </select>
                </label>
                <Button variant="secondary" disabled={busy} onClick={() => void run(refreshHistory)}>Actualizar</Button>
              </div>
            </div>
            {!visibleJobs.length ? <p className="text-sm text-slate-600">{jobs.length ? 'No hay envíos con ese filtro.' : 'Aún no hay envíos.'}</p> : (
              <div>
                <table className="block w-full text-left text-sm md:table" role="table">
                  <thead className="sr-only md:not-sr-only md:table-header-group"><tr className="border-b border-slate-200"><th className="p-2">Fecha</th><th className="p-2">Origen</th>
                    <th className="p-2">Proforma</th><th className="p-2">Estado</th><th className="p-2">Regla / versión</th></tr></thead>
                  <tbody className="block md:table-row-group" role="rowgroup">{visibleJobs.map((job) => <tr role="row"
                    className="grid gap-x-3 gap-y-1 border-b border-slate-100 py-3 min-[420px]:grid-cols-2 md:table-row" key={job.id}>
                    <td role="cell" className="block md:table-cell md:p-2"><span aria-hidden="true" className="font-medium md:hidden">Fecha </span>{displayDate(job.created_at)}</td>
                    <td role="cell" className="block md:table-cell md:p-2"><span aria-hidden="true" className="font-medium md:hidden">Origen </span>{job.origin === 'automatic' ? 'Automático' : job.origin === 'test' ? 'Prueba' : job.origin === 'resend' ? 'Reenvío' : 'Manual'}</td>
                    <td role="cell" className="block break-all md:table-cell md:p-2"><span aria-hidden="true" className="font-medium md:hidden">Proforma </span>{job.proforma_id ?? '—'}</td>
                    <td role="cell" className="block break-words md:table-cell md:p-2"><span aria-hidden="true" className="font-medium md:hidden">Estado </span>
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
                    <td role="cell" className="block break-words md:table-cell md:p-2"><span aria-hidden="true" className="font-medium md:hidden">Regla / versión </span>{job.rule_name ?? '—'} ({job.config_version ?? '—'})</td>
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
