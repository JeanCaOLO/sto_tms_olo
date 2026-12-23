-- Revoca los permisos por defecto que permitirían modificar o borrar facturas registradas.
BEGIN;

REVOKE UPDATE, DELETE ON TABLE public.tbl_tarifas_carrier_invoices FROM tms_app;

COMMIT;
