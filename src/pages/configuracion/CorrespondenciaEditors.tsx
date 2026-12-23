import { useCallback, useId, useRef, useState, type KeyboardEvent } from 'react';
import Button from '../../components/base/Button';
import Modal from '../../components/base/Modal';
import {
  correspondence, defaultContent, emailRecipientLimit, mailEvents, mailSources, validMailAddress,
  type ConfigResponse, type MailMessage, type MailRule, type MailTemplate, type RuleRouting,
  type TemplateContent,
} from '../../lib/tarifas/correspondencia';

export const fieldClass = 'mt-1 w-full min-w-0 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500';
export const primaryClass = 'bg-teal-700 hover:bg-teal-800';

const addressFields = [
  ['to', 'Destinatarios fijos'],
  ['cc', 'Copias fijas (CC)'],
  ['bcc', 'Copias ocultas fijas (CCO)'],
] as const;
const editorActions = 'sticky bottom-0 flex flex-wrap justify-end gap-2 border-t border-slate-200 bg-white py-3';

function AddressField({ label, addresses, otherAddresses, value, onInput, onChange }: {
  label: string; addresses: string[]; otherAddresses: string[]; value: string;
  onInput: (value: string) => void; onChange: (addresses: string[]) => void;
}) {
  const id = useId();
  const [error, setError] = useState('');
  function add() {
    const email = value.trim();
    if (!validMailAddress(email)) return setError('Ingresa un correo válido, uno a la vez.');
    if ([...addresses, ...otherAddresses].some((address) => address.toLowerCase() === email.toLowerCase())) {
      return setError('Ese correo ya está en la regla.');
    }
    onChange([...addresses, email]);
    onInput('');
    setError('');
    document.getElementById(id)?.focus();
  }
  function addWithEnter(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') {
      event.preventDefault();
      if (value.trim()) add();
    }
  }
  return <div className="min-w-0 space-y-2">
    <label htmlFor={id} className="text-sm font-medium">{label}</label>
    <div className="flex flex-wrap items-end gap-2">
      <input className={fieldClass + ' min-w-32 flex-1'} id={id} inputMode="email" autoComplete="off"
        placeholder="correo@ejemplo.com" maxLength={254} value={value}
        disabled={addresses.length >= emailRecipientLimit}
        aria-invalid={!!error} aria-describedby={error ? id + '-error' : undefined}
        onChange={(event) => { onInput(event.target.value); setError(''); }} onKeyDown={addWithEnter} />
      <Button type="button" variant="secondary"
        disabled={!value.trim() || addresses.length >= emailRecipientLimit} onClick={add}
        aria-label={`Añadir a ${label}`}>Añadir</Button>
    </div>
    {error && <p id={id + '-error'} role="alert" className="text-sm text-red-800">{error}</p>}
    {addresses.length >= emailRecipientLimit && <p className="text-sm text-slate-600">Límite de 20 direcciones.</p>}
    {!!addresses.length && <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200">
      {addresses.map((address) => <li key={address} className="flex items-center justify-between gap-2 px-3 py-1 text-sm">
        <span className="min-w-0 break-all">{address}</span>
        <button type="button" aria-label={`Quitar ${address} de ${label}`}
          className="shrink-0 rounded px-2 py-2 text-slate-600 hover:bg-slate-100"
          onClick={() => { onChange(addresses.filter((item) => item !== address)); document.getElementById(id)?.focus(); }}>Quitar</button>
      </li>)}
    </ul>}
  </div>;
}

export function RuleEditor({ initial, record, templates, close, save }: {
  initial: MailRule; record: ConfigResponse; templates: MailTemplate[]; close: () => void;
  save: (rule: MailRule) => string | undefined;
}) {
  const [rule, setRule] = useState(initial);
  const [pending, setPending] = useState({ to: '', cc: '', bcc: '' });
  const [error, setError] = useState('');
  const sources = rule.recipientSources ?? ['carrier'];
  const eventType = rule.event ?? 'proforma.approved';
  function edit(patch: Partial<RuleRouting & { name: string }>) {
    setRule((old) => ({ ...old, ...patch }));
    setError('');
  }
  return <Modal isOpen onClose={close} closeOnBackdrop={false} title={initial.name ? 'Editar regla' : 'Añadir regla'} zClass="z-[60]">
    <form className="space-y-5 p-4 sm:p-6" onSubmit={(event) => {
      event.preventDefault();
      if (!rule.name.trim()) return setError('Indica el nombre de la regla.');
      if (Object.values(pending).some((value) => value.trim())) return setError('Añade los correos escritos o vacía los campos antes de guardar.');
      if (rule.enabled && (!sources.length || (sources.includes('fixed') && !rule.to.length))) {
        return setError('Configura los destinatarios del envío automático.');
      }
      const message = save({ ...rule, event: eventType, recipientSources: sources, name: rule.name.trim() });
      if (message) setError(message);
    }}>
      <h3 aria-hidden="true" className="text-lg font-semibold">{initial.name ? 'Editar regla' : 'Añadir regla'}</h3>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="text-sm">Nombre
          <input required maxLength={100} className={fieldClass} value={rule.name} onChange={(event) => edit({ name: event.target.value })} />
        </label>
        <label className="text-sm">Evento disparador
          <select className={fieldClass} value={eventType}
            onChange={(event) => edit({ event: event.target.value as keyof typeof mailEvents })}>
            {Object.entries(mailEvents).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <label className="text-sm">País
          <select className={fieldClass} value={rule.countryId} onChange={(event) => edit({ countryId: event.target.value, carrierId: '' })}>
            <option value="">Todos los países</option>
            {record.countries.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
        <label className="text-sm">Transportista
          <select className={fieldClass} value={rule.carrierId} onChange={(event) => edit({ carrierId: event.target.value })}>
            <option value="">Todos los transportistas</option>
            {record.carriers.filter(({ country_id }) => !rule.countryId || country_id === rule.countryId)
              .map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
      </div>
      <label className="block text-sm">Plantilla
        <select className={fieldClass} value={rule.templateId ?? ''} onChange={(event) => {
          const { templateId: previous, ...routing } = rule;
          const templateId = event.target.value;
          if ((previous ?? '') !== templateId) {
            setRule(templateId ? { ...routing, templateId } : { ...routing, ...defaultContent(record.settings.fallbackLanguage) });
            setError('');
          }
        }}>
          <option value="">Predeterminada</option>
          {templates.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      <div className="space-y-3">
        <label className="flex items-start gap-2 text-sm"><input className="mt-0.5" type="checkbox" checked={rule.enabled}
          onChange={(event) => edit({ enabled: event.target.checked })} />Activar envío automático</label>
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-medium">Destinatarios del evento</legend>
          {(Object.keys(mailSources) as (keyof typeof mailSources)[]).map((source) => (
            <label key={source} className="flex items-start gap-2 text-sm">
              <input className="mt-0.5" type="checkbox" checked={sources.includes(source)}
                onChange={(event) => edit({ recipientSources: event.target.checked
                  ? [...sources, source] : sources.filter((item) => item !== source) })} />
              {mailSources[source]}
            </label>
          ))}
        </fieldset>
        {eventType === 'proforma.approved' && (
          <label className="flex items-start gap-2 text-sm"><input className="mt-0.5" type="checkbox" checked={rule.includeCarrier}
            onChange={(event) => edit({ includeCarrier: event.target.checked })} />Sugerir el correo del transportista en el envío manual</label>
        )}
      </div>
      <div className="space-y-4 border-t border-slate-200 pt-4">
        {addressFields.map(([key, label]) => <AddressField key={key} label={label} addresses={rule[key]}
          otherAddresses={addressFields.flatMap(([other]) => other === key ? [] : rule[other])}
          value={pending[key]} onInput={(value) => { setPending((old) => ({ ...old, [key]: value })); setError(''); }}
          onChange={(addresses) => edit({ [key]: addresses })} />)}
      </div>
      {error && <p className="text-sm text-red-800" role="alert">{error}</p>}
      <div className={editorActions}>
        <Button type="button" variant="secondary" onClick={close}>Cancelar</Button>
        <Button type="submit" className={primaryClass}>Guardar en borrador</Button>
      </div>
    </form>
  </Modal>;
}

export function TemplateEditor({ initial, existing, fallbackLanguage, close, save }: {
  initial: MailTemplate; existing: boolean; fallbackLanguage: TemplateContent['language']; close: () => void;
  save: (template: MailTemplate) => string | undefined;
}) {
  const [item, setItem] = useState(initial);
  const [preview, setPreview] = useState<MailMessage | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const subjectInput = useRef<HTMLInputElement>(null);
  const bodyInput = useRef<HTMLTextAreaElement>(null);
  const activeField = useRef<'subject' | 'body'>('body');
  function edit(patch: Partial<MailTemplate>) {
    setItem((old) => ({ ...old, ...patch }));
    setError('');
    setPreview(null);
  }
  function insertVariable(variable: string) {
    const field = activeField.current;
    const input = field === 'subject' ? subjectInput.current : bodyInput.current;
    if (!input) return;
    const start = input.selectionStart ?? item[field].length;
    const end = input.selectionEnd ?? start;
    const value = item[field].slice(0, start) + variable + item[field].slice(end);
    if (value.length > input.maxLength) return;
    edit({ [field]: value });
    requestAnimationFrame(() => {
      input.focus();
      input.setSelectionRange(start + variable.length, start + variable.length);
    });
  }
  async function validate(showPreview: boolean) {
    setError('');
    const next = { ...item, name: item.name.trim() };
    setBusy(true);
    try {
      const result = await correspondence<MailMessage>('preview', { rule: next, fallbackLanguage });
      if (showPreview) setPreview(result);
      else setError(save(next) ?? '');
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }
  const closeWhenIdle = useCallback(() => { if (!busy) close(); }, [busy, close]);
  const title = existing ? 'Editar plantilla' : 'Añadir plantilla';
  return <Modal isOpen onClose={closeWhenIdle} closeOnBackdrop={false} title={title} zClass="z-[60]">
    <form className="space-y-4 p-4 sm:p-6" onSubmit={(event) => {
      event.preventDefault();
      void validate(false);
    }}>
      <h3 aria-hidden="true" className="text-lg font-semibold">{title}</h3>
      <fieldset disabled={busy} className="min-w-0 space-y-4">
        <label className="block text-sm">Nombre
          <input required maxLength={100} className={fieldClass} value={item.name} onChange={(event) => edit({ name: event.target.value })} />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-sm">Idioma
            <select className={fieldClass} value={item.language} onChange={(event) => {
              const language = event.target.value as TemplateContent['language'];
              const defaults = defaultContent(item.language);
              const next = defaultContent(language);
              edit({ language, subject: item.subject === defaults.subject ? next.subject : item.subject,
                body: item.body === defaults.body ? next.body : item.body });
            }}>
              <option value="es">Español</option><option value="en">English</option>
            </select>
          </label>
          <label className="text-sm">Formato
            <select className={fieldClass} value={item.format} onChange={(event) => edit({ format: event.target.value as TemplateContent['format'] })}>
              <option value="text">Texto</option><option value="html">HTML básico</option>
            </select>
          </label>
        </div>
        <fieldset>
          <legend className="text-sm font-medium">Insertar variable en asunto o mensaje</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {['number', 'carrier', 'total', 'currency', 'country'].map((key) => (
              <button key={key} type="button" onClick={() => insertVariable('{' + key + '}')}
                className="rounded-full bg-teal-50 px-3 py-1 text-xs text-teal-800 hover:bg-teal-100">
                {'{' + key + '}'}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="block text-sm">Asunto
          <input ref={subjectInput} required maxLength={200} className={fieldClass} value={item.subject}
            onFocus={() => { activeField.current = 'subject'; }} onChange={(event) => edit({ subject: event.target.value })} />
        </label>
        <label className="block text-sm">Mensaje
          <textarea ref={bodyInput} required maxLength={16000} rows={6} className={fieldClass} value={item.body}
            onFocus={() => { activeField.current = 'body'; }} onChange={(event) => edit({ body: event.target.value })} />
        </label>
        <label className="block text-sm">Firma o aviso
          <textarea maxLength={1000} rows={2} className={fieldClass} value={item.signature} onChange={(event) => edit({ signature: event.target.value })} />
        </label>
        <label className="block text-sm">Nombre del PDF
          <input required maxLength={100} className={fieldClass} value={item.fileName} onChange={(event) => edit({ fileName: event.target.value })} />
        </label>
      </fieldset>
      {error && <p className="text-sm text-red-800" role="alert">{error}</p>}
      {preview && <section aria-label="Vista previa" className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
        <p className="break-words"><strong>Asunto</strong> {preview.subject}</p>
        {preview.format === 'html'
          ? <iframe className="h-40 w-full rounded border border-slate-200 bg-white" title="Vista previa HTML" sandbox="" srcDoc={preview.body} />
          : <p className="whitespace-pre-wrap break-words">{preview.body}</p>}
        <p className="break-all"><strong>Adjunto</strong> {preview.fileName}</p>
      </section>}
      <div className={editorActions}>
        <Button type="button" variant="secondary" disabled={busy} onClick={close}>Cancelar</Button>
        <Button type="button" variant="secondary" disabled={busy} onClick={(event) => {
          if (event.currentTarget.form?.reportValidity()) void validate(true);
        }}>Vista previa</Button>
        <Button type="submit" className={primaryClass} disabled={busy}>Guardar en borrador</Button>
      </div>
    </form>
  </Modal>;
}
