-- Mantiene return_number como clave de sincronización y asigna una referencia a toda alta nueva.
BEGIN;

CREATE SEQUENCE IF NOT EXISTS public.seq_devolucion_referencia AS bigint;
ALTER TABLE public.tbl_returns ADD COLUMN IF NOT EXISTS display_sequence bigint;
ALTER TABLE public.tbl_returns
  ALTER COLUMN display_sequence SET DEFAULT nextval('public.seq_devolucion_referencia'::regclass);
ALTER SEQUENCE public.seq_devolucion_referencia OWNED BY public.tbl_returns.display_sequence;
CREATE UNIQUE INDEX IF NOT EXISTS uq_returns_display_sequence
  ON public.tbl_returns (display_sequence) WHERE display_sequence IS NOT NULL;
GRANT USAGE ON SEQUENCE public.seq_devolucion_referencia TO tms_app;

COMMIT;
