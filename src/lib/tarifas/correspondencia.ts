import { apiFetch } from '../api-client';

const BASE = '/tarifas-mail';
export const globalMailEnabled = import.meta.env.VITE_TMS_GLOBAL_MAIL === 'on';
export const correspondenceAdmin = 'admin@ologistics.com';

export interface MailRule {
  name: string;
  enabled: boolean;
  priority: number;
  countryId: string;
  carrierId: string;
  includeCarrier: boolean;
  to: string[];
  cc: string[];
  bcc: string[];
  language: 'es' | 'en';
  format: 'text' | 'html';
  subject: string;
  body: string;
  signature: string;
  fileName: string;
}

export interface Settings {
  paused: boolean;
  fallbackLanguage: 'es' | 'en';
  rules: MailRule[];
}

export interface Connection {
  connected: boolean;
  email: string;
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
  from: string;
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
