-- Correspondencia de Proformas. Aplicar solamente a dev antes de activar el flujo.
begin;

create table if not exists tbl_tarifas_mail_config (
  version bigint generated always as identity primary key,
  settings jsonb not null,
  actor text not null,
  created_at timestamptz not null default now()
);

create table if not exists tbl_tarifas_mail_jobs (
  id uuid primary key,
  proforma_id text references tbl_tarifas_proformas (id),
  origin text not null check (origin in ('automatic', 'manual', 'resend', 'test')),
  actor text not null,
  config_version bigint references tbl_tarifas_mail_config (version),
  rule_name text,
  message jsonb not null default '{}',
  state text not null check (state in ('queued', 'sending', 'sent', 'blocked', 'unknown', 'retry')),
  reason text,
  request_reason text,
  reviewed_by text,
  reviewed_at timestamptz,
  review_note text,
  gmail_id text,
  attempts integer not null default 0,
  next_attempt timestamptz not null default now(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists uq_tarifas_mail_initial
  on tbl_tarifas_mail_jobs (proforma_id) where origin in ('manual', 'automatic');
create index if not exists ix_tarifas_mail_ready
  on tbl_tarifas_mail_jobs (next_attempt, created_at) where state in ('queued', 'retry');

-- Las preferencias previas quedan como reglas manuales. Revisarlas antes de activar el envío automático.
insert into tbl_tarifas_mail_config (settings, actor)
select jsonb_build_object('paused', true, 'fallbackLanguage', 'es', 'rules', coalesce((
  select jsonb_agg(jsonb_build_object(
    'name', 'Configuración anterior ' || country_id, 'countryId', country_id, 'carrierId', '',
    'enabled', false, 'priority', 100, 'to', recipients, 'cc', '[]'::jsonb, 'bcc', '[]'::jsonb,
    'includeCarrier', include_carrier_email, 'subject', subject_template, 'body', body_template,
    'language', 'es', 'fileName', '{number}.pdf', 'signature', '', 'format', 'text'
  ) order by country_id) from tbl_tarifas_proforma_email_config
), '[]'::jsonb)), 'migration:85'
where not exists (select 1 from tbl_tarifas_mail_config);

grant select, insert on tbl_tarifas_mail_config to tms_app;
grant select, insert, update on tbl_tarifas_mail_jobs to tms_app;
grant usage on sequence tbl_tarifas_mail_config_version_seq to tms_app;

commit;
