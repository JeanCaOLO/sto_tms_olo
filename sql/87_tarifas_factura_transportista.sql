-- Factura privada de la fase Transportista. Cada nueva aceptación conserva su evidencia.
BEGIN;

CREATE TABLE IF NOT EXISTS public.tbl_tarifas_carrier_invoices (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  phase_id text NOT NULL REFERENCES public.tbl_tarifas_proforma_phases (id),
  actor_id uuid NOT NULL REFERENCES public.tbl_app_users (id),
  pdf bytea NOT NULL CHECK (octet_length(pdf) BETWEEN 1 AND 2097152),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_tarifas_carrier_invoices_phase
  ON public.tbl_tarifas_carrier_invoices (phase_id, id DESC);
GRANT SELECT, INSERT ON public.tbl_tarifas_carrier_invoices TO tms_app;
GRANT USAGE ON SEQUENCE public.tbl_tarifas_carrier_invoices_id_seq TO tms_app;

COMMIT;
