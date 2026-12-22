-- ============================================================================
-- 83 — Días no laborables por país (tbl_holidays), con los feriados obligatorios de CR 2026-2027.
--
-- Reunión de equipo 2026-12 (domingos y feriados de CR): la bodega no prepara pedidos en
-- domingo ni en feriado. Planificación mantiene su fecha de salida (entrega − días de
-- tránsito, en calendario) y cada módulo usa esta tabla para su propio cálculo:
--   - OMS: libera el pedido el día de trabajo anterior a la salida (p. ej. salida el 26,
--     con 24 y 25 feriados → se libera el 23).
--   - Planificación: alarga su ventana hasta el 3.er día de trabajo.
-- La tabla es lo ÚNICO compartido; el cálculo es de cada módulo.
--
-- Qué guarda: una fila por día en que NO se trabaja, por país.
--   - Los domingos NO se guardan (los maneja el código). El sábado es día de trabajo.
--   - holiday_date = el día en que de verdad se libra (si un feriado se corre, va la fecha corrida).
--   - kind: 'oficial'          = feriado de ley.
--           'cierre_operacion' = día propio de OLO sin operación (p. ej. 24/31 de diciembre),
--                                pendiente de que el equipo lo confirme; hoy no se carga ninguno.
--     Cada módulo decide qué tipos salta.
--
-- Carga: los 9 feriados de PAGO OBLIGATORIO de CR (Código de Trabajo, art. 148) de 2026 y 2027.
--   - 2027: según la carta del MTSS CARTA-FP-MTSS-DAJ-DALR-566-2026 (ninguno se corre).
--   - 2026: fechas de ley; ya pasaron todas menos el 25 de diciembre.
--   - NO se cargan los 3 de pago no obligatorio (2 de agosto, 31 de agosto, 1 de diciembre) ni
--     el 24 y el 31 de diciembre: el equipo tiene que confirmar si se trabajan.
--   - El año siguiente hay que cargarlo antes de diciembre (la ventana mira ~1 semana adelante).
--
-- tms_app: solo SELECT (las Lambdas leen; la carga va por migración).
--
-- Aplicar con: node --env-file=.env.local scripts/run-migration.mjs sql/83_feriados.sql [--execute]
-- Deshacer con: sql/83_feriados_rollback.sql
-- Estándar OLTP INTELIX (sql/README.md). Aurora PostgreSQL. Idempotente.
-- ============================================================================

begin;

create table if not exists tbl_holidays (
  id               uuid        not null default gen_random_uuid(),
  organization_id  uuid        not null,
  country_id       uuid        not null,
  holiday_date     date        not null,
  name             text        not null,
  kind             text        not null default 'oficial',
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint pk_holidays primary key (id),
  constraint fk_holidays_organization_id foreign key (organization_id) references tbl_organizations (id),
  constraint fk_holidays_country_id foreign key (country_id) references tbl_countries (id),
  constraint uq_holidays_country_id_holiday_date unique (country_id, holiday_date),
  constraint ck_holidays_kind check (kind in ('oficial', 'cierre_operacion'))
);

comment on table tbl_holidays is
  'Dias no laborables por pais (sin domingos, que los maneja el codigo). Compartida: OMS la usa para el dia de liberacion y Planificacion para su ventana; cada modulo hace su propio calculo.';
comment on column tbl_holidays.holiday_date is 'Dia en que de verdad no se trabaja (si el feriado se corre, la fecha corrida).';
comment on column tbl_holidays.kind is 'oficial = feriado de ley; cierre_operacion = dia propio de OLO sin operacion. Cada modulo decide que tipos salta.';

drop trigger if exists trg_holidays_updated on tbl_holidays;
create trigger trg_holidays_updated before update on tbl_holidays
  for each row execute function set_updated_at();

-- Feriados de pago obligatorio de Costa Rica, 2026 y 2027.
insert into tbl_holidays (organization_id, country_id, holiday_date, name, kind)
select c.organization_id, c.id, v.holiday_date, v.name, 'oficial'
from (values
  (date '2026-01-01', 'Año Nuevo'),
  (date '2026-04-02', 'Jueves Santo'),
  (date '2026-04-03', 'Viernes Santo'),
  (date '2026-04-11', 'Día de Juan Santamaría'),
  (date '2026-05-01', 'Día Internacional del Trabajo'),
  (date '2026-07-25', 'Anexión del Partido de Nicoya'),
  (date '2026-08-15', 'Día de la Madre'),
  (date '2026-09-15', 'Día de la Independencia'),
  (date '2026-12-25', 'Navidad'),
  (date '2027-01-01', 'Año Nuevo'),
  (date '2027-03-25', 'Jueves Santo'),
  (date '2027-03-26', 'Viernes Santo'),
  (date '2027-04-11', 'Día de Juan Santamaría'),
  (date '2027-05-01', 'Día Internacional del Trabajo'),
  (date '2027-07-25', 'Anexión del Partido de Nicoya'),
  (date '2027-08-15', 'Día de la Madre'),
  (date '2027-09-15', 'Día de la Independencia'),
  (date '2027-12-25', 'Navidad')
) as v (holiday_date, name)
join tbl_countries c on c.code = 'CR'
on conflict (country_id, holiday_date) do nothing;

-- Auditoría (sql/README.md): quién cambia un feriado cambia qué día se libera.
-- Después de la carga inicial, para no llenar audit.tbl_events con las 18 filas de la migración.
insert into audit.tbl_tracked_tables (table_name, module_key, id_column, masked_columns)
values ('tbl_holidays', 'feriados', 'id', '{}')  -- compartida: como 'zonas' o 'paises', no de un módulo
on conflict (table_name) do nothing;
drop trigger if exists trg_holidays_audit_row_change on tbl_holidays;
create trigger trg_holidays_audit_row_change after insert or update or delete on public.tbl_holidays
  for each row execute function audit.capture_row_change();

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'tms_app') then
    grant select on public.tbl_holidays to tms_app;
  else
    raise notice 'tms_app no existe: se omite el GRANT (correr sql/18 primero)';
  end if;
end;
$$;

-- Validación.
do $$
declare
  n integer;
begin
  if to_regclass('public.tbl_holidays') is null then
    raise exception '83: tbl_holidays no quedo creada';
  end if;
  select count(*) into n
  from tbl_holidays h join tbl_countries c on c.id = h.country_id
  where c.code = 'CR' and h.kind = 'oficial' and h.holiday_date between date '2026-01-01' and date '2027-12-31';
  if n <> 18 then
    raise exception '83: se esperaban 18 feriados oficiales de CR 2026-2027 y hay %', n;
  end if;
end;
$$;

commit;
