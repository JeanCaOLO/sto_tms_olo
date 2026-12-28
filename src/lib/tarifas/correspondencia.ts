import { apiFetch } from '../api-client';

const BASE = '/tarifas-mail';
export const globalMailEnabled = import.meta.env.DEV
  ? import.meta.env.VITE_TMS_GLOBAL_MAIL !== 'off'
  : import.meta.env.VITE_TMS_GLOBAL_MAIL === 'on';
export const correspondenceAdmin = 'admin@ologistics.com';

export interface TemplateContent {
  language: 'es' | 'en';
  format: 'text' | 'html';
  subject: string;
  body: string;
  signature: string;
  fileName: string;
}

export interface MailTemplate extends TemplateContent {
  id: string;
  name: string;
}

export const mailEvents = {
  'proforma.approved': 'Proforma aprobada',
  'proforma.created': 'Nueva proforma generada',
  'settlement.created': 'Liquidación generada',
} as const;
export const mailSources = {
  carrier: 'Correo del transportista',
  organization: 'Correo de la organización del país',
  fixed: 'Destinatarios fijos de la regla',
} as const;

export interface RuleRouting {
  enabled: boolean;
  event?: keyof typeof mailEvents;
  recipientSources?: (keyof typeof mailSources)[];
  countryId: string;
  carrierId: string;
  includeCarrier: boolean;
  to: string[];
  cc: string[];
  bcc: string[];
}

export type MailRule = RuleRouting & { name: string } & (
  | ({ templateId?: undefined } & TemplateContent)
  | { templateId: string }
);

export function defaultContent(language: TemplateContent['language']): TemplateContent {
  return {
    language, format: 'text', signature: '', fileName: '{number}.pdf',
    subject: language === 'en' ? 'Pro forma {number} – {carrier}' : 'Proforma {number} – {carrier}',
    body: language === 'en' ? 'Dear {carrier},\n\nPlease find attached pro forma {number} for {total}.'
      : 'Estimados {carrier}:\n\nAdjuntamos la proforma {number} por {total}.',
  };
}

export const ruleDefaults: RuleRouting = {
  enabled: false, event: 'proforma.approved', recipientSources: ['carrier'],
  countryId: '', carrierId: '', includeCarrier: true, to: [], cc: [], bcc: [],
};

export const emailRecipientLimit = 20;
const emailAtom = "[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+";
const domainLabel = '[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?';
const emailAddress = new RegExp(`^${emailAtom}(?:\\.${emailAtom})*@${domainLabel}(?:\\.${domainLabel})+$`);

export function validMailAddress(address: string) {
  return address.length <= 254 && address.split('@')[0].length <= 64 && emailAddress.test(address);
}

export interface Settings {
  paused: boolean;
  fallbackLanguage: 'es' | 'en';
  rules: MailRule[];
  templates?: MailTemplate[];
}

export interface Connection {
  connected: boolean;
  email: string | null;
  localPreview?: boolean;
  host?: string;
  port?: number;
  security?: string;
  verifiedAt?: string;
}

export interface MailMessage {
  to: string[];
  cc: string[];
  bcc: string[];
  subject: string;
  body: string;
  format: 'text' | 'html';
  fileName: string;
  language: 'es' | 'en';
}

export interface MailJob {
  id?: string;
  state: 'queued' | 'sending' | 'sent' | 'blocked' | 'unknown' | 'retry';
  reason?: string;
  origin?: string;
  rule_name?: string;
  proforma_id?: string;
  config_version?: number;
  created_at?: string;
  gmail_id?: string;
  actor?: string;
  request_reason?: string;
  reviewed_by?: string;
  review_note?: string;
}

export interface ConfigResponse {
  version: number;
  settings: Settings;
  versions: { version: number; actor: string; created_at: string }[];
  countries: { id: string; name: string }[];
  carriers: { id: string; name: string; country_id: string }[];
}

export interface MailPreview {
  version: number;
  from: string | null;
  localPreview?: boolean;
  warning?: string;
  job: MailJob | null;
  resendJob: MailJob | null;
  alreadySent: boolean;
  canTakeOver: boolean;
  message: MailMessage | null;
}

export const stateLabels: Record<MailJob['state'], string> = {
  queued: 'En cola',
  sending: 'Enviando',
  sent: 'Aceptado por el servidor SMTP',
  blocked: 'Pendiente de revisión',
  unknown: 'Resultado por verificar',
  retry: 'Pendiente de reintento',
};

export const splitAddresses = (value: string) => value.split(/[\s,;]+/).filter(Boolean);

async function request<T>(path: string, init?: Parameters<typeof apiFetch>[1]): Promise<T> {
  const { ok, status, body } = await apiFetch(BASE + path, init);
  if (!ok) throw new Error(body?.error?.message ?? `No se pudo completar la operación (${status}).`);
  return body.data as T;
}

export function correspondence<T>(operation: string, data = {}): Promise<T> {
  return request(`/correspondencia/${operation}`, { method: 'POST', body: JSON.stringify(data) });
}

export function previewGlobalProforma(id: string) {
  return request<MailPreview>(`/proformas/${encodeURIComponent(id)}/preview`);
}

export function queueGlobalProforma(id: string, message: object) {
  return request<MailJob>(`/proformas/${encodeURIComponent(id)}/send`, {
    method: 'POST',
    body: JSON.stringify(message),
  });
}
