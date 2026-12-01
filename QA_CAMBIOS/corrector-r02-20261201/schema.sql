--
-- PostgreSQL database dump
--

-- Dumped from database version 17.5 (Debian 17.5-1.pgdg110+1)
-- Dumped by pg_dump version 17.5 (Debian 17.5-1.pgdg110+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: audit; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA audit;


--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--

-- *not* creating schema, since initdb creates it


--
-- Name: tiger; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA tiger;


--
-- Name: tiger_data; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA tiger_data;


--
-- Name: topology; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA topology;


--
-- Name: SCHEMA topology; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA topology IS 'PostGIS Topology schema';


--
-- Name: pg_trgm; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;


--
-- Name: EXTENSION pg_trgm; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION pg_trgm IS 'text similarity measurement and index searching based on trigrams';


--
-- Name: postgis; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA public;


--
-- Name: EXTENSION postgis; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION postgis IS 'PostGIS geometry and geography spatial types and functions';


--
-- Name: costo_fijo_categoria; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.costo_fijo_categoria AS ENUM (
    'conductor',
    'ayudante',
    'otros'
);


--
-- Name: frecuencia_tipo; Type: TYPE; Schema: public; Owner: -
--

CREATE TYPE public.frecuencia_tipo AS ENUM (
    'km',
    'year',
    'month'
);


--
-- Name: capture_row_change(); Type: FUNCTION; Schema: audit; Owner: -
--

CREATE FUNCTION audit.capture_row_change() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog', 'public'
    AS $$
declare
  cfg      audit.tbl_tracked_tables;
  actor    jsonb := nullif(current_setting('tms.audit_actor', true), '')::jsonb;
  old_row  jsonb;
  new_row  jsonb;
  diff     jsonb;
  masked   text[];
  v_app_user uuid;
  v_role     text;
begin
  select * into cfg from audit.tbl_tracked_tables where table_name = tg_table_name;
  masked := coalesce(cfg.masked_columns, '{}');
  if tg_op <> 'INSERT' then old_row := to_jsonb(old); end if;
  if tg_op <> 'DELETE' then new_row := to_jsonb(new); end if;

  if tg_op = 'UPDATE' then
    select jsonb_object_agg(k, case when k = any(masked) then '["[oculto]", "[oculto]"]'::jsonb
                                    else jsonb_build_array(old_row -> k, new_row -> k) end)
      into diff
      from jsonb_object_keys(new_row) as k
     where (old_row -> k) is distinct from (new_row -> k) and k <> 'updated_at';
    if diff is null then
      return null;
    end if;
  end if;

  if actor ->> 'auth_user_id' is not null then
    select au.id, r.name into v_app_user, v_role
      from public.tbl_app_users au left join public.tbl_roles r on r.id = au.role_id
     where au.auth_user_id = (actor ->> 'auth_user_id')::uuid;
  end if;

  insert into audit.tbl_events (actor_type, auth_user_id, app_user_id, actor_email, role_name, source, action,
                                module_key, entity_table, entity_id, changes, before, after,
                                request_id, ip, user_agent)
  values (coalesce(actor ->> 'type', 'system'),
          (actor ->> 'auth_user_id')::uuid, v_app_user, actor ->> 'email', v_role,
          coalesce(actor ->> 'source', 'db:' || coalesce(nullif(current_setting('application_name', true), ''),
                                                         session_user::text)),
          case tg_op when 'INSERT' then 'create' when 'UPDATE' then 'update' else 'delete' end,
          cfg.module_key, regexp_replace(tg_table_name, '^tbl_', ''),
          coalesce(new_row, old_row) ->> coalesce(cfg.id_column, 'id'),
          diff,
          case when tg_op = 'DELETE' then old_row - masked end,
          case when tg_op = 'INSERT' then new_row - masked end,
          actor ->> 'request_id', actor ->> 'ip', actor ->> 'user_agent');
  return null;
end $$;


--
-- Name: ensure_partitions(integer, date); Type: FUNCTION; Schema: audit; Owner: -
--

CREATE FUNCTION audit.ensure_partitions(months_ahead integer DEFAULT 3, from_month date DEFAULT NULL::date) RETURNS integer
    LANGUAGE plpgsql
    AS $$
declare
  first_month date := date_trunc('month', coalesce(from_month, current_date))::date;
  month_start date;
  part text;
  created int := 0;
begin
  for i in 0..months_ahead loop
    month_start := (first_month + make_interval(months => i))::date;
    part := 'tbl_events_' || to_char(month_start, 'YYYY_MM');
    if to_regclass('audit.' || part) is null then
      execute format('create table audit.%I partition of audit.tbl_events for values from (%L) to (%L)',
                     part, month_start, (month_start + interval '1 month')::date);
      execute format('create trigger %I before truncate on audit.%I '
                     'for each statement execute function audit.forbid_change()',
                     'trg_events_' || to_char(month_start, 'YYYY_MM') || '_no_truncate', part);
      created := created + 1;
    end if;
  end loop;
  return created;
end $$;


--
-- Name: forbid_change(); Type: FUNCTION; Schema: audit; Owner: -
--

CREATE FUNCTION audit.forbid_change() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  raise exception 'audit.events es de solo inserción: no se modifica ni se borra';
end $$;


--
-- Name: addresses_reassign_point(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.addresses_reassign_point() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  perform assign_zones_by_map(new.country_id, new.id);
  return null;
end
$$;


--
-- Name: assign_return_collection_v2(uuid, uuid, uuid, uuid, uuid, uuid); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.assign_return_collection_v2(p_org uuid, p_request uuid, p_trip uuid, p_stop uuid, p_actor uuid, p_operation uuid) RETURNS uuid
    LANGUAGE plpgsql
    AS $$ declare c record;t record;s record;b record;v_snapshot jsonb;begin
 perform id from public.tbl_plan_trips where id=p_trip for update;
 v_snapshot:=public.lock_return_collection_request_v2(p_org,p_request,p_actor);
 select * into b from public.tbl_return_collection_allocations where id=p_operation;
 if found then
  if b.request_id<>p_request or b.planned_snapshot->>'plan_trip_id'<>p_trip::text or b.planned_snapshot->>'plan_stop_id'<>p_stop::text then
   raise exception 'Operacion reutilizada con otro contenido' using errcode='23514';end if;
  return b.id;
 end if;
 select * into c from public.vw_return_collection_candidates where request_id=p_request and organization_id=p_org;
 if not found then raise exception 'Solicitud no elegible o ya reservada' using errcode='23514';end if;
 select pt.*,pl.organization_id,pl.customer_id,pl.warehouse_id,pl.country_id,pl.status as plan_status
 into t from public.tbl_plan_trips pt join public.tbl_route_plans pl on pl.id=pt.plan_id where pt.id=p_trip;
 select * into s from public.tbl_plan_stops where id=p_stop and trip_id=p_trip for update;
 if t.id is null or s.id is null or t.organization_id<>p_org or t.customer_id<>c.customer_id or t.warehouse_id<>c.warehouse_id
 or t.country_id<>c.country_id or t.status<>'pending' or t.plan_status not in ('draft','confirmed')
 or t.vehicle_id is null or s.stop_type<>'collection' or s.order_id<>c.order_id or s.return_id is not null
 or exists(select 1 from public.tbl_routes where plan_trip_id=p_trip) then
  raise exception 'Viaje o parada incompatible/no modificable' using errcode='23514';end if;
 insert into public.tbl_return_collection_events values(p_operation,p_request,null,'planning.assigned',
 jsonb_build_object('plan_trip_id',p_trip,'plan_stop_id',p_stop,'items',c.items,'service_minutes',5),p_actor,now(),now());
 insert into public.tbl_return_collection_allocations(id,request_id,plan_trip_id,plan_stop_id,planned_snapshot)
 values(p_operation,p_request,p_trip,p_stop,jsonb_build_object('plan_trip_id',p_trip,'plan_stop_id',p_stop,'origin',v_snapshot,'items',c.items));
 insert into public.tbl_return_collection_assignments(id,allocation_id,request_item_id,attempt_id,quantity,event_id)
 select gen_random_uuid(),p_operation,(item->>'request_item_id')::uuid,gen_random_uuid(),(item->>'quantity')::int,p_operation
 from jsonb_array_elements(c.items) item;
 update public.tbl_plan_stops set weight=c.weight_kg,volume=c.volume_m3,
 latitude=(v_snapshot->>'latitude')::numeric,longitude=(v_snapshot->>'longitude')::numeric where id=p_stop;
 perform public.check_return_collection_capacity_v2(p_trip);
 return p_operation;
end $$;


--
-- Name: assign_zones_by_map(uuid, uuid); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.assign_zones_by_map(p_country_id uuid, p_address_id uuid DEFAULT NULL::uuid) RETURNS integer
    LANGUAGE plpgsql
    AS $$
declare
  changed integer;
  previous text := coalesce(current_setting('tms.zone_source_explicit', true), 'off');
begin
  perform set_config('tms.zone_source_explicit', 'on', true);
  with target as (
    select dp.id, zone_for_point(a.country_id, a.latitude, a.longitude) as zone_id
    from tbl_delivery_points dp
    join tbl_addresses a on a.id = dp.address_id
    where dp.zone_source = 'map' and a.country_id = p_country_id
      and (p_address_id is null or a.id = p_address_id)
  )
  update tbl_delivery_points dp set zone_id = t.zone_id, updated_at = now()
  from target t
  where dp.id = t.id and dp.zone_id is distinct from t.zone_id;
  get diagnostics changed = row_count;
  perform set_config('tms.zone_source_explicit', previous, true);
  return changed;
end
$$;


--
-- Name: bind_return_collection_v2(uuid, uuid, uuid, uuid, uuid, uuid); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.bind_return_collection_v2(p_org uuid, p_trip uuid, p_stop uuid, p_route uuid, p_guide uuid, p_actor uuid) RETURNS uuid
    LANGUAGE plpgsql
    AS $$ declare a record;v_snapshot jsonb;begin
 perform id from public.tbl_plan_trips where id=p_trip for update;
 perform id from public.tbl_routes where id=p_route and organization_id=p_org for update;
 select * into a from public.tbl_return_collection_allocations where plan_stop_id=p_stop;
 if not found then
  if exists(select 1 from public.tbl_plan_stops where id=p_stop and trip_id=p_trip
   and stop_type='collection' and return_id is null) then
   raise exception 'Recolecta nueva sin asignacion completa' using errcode='23514';end if;
  return null;
 end if;
 v_snapshot:=public.lock_return_collection_request_v2(p_org,a.request_id,p_actor);
 select * into a from public.tbl_return_collection_allocations where id=a.id for update;
 if a.route_id is not null then
  if a.route_id<>p_route or a.dispatch_guide_id<>p_guide then raise exception 'Vinculo de ejecucion ya fijado' using errcode='23514';end if;
  return a.id;
 end if;
 if a.state<>'planned' or a.plan_trip_id<>p_trip or not exists(select 1 from public.tbl_dispatch_guides g
 join public.tbl_routes r on r.id=g.route_id where g.id=p_guide and g.route_id=p_route and r.plan_trip_id=p_trip
 and r.organization_id=p_org and g.organization_id=p_org and g.stop_type='collection'
 and g.order_id=(select order_id from public.tbl_return_request_origins where request_id=a.request_id)) then
  raise exception 'Guia incompatible con asignacion' using errcode='23514';end if;
 update public.tbl_return_collection_allocations set route_id=p_route,dispatch_guide_id=p_guide,state='executing' where id=a.id;
 return a.id;
end $$;


--
-- Name: cancel_return_collection_v2(uuid, uuid, uuid, uuid, text); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.cancel_return_collection_v2(p_org uuid, p_allocation uuid, p_actor uuid, p_operation uuid, p_reason text) RETURNS uuid
    LANGUAGE plpgsql
    AS $$ declare a record;e record;v_payload jsonb;v_stop uuid;begin
 select * into a from public.tbl_return_collection_allocations where id=p_allocation;
 if not found then raise exception 'Asignacion inexistente' using errcode='23514';end if;
 if a.plan_trip_id is not null then perform id from public.tbl_plan_trips where id=a.plan_trip_id for update;end if;
 perform public.lock_return_collection_request_v2(p_org,a.request_id,p_actor);
 select * into a from public.tbl_return_collection_allocations where id=p_allocation for update;
 v_payload:=jsonb_build_object('allocation_id',p_allocation,'reason',p_reason);
 select * into e from public.tbl_return_collection_events where id=p_operation;
 if found then
  if e.request_id<>a.request_id or e.event_type<>'planning.cancelled' or e.payload<>v_payload then
   raise exception 'Operacion reutilizada' using errcode='23514';end if;return p_allocation;
 end if;
 if a.state<>'planned' or nullif(btrim(p_reason),'') is null or length(p_reason)>1000 then
  raise exception 'Solo se cancela una asignacion futura con causa' using errcode='23514';end if;
 insert into public.tbl_return_collection_events values(p_operation,a.request_id,a.id,'planning.cancelled',v_payload,p_actor,now(),now());
 v_stop:=a.plan_stop_id;
 update public.tbl_return_collection_allocations set state='cancelled',plan_stop_id=null,plan_trip_id=null where id=a.id;
 delete from public.tbl_plan_stops where id=v_stop and stop_type='collection' and return_id is null;
 return a.id;
end $$;


--
-- Name: check_return_collection_capacity_v2(uuid); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.check_return_collection_capacity_v2(p_trip uuid) RETURNS void
    LANGUAGE plpgsql
    AS $$
declare v_weight numeric;v_volume numeric;v_max_w numeric;v_max_v numeric;s record;begin
 select vehicle_capacity_weight*0.85,vehicle_capacity_volume*0.95 into v_max_w,v_max_v
 from public.tbl_plan_trips where id=p_trip;
 if v_max_w is null or v_max_v is null or v_max_w<=0 or v_max_v<=0
 or v_max_w::text in ('NaN','Infinity') or v_max_v::text in ('NaN','Infinity') then
  raise exception 'Capacidad del vehiculo incompleta' using errcode='23514';end if;
 if exists(select 1 from public.tbl_plan_stops where trip_id=p_trip and not coalesce(es_cliente_retira,false)
 and (weight is null or volume is null or weight<0 or volume<0 or weight::text in ('NaN','Infinity') or volume::text in ('NaN','Infinity'))) then
  raise exception 'Magnitudes de parada incompletas' using errcode='23514';end if;
 select coalesce(sum(weight),0),coalesce(sum(volume),0) into v_weight,v_volume from public.tbl_plan_stops
 where trip_id=p_trip and stop_type='delivery' and not coalesce(es_cliente_retira,false);
 if v_weight>v_max_w or v_volume>v_max_v then raise exception 'Carga inicial excede capacidad' using errcode='23514';end if;
 for s in select * from public.tbl_plan_stops where trip_id=p_trip and not coalesce(es_cliente_retira,false) order by stop_order,id loop
  if s.stop_type='delivery' then v_weight:=v_weight-s.weight;v_volume:=v_volume-s.volume;
  else v_weight:=v_weight+s.weight;v_volume:=v_volume+s.volume;end if;
  if v_weight>v_max_w or v_volume>v_max_v then raise exception 'Recolecta excede capacidad del viaje' using errcode='23514';end if;
 end loop;
end $$;


--
-- Name: check_return_collection_complete_77(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.check_return_collection_complete_77() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ begin
 if exists(select 1 from public.tbl_return_collection_allocations where id=NEW.id and state in ('planned','executing'))
 and (not exists(select 1 from public.tbl_return_collection_assignments where allocation_id=NEW.id)
 or exists(select 1 from public.vw_return_collection_item_balances where request_id=NEW.request_id and remaining<>0)) then
  raise exception 'La asignacion debe reservar toda la solicitud pendiente' using errcode='23514';end if;
 return NEW;
end $$;


--
-- Name: check_return_incident_resolution_75(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.check_return_incident_resolution_75() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
 if not exists (select 1 from public.tbl_returns r
    where r.id=NEW.return_id and r.organization_id=NEW.organization_id
      and row(r.status,r.received_quantity,r.received_condition)
        is not distinct from row(NEW.resulting_status,NEW.resulting_received_quantity,NEW.resulting_received_condition)) then
  raise exception 'Una resolucion debe dejar la devolucion con el estado, cantidad y condicion registrados' using errcode='23514';
 end if;
 return NEW;
end;
$$;


--
-- Name: check_return_incident_review_70(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.check_return_incident_review_70() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
 if not exists (select 1 from public.tbl_returns r
    where r.id=NEW.return_id and r.organization_id=NEW.organization_id and r.status='in_review') then
  raise exception 'Una novedad debe dejar su devolucion en revision' using errcode='23514';
 end if;
 return NEW;
end;
$$;


--
-- Name: close_return_collection_pickup_77(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.close_return_collection_pickup_77() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ begin
 update public.tbl_return_collection_allocations b set state='pickup_closed'
 where b.id=(select allocation_id from public.tbl_return_collection_assignments where attempt_id=NEW.attempt_id)
 and b.state='executing' and not exists(select 1 from public.tbl_return_collection_assignments a
 left join public.tbl_return_collection_results r on r.attempt_id=a.attempt_id where a.allocation_id=b.id and r.attempt_id is null);
 return NEW;
end $$;


--
-- Name: delivery_points_zone_source(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.delivery_points_zone_source() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
declare
  addr record;
begin
  if coalesce(current_setting('tms.zone_source_explicit', true), 'off') = 'on' then
    return new;
  end if;
  if tg_op = 'INSERT' then
    if new.zone_id is not null and new.zone_source = 'map' then
      new.zone_source := 'manual';
    end if;
  elsif new.zone_source is distinct from old.zone_source then
    null;  -- cambio explícito de origen: se respeta
  elsif new.zone_id is distinct from old.zone_id then
    new.zone_source := 'manual';
  end if;
  if new.zone_source = 'map' then
    select country_id, latitude, longitude into addr from tbl_addresses where id = new.address_id;
    new.zone_id := case when found then zone_for_point(addr.country_id, addr.latitude, addr.longitude) end;
  end if;
  return new;
end
$$;


--
-- Name: fn_orders_set_tms_zone(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_orders_set_tms_zone() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  new.tms_zone_id := public.fn_zona_tms(new.delivery_latitude, new.delivery_longitude, new.warehouse_id);
  return new;
end $$;


--
-- Name: fn_zona_tms(numeric, numeric, uuid); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.fn_zona_tms(p_lat numeric, p_lng numeric, p_warehouse_id uuid) RETURNS uuid
    LANGUAGE sql STABLE
    AS $$
  select z.id
  from public.tbl_zones z
  join public.tbl_warehouses w on w.country_id = z.country_id
  where w.id = p_warehouse_id
    and z.geofence is not null
    and p_lat is not null and p_lng is not null
    and ST_Covers(ST_GeomFromGeoJSON(z.geofence::text),
                  ST_SetSRID(ST_MakePoint(p_lng::float8, p_lat::float8), 4326))
  order by ST_Area(ST_GeomFromGeoJSON(z.geofence::text)), z.code
  limit 1
$$;


--
-- Name: guard_return_collection_allocation_77(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_collection_allocation_77() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ begin
 if TG_OP='DELETE' then raise exception 'No se elimina una asignacion' using errcode='23514';end if;
 if TG_OP='INSERT' and not exists(select 1 from public.tbl_return_collection_events e
 where e.id=NEW.id and e.request_id=NEW.request_id and e.event_type='planning.assigned'
 and e.payload->>'plan_trip_id'=NEW.plan_trip_id::text and e.payload->>'plan_stop_id'=NEW.plan_stop_id::text) then
  raise exception 'Asignacion sin hecho de planificacion compatible' using errcode='23514';end if;
 if TG_OP='UPDATE' then
  if row(NEW.id,NEW.request_id,NEW.planned_snapshot,NEW.created_at) is distinct from
     row(OLD.id,OLD.request_id,OLD.planned_snapshot,OLD.created_at) then
   raise exception 'Identidad planificada inmutable' using errcode='23514';end if;
  if not ((OLD.state='planned' and NEW.state in ('executing','cancelled')) or
          (OLD.state='executing' and NEW.state='pickup_closed')) then
   raise exception 'Transicion de asignacion invalida' using errcode='23514';end if;
  if OLD.route_id is not null and row(NEW.route_id,NEW.dispatch_guide_id) is distinct from row(OLD.route_id,OLD.dispatch_guide_id) then
   raise exception 'La ejecucion solo se vincula una vez' using errcode='23514';end if;
  if NEW.state<>'cancelled' and row(NEW.plan_trip_id,NEW.plan_stop_id) is distinct from row(OLD.plan_trip_id,OLD.plan_stop_id) then
   raise exception 'El plan no se cambia sobre una asignacion existente' using errcode='23514';end if;
 end if;
 if NEW.state='pickup_closed' and exists(select 1 from public.tbl_return_collection_assignments a
 left join public.tbl_return_collection_results r on r.attempt_id=a.attempt_id
 where a.allocation_id=NEW.id and r.attempt_id is null) then
  raise exception 'Quedan resultados pendientes' using errcode='23514';end if;
 return NEW;
end $$;


--
-- Name: guard_return_collection_assignment_77(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_collection_assignment_77() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
declare v_request uuid;v_state text;v_remaining bigint;begin
 if TG_OP<>'INSERT' then raise exception 'Asignaciones inmutables' using errcode='23514';end if;
 select request_id,state into v_request,v_state from public.tbl_return_collection_allocations where id=NEW.allocation_id for update;
 if v_state<>'planned' or NEW.event_id<>NEW.allocation_id or not exists(select 1 from public.tbl_return_request_items
 where id=NEW.request_item_id and request_id=v_request) then
  raise exception 'Asignacion incompatible con solicitud y plan' using errcode='23514';end if;
 select remaining into v_remaining from public.vw_return_collection_item_balances where request_item_id=NEW.request_item_id;
 if v_remaining is null or NEW.quantity>v_remaining then raise exception 'Saldo insuficiente' using errcode='23514';end if;
 return NEW;
end $$;


--
-- Name: guard_return_collection_event_77(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_collection_event_77() RETURNS trigger
    LANGUAGE plpgsql
    AS $$ begin
 if TG_OP<>'INSERT' then raise exception 'Historial de recolectas inmutable' using errcode='23514';end if;
 if not exists(select 1 from public.tbl_return_requests r join public.tbl_app_users u on u.organization_id=r.organization_id
 where r.id=NEW.request_id and u.id=NEW.actor_id) then
  raise exception 'Actor y solicitud incompatibles' using errcode='23514';end if;
 if NEW.causation_id is not null and not exists(select 1 from public.tbl_return_collection_events e
 where e.id=NEW.causation_id and e.request_id=NEW.request_id) then
  raise exception 'Causalidad de otra solicitud' using errcode='23514';end if;
 if NEW.event_type like 'tracking.%' and NEW.causation_id is null then
  raise exception 'Tracking requiere un hecho causal' using errcode='23514';end if;
 return NEW;
end $$;


--
-- Name: guard_return_collection_result_77(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_collection_result_77() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
declare v_assignment record;begin
 if TG_OP='DELETE' then raise exception 'No se elimina historial de ejecucion' using errcode='23514';end if;
 select a.* into v_assignment from public.vw_return_collection_assignments a
 where a.attempt_id=NEW.attempt_id for update of a;
 if TG_OP='INSERT' then
  if NEW.delivered_event_id is not null or NEW.return_id is not null then
   raise exception 'La entrega es un hecho posterior a la recogida' using errcode='23514';end if;
  if v_assignment.allocation_state<>'executing' or NEW.quantity>v_assignment.quantity then
   raise exception 'Resultado fuera de ejecucion o de saldo' using errcode='23514';end if;
  if not exists(select 1 from public.tbl_return_collection_events e where e.id=NEW.event_id
   and e.request_id=v_assignment.request_id and e.causation_id=v_assignment.event_id
   and e.event_type=case when NEW.quantity>0 then 'tracking.collected' else 'tracking.failed' end) then
   raise exception 'Resultado sin hecho causal de su intento' using errcode='23514';end if;
  if NEW.quantity>0 and (not exists(select 1 from public.tbl_tracking_evidences e
   join public.tbl_return_requests rq on rq.id=v_assignment.request_id and rq.organization_id=e.organization_id
   where e.id=NEW.photo_evidence_id and e.dispatch_guide_id=v_assignment.dispatch_guide_id and e.kind='photo_product')
   or not exists(select 1 from public.tbl_tracking_evidences e
   join public.tbl_return_requests rq on rq.id=v_assignment.request_id and rq.organization_id=e.organization_id
   where e.id=NEW.signature_evidence_id and e.dispatch_guide_id=v_assignment.dispatch_guide_id and e.kind='signature')) then
   raise exception 'La evidencia no pertenece a la parada/organizacion' using errcode='23514';end if;
 elsif row(NEW.attempt_id,NEW.event_id,NEW.quantity,NEW.photo_evidence_id,NEW.signature_evidence_id,NEW.accepted_at)
 is distinct from row(OLD.attempt_id,OLD.event_id,OLD.quantity,OLD.photo_evidence_id,OLD.signature_evidence_id,OLD.accepted_at)
 or OLD.delivered_event_id is not null then
  raise exception 'Resultado aceptado y entrega inmutables' using errcode='23514';
 end if;
 if TG_OP='UPDATE' and (NEW.quantity<=0 or NEW.delivered_event_id is null or NEW.return_id is null
 or not exists(select 1 from public.tbl_return_collection_events e where e.id=NEW.delivered_event_id
 and e.causation_id=OLD.event_id and e.event_type='tracking.delivered')) then
  raise exception 'Entrega sin resultado recogido causal' using errcode='23514';end if;
 if TG_OP='UPDATE' and not exists(select 1 from public.tbl_returns rt
 join public.tbl_return_requests rq on rq.id=v_assignment.request_id and rq.organization_id=rt.organization_id
 join public.tbl_return_request_items i on i.id=v_assignment.request_item_id and i.id=rt.request_item_id
  and i.order_item_id=rt.order_item_id
 join public.tbl_return_request_origins ro on ro.request_id=rq.id and ro.order_id=rt.order_id
 join public.tbl_tracking_evidences e on e.id=OLD.photo_evidence_id and e.storage_key=rt.photo_url
 where rt.id=NEW.return_id and rt.dispatch_guide_id=v_assignment.dispatch_guide_id
 and rt.quantity=OLD.quantity and rt.status='pending' and rt.return_type='recolecta') then
  raise exception 'La devolucion fisica no coincide con la recogida aceptada' using errcode='23514';end if;
 return NEW;
end $$;


--
-- Name: guard_return_incident_history_70(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_incident_history_70() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
declare original_status text; original_org uuid;
begin
 if TG_OP <> 'INSERT' then
  raise exception 'El historial de novedades es inmutable' using errcode='23514';
 end if;
 select coalesce(r.status,'pending'),r.organization_id into original_status,original_org
  from public.tbl_returns r where r.id=NEW.return_id for update;
 if original_org is distinct from NEW.organization_id or original_status is distinct from NEW.previous_status
    or original_status not in ('pending','approved','received','completed') then
  raise exception 'La novedad no corresponde al estado u organizacion de la devolucion' using errcode='23514';
 end if;
 if not exists (select 1 from public.tbl_app_users u where u.id=NEW.reported_by and u.organization_id=NEW.organization_id) then
  raise exception 'El autor de la novedad debe pertenecer a su organizacion' using errcode='23514';
 end if;
 return NEW;
end;
$$;


--
-- Name: guard_return_incident_resolution_75(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_incident_resolution_75() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
declare current_status text; current_org uuid; latest uuid; incident_org uuid; incident_return uuid;
begin
 if TG_OP <> 'INSERT' then
  raise exception 'El historial de resoluciones es inmutable' using errcode='23514';
 end if;
 select coalesce(r.status,'pending'),r.organization_id into current_status,current_org
  from public.tbl_returns r where r.id=NEW.return_id for update;
 if current_org is distinct from NEW.organization_id then
  raise exception 'La resolucion no corresponde a la organizacion de la devolucion' using errcode='23514';
 end if;
 if current_status <> 'in_review' then
  raise exception 'Solo una devolucion en revision puede resolverse' using errcode='23514';
 end if;
 select i.organization_id,i.return_id into incident_org,incident_return
  from public.tbl_return_incidents i where i.id=NEW.incident_id;
 if incident_org is distinct from NEW.organization_id or incident_return is distinct from NEW.return_id then
  raise exception 'La novedad no pertenece a la devolucion' using errcode='23514';
 end if;
 select i.id into latest from public.tbl_return_incidents i
  where i.return_id=NEW.return_id and i.organization_id=NEW.organization_id
  order by i.reported_at desc,i.id desc limit 1;
 if latest is distinct from NEW.incident_id then
  raise exception 'Solo se resuelve la ultima novedad de la devolucion' using errcode='23514';
 end if;
 if not exists (select 1 from public.tbl_app_users u where u.id=NEW.resolved_by and u.organization_id=NEW.organization_id) then
  raise exception 'Quien resuelve debe pertenecer a la organizacion' using errcode='23514';
 end if;
 NEW.resolved_in_transaction := txid_current();
 return NEW;
end;
$$;


--
-- Name: guard_return_leaves_review_75(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_leaves_review_75() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
 if OLD.status = 'in_review' and NEW.status is distinct from 'in_review' then
  if not exists (
   select 1 from public.tbl_return_incident_resolutions x
   where x.return_id=OLD.id and x.organization_id=OLD.organization_id and x.resulting_status=NEW.status
     and x.resolved_in_transaction=txid_current()
     and row(NEW.received_quantity,NEW.received_condition)
       is not distinct from row(x.resulting_received_quantity,x.resulting_received_condition)
     and x.incident_id = (select i.id from public.tbl_return_incidents i
          where i.return_id=OLD.id and i.organization_id=OLD.organization_id
          order by i.reported_at desc,i.id desc limit 1)
  ) then
   raise exception 'Una devolucion en revision solo sale resolviendo su novedad' using errcode='23514';
  end if;
 end if;
 return NEW;
end;
$$;


--
-- Name: guard_return_origin_76(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_origin_76() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  raise exception 'El origen operativo es historial inmutable' using errcode='23514';
end $$;


--
-- Name: guard_return_request_approval_mode_69(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_request_approval_mode_69() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  if NEW.approval_mode is distinct from OLD.approval_mode then
    raise exception 'El origen de aprobacion de la solicitud es inmutable' using errcode = '23514';
  end if;
  return NEW;
end;
$$;


--
-- Name: guard_return_request_decision_67(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_request_decision_67() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  if TG_OP = 'UPDATE' then
    if row(NEW.id, NEW.organization_id, NEW.customer_id, NEW.requested_by, NEW.request_number)
       is distinct from row(OLD.id, OLD.organization_id, OLD.customer_id, OLD.requested_by, OLD.request_number) then
      raise exception 'La identidad y el destino historico de la solicitud son inmutables' using errcode = '23514';
    end if;
    if OLD.status in ('aprobada', 'rechazada') and
       row(NEW.status, NEW.decided_by, NEW.decided_at, NEW.rejection_reason)
       is distinct from row(OLD.status, OLD.decided_by, OLD.decided_at, OLD.rejection_reason) then
      raise exception 'La decision comercial ya fue registrada' using errcode = '23514';
    end if;
  else
    if not exists (
      select 1 from public.tbl_customers c join public.tbl_app_users u
        on u.id = NEW.requested_by and u.organization_id = c.organization_id
      where c.id = NEW.customer_id and c.organization_id = NEW.organization_id
        and (u.customer_id = c.id or exists (
          select 1 from public.tbl_roles creator_role
          where creator_role.id = u.role_id
            and lower(btrim(creator_role.name)) in ('gerente','superadministrador','superusuario','administrador','admin')
        ))
    ) then
      raise exception 'Empresa o solicitante incompatibles con la organizacion/asignacion' using errcode = '23514';
    end if;
  end if;
  if NEW.decided_by is not null and not exists (
    select 1 from public.tbl_app_users u
    where u.id = NEW.decided_by and u.organization_id = NEW.organization_id
  ) then
    raise exception 'El decisor debe pertenecer a la organizacion de la solicitud' using errcode = '23514';
  end if;
  return NEW;
end;
$$;


--
-- Name: guard_return_request_link_67(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.guard_return_request_link_67() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  if TG_OP = 'UPDATE' and OLD.request_item_id is not null and
    row(NEW.request_item_id, NEW.organization_id, NEW.order_id, NEW.dispatch_guide_id, NEW.return_type)
    is distinct from row(OLD.request_item_id, OLD.organization_id, OLD.order_id, OLD.dispatch_guide_id, OLD.return_type) then
    raise exception 'La identidad operativa vinculada no puede reasignarse ni eliminarse' using errcode = '23514';
  end if;
  if NEW.request_item_id is not null and not exists (
    select 1 from public.tbl_return_request_items i
    join public.tbl_return_requests q on q.id = i.request_id
    join public.tbl_orders o on o.id = NEW.order_id and o.customer_id = q.customer_id
      and o.organization_id = q.organization_id
    join public.tbl_customers c on c.id = o.customer_id and c.organization_id = q.organization_id
    join public.tbl_dispatch_guides g on g.id = NEW.dispatch_guide_id and g.order_id = o.id
      and g.organization_id = q.organization_id
    join public.tbl_routes r on r.id = g.route_id and r.organization_id = q.organization_id
    where i.id = NEW.request_item_id and q.organization_id = NEW.organization_id
      and q.status = 'aprobada' and NEW.return_type = 'recolecta'
  ) then
    raise exception 'Recolecta sin solicitud aprobada o con relacion operativa incoherente' using errcode = '23514';
  end if;
  return NEW;
end;
$$;


--
-- Name: lock_return_collection_request_v2(uuid, uuid, uuid); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.lock_return_collection_request_v2(p_org uuid, p_request uuid, p_actor uuid) RETURNS jsonb
    LANGUAGE plpgsql
    AS $$ declare v_order uuid;v_snapshot jsonb;begin
 select o.order_id into v_order from public.tbl_return_request_origins o
 join public.tbl_return_requests r on r.id=o.request_id where r.id=p_request and r.organization_id=p_org;
 if v_order is null or not exists(select 1 from public.tbl_app_users where id=p_actor and organization_id=p_org) then
  raise exception 'Solicitud o actor fuera de organizacion' using errcode='23514';end if;
 perform id from public.tbl_orders where id=v_order and organization_id=p_org for update;
 perform id from public.tbl_return_requests where id=p_request and organization_id=p_org for update;
 perform id from public.tbl_return_request_items where request_id=p_request order by id for update;
 select snapshot into v_snapshot from public.tbl_return_request_origins where request_id=p_request;
 return v_snapshot;
end $$;


--
-- Name: record_return_collection_evaluation_v2(uuid, uuid, uuid, uuid, text, text); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.record_return_collection_evaluation_v2(p_org uuid, p_request uuid, p_actor uuid, p_operation uuid, p_outcome text, p_reason text) RETURNS uuid
    LANGUAGE plpgsql
    AS $$ declare e record;v_payload jsonb;begin
 perform public.lock_return_collection_request_v2(p_org,p_request,p_actor);
 if p_outcome not in ('planning.no_candidate','planning.failed') or nullif(btrim(p_reason),'') is null or length(p_reason)>1000 then
  raise exception 'Resultado o causa invalidos' using errcode='23514';end if;
 if not exists(select 1 from public.tbl_return_requests where id=p_request and status='aprobada' and collection_contract_version=2) then
  raise exception 'Solicitud fuera del contrato directo' using errcode='23514';end if;
 v_payload:=jsonb_build_object('reason',p_reason);
 select * into e from public.tbl_return_collection_events where id=p_operation;
 if found then
  if e.request_id<>p_request or e.event_type<>p_outcome or e.payload<>v_payload then
   raise exception 'Operacion reutilizada' using errcode='23514';end if;return e.id;
 end if;
 insert into public.tbl_return_collection_events values(p_operation,p_request,null,p_outcome,v_payload,p_actor,now(),now());
 return p_operation;
end $$;


--
-- Name: return_balance_76(uuid, uuid); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.return_balance_76(p_org uuid, p_order uuid) RETURNS TABLE(id uuid, line_number integer, product_code text, product_name text, presentation text, quantity bigint, remaining bigint)
    LANGUAGE sql STABLE
    AS $$
 select i.id,i.line_number,i.product_code::text,i.product_name::text,i.presentation::text,
        greatest(0, i.quantity-coalesce(i.quantity_cancelled,0))::bigint,
        greatest(0, i.quantity-coalesce(i.quantity_cancelled,0))::bigint
        - coalesce((select sum(ri.quantity) from public.tbl_return_request_items ri
          join public.tbl_return_requests rq on rq.id=ri.request_id
          join public.tbl_return_request_origins ro on ro.request_id=rq.id and ro.order_id=i.order_id
          where ri.order_item_id=i.id and rq.organization_id=p_org and rq.status<>'rechazada'),0)::bigint
        - coalesce((select sum(rt.quantity) from public.tbl_returns rt
          where rt.order_id=i.order_id and rt.organization_id=p_org
          and (rt.order_item_id=i.id or (rt.order_item_id is null and
            (rt.product_code=i.product_code or (nullif(btrim(rt.product_code),'') is null
              and rt.product_name=i.product_name))))
          and not exists (select 1 from public.tbl_return_request_items ri
            join public.tbl_return_requests rq on rq.id=ri.request_id
            join public.tbl_return_request_origins ro on ro.request_id=rq.id
            where ri.id=rt.request_item_id and ro.order_id=i.order_id and rq.status<>'rechazada')
        ),0)::bigint
 from public.tbl_order_items i join public.tbl_orders o on o.id=i.order_id
 where o.id=p_order and o.organization_id=p_org;
$$;


--
-- Name: set_updated_at(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.set_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  new.updated_at = now();
  return new;
end $$;


--
-- Name: tarifas_forbid_change(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.tarifas_forbid_change() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  raise exception 'tarifas_audit_log es de solo inserción: no se modifica ni se borra';
end $$;


--
-- Name: zone_for_point(uuid, numeric, numeric); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.zone_for_point(p_country_id uuid, p_latitude numeric, p_longitude numeric) RETURNS uuid
    LANGUAGE sql STABLE
    AS $$
  select z.id
  from tbl_zones z
  cross join lateral (select ST_SetSRID(ST_GeomFromGeoJSON(z.geofence::text), 4326) as geom) g
  where p_latitude is not null and p_longitude is not null
    and z.country_id = p_country_id and z.status = 'active' and z.geofence is not null
    and ST_Covers(g.geom, ST_SetSRID(ST_MakePoint(p_longitude::float8, p_latitude::float8), 4326))
  order by ST_Area(g.geom), z.code
  limit 1
$$;


--
-- Name: zones_reassign_points(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.zones_reassign_points() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
begin
  if tg_op in ('UPDATE', 'DELETE') then
    perform assign_zones_by_map(old.country_id);
  end if;
  if tg_op in ('INSERT', 'UPDATE') and (tg_op = 'INSERT' or new.country_id is distinct from old.country_id) then
    perform assign_zones_by_map(new.country_id);
  end if;
  return null;
end
$$;


--
-- Name: seq_events_id; Type: SEQUENCE; Schema: audit; Owner: -
--

CREATE SEQUENCE audit.seq_events_id
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


SET default_tablespace = '';

--
-- Name: tbl_events; Type: TABLE; Schema: audit; Owner: -
--

CREATE TABLE audit.tbl_events (
    id bigint DEFAULT nextval('audit.seq_events_id'::regclass) NOT NULL,
    occurred_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    actor_type text NOT NULL,
    auth_user_id uuid,
    app_user_id uuid,
    actor_email text,
    role_name text,
    source text NOT NULL,
    action text NOT NULL,
    module_key text,
    entity_table text,
    entity_id text,
    changes jsonb,
    before jsonb,
    after jsonb,
    request_id text,
    ip text,
    user_agent text,
    metadata jsonb,
    CONSTRAINT ck_events_actor_type CHECK ((actor_type = ANY (ARRAY['user'::text, 'system'::text, 'anonymous'::text])))
)
PARTITION BY RANGE (occurred_at);


SET default_table_access_method = heap;

--
-- Name: tbl_events_default; Type: TABLE; Schema: audit; Owner: -
--

CREATE TABLE audit.tbl_events_default (
    id bigint DEFAULT nextval('audit.seq_events_id'::regclass) NOT NULL,
    occurred_at timestamp with time zone DEFAULT clock_timestamp() NOT NULL,
    actor_type text NOT NULL,
    auth_user_id uuid,
    app_user_id uuid,
    actor_email text,
    role_name text,
    source text NOT NULL,
    action text NOT NULL,
    module_key text,
    entity_table text,
    entity_id text,
    changes jsonb,
    before jsonb,
    after jsonb,
    request_id text,
    ip text,
    user_agent text,
    metadata jsonb,
    CONSTRAINT ck_events_actor_type CHECK ((actor_type = ANY (ARRAY['user'::text, 'system'::text, 'anonymous'::text])))
);


--
-- Name: tbl_tracked_tables; Type: TABLE; Schema: audit; Owner: -
--

CREATE TABLE audit.tbl_tracked_tables (
    table_name text NOT NULL,
    module_key text,
    id_column text DEFAULT 'id'::text NOT NULL,
    masked_columns text[] DEFAULT '{}'::text[] NOT NULL
);


--
-- Name: tbl_costos_fijos; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_costos_fijos (
    id bigint NOT NULL,
    categoria public.costo_fijo_categoria NOT NULL,
    concepto text NOT NULL,
    monto numeric(14,2) NOT NULL,
    orden smallint DEFAULT 0 NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_costos_fijos_monto CHECK ((monto >= (0)::numeric))
);


--
-- Name: seq_costos_fijos_id; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.seq_costos_fijos_id
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: seq_costos_fijos_id; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.seq_costos_fijos_id OWNED BY public.tbl_costos_fijos.id;


--
-- Name: tbl_costos_variables; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_costos_variables (
    id bigint NOT NULL,
    componente text NOT NULL,
    frecuencia public.frecuencia_tipo NOT NULL,
    cantidad text,
    freq_t1 numeric(12,2) NOT NULL,
    costo_t1 numeric(14,2) NOT NULL,
    freq_t3 numeric(12,2) NOT NULL,
    costo_t3 numeric(14,2) NOT NULL,
    freq_t5 numeric(12,2) NOT NULL,
    costo_t5 numeric(14,2) NOT NULL,
    orden smallint DEFAULT 0 NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_costos_variables_costo_t1 CHECK ((costo_t1 >= (0)::numeric)),
    CONSTRAINT ck_costos_variables_costo_t3 CHECK ((costo_t3 >= (0)::numeric)),
    CONSTRAINT ck_costos_variables_costo_t5 CHECK ((costo_t5 >= (0)::numeric)),
    CONSTRAINT ck_costos_variables_freq_t1 CHECK ((freq_t1 > (0)::numeric)),
    CONSTRAINT ck_costos_variables_freq_t3 CHECK ((freq_t3 > (0)::numeric)),
    CONSTRAINT ck_costos_variables_freq_t5 CHECK ((freq_t5 > (0)::numeric))
);


--
-- Name: seq_costos_variables_id; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.seq_costos_variables_id
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: seq_costos_variables_id; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.seq_costos_variables_id OWNED BY public.tbl_costos_variables.id;


--
-- Name: tbl_tracking_positions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_positions (
    id bigint NOT NULL,
    organization_id uuid NOT NULL,
    route_id uuid NOT NULL,
    vehicle_id uuid,
    driver_id uuid,
    device_id text,
    client_id uuid NOT NULL,
    latitude numeric(10,8) NOT NULL,
    longitude numeric(11,8) NOT NULL,
    accuracy_m numeric,
    speed_mps numeric,
    heading_deg numeric,
    battery_pct smallint,
    is_mock boolean DEFAULT false NOT NULL,
    recorded_at timestamp with time zone NOT NULL,
    received_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_tracking_positions_battery_pct CHECK (((battery_pct IS NULL) OR ((battery_pct >= 0) AND (battery_pct <= 100)))),
    CONSTRAINT ck_tracking_positions_heading_deg CHECK (((heading_deg IS NULL) OR ((heading_deg >= (0)::numeric) AND (heading_deg <= (360)::numeric)))),
    CONSTRAINT ck_tracking_positions_latitude CHECK (((latitude >= ('-90'::integer)::numeric) AND (latitude <= (90)::numeric))),
    CONSTRAINT ck_tracking_positions_longitude CHECK (((longitude >= ('-180'::integer)::numeric) AND (longitude <= (180)::numeric))),
    CONSTRAINT ck_tracking_positions_speed_mps CHECK (((speed_mps IS NULL) OR ((speed_mps >= (0)::numeric) AND (speed_mps <= (90)::numeric))))
);


--
-- Name: seq_tracking_positions_id; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.tbl_tracking_positions ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.seq_tracking_positions_id
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: sim_expedicionescabecera; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sim_expedicionescabecera (
    "IDALMACEN" text NOT NULL,
    "IDCOMPANIA" text NOT NULL,
    "IDSUCURSAL" text NOT NULL,
    "IDEXPEDICION" text NOT NULL,
    "TPEXPE" text,
    "IDCLIENTE" text,
    "IDCLIENTEPROPIETARIO" text,
    "MUELLEEXPEDICION" text,
    "IDUNIDADTRANSPORTE" text,
    "CLASIFICACION1" text,
    "CLASIFICACION2" text,
    "CLASIFICACION3" text,
    "CLASIFICACION4" text,
    "FECHAEXPEDICION" timestamp with time zone,
    "FECHAEXPEDICIONPLANIFICADA" timestamp with time zone,
    "FECHAGENERACION" timestamp with time zone,
    "FECHACIERRE" timestamp with time zone,
    "FECHAPLANIFICADADESPACHO" timestamp with time zone,
    "MANIFIESTOFISCAL" text,
    "PRIORIDAD" integer,
    "OBSERVACIONESEXPEDICION" text,
    "OBSERVACIONESINTEGRACION" text,
    "TPEXES" text,
    "TPEXSI" text,
    "IDEXPEDICIONFUCION" text,
    "TPDOCERP" text,
    "DOCDEST" text,
    "TIPOCARGA" text,
    "REF1" text,
    "REF2" text,
    "REF3" text,
    "EMERGENCIA" text,
    "KITS" text,
    "FECHACREACION" timestamp with time zone,
    "RUTA" text,
    "IDALMACENDESTINO" text,
    "IDUSUARIOCREADOR" text,
    "MEDIOTRANSPORTE" text,
    "METODOENVIO" text,
    "NOMBREPRIORIDAD" text,
    "MAX_LINEAS_USUARIO" integer,
    "COSTO_TOTAL" double precision,
    "PESOPEDIDO_TOTAL" double precision,
    "CUBICAJEPEDIDO_TOTAL" double precision,
    "DIRECCIONPEDIDO" text,
    "FACTURA" text,
    "DUA" text,
    "NUMEROVIAJEWMH" bigint,
    "KITSPROCESADO" boolean,
    "TPDECO" text,
    "KITSVERIFICADOS" boolean,
    "BAJADA" text,
    "ORDEN_PRODUCCION" text,
    "CODIGOUSUARIOMODIFICACION" text,
    "FECHAMODIFICACION" timestamp with time zone,
    "DOCUMENTOERP" text,
    planning_run_id uuid,
    escrito_en timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE sim_expedicionescabecera; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.sim_expedicionescabecera IS 'Copia estructural de EXPEDICIONESCABECERA de eFlow (56 columnas, mismos nombres) para simular el write-back del NUMEROVIAJEWMH mientras eFlow real es read-only. Planificacion la sincroniza y escribe NUMEROVIAJEWMH.';


--
-- Name: tbl_addresses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_addresses (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    country_id uuid NOT NULL,
    line1 text,
    line2 text,
    city text,
    state text,
    postal_code text,
    latitude numeric,
    longitude numeric,
    geocoding_status text DEFAULT 'PENDING'::text NOT NULL,
    geocoding_provider text,
    geocoded_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_app_modules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_app_modules (
    key text NOT NULL,
    group_key text,
    path text NOT NULL,
    sort_order integer NOT NULL
);


--
-- Name: tbl_app_users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_app_users (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    auth_user_id uuid,
    email character varying(255) NOT NULL,
    full_name character varying(255),
    role_id uuid,
    organization_id uuid,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    carrier_id uuid,
    customer_id uuid
);


--
-- Name: tbl_auth_credentials; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_auth_credentials (
    auth_user_id uuid NOT NULL,
    email text NOT NULL,
    password_hash text NOT NULL,
    created_at timestamp with time zone DEFAULT now()
);


--
-- Name: tbl_branches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_branches (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    customer_id uuid NOT NULL,
    external_code character varying(4) NOT NULL,
    name text NOT NULL,
    short_name text,
    branch_type text,
    tax_id text,
    erp_reference text,
    country text,
    province text,
    city text,
    address text,
    email text,
    phone text,
    status text DEFAULT 'active'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_branch_status CHECK ((status = ANY (ARRAY['active'::text, 'inactive'::text])))
);


--
-- Name: TABLE tbl_branches; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.tbl_branches IS 'Sucursales de cada compañía (EFLOW SUCURSAL, PK IDCOMPANIA+IDSUCURSAL). Cambian reglas de despacho/prioridad (sobrante, garantía, crossdock).';


--
-- Name: COLUMN tbl_branches.external_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_branches.external_code IS 'EFLOW SUCURSAL.IDSUCURSAL. Único por compañía.';


--
-- Name: COLUMN tbl_branches.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_branches.name IS 'EFLOW NOMBRELARGOSUCURSAL.';


--
-- Name: COLUMN tbl_branches.short_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_branches.short_name IS 'EFLOW NOMBRECORTOSUCURSAL.';


--
-- Name: COLUMN tbl_branches.branch_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_branches.branch_type IS 'EFLOW TIPOSUCURSAL.';


--
-- Name: COLUMN tbl_branches.tax_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_branches.tax_id IS 'EFLOW NUMEROIDENTIFICACION.';


--
-- Name: COLUMN tbl_branches.erp_reference; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_branches.erp_reference IS 'EFLOW IDREFERENCIAERP (cruce con Softland).';


--
-- Name: COLUMN tbl_branches.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_branches.status IS 'Derivado de EFLOW SITUACION.';


--
-- Name: tbl_carriers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_carriers (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    code character varying(50) NOT NULL,
    tax_id character varying(50),
    email character varying(255),
    phone character varying(50),
    address text,
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    contact_name character varying(255),
    country_id uuid,
    payment_account text,
    softland_code text,
    is_flota_propia boolean DEFAULT false NOT NULL,
    contract_expiry date,
    contract_file_key text,
    rate_type text,
    flat_rate_amount numeric,
    CONSTRAINT ck_carriers_flat_rate_amount CHECK (((flat_rate_amount IS NULL) OR (flat_rate_amount >= (0)::numeric))),
    CONSTRAINT ck_carriers_rate_type CHECK (((rate_type IS NULL) OR (rate_type = ANY (ARRAY['PER_KM'::text, 'PER_UNIT'::text, 'FIXED'::text, 'VOLUME'::text, 'TENDERING'::text]))))
);


--
-- Name: COLUMN tbl_carriers.payment_account; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_carriers.payment_account IS 'Cuenta bancaria/contable para pagar al transportista (borrador, 2026-09-16)';


--
-- Name: COLUMN tbl_carriers.softland_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_carriers.softland_code IS 'Código del transportista en Softland (ERP externo) — integración aún no confirmada (borrador, 2026-09-16)';


--
-- Name: COLUMN tbl_carriers.is_flota_propia; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_carriers.is_flota_propia IS 'true = flota propia de la empresa (prioridad en el reparto automático de Planificación); false = transportista tercero.';


--
-- Name: tbl_contacts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_contacts (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    final_customer_id uuid,
    delivery_point_id uuid,
    name text,
    phone text,
    email text,
    role text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_contacts_exactly_one_parent CHECK (((((final_customer_id IS NOT NULL))::integer + ((delivery_point_id IS NOT NULL))::integer) = 1))
);


--
-- Name: tbl_contract_documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_contract_documents (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    contract_id uuid,
    organization_id uuid,
    name text NOT NULL,
    document_type text DEFAULT 'contract'::text NOT NULL,
    file_url text,
    file_name text,
    file_size_kb integer,
    notes text,
    uploaded_at timestamp with time zone DEFAULT now(),
    uploaded_by text
);


--
-- Name: tbl_contracts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_contracts (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid,
    contract_number text NOT NULL,
    title text NOT NULL,
    contract_type text DEFAULT 'service'::text NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    entity_type text,
    entity_id uuid,
    entity_name text,
    start_date date NOT NULL,
    end_date date,
    value numeric(12,2),
    currency text DEFAULT 'USD'::text,
    description text,
    terms text,
    auto_renew boolean DEFAULT false,
    renewal_period_months integer DEFAULT 12,
    alert_days_before integer DEFAULT 30,
    signed_by text,
    signed_date date,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: tbl_countries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_countries (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(100) NOT NULL,
    code character varying(3) NOT NULL,
    currency character varying(3) NOT NULL,
    timezone character varying(50) NOT NULL,
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    iso_code character varying(3),
    phone_code character varying(10),
    flag_emoji character varying(10),
    capital character varying(100),
    language character varying(100),
    notes text,
    locale text,
    unit_system text,
    date_format text
);


--
-- Name: tbl_customers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_customers (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    country_id uuid NOT NULL,
    code character varying(50) NOT NULL,
    name character varying(255) NOT NULL,
    tax_id character varying(50),
    email character varying(255),
    phone character varying(50),
    address text,
    city character varying(100),
    state character varying(100),
    postal_code character varying(20),
    latitude numeric(10,8),
    longitude numeric(11,8),
    delivery_zone character varying(100),
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    warehouse_id uuid,
    source_system text,
    external_code character varying(4)
);


--
-- Name: TABLE tbl_customers; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.tbl_customers IS 'Incluye Cofersa/EPA como clientes reales desde 2026-09-16 (antes solo existían como fuentes de datos/reglas del OMS, no como filas de este catálogo).';


--
-- Name: COLUMN tbl_customers.source_system; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_customers.source_system IS 'Instancia de EFLOW de donde viene la compañía: EFLOW_OLO (CR), EFLOW_FEBECA, EFLOW_BEVAL (VE).';


--
-- Name: COLUMN tbl_customers.external_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_customers.external_code IS 'EFLOW COMPANIA.IDCOMPANIA (ej. 0029 = EPA, 0109 = Cofersa). Único por source_system.';


--
-- Name: tbl_delivery_points; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_delivery_points (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    final_customer_id uuid NOT NULL,
    address_id uuid,
    external_code text,
    name text NOT NULL,
    delivery_instructions text,
    delivery_window_start time without time zone,
    delivery_window_end time without time zone,
    is_default boolean DEFAULT false NOT NULL,
    active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    zone_id uuid,
    route_code text,
    wms_zone_code text,
    zone_source text DEFAULT 'map'::text NOT NULL,
    contact_phone text,
    CONSTRAINT ck_delivery_points_zone_source CHECK ((zone_source = ANY (ARRAY['map'::text, 'manual'::text, 'wms'::text])))
);


--
-- Name: tbl_depreciacion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_depreciacion (
    codigo_camion text NOT NULL,
    valor_vehiculo numeric(14,2) NOT NULL,
    vida_meses smallint NOT NULL,
    monto_mensual numeric(14,2) GENERATED ALWAYS AS ((valor_vehiculo / (vida_meses)::numeric)) STORED,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_depreciacion_valor_vehiculo CHECK ((valor_vehiculo > (0)::numeric)),
    CONSTRAINT ck_depreciacion_vida_meses CHECK ((vida_meses > 0))
);


--
-- Name: tbl_dispatch_guides; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_dispatch_guides (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    route_id uuid NOT NULL,
    order_id uuid NOT NULL,
    guide_number character varying(100) NOT NULL,
    sequence_number integer NOT NULL,
    planned_arrival_time timestamp with time zone,
    actual_arrival_time timestamp with time zone,
    planned_departure_time timestamp with time zone,
    actual_departure_time timestamp with time zone,
    status character varying(50) DEFAULT 'pending'::character varying,
    delivery_status character varying(50),
    signature_url text,
    photo_url text,
    recipient_name character varying(255),
    recipient_id character varying(50),
    notes text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    stop_type text DEFAULT 'delivery'::text NOT NULL,
    CONSTRAINT ck_dispatch_guide_stop_type CHECK ((stop_type = ANY (ARRAY['delivery'::text, 'collection'::text])))
);


--
-- Name: tbl_driver_license_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_driver_license_types (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    description text,
    orden smallint DEFAULT 0 NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    country_id uuid NOT NULL,
    vehicle_restrictions jsonb,
    validity_rules jsonb
);


--
-- Name: TABLE tbl_driver_license_types; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.tbl_driver_license_types IS 'Catálogo de tipos/categorías de licencia de conducir (borrador, 2026-09-16). Sembrado solo con los códigos que ya usan los conductores reales (B, A2, A4) — la lista completa CR/VE queda pendiente de validar.';


--
-- Name: tbl_driver_licenses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_driver_licenses (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    driver_id uuid NOT NULL,
    driver_license_type_id uuid NOT NULL,
    license_number text,
    expiry_date date,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_driver_presence; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_driver_presence (
    driver_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    status text NOT NULL,
    last_event text NOT NULL,
    last_seen_at timestamp with time zone NOT NULL,
    device_id text,
    battery_pct smallint,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_driver_presence_battery_pct CHECK (((battery_pct IS NULL) OR ((battery_pct >= 0) AND (battery_pct <= 100)))),
    CONSTRAINT ck_driver_presence_last_event CHECK ((last_event = ANY (ARRAY['login'::text, 'logout'::text, 'heartbeat'::text, 'position'::text]))),
    CONSTRAINT ck_driver_presence_status CHECK ((status = ANY (ARRAY['online'::text, 'offline'::text])))
);


--
-- Name: tbl_drivers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_drivers (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    carrier_id uuid,
    code character varying(50) NOT NULL,
    full_name character varying(255) NOT NULL,
    license_number character varying(50) NOT NULL,
    license_expiry date,
    phone character varying(50) NOT NULL,
    email character varying(255),
    photo_url text,
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    document character varying(50),
    license_type character varying(20),
    notes text,
    license_type_id uuid,
    app_user_id uuid
);


--
-- Name: COLUMN tbl_drivers.license_type_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_drivers.license_type_id IS 'FK a license_types (borrador, 2026-09-16). drivers.license_type (texto libre) se conserva por compatibilidad hacia atrás.';


--
-- Name: tbl_final_customers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_final_customers (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    customer_id uuid NOT NULL,
    external_code text NOT NULL,
    name text NOT NULL,
    region text,
    status text DEFAULT 'active'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    customer_type text NOT NULL,
    short_name text,
    contact text,
    phone text,
    mobile text,
    email text,
    erp_reference text,
    wms_client_type text,
    wms_client_class text,
    CONSTRAINT ck_final_customer_customer_type CHECK ((customer_type = ANY (ARRAY['TIENDA'::text, 'MAYOREO'::text]))),
    CONSTRAINT ck_final_customer_status CHECK ((status = ANY (ARRAY['active'::text, 'inactive'::text])))
);


--
-- Name: COLUMN tbl_final_customers.external_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.external_code IS 'EFLOW CLIENTES.IDCLIENTE (texto, ceros a la izquierda). Único por compañía (customer_id).';


--
-- Name: COLUMN tbl_final_customers.name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.name IS 'EFLOW NOMBRELARGO.';


--
-- Name: COLUMN tbl_final_customers.status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.status IS 'active / inactive. Derivado de EFLOW TPCLSI (DISP -> active, BLOQ -> inactive).';


--
-- Name: COLUMN tbl_final_customers.customer_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.customer_type IS 'TIENDA (tiendas de EPA) o MAYOREO (resto de clientes).';


--
-- Name: COLUMN tbl_final_customers.short_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.short_name IS 'EFLOW NOMBRECORTO.';


--
-- Name: COLUMN tbl_final_customers.contact; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.contact IS 'EFLOW CONTACTO.';


--
-- Name: COLUMN tbl_final_customers.phone; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.phone IS 'EFLOW TELEFONO.';


--
-- Name: COLUMN tbl_final_customers.mobile; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.mobile IS 'EFLOW CELULAR.';


--
-- Name: COLUMN tbl_final_customers.email; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.email IS 'EFLOW EMAIL.';


--
-- Name: COLUMN tbl_final_customers.erp_reference; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.erp_reference IS 'EFLOW REFERENCIA_ERP.';


--
-- Name: COLUMN tbl_final_customers.wms_client_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.wms_client_type IS 'EFLOW TPCLIE (ej. NACION, INTERN).';


--
-- Name: COLUMN tbl_final_customers.wms_client_class; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_final_customers.wms_client_class IS 'EFLOW TPCLSE (ej. A, B, C, Z).';


--
-- Name: tbl_mobile_refresh_tokens; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_mobile_refresh_tokens (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    app_user_id uuid NOT NULL,
    token_hash text NOT NULL,
    device_id text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    revoked_at timestamp with time zone
);


--
-- Name: tbl_oms_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_oms_logs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    level text DEFAULT 'info'::text NOT NULL,
    action text NOT NULL,
    corrida_id text,
    message text NOT NULL,
    detail jsonb,
    actor text DEFAULT 'system'::text NOT NULL,
    CONSTRAINT ck_oms_log_level CHECK ((level = ANY (ARRAY['info'::text, 'warn'::text, 'error'::text])))
);


--
-- Name: tbl_oms_rule_configs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_oms_rule_configs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    scope_type text NOT NULL,
    customer_id uuid,
    warehouse_id uuid,
    country_id uuid,
    priorizar boolean DEFAULT true NOT NULL,
    reglas jsonb DEFAULT '{}'::jsonb NOT NULL,
    dias_prep_picking integer DEFAULT 1 NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    escala_prioridad integer DEFAULT 100 NOT NULL,
    estrategia text DEFAULT 'escala_lineal'::text NOT NULL,
    ancla_fecha text DEFAULT 'alistado'::text NOT NULL,
    prioridad_piso integer DEFAULT 1 NOT NULL,
    CONSTRAINT ck_oms_rule_config_ancla CHECK ((ancla_fecha = ANY (ARRAY['alistado'::text, 'entrega'::text]))),
    CONSTRAINT ck_oms_rule_config_escala CHECK (((escala_prioridad >= 1) AND (escala_prioridad <= 100))),
    CONSTRAINT ck_oms_rule_config_estrategia CHECK ((estrategia = ANY (ARRAY['escala_lineal'::text, 'dias_hasta_salida'::text]))),
    CONSTRAINT ck_oms_rule_config_piso CHECK ((prioridad_piso >= 0)),
    CONSTRAINT ck_oms_rule_config_scope CHECK ((scope_type = ANY (ARRAY['customer'::text, 'warehouse'::text, 'country'::text, 'global'::text]))),
    CONSTRAINT ck_oms_rule_config_scope_target CHECK ((((scope_type = 'customer'::text) AND (customer_id IS NOT NULL) AND (warehouse_id IS NULL) AND (country_id IS NULL)) OR ((scope_type = 'warehouse'::text) AND (warehouse_id IS NOT NULL) AND (customer_id IS NULL) AND (country_id IS NULL)) OR ((scope_type = 'country'::text) AND (country_id IS NOT NULL) AND (customer_id IS NULL) AND (warehouse_id IS NULL)) OR ((scope_type = 'global'::text) AND (customer_id IS NULL) AND (warehouse_id IS NULL) AND (country_id IS NULL))))
);


--
-- Name: tbl_order_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_order_items (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    order_id uuid NOT NULL,
    product_code character varying(100) NOT NULL,
    product_name character varying(255),
    quantity integer NOT NULL,
    weight numeric(10,2),
    volume numeric(12,4),
    unit_price numeric(12,2),
    total_price numeric(12,2),
    created_at timestamp with time zone DEFAULT now(),
    guia_fiscal character varying,
    line_number integer NOT NULL,
    presentation character varying(6),
    lot character varying(30),
    quantity_prepared integer,
    quantity_loaded integer,
    quantity_cancelled integer,
    expiry_date date,
    wms_status character varying(6),
    wms_situation character varying(6),
    notes text,
    CONSTRAINT ck_order_item_line_number CHECK ((line_number >= 0))
);


--
-- Name: TABLE tbl_order_items; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.tbl_order_items IS 'Líneas del pedido. Equivale a EFLOW EXPEDICIONESDETALLE (PK = la de EXPEDICIONESCABECERA + IDEXPEDICIONLINEA).';


--
-- Name: COLUMN tbl_order_items.product_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.product_code IS 'EFLOW IDARTICULO.';


--
-- Name: COLUMN tbl_order_items.product_name; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.product_name IS 'Nombre del artículo (EFLOW ARTICULOSGESTION; el detalle no lo trae).';


--
-- Name: COLUMN tbl_order_items.quantity; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.quantity IS 'EFLOW UNIDADESPEDIDAS.';


--
-- Name: COLUMN tbl_order_items.weight; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.weight IS 'EFLOW PESOPEDIDO.';


--
-- Name: COLUMN tbl_order_items.volume; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.volume IS 'EFLOW CUBICAJEPEDIDO (m³).';


--
-- Name: COLUMN tbl_order_items.guia_fiscal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.guia_fiscal IS 'Guía fiscal por línea (WMS EFLOW: EXPEDICIONESDETALLE.GUIAFISCAL). Puede ser NULL.';


--
-- Name: COLUMN tbl_order_items.line_number; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.line_number IS 'EFLOW IDEXPEDICIONLINEA (empieza en 0). Único por pedido.';


--
-- Name: COLUMN tbl_order_items.presentation; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.presentation IS 'EFLOW IDPRESENTACION.';


--
-- Name: COLUMN tbl_order_items.lot; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.lot IS 'EFLOW LOTEEXPECIFICO.';


--
-- Name: COLUMN tbl_order_items.quantity_prepared; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.quantity_prepared IS 'EFLOW UNIDADESPREPARADAS.';


--
-- Name: COLUMN tbl_order_items.quantity_loaded; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.quantity_loaded IS 'EFLOW UNIDADESCARGADAS.';


--
-- Name: COLUMN tbl_order_items.quantity_cancelled; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.quantity_cancelled IS 'EFLOW UNIDADESANULADAS.';


--
-- Name: COLUMN tbl_order_items.expiry_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.expiry_date IS 'EFLOW FECHACADUCIDAD.';


--
-- Name: COLUMN tbl_order_items.wms_status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.wms_status IS 'EFLOW TPEXES (estado de la línea en el WMS).';


--
-- Name: COLUMN tbl_order_items.wms_situation; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.wms_situation IS 'EFLOW TPEXSI (situación de la línea en el WMS).';


--
-- Name: COLUMN tbl_order_items.notes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_order_items.notes IS 'EFLOW OBSERVACIONES de la línea.';


--
-- Name: tbl_orders; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_orders (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    customer_id uuid NOT NULL,
    order_number character varying(100) NOT NULL,
    invoice_number character varying(100),
    order_date date NOT NULL,
    delivery_date date,
    total_weight numeric(14,6),
    total_volume numeric(14,6),
    total_items integer,
    total_amount numeric(12,2),
    delivery_address text,
    delivery_city character varying(100),
    delivery_latitude numeric(10,8),
    delivery_longitude numeric(11,8),
    delivery_zone character varying(100),
    priority integer,
    status character varying(50) DEFAULT 'pending'::character varying,
    notes text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    tms_zone_id uuid,
    delivery_point_id uuid,
    warehouse_id uuid NOT NULL,
    branch_id uuid NOT NULL,
    final_customer_id uuid NOT NULL,
    destination_warehouse_id uuid,
    eflow_id_almacen character varying(4),
    eflow_id_compania character varying(4),
    eflow_id_sucursal character varying(4),
    eflow_id_expedicion character varying(50),
    eflow_id_cliente character varying(30),
    order_type character varying(6),
    wms_status character varying(6),
    wms_situation character varying(6),
    drop_code character varying(3),
    emergency boolean,
    erp_document character varying(50),
    generated_at timestamp with time zone,
    closed_at timestamp with time zone,
    planned_dispatch_at timestamp with time zone,
    wms_created_at timestamp with time zone,
    wms_modified_at timestamp with time zone,
    oms_score numeric(10,2),
    handoff_status text,
    prioritization_run_id text,
    numero_viaje text,
    lead_time_days integer,
    planning_run_id uuid,
    oms_processed_at timestamp with time zone,
    observaciones text,
    es_cliente_retira boolean DEFAULT false NOT NULL,
    dispatch_date date,
    delivery_date_eflow date,
    delivery_date_changed_at timestamp with time zone,
    delivery_date_changed_by uuid,
    delivery_date_change_count integer DEFAULT 0 NOT NULL,
    CONSTRAINT ck_order_delivery_date_change_count CHECK ((delivery_date_change_count >= 0)),
    CONSTRAINT ck_order_handoff_status CHECK ((handoff_status = ANY (ARRAY['priorizado'::text, 'disparo_pendiente'::text, 'completado'::text]))),
    CONSTRAINT ck_order_priority CHECK ((priority >= 0))
);


--
-- Name: TABLE tbl_orders; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.tbl_orders IS 'Pedidos. Equivale a EFLOW EXPEDICIONESCABECERA (PK IDALMACEN+IDCOMPANIA+IDSUCURSAL+IDEXPEDICION). El OMS escribe aquí prioridad, score y situación; Planificación lee de aquí.';


--
-- Name: COLUMN tbl_orders.delivery_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.delivery_date IS 'EFLOW FECHAEXPEDICIONPLANIFICADA: fecha de ENTREGA que manda el cliente. El OMS la lee y no la modifica.';


--
-- Name: COLUMN tbl_orders.total_weight; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.total_weight IS 'Peso total del pedido (kg), 6 decimales.';


--
-- Name: COLUMN tbl_orders.total_volume; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.total_volume IS 'Volumen total del pedido (m³), 6 decimales (los m³ son chicos; 2 decimales lo redondeaban a 0).';


--
-- Name: COLUMN tbl_orders.priority; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.priority IS 'Prioridad numérica invertida (EFLOW PRIORIDAD): menor número = más urgente.';


--
-- Name: COLUMN tbl_orders.tms_zone_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.tms_zone_id IS 'Zona TMS (tbl_zones) donde cae la coordenada de entrega. La calcula trg_orders_tms_zone; nula si no hay coordenada o geocerca que la contenga.';


--
-- Name: COLUMN tbl_orders.warehouse_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.warehouse_id IS 'Almacén del pedido (EFLOW IDALMACEN -> warehouses.external_code).';


--
-- Name: COLUMN tbl_orders.branch_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.branch_id IS 'Sucursal de la compañía (EFLOW IDSUCURSAL -> branches.external_code).';


--
-- Name: COLUMN tbl_orders.final_customer_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.final_customer_id IS 'Cliente destino: tienda o mayoreo (EFLOW IDCLIENTE -> final_customers.external_code).';


--
-- Name: COLUMN tbl_orders.destination_warehouse_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.destination_warehouse_id IS 'Almacén destino (EFLOW IDALMACENDESTINO), para traslados entre almacenes.';


--
-- Name: COLUMN tbl_orders.eflow_id_almacen; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.eflow_id_almacen IS 'EFLOW IDALMACEN. Parte de la llave única de EFLOW.';


--
-- Name: COLUMN tbl_orders.eflow_id_compania; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.eflow_id_compania IS 'EFLOW IDCOMPANIA. Parte de la llave única de EFLOW.';


--
-- Name: COLUMN tbl_orders.eflow_id_sucursal; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.eflow_id_sucursal IS 'EFLOW IDSUCURSAL. Parte de la llave única de EFLOW.';


--
-- Name: COLUMN tbl_orders.eflow_id_expedicion; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.eflow_id_expedicion IS 'EFLOW IDEXPEDICION. Parte de la llave única de EFLOW (se repite entre sucursales).';


--
-- Name: COLUMN tbl_orders.eflow_id_cliente; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.eflow_id_cliente IS 'EFLOW IDCLIENTE, tal cual viene (se conserva aunque no se resuelva final_customer_id).';


--
-- Name: COLUMN tbl_orders.order_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.order_type IS 'EFLOW TPEXPE (tipo de expedición, ej. EXPERP).';


--
-- Name: COLUMN tbl_orders.wms_status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.wms_status IS 'EFLOW TPEXES (estado en el WMS, ej. DISP). status es el estado del TMS.';


--
-- Name: COLUMN tbl_orders.wms_situation; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.wms_situation IS 'EFLOW TPEXSI (situación en el WMS). El OMS la deja en GENE (generada) para que el WMS haga el picking.';


--
-- Name: COLUMN tbl_orders.drop_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.drop_code IS 'EFLOW BAJADA.';


--
-- Name: COLUMN tbl_orders.emergency; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.emergency IS 'EFLOW EMERGENCIA (varchar(1) en EFLOW).';


--
-- Name: COLUMN tbl_orders.erp_document; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.erp_document IS 'EFLOW DOCUMENTOERP.';


--
-- Name: COLUMN tbl_orders.generated_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.generated_at IS 'EFLOW FECHAGENERACION (cuándo el pedido quedó generado).';


--
-- Name: COLUMN tbl_orders.closed_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.closed_at IS 'EFLOW FECHACIERRE. La cola del OMS solo toma pedidos sin cierre.';


--
-- Name: COLUMN tbl_orders.planned_dispatch_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.planned_dispatch_at IS 'EFLOW FECHAPLANIFICADADESPACHO.';


--
-- Name: COLUMN tbl_orders.wms_created_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.wms_created_at IS 'EFLOW FECHACREACION.';


--
-- Name: COLUMN tbl_orders.wms_modified_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.wms_modified_at IS 'EFLOW FECHAMODIFICACION.';


--
-- Name: COLUMN tbl_orders.oms_score; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.oms_score IS 'Score calculado por el motor de reglas del OMS.';


--
-- Name: COLUMN tbl_orders.handoff_status; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.handoff_status IS 'Estado del handoff OMS (ADR-013): priorizado | disparo_pendiente | completado.';


--
-- Name: COLUMN tbl_orders.prioritization_run_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.prioritization_run_id IS 'Corrida de priorización del OMS que dejó el pedido así.';


--
-- Name: COLUMN tbl_orders.numero_viaje; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.numero_viaje IS 'Nro de viaje que asigna Planificacion (no el NUMEROVIAJEWMH legado). Senal de viaje asignado para el OMS.';


--
-- Name: COLUMN tbl_orders.lead_time_days; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.lead_time_days IS 'Duracion logistica del cluster (dias) estampada por Planificacion; el OMS la usa para la regla de fecha. NULL = sin calculo (el OMS aplica su default).';


--
-- Name: COLUMN tbl_orders.planning_run_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.planning_run_id IS 'Id de la corrida de planificacion que toco este pedido (correlacion + lote). Lo escribe Planificacion.';


--
-- Name: COLUMN tbl_orders.oms_processed_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.oms_processed_at IS 'Marca now() que escribe SOLO el OMS al terminar de procesar el pedido. Planificacion no la toca.';


--
-- Name: COLUMN tbl_orders.observaciones; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.observaciones IS 'OBSERVACIONESEXPEDICION de eFlow (texto libre) tal cual.';


--
-- Name: COLUMN tbl_orders.es_cliente_retira; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.es_cliente_retira IS 'true = el cliente retira en almacén (no se entrega). Capa 1: patrón de texto sobre observaciones.';


--
-- Name: COLUMN tbl_orders.dispatch_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.dispatch_date IS 'Fecha de SALIDA del viaje (delivery_date - lead_time_days) que estampa Planificacion. El OMS libera a alistar un dia antes de esta fecha. NULL = sin calculo (el OMS aplica su default).';


--
-- Name: COLUMN tbl_orders.delivery_date_eflow; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.delivery_date_eflow IS 'Fecha de entrega que manda eFlow (FECHAEXPEDICIONPLANIFICADA), aunque delivery_date se haya cambiado a mano.';


--
-- Name: COLUMN tbl_orders.delivery_date_changed_at; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.delivery_date_changed_at IS 'Último cambio manual de delivery_date. Si no es NULL, la ingesta de eFlow ya no pisa delivery_date.';


--
-- Name: COLUMN tbl_orders.delivery_date_changed_by; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.delivery_date_changed_by IS 'app_users.id del admin que aprobó el último cambio manual de delivery_date.';


--
-- Name: COLUMN tbl_orders.delivery_date_change_count; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_orders.delivery_date_change_count IS 'Veces que se ha modificado la fecha de entrega del pedido desde el TMS/OMS (edición con aprobación de coordinador). Lo incrementa cada edición aprobada; 0 = sin modificaciones. Distinto de wms_modified_at (modificación del WMS).';


--
-- Name: tbl_organizations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_organizations (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name character varying(255) NOT NULL,
    slug character varying(100) NOT NULL,
    logo_url text,
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: tbl_parametros_globales; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_parametros_globales (
    clave text NOT NULL,
    valor numeric(14,4) NOT NULL,
    unidad text,
    descripcion text NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_plan_stops; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_plan_stops (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    trip_id uuid NOT NULL,
    order_id uuid NOT NULL,
    stop_order integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    order_number text,
    customer_name text,
    delivery_city text,
    delivery_zone text,
    latitude numeric,
    longitude numeric,
    weight numeric,
    volume numeric,
    es_cliente_retira boolean DEFAULT false NOT NULL,
    stop_type text DEFAULT 'delivery'::text NOT NULL,
    return_id uuid,
    CONSTRAINT ck_plan_stops_collection_return CHECK (((return_id IS NULL) OR (stop_type = 'collection'::text))),
    CONSTRAINT ck_plan_stops_stop_type CHECK ((stop_type = ANY (ARRAY['delivery'::text, 'collection'::text])))
);


--
-- Name: COLUMN tbl_plan_stops.es_cliente_retira; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_plan_stops.es_cliente_retira IS 'Arrastrado de orders: la parada es un retiro en almacén, no una entrega.';


--
-- Name: COLUMN tbl_plan_stops.stop_type; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_plan_stops.stop_type IS 'delivery = entrega del pedido; collection = recolecta de la devolución return_id.';


--
-- Name: CONSTRAINT ck_plan_stops_collection_return ON tbl_plan_stops; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON CONSTRAINT ck_plan_stops_collection_return ON public.tbl_plan_stops IS 'return_id solo en recolectas; una recolecta v2 (sql/77) va sin return_id.';


--
-- Name: tbl_plan_trips; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_plan_trips (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    plan_id uuid NOT NULL,
    vehicle_id uuid,
    driver_id uuid,
    delivery_zone text,
    sequence_order integer DEFAULT 0 NOT NULL,
    total_weight numeric,
    total_volume numeric,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    vehicle_plate text,
    vehicle_capacity_weight numeric,
    vehicle_capacity_volume numeric,
    is_owned boolean,
    status text DEFAULT 'pending'::text NOT NULL,
    numero_viaje text,
    lead_time_days integer,
    CONSTRAINT ck_plan_trips_status CHECK ((status = ANY (ARRAY['pending'::text, 'completed'::text, 'cancelled'::text])))
);


--
-- Name: COLUMN tbl_plan_trips.vehicle_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_plan_trips.vehicle_id IS 'Vehículo asignado; NULL en el viaje de cliente-retira (sin camión).';


--
-- Name: COLUMN tbl_plan_trips.numero_viaje; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_plan_trips.numero_viaje IS 'Nro de viaje asignado por el planificador (canonico; se denormaliza en orders.numero_viaje).';


--
-- Name: COLUMN tbl_plan_trips.lead_time_days; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_plan_trips.lead_time_days IS 'Duracion logistica del cluster (dias), canonica; se denormaliza en orders.lead_time_days.';


--
-- Name: tbl_rates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_rates (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    carrier_id uuid,
    country_id uuid,
    rate_type character varying(50) NOT NULL,
    zone character varying(100),
    base_rate numeric(12,2) NOT NULL,
    per_km_rate numeric(12,2),
    per_delivery_rate numeric(12,2),
    per_return_rate numeric(12,2),
    min_charge numeric(12,2),
    effective_from date NOT NULL,
    effective_to date,
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    tariff_type_id uuid,
    occupancy_pct numeric(5,2)
);


--
-- Name: COLUMN tbl_rates.tariff_type_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_rates.tariff_type_id IS 'FK a tariff_types (borrador, 2026-09-16). Filas existentes (rate_type=''standard'') quedan sin mapear a propósito.';


--
-- Name: COLUMN tbl_rates.occupancy_pct; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_rates.occupancy_pct IS 'Variable de % de ocupación mencionada en las notas de Jean Carlo — unidad/base de cálculo sin confirmar (volumen vs. peso). Borrador, 2026-09-16.';


--
-- Name: tbl_return_collection_allocations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_collection_allocations (
    id uuid NOT NULL,
    request_id uuid NOT NULL,
    plan_trip_id uuid,
    plan_stop_id uuid,
    route_id uuid,
    dispatch_guide_id uuid,
    state text DEFAULT 'planned'::text NOT NULL,
    planned_snapshot jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT tbl_return_collection_allocations_check CHECK (((route_id IS NULL) = (dispatch_guide_id IS NULL))),
    CONSTRAINT tbl_return_collection_allocations_check1 CHECK (((state = 'cancelled'::text) OR ((plan_trip_id IS NOT NULL) AND (plan_stop_id IS NOT NULL)))),
    CONSTRAINT tbl_return_collection_allocations_check2 CHECK ((((state = 'planned'::text) AND (route_id IS NULL)) OR (state = 'cancelled'::text) OR ((state = ANY (ARRAY['executing'::text, 'pickup_closed'::text])) AND (route_id IS NOT NULL)))),
    CONSTRAINT tbl_return_collection_allocations_state_check CHECK ((state = ANY (ARRAY['planned'::text, 'executing'::text, 'pickup_closed'::text, 'cancelled'::text])))
);


--
-- Name: tbl_return_collection_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_collection_assignments (
    id uuid NOT NULL,
    allocation_id uuid NOT NULL,
    request_item_id uuid NOT NULL,
    attempt_id uuid NOT NULL,
    quantity integer NOT NULL,
    event_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT tbl_return_collection_assignments_quantity_check CHECK ((quantity > 0))
);


--
-- Name: tbl_return_collection_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_collection_events (
    id uuid NOT NULL,
    request_id uuid NOT NULL,
    causation_id uuid,
    event_type text NOT NULL,
    payload jsonb NOT NULL,
    actor_id uuid NOT NULL,
    occurred_at timestamp with time zone NOT NULL,
    accepted_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT tbl_return_collection_events_event_type_check CHECK ((event_type = ANY (ARRAY['planning.no_candidate'::text, 'planning.failed'::text, 'planning.assigned'::text, 'planning.cancelled'::text, 'tracking.collected'::text, 'tracking.failed'::text, 'tracking.delivered'::text]))),
    CONSTRAINT tbl_return_collection_events_payload_check CHECK ((jsonb_typeof(payload) = 'object'::text))
);


--
-- Name: tbl_return_collection_results; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_collection_results (
    attempt_id uuid NOT NULL,
    event_id uuid NOT NULL,
    quantity integer NOT NULL,
    photo_evidence_id uuid,
    signature_evidence_id uuid,
    delivered_event_id uuid,
    return_id uuid,
    accepted_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT tbl_return_collection_results_check CHECK (((delivered_event_id IS NULL) = (return_id IS NULL))),
    CONSTRAINT tbl_return_collection_results_check1 CHECK (((quantity = 0) OR ((photo_evidence_id IS NOT NULL) AND (signature_evidence_id IS NOT NULL)))),
    CONSTRAINT tbl_return_collection_results_quantity_check CHECK ((quantity >= 0))
);


--
-- Name: tbl_return_form_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_form_items (
    form_id uuid NOT NULL,
    return_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_return_form_sections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_form_sections (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    form_id uuid NOT NULL,
    dispatch_guide_id uuid,
    sort_order integer DEFAULT 0 NOT NULL,
    invoice_number character varying(100),
    customer_code character varying(100),
    customer_name character varying(255),
    phone character varying(50),
    address text,
    route_label character varying(100),
    sellers text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_return_forms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_forms (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    route_id uuid NOT NULL,
    form_number character varying(30) NOT NULL,
    physical_receipt_number character varying(50),
    branch character varying(100),
    return_kind character varying(20) DEFAULT 'devolucion'::character varying NOT NULL,
    merchandise_for character varying(255),
    observations text,
    transport character varying(255),
    guide_number character varying(100),
    comments text,
    received_by_name character varying(255),
    received_date date,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_return_form_kind CHECK (((return_kind)::text = ANY (ARRAY[('devolucion'::character varying)::text, ('reparacion'::character varying)::text, ('cambio'::character varying)::text])))
);


--
-- Name: tbl_return_incident_resolutions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_incident_resolutions (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    return_id uuid NOT NULL,
    incident_id uuid NOT NULL,
    request_key uuid NOT NULL,
    outcome text NOT NULL,
    note text NOT NULL,
    resolved_by uuid NOT NULL,
    resolved_at timestamp with time zone DEFAULT now() NOT NULL,
    resulting_status text NOT NULL,
    resulting_received_quantity integer,
    resulting_received_condition character varying(50),
    resolved_in_transaction bigint,
    CONSTRAINT ck_return_incident_resolution_accept CHECK (((outcome <> 'accepted'::text) OR (resulting_status = ANY (ARRAY['received'::text, 'completed'::text])))),
    CONSTRAINT ck_return_incident_resolution_note CHECK (((length(btrim(note, ' 	

'::text)) >= 1) AND (length(btrim(note, ' 	

'::text)) <= 1000) AND (length(note) <= 1000))),
    CONSTRAINT ck_return_incident_resolution_outcome CHECK ((outcome = ANY (ARRAY['accepted'::text, 'restored'::text]))),
    CONSTRAINT ck_return_incident_resolution_status CHECK ((resulting_status = ANY (ARRAY['pending'::text, 'approved'::text, 'received'::text, 'completed'::text])))
);


--
-- Name: tbl_return_incidents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_incidents (
    id uuid NOT NULL,
    organization_id uuid NOT NULL,
    return_id uuid NOT NULL,
    request_key uuid NOT NULL,
    explanation text NOT NULL,
    reported_by uuid NOT NULL,
    reported_at timestamp with time zone DEFAULT now() NOT NULL,
    previous_status text NOT NULL,
    previous_received_quantity integer,
    previous_received_condition character varying(50),
    CONSTRAINT ck_return_incident_explanation CHECK (((length(btrim(explanation, ' 	

'::text)) >= 1) AND (length(btrim(explanation, ' 	

'::text)) <= 1000) AND (length(explanation) <= 1000))),
    CONSTRAINT ck_return_incident_previous_status CHECK ((previous_status = ANY (ARRAY['pending'::text, 'approved'::text, 'received'::text, 'completed'::text])))
);


--
-- Name: tbl_return_request_files; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_request_files (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    item_id uuid NOT NULL,
    s3_key character varying(500) NOT NULL,
    kind character varying(10) NOT NULL,
    mime_type character varying(50) NOT NULL,
    size_bytes bigint NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_return_request_file_kind CHECK (((kind)::text = ANY (ARRAY[('photo'::character varying)::text, ('video'::character varying)::text])))
);


--
-- Name: tbl_return_request_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_request_items (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    request_id uuid NOT NULL,
    line_number integer NOT NULL,
    product_code character varying(100) NOT NULL,
    product_name character varying(255),
    quantity integer NOT NULL,
    reason_code character varying(30) NOT NULL,
    description character varying(500),
    order_item_id uuid,
    CONSTRAINT ck_return_request_item_other_desc CHECK ((((reason_code)::text <> 'otro'::text) OR (length(btrim((COALESCE(description, ''::character varying))::text)) > 0))),
    CONSTRAINT ck_return_request_item_quantity CHECK ((quantity > 0)),
    CONSTRAINT ck_return_request_item_reason CHECK (((reason_code)::text = ANY (ARRAY[('no_solicitado'::character varying)::text, ('danado'::character varying)::text, ('cantidad_de_mas'::character varying)::text, ('rechazado'::character varying)::text, ('otro'::character varying)::text])))
);


--
-- Name: tbl_return_request_origins; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_request_origins (
    request_id uuid NOT NULL,
    order_id uuid NOT NULL,
    delivery_point_id uuid NOT NULL,
    snapshot jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT tbl_return_request_origins_snapshot_check CHECK ((jsonb_typeof(snapshot) = 'object'::text))
);


--
-- Name: tbl_return_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_return_requests (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    customer_id uuid NOT NULL,
    requested_by uuid NOT NULL,
    request_number character varying(30) NOT NULL,
    status character varying(30) DEFAULT 'pendiente_asignacion'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    decided_by uuid,
    decided_at timestamp with time zone,
    rejection_reason text,
    approval_mode text DEFAULT 'legacy'::text NOT NULL,
    collection_contract_version smallint,
    CONSTRAINT ck_return_request_approval_mode CHECK (((approval_mode = 'legacy'::text) OR ((approval_mode = 'automatic'::text) AND ((status)::text = 'aprobada'::text) AND (decided_by IS NOT NULL) AND (decided_by = requested_by) AND (decided_at IS NOT NULL) AND (rejection_reason IS NULL)))),
    CONSTRAINT ck_return_request_decision CHECK (((((status)::text = 'pendiente_asignacion'::text) AND (decided_by IS NULL) AND (decided_at IS NULL) AND (rejection_reason IS NULL)) OR (((status)::text = 'aprobada'::text) AND (decided_by IS NOT NULL) AND (decided_at IS NOT NULL) AND (rejection_reason IS NULL)) OR (((status)::text = 'rechazada'::text) AND (decided_by IS NOT NULL) AND (decided_at IS NOT NULL) AND (rejection_reason IS NOT NULL) AND ((length(btrim(rejection_reason)) >= 1) AND (length(btrim(rejection_reason)) <= 500)) AND (length(rejection_reason) <= 500)))),
    CONSTRAINT ck_return_request_status CHECK (((status)::text = ANY (ARRAY[('pendiente_asignacion'::character varying)::text, ('aprobada'::character varying)::text, ('rechazada'::character varying)::text]))),
    CONSTRAINT tbl_return_requests_collection_contract_version_check CHECK ((collection_contract_version = 2))
);


--
-- Name: tbl_returns; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_returns (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    dispatch_guide_id uuid,
    order_id uuid NOT NULL,
    return_number character varying(100) NOT NULL,
    return_type character varying(50) NOT NULL,
    return_date timestamp with time zone DEFAULT now(),
    reason character varying(255) NOT NULL,
    product_code character varying(100),
    product_name character varying(255),
    quantity integer,
    photo_url text,
    signature_url text,
    notes text,
    status character varying(50) DEFAULT 'pending'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    received_at timestamp with time zone,
    received_by uuid,
    received_quantity integer,
    received_condition character varying(50),
    pickup_date date,
    request_item_id uuid,
    rejection_reason text,
    rejected_by uuid,
    rejected_at timestamp with time zone,
    order_item_id uuid,
    CONSTRAINT ck_return_received_quantity CHECK (((received_quantity IS NULL) OR (received_quantity >= 0))),
    CONSTRAINT ck_return_status CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('approved'::character varying)::text, ('received'::character varying)::text, ('completed'::character varying)::text, ('rejected'::character varying)::text, ('cancelled'::character varying)::text, ('in_review'::character varying)::text])))
);


--
-- Name: COLUMN tbl_returns.pickup_date; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_returns.pickup_date IS 'Fecha de recolección agendada por Planificación (NULL = sin agendar).';


--
-- Name: tbl_role_countries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_role_countries (
    role_id uuid NOT NULL,
    country_id uuid NOT NULL
);


--
-- Name: tbl_role_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_role_permissions (
    role_id uuid NOT NULL,
    module_key text NOT NULL,
    action text NOT NULL,
    CONSTRAINT ck_role_permissions_action CHECK ((action = ANY (ARRAY['view'::text, 'create'::text, 'edit'::text, 'delete'::text, 'export'::text])))
);


--
-- Name: tbl_roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_roles (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name character varying(50) NOT NULL,
    description text,
    created_at timestamp with time zone DEFAULT now(),
    all_countries boolean DEFAULT true NOT NULL
);


--
-- Name: tbl_route_plans; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_route_plans (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    country_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    plan_date date NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    created_by uuid NOT NULL,
    notes text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    customer_id uuid,
    CONSTRAINT ck_route_plans_status CHECK ((status = ANY (ARRAY['draft'::text, 'confirmed'::text, 'completed'::text, 'cancelled'::text])))
);


--
-- Name: tbl_routes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_routes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    store_id uuid NOT NULL,
    driver_id uuid,
    vehicle_id uuid,
    carrier_id uuid,
    route_number character varying(100) NOT NULL,
    route_date date NOT NULL,
    planned_start_time timestamp with time zone,
    actual_start_time timestamp with time zone,
    planned_end_time timestamp with time zone,
    actual_end_time timestamp with time zone,
    total_distance numeric(10,2),
    total_stops integer DEFAULT 0,
    completed_stops integer DEFAULT 0,
    total_weight numeric(10,2),
    total_volume numeric(10,2),
    status character varying(50) DEFAULT 'planned'::character varying,
    notes text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    route_type_id uuid,
    capacity_percentage numeric,
    plan_trip_id uuid,
    departed_at timestamp with time zone
);


--
-- Name: tbl_routing_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_routing_runs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    planning_run_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    customer_id uuid NOT NULL,
    plan_date date NOT NULL,
    plan_id uuid,
    motor text NOT NULL,
    motor_solicitado text NOT NULL,
    region text,
    deposito_origen text,
    fuente_matriz text,
    pedidos integer NOT NULL,
    viajes integer NOT NULL,
    km numeric(12,1),
    duracion_ms integer NOT NULL,
    error text,
    parametros jsonb DEFAULT '{}'::jsonb NOT NULL,
    entrada jsonb NOT NULL,
    resultado jsonb NOT NULL,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_routing_runs_motor CHECK ((motor = ANY (ARRAY['ortools'::text, 'heuristico'::text]))),
    CONSTRAINT ck_routing_runs_motor_solicitado CHECK ((motor_solicitado = ANY (ARRAY['ortools'::text, 'heuristico'::text])))
);


--
-- Name: TABLE tbl_routing_runs; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.tbl_routing_runs IS 'Una fila por corrida del motor de ruteo (compania, dia): entrada, resultado y parametros, para explicar y reproducir el plan (ADR-005, ADR-007). Sin UPDATE; se borran las filas de mas de ROUTING_RUNS_RETENCION_DIAS (sql/74).';


--
-- Name: COLUMN tbl_routing_runs.motor; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_routing_runs.motor IS 'Motor que armo el plan: ortools | heuristico.';


--
-- Name: COLUMN tbl_routing_runs.motor_solicitado; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_routing_runs.motor_solicitado IS 'Motor del interruptor MOTOR_RUTEO. Si difiere de motor, el solver fallo (ver error).';


--
-- Name: tbl_rutas_costeo; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_rutas_costeo (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid,
    nombre text NOT NULL,
    codigo_camion text NOT NULL,
    kilometros numeric(10,2) NOT NULL,
    dias smallint DEFAULT 1 NOT NULL,
    horas smallint DEFAULT 8 NOT NULL,
    con_ayudante boolean DEFAULT false NOT NULL,
    precio_diesel numeric(10,2) NOT NULL,
    tipo_cambio numeric(10,2) NOT NULL,
    dias_operativos smallint DEFAULT 30 NOT NULL,
    factor_ocupacion numeric(5,2) DEFAULT 85 NOT NULL,
    factor_volumetrico numeric(8,2) DEFAULT 333 NOT NULL,
    carga_peso_kg numeric(12,2) DEFAULT 0,
    carga_vol_m3 numeric(12,3) DEFAULT 0,
    costo_fijo numeric(14,2),
    costo_combustible numeric(14,2),
    costo_mantenimiento numeric(14,2),
    costo_horas_extra numeric(14,2),
    costo_total numeric(14,2),
    notas text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_rutas_costeo_dias CHECK (((dias >= 1) AND (dias <= 7))),
    CONSTRAINT ck_rutas_costeo_horas CHECK (((horas >= 1) AND (horas <= 16))),
    CONSTRAINT ck_rutas_costeo_kilometros CHECK ((kilometros >= (0)::numeric))
);


--
-- Name: tbl_settlements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_settlements (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    route_id uuid NOT NULL,
    carrier_id uuid,
    driver_id uuid,
    settlement_number character varying(100) NOT NULL,
    settlement_date date NOT NULL,
    total_distance numeric(10,2),
    total_deliveries integer,
    total_returns integer,
    base_amount numeric(12,2),
    distance_amount numeric(12,2),
    delivery_amount numeric(12,2),
    return_amount numeric(12,2),
    bonus_amount numeric(12,2),
    penalty_amount numeric(12,2),
    total_amount numeric(12,2),
    status character varying(50) DEFAULT 'pending'::character varying,
    notes text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);


--
-- Name: tbl_sku_cotizaciones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_sku_cotizaciones (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    ruta_id uuid,
    user_id uuid,
    referencia text NOT NULL,
    peso_kg numeric(12,3) NOT NULL,
    volumen_m3 numeric(12,4) NOT NULL,
    cantidad integer DEFAULT 1 NOT NULL,
    peso_volumetrico numeric(12,3),
    peso_facturable numeric(12,3),
    costo_unitario numeric(14,4),
    costo_total numeric(14,2),
    max_uds_peso integer,
    max_uds_volumen integer,
    max_uds_efectivo integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_sku_cotizaciones_cantidad CHECK ((cantidad > 0)),
    CONSTRAINT ck_sku_cotizaciones_peso_kg CHECK ((peso_kg >= (0)::numeric)),
    CONSTRAINT ck_sku_cotizaciones_volumen_m3 CHECK ((volumen_m3 >= (0)::numeric))
);


--
-- Name: tbl_stores; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_stores (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    country_id uuid NOT NULL,
    name character varying(255) NOT NULL,
    code character varying(50) NOT NULL,
    address text NOT NULL,
    city character varying(100) NOT NULL,
    state character varying(100),
    postal_code character varying(20),
    latitude numeric(10,8),
    longitude numeric(11,8),
    phone character varying(50),
    email character varying(255),
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    store_type character varying(50),
    manager_name character varying(255),
    opening_hours character varying(100),
    capacity integer,
    area_m2 numeric(10,2),
    notes text,
    contact_name character varying(100),
    contact_phone character varying(50),
    contact_email character varying(100),
    delivery_zone character varying(100),
    is_origin boolean DEFAULT false,
    warehouse_id uuid
);


--
-- Name: tbl_tarifas_audit_log; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_audit_log (
    id text NOT NULL,
    entity text NOT NULL,
    entity_id text NOT NULL,
    action text NOT NULL,
    user_name text NOT NULL,
    role text NOT NULL,
    before jsonb,
    after jsonb,
    reason text,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: tbl_tarifas_cost_structure_rows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_cost_structure_rows (
    id text NOT NULL,
    structure_id text NOT NULL,
    code text NOT NULL,
    label text NOT NULL,
    driver text NOT NULL,
    amount numeric NOT NULL,
    sign text NOT NULL,
    applies_when jsonb,
    unit text,
    row_order integer NOT NULL,
    active boolean NOT NULL,
    cost_group text,
    frequency text,
    frequency_qty numeric,
    unit_qty numeric,
    cost_per_km numeric,
    truck_type text
);


--
-- Name: tbl_tarifas_cost_structures; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_cost_structures (
    id text NOT NULL,
    party_id text,
    country_id uuid NOT NULL,
    name text NOT NULL,
    operating_days_per_month integer NOT NULL,
    effective_from timestamp with time zone,
    active boolean NOT NULL,
    notes text,
    params jsonb DEFAULT '{"fuelPrice": null, "kmPerYear": null, "fuelEfficiency": {}}'::jsonb NOT NULL
);


--
-- Name: tbl_tarifas_country_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_country_settings (
    id text NOT NULL,
    country_id uuid NOT NULL,
    rounding_decimals integer NOT NULL,
    rounding_mode text NOT NULL,
    overnight_threshold_hours integer NOT NULL
);


--
-- Name: tbl_tarifas_margin_policies; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_margin_policies (
    id text NOT NULL,
    country_id uuid NOT NULL,
    warn_below numeric NOT NULL,
    critical_below numeric NOT NULL,
    require_reason_below numeric NOT NULL,
    block_on_loss boolean NOT NULL
);


--
-- Name: tbl_tarifas_party_variables; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_party_variables (
    id text NOT NULL,
    party_id text NOT NULL,
    key text NOT NULL,
    label text NOT NULL,
    kind text NOT NULL,
    origin text NOT NULL,
    default_value text,
    unit text,
    active boolean NOT NULL
);


--
-- Name: tbl_tarifas_pricing_rules; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_pricing_rules (
    id text NOT NULL,
    country_id uuid,
    scope text,
    party_id text,
    code text NOT NULL,
    name text NOT NULL,
    stage text NOT NULL,
    priority integer NOT NULL,
    stacking text NOT NULL,
    exclusion_group text,
    conditions jsonb NOT NULL,
    expression jsonb NOT NULL,
    description text,
    reason text,
    effect text,
    builder jsonb,
    condition_builder jsonb,
    is_adhoc boolean NOT NULL,
    active boolean NOT NULL,
    effective_from text,
    effective_to text,
    version integer NOT NULL,
    base_method text,
    applies_to_base jsonb,
    category text,
    CONSTRAINT ck_tarifas_pricing_rules_applies_to_base CHECK (((applies_to_base IS NULL) OR ((jsonb_typeof(applies_to_base) = 'array'::text) AND (applies_to_base <@ '["PER_KM", "PER_UNIT", "FIXED", "VOLUME", "TENDERING"]'::jsonb)))),
    CONSTRAINT ck_tarifas_pricing_rules_base_method CHECK (((base_method IS NULL) OR ((stage = 'BASE'::text) AND (base_method = ANY (ARRAY['PER_KM'::text, 'PER_UNIT'::text, 'FIXED'::text, 'VOLUME'::text]))))),
    CONSTRAINT ck_tarifas_pricing_rules_category CHECK (((category IS NULL) OR (category = ANY (ARRAY['VARIABLE'::text, 'MODIFIER'::text, 'SURCHARGE'::text, 'ADJUSTMENT'::text, 'TAX'::text])))),
    CONSTRAINT ck_tarifas_pricing_rules_exclusive_only_base CHECK (((stacking <> 'EXCLUSIVE'::text) OR (stage = 'BASE'::text)))
);


--
-- Name: COLUMN tbl_tarifas_pricing_rules.base_method; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_tarifas_pricing_rules.base_method IS 'Forma de cobro que declara una regla BASE (NULL = se deduce de la expresión). Solo etapa BASE.';


--
-- Name: COLUMN tbl_tarifas_pricing_rules.applies_to_base; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_tarifas_pricing_rules.applies_to_base IS 'Formas de cobro de la base a las que está ligado el ajuste (NULL o [] = aplica con cualquier base). Solo etapas que no son BASE.';


--
-- Name: COLUMN tbl_tarifas_pricing_rules.category; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_tarifas_pricing_rules.category IS 'Etiqueta de reporte de la regla (VARIABLE, MODIFIER, SURCHARGE, ADJUSTMENT, TAX). No afecta el cálculo: el orden lo da la prioridad dentro de la fase.';


--
-- Name: tbl_tarifas_pricing_templates; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_pricing_templates (
    id text NOT NULL,
    country_id uuid NOT NULL,
    name text NOT NULL,
    trip jsonb NOT NULL
);


--
-- Name: tbl_tarifas_proforma_claims; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_proforma_claims (
    id text NOT NULL,
    country_id uuid NOT NULL,
    proforma_id text NOT NULL,
    phase_id text NOT NULL,
    phase_name text NOT NULL,
    raised_by text NOT NULL,
    raised_role text,
    reason text NOT NULL,
    status text NOT NULL,
    appeal_reason text,
    appealed_by text,
    appealed_at timestamp with time zone,
    resolved_by text,
    resolved_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: tbl_tarifas_proforma_email_config; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_proforma_email_config (
    id text NOT NULL,
    country_id uuid NOT NULL,
    recipients jsonb NOT NULL,
    include_carrier_email boolean NOT NULL,
    subject_template text NOT NULL,
    body_template text NOT NULL,
    mode text NOT NULL
);


--
-- Name: tbl_tarifas_proforma_flow_phases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_proforma_flow_phases (
    id text NOT NULL,
    country_id uuid NOT NULL,
    "position" integer NOT NULL,
    name text NOT NULL,
    approver_type text NOT NULL,
    role_name text,
    user_id text,
    approver_label text NOT NULL,
    active boolean NOT NULL
);


--
-- Name: tbl_tarifas_proforma_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_proforma_items (
    id text NOT NULL,
    proforma_id text NOT NULL,
    settlement_id text NOT NULL,
    state text NOT NULL,
    exclusion_reason text,
    amount numeric NOT NULL
);


--
-- Name: tbl_tarifas_proforma_phases; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_proforma_phases (
    id text NOT NULL,
    proforma_id text NOT NULL,
    "position" integer NOT NULL,
    name text NOT NULL,
    approver_type text NOT NULL,
    role_name text,
    user_id text,
    approver_label text NOT NULL,
    state text NOT NULL,
    decided_by text,
    decided_at timestamp with time zone,
    comment text,
    removed_by text
);


--
-- Name: tbl_tarifas_proformas; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_proformas (
    id text NOT NULL,
    country_id uuid NOT NULL,
    number text NOT NULL,
    carrier_id uuid NOT NULL,
    carrier_name text NOT NULL,
    status text NOT NULL,
    currency text NOT NULL,
    total_amount numeric NOT NULL,
    created_by text NOT NULL,
    email_sent_at timestamp with time zone,
    notes text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: tbl_tarifas_rate_table_rows; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_rate_table_rows (
    id text NOT NULL,
    table_id text NOT NULL,
    key jsonb NOT NULL,
    amount numeric NOT NULL,
    row_order integer NOT NULL,
    active boolean NOT NULL,
    extra_values jsonb
);


--
-- Name: tbl_tarifas_rate_tables; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_rate_tables (
    id text NOT NULL,
    country_id uuid NOT NULL,
    party_id text,
    code text NOT NULL,
    name text NOT NULL,
    key_columns jsonb NOT NULL,
    active boolean NOT NULL,
    value_columns jsonb
);


--
-- Name: tbl_tarifas_settlement_parties; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_settlement_parties (
    id text NOT NULL,
    carrier_id uuid NOT NULL,
    status text NOT NULL,
    notes text
);


--
-- Name: tbl_tarifas_settlements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_settlements (
    id text NOT NULL,
    country_id uuid NOT NULL,
    trip_id uuid NOT NULL,
    party_id text,
    number text NOT NULL,
    trip_number text NOT NULL,
    settlement_date text NOT NULL,
    status text NOT NULL,
    currency text NOT NULL,
    total_amount numeric NOT NULL,
    notes text,
    margin_reason text,
    margin_status text,
    margin_amount numeric,
    margin_pct numeric,
    cost_total numeric,
    cost_model_id text,
    trip_info jsonb NOT NULL,
    trip_edits jsonb NOT NULL,
    trip jsonb NOT NULL,
    trace jsonb NOT NULL,
    discarded jsonb NOT NULL,
    stage_subtotals jsonb NOT NULL,
    warnings jsonb NOT NULL,
    overrides jsonb NOT NULL,
    adhoc_rules jsonb NOT NULL,
    excluded_seqs jsonb NOT NULL,
    returns jsonb NOT NULL,
    superseded_by text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    rules_used jsonb DEFAULT '[]'::jsonb NOT NULL,
    cargo_value numeric,
    allocation jsonb,
    orders jsonb,
    base_change jsonb,
    void_kind text,
    void_reason text,
    claim_id text,
    from_claim_id text
);


--
-- Name: tbl_tarifas_trip_order_marks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_trip_order_marks (
    id text NOT NULL,
    country_id uuid NOT NULL,
    trip_id uuid NOT NULL,
    order_id uuid NOT NULL,
    mark text NOT NULL,
    reason text,
    actor text
);


--
-- Name: tbl_tarifas_trip_tender_awards; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_trip_tender_awards (
    id text NOT NULL,
    country_id uuid NOT NULL,
    trip_id uuid NOT NULL,
    carrier_id uuid NOT NULL,
    amount numeric NOT NULL,
    awarded_at timestamp with time zone,
    actor text,
    notes text,
    CONSTRAINT ck_tarifas_trip_tender_awards_amount CHECK ((amount >= (0)::numeric))
);


--
-- Name: tbl_tarifas_zone_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tarifas_zone_groups (
    id text NOT NULL,
    country_id uuid NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    zone_codes jsonb NOT NULL,
    status text NOT NULL
);


--
-- Name: tbl_tariff_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tariff_types (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    description text,
    orden smallint DEFAULT 0 NOT NULL,
    activo boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: TABLE tbl_tariff_types; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.tbl_tariff_types IS 'Catálogo de tipos de tarifa (borrador, 2026-09-16): km, unidad, fija, volumen, tendering. "tendering" sin mecánica definida todavía — ver pregunta abierta en el documento de origen.';


--
-- Name: tbl_tipos_camion; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tipos_camion (
    codigo text NOT NULL,
    etiqueta text NOT NULL,
    descripcion text NOT NULL,
    capacidad_kg numeric(10,2) NOT NULL,
    capacidad_m3 numeric(10,2) NOT NULL,
    km_por_litro numeric(6,2) NOT NULL,
    orden smallint NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_tipos_camion_capacidad_kg CHECK ((capacidad_kg > (0)::numeric)),
    CONSTRAINT ck_tipos_camion_capacidad_m3 CHECK ((capacidad_m3 > (0)::numeric)),
    CONSTRAINT ck_tipos_camion_km_por_litro CHECK ((km_por_litro > (0)::numeric))
);


--
-- Name: tbl_tracking_client_access; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_client_access (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    app_user_id uuid NOT NULL,
    delivery_point_id uuid,
    final_customer_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_tracking_client_access_target CHECK (((delivery_point_id IS NOT NULL) OR (final_customer_id IS NOT NULL)))
);


--
-- Name: tbl_tracking_consents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_consents (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    app_user_id uuid NOT NULL,
    version text NOT NULL,
    consented_at timestamp with time zone DEFAULT now() NOT NULL,
    device_id text
);


--
-- Name: tbl_tracking_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_events (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    route_id uuid,
    dispatch_guide_id uuid,
    event_type character varying(50) NOT NULL,
    event_status character varying(50) NOT NULL,
    event_time timestamp with time zone DEFAULT now(),
    latitude numeric(10,8),
    longitude numeric(11,8),
    notes text,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now(),
    distance_m integer,
    client_id uuid,
    CONSTRAINT ck_tracking_events_distance_m CHECK (((distance_m IS NULL) OR (distance_m >= 0)))
);


--
-- Name: tbl_tracking_evidences; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_evidences (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    route_id uuid NOT NULL,
    dispatch_guide_id uuid NOT NULL,
    kind text NOT NULL,
    storage_key text NOT NULL,
    mime_type text NOT NULL,
    size_bytes integer,
    captured_at timestamp with time zone,
    latitude numeric(10,8),
    longitude numeric(11,8),
    client_id uuid,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    order_id uuid,
    order_number text,
    storage_bucket text,
    CONSTRAINT ck_tracking_evidence_kind CHECK ((kind = ANY (ARRAY['photo_invoice'::text, 'photo_product'::text, 'photo_return'::text, 'signature'::text, 'photo_other'::text])))
);


--
-- Name: COLUMN tbl_tracking_evidences.order_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_tracking_evidences.order_id IS 'Pedido de la parada al subir la evidencia (dispatch_guides.order_id).';


--
-- Name: COLUMN tbl_tracking_evidences.order_number; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_tracking_evidences.order_number IS 'Número del pedido al subir la evidencia (copia legible).';


--
-- Name: COLUMN tbl_tracking_evidences.storage_bucket; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_tracking_evidences.storage_bucket IS 'Bucket S3 del archivo; NULL = bucket del stack tracking.';


--
-- Name: tbl_tracking_last_positions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_last_positions (
    route_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    latitude numeric(10,8) NOT NULL,
    longitude numeric(11,8) NOT NULL,
    speed_mps numeric,
    heading_deg numeric,
    battery_pct smallint,
    recorded_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_tracking_reviews; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_reviews (
    route_id uuid NOT NULL,
    organization_id uuid NOT NULL,
    reviewed_by uuid NOT NULL,
    reviewed_at timestamp with time zone DEFAULT now() NOT NULL,
    note text
);


--
-- Name: tbl_tracking_stop_visits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_tracking_stop_visits (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    route_id uuid NOT NULL,
    guide_id uuid NOT NULL,
    arrived_at timestamp with time zone NOT NULL,
    departed_at timestamp with time zone,
    dwell_seconds integer,
    arrival_distance_m integer,
    completed_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_tracking_stop_visits_distance CHECK (((arrival_distance_m IS NULL) OR (arrival_distance_m >= 0))),
    CONSTRAINT ck_tracking_stop_visits_dwell CHECK (((dwell_seconds IS NULL) OR (dwell_seconds >= 0))),
    CONSTRAINT ck_tracking_stop_visits_order CHECK (((departed_at IS NULL) OR (departed_at >= arrived_at)))
);


--
-- Name: tbl_user_scopes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_user_scopes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    app_user_id uuid NOT NULL,
    role_id uuid,
    country_id uuid,
    warehouse_id uuid,
    customer_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_vehicle_types; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_vehicle_types (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    name character varying(100) NOT NULL,
    description text,
    icon character varying(50) DEFAULT 'ri-truck-line'::character varying,
    status character varying(20) DEFAULT 'activo'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    CONSTRAINT ck_vehicle_types_status CHECK (((status)::text = ANY (ARRAY[('activo'::character varying)::text, ('inactivo'::character varying)::text])))
);


--
-- Name: tbl_vehicles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_vehicles (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    carrier_id uuid,
    plate character varying(50) NOT NULL,
    brand character varying(100),
    model character varying(100),
    year integer,
    vehicle_type character varying(50) NOT NULL,
    capacity_weight numeric(10,2),
    capacity_volume numeric(10,2),
    fuel_type character varying(50),
    status character varying(50) DEFAULT 'active'::character varying,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    pallets integer,
    image_url text,
    notes text,
    container_width numeric,
    container_height numeric,
    container_length numeric,
    container_unit text DEFAULT 'cm'::text NOT NULL,
    country_id uuid,
    CONSTRAINT ck_vehicles_container_dimensions CHECK (((COALESCE(container_width, (1)::numeric) > (0)::numeric) AND (COALESCE(container_height, (1)::numeric) > (0)::numeric) AND (COALESCE(container_length, (1)::numeric) > (0)::numeric))),
    CONSTRAINT ck_vehicles_container_unit CHECK ((container_unit = ANY (ARRAY['cm'::text, 'in'::text, 'ft'::text])))
);


--
-- Name: COLUMN tbl_vehicles.country_id; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_vehicles.country_id IS 'Pais donde opera el vehiculo. Planificacion arma los viajes de un almacen solo con la flota propia de su pais (sql/71).';


--
-- Name: tbl_warehouses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_warehouses (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    country_id uuid NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    timezone text NOT NULL,
    currency_id text,
    address text,
    latitude numeric,
    longitude numeric,
    active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    source_system text,
    external_code character varying(4)
);


--
-- Name: COLUMN tbl_warehouses.source_system; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_warehouses.source_system IS 'Instancia de EFLOW de donde viene el almacén: EFLOW_OLO (CR), EFLOW_FEBECA, EFLOW_BEVAL (VE).';


--
-- Name: COLUMN tbl_warehouses.external_code; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_warehouses.external_code IS 'EFLOW ALMACENES.IDALMACEN. Único por source_system.';


--
-- Name: tbl_wms_expediciones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_wms_expediciones (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    organization_id uuid NOT NULL,
    warehouse_id uuid NOT NULL,
    id_compania text NOT NULL,
    id_sucursal text DEFAULT '0001'::text NOT NULL,
    expedicion text NOT NULL,
    tipo_expedicion text NOT NULL,
    estado text NOT NULL,
    situacion text NOT NULL,
    avance_pct numeric DEFAULT 0 NOT NULL,
    ruta text,
    cliente_code text NOT NULL,
    nombre_cliente text NOT NULL,
    final_customer_id uuid,
    cant_lineas integer DEFAULT 0 NOT NULL,
    muelle_asignado text,
    fecha_expedicion date,
    fecha_planificada date,
    prioridad integer,
    numero_viaje_wmh text,
    observaciones text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    viaje_asignado_at timestamp with time zone,
    viaje_asignado_por text
);


--
-- Name: COLUMN tbl_wms_expediciones.numero_viaje_wmh; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_wms_expediciones.numero_viaje_wmh IS 'Número de viaje. A futuro lo ESCRIBE el TMS/Planificación (no el WMH). En la simulación se actualiza por UPDATE desde la API eflow-sim.';


--
-- Name: tbl_wms_expediciones_detalle; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_wms_expediciones_detalle (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    expedicion_id uuid NOT NULL,
    id_linea integer NOT NULL,
    id_articulo text,
    descripcion text,
    cantidad numeric,
    peso numeric,
    volumen numeric,
    guia_fiscal text,
    prioridad integer,
    estado text,
    situacion text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: tbl_zones; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tbl_zones (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    status text DEFAULT 'active'::text NOT NULL,
    organization_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    country_id uuid NOT NULL,
    code text,
    geofence jsonb,
    color text,
    dias_anticipo smallint DEFAULT 1 NOT NULL,
    tipo_zona text,
    CONSTRAINT ck_zones_dias_anticipo CHECK ((dias_anticipo >= 0)),
    CONSTRAINT ck_zones_geofence_geojson CHECK (((geofence IS NULL) OR ((geofence ->> 'type'::text) = ANY (ARRAY['Polygon'::text, 'MultiPolygon'::text])))),
    CONSTRAINT ck_zones_status CHECK ((status = ANY (ARRAY['active'::text, 'inactive'::text]))),
    CONSTRAINT ck_zones_tipo_zona CHECK (((tipo_zona IS NULL) OR (tipo_zona = ANY (ARRAY['corta'::text, 'larga'::text]))))
);


--
-- Name: COLUMN tbl_zones.dias_anticipo; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_zones.dias_anticipo IS 'Dias de anticipo de la ventana de liberacion del OMS para los pedidos de esta zona. Default 1. Fuente que reemplaza a oms_rule_configs.dias_prep_picking (handoff 2026-11-09).';


--
-- Name: COLUMN tbl_zones.tipo_zona; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.tbl_zones.tipo_zona IS 'Clasificacion de la zona: corta | larga. La usa Planificacion; el OMS no la lee.';


--
-- Name: tracking_client_access; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.tracking_client_access AS
 SELECT id,
    organization_id,
    app_user_id,
    delivery_point_id,
    final_customer_id,
    created_at
   FROM public.tbl_tracking_client_access;


--
-- Name: tracking_stop_visits; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.tracking_stop_visits AS
 SELECT id,
    organization_id,
    route_id,
    guide_id,
    arrived_at,
    departed_at,
    dwell_seconds,
    arrival_distance_m,
    completed_at,
    created_at
   FROM public.tbl_tracking_stop_visits;


--
-- Name: vw_costo_fijo_mensual; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_costo_fijo_mensual AS
 SELECT tc.codigo AS codigo_camion,
    tc.etiqueta,
    COALESCE(cond.total, (0)::numeric) AS total_conductor,
    COALESCE(ayud.total, (0)::numeric) AS total_ayudante,
    COALESCE(otro.total, (0)::numeric) AS total_otros,
    d.monto_mensual AS depreciacion_mensual,
    ((COALESCE(cond.total, (0)::numeric) + COALESCE(otro.total, (0)::numeric)) + d.monto_mensual) AS fijo_sin_ayudante,
    (((COALESCE(cond.total, (0)::numeric) + COALESCE(otro.total, (0)::numeric)) + d.monto_mensual) + COALESCE(ayud.total, (0)::numeric)) AS fijo_con_ayudante
   FROM ((((public.tbl_tipos_camion tc
     JOIN public.tbl_depreciacion d ON ((d.codigo_camion = tc.codigo)))
     LEFT JOIN ( SELECT sum(tbl_costos_fijos.monto) AS total
           FROM public.tbl_costos_fijos
          WHERE ((tbl_costos_fijos.categoria = 'conductor'::public.costo_fijo_categoria) AND tbl_costos_fijos.activo)) cond ON (true))
     LEFT JOIN ( SELECT sum(tbl_costos_fijos.monto) AS total
           FROM public.tbl_costos_fijos
          WHERE ((tbl_costos_fijos.categoria = 'ayudante'::public.costo_fijo_categoria) AND tbl_costos_fijos.activo)) ayud ON (true))
     LEFT JOIN ( SELECT sum(tbl_costos_fijos.monto) AS total
           FROM public.tbl_costos_fijos
          WHERE ((tbl_costos_fijos.categoria = 'otros'::public.costo_fijo_categoria) AND tbl_costos_fijos.activo)) otro ON (true));


--
-- Name: vw_costo_variable_por_km; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_costo_variable_por_km AS
 WITH km_anual AS (
         SELECT tbl_parametros_globales.valor AS v
           FROM public.tbl_parametros_globales
          WHERE (tbl_parametros_globales.clave = 'km_anual'::text)
        )
 SELECT cv.id,
    cv.componente,
    cv.frecuencia,
    cv.cantidad,
    t.codigo_camion,
    t.frecuencia_valor,
    t.costo_valor,
        CASE cv.frecuencia
            WHEN 'km'::public.frecuencia_tipo THEN (t.costo_valor / NULLIF(t.frecuencia_valor, (0)::numeric))
            WHEN 'year'::public.frecuencia_tipo THEN (t.costo_valor / NULLIF((t.frecuencia_valor * ( SELECT km_anual.v
               FROM km_anual)), (0)::numeric))
            WHEN 'month'::public.frecuencia_tipo THEN (t.costo_valor / NULLIF((( SELECT km_anual.v
               FROM km_anual) / 12.0), (0)::numeric))
            ELSE NULL::numeric
        END AS costo_por_km
   FROM (public.tbl_costos_variables cv
     CROSS JOIN LATERAL ( VALUES ('t1'::text,cv.freq_t1,cv.costo_t1), ('t3'::text,cv.freq_t3,cv.costo_t3), ('t5'::text,cv.freq_t5,cv.costo_t5)) t(codigo_camion, frecuencia_valor, costo_valor))
  WHERE cv.activo;


--
-- Name: vw_return_collection_assignments; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_return_collection_assignments AS
 SELECT a.id,
    a.allocation_id,
    a.request_item_id,
    a.attempt_id,
    a.quantity,
    a.event_id,
    a.created_at,
    b.request_id,
    b.plan_trip_id,
    b.plan_stop_id,
    b.route_id,
    b.dispatch_guide_id,
    b.state AS allocation_state
   FROM (public.tbl_return_collection_assignments a
     JOIN public.tbl_return_collection_allocations b ON ((b.id = a.allocation_id)));


--
-- Name: vw_return_collection_item_balances; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_return_collection_item_balances AS
 SELECT i.id AS request_item_id,
    i.request_id,
    i.order_item_id,
    i.quantity AS requested,
    COALESCE(sum(r.quantity), (0)::bigint) AS collected,
    COALESCE(sum(a.quantity) FILTER (WHERE ((r.attempt_id IS NULL) AND (b.state = ANY (ARRAY['planned'::text, 'executing'::text])))), (0)::bigint) AS reserved,
    ((i.quantity - COALESCE(sum(r.quantity), (0)::bigint)) - COALESCE(sum(a.quantity) FILTER (WHERE ((r.attempt_id IS NULL) AND (b.state = ANY (ARRAY['planned'::text, 'executing'::text])))), (0)::bigint)) AS remaining
   FROM (((public.tbl_return_request_items i
     LEFT JOIN public.tbl_return_collection_assignments a ON ((a.request_item_id = i.id)))
     LEFT JOIN public.tbl_return_collection_allocations b ON ((b.id = a.allocation_id)))
     LEFT JOIN public.tbl_return_collection_results r ON ((r.attempt_id = a.attempt_id)))
  GROUP BY i.id, i.request_id, i.order_item_id, i.quantity;


--
-- Name: vw_return_collection_candidates; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_return_collection_candidates AS
 WITH eligible AS MATERIALIZED (
         SELECT r.id AS request_id,
            r.organization_id,
            r.customer_id,
            o.order_id,
            ((o.snapshot ->> 'warehouse_id'::text))::uuid AS warehouse_id,
            ((o.snapshot ->> 'country_id'::text))::uuid AS country_id,
            o.snapshot
           FROM (public.tbl_return_requests r
             JOIN public.tbl_return_request_origins o ON ((o.request_id = r.id)))
          WHERE (((r.status)::text = 'aprobada'::text) AND (r.collection_contract_version = 2) AND (((o.snapshot -> 'planning'::text) ->> 'capacity_complete'::text) = 'true'::text) AND (NOT (EXISTS ( SELECT 1
                   FROM public.tbl_return_collection_allocations a
                  WHERE ((a.request_id = r.id) AND (a.state = ANY (ARRAY['planned'::text, 'executing'::text])))))))
        ), lines AS (
         SELECT e.request_id,
            e.organization_id,
            e.customer_id,
            e.order_id,
            e.warehouse_id,
            e.country_id,
            e.snapshot,
            b.request_item_id,
            b.order_item_id,
            b.remaining,
            (ceil((((((s.item ->> 'source_weight_kg'::text))::numeric * (b.remaining)::numeric) / NULLIF(((s.item ->> 'source_quantity'::text))::numeric, (0)::numeric)) * (100)::numeric)) / (100)::numeric) AS weight_kg,
            (ceil((((((s.item ->> 'source_volume_m3'::text))::numeric * (b.remaining)::numeric) / NULLIF(((s.item ->> 'source_quantity'::text))::numeric, (0)::numeric)) * (10000)::numeric)) / (10000)::numeric) AS volume_m3
           FROM ((eligible e
             JOIN public.vw_return_collection_item_balances b ON (((b.request_id = e.request_id) AND (b.remaining > 0))))
             JOIN LATERAL ( SELECT item.value AS item
                   FROM jsonb_array_elements(((e.snapshot -> 'planning'::text) -> 'items'::text)) item(value)
                  WHERE ((item.value ->> 'order_item_id'::text) = (b.order_item_id)::text)
                 LIMIT 1) s ON (true))
        )
 SELECT request_id,
    organization_id,
    customer_id,
    order_id,
    warehouse_id,
    country_id,
    snapshot,
    sum(weight_kg) AS weight_kg,
    sum(volume_m3) AS volume_m3,
    5 AS service_minutes,
    jsonb_agg(jsonb_build_object('request_item_id', request_item_id, 'order_item_id', order_item_id, 'quantity', remaining, 'weight_kg', (weight_kg)::text, 'volume_m3', (volume_m3)::text) ORDER BY request_item_id) AS items
   FROM lines
  GROUP BY request_id, organization_id, customer_id, order_id, warehouse_id, country_id, snapshot
 HAVING (bool_and(((weight_kg IS NOT NULL) AND (volume_m3 IS NOT NULL) AND (weight_kg > (0)::numeric) AND (volume_m3 > (0)::numeric) AND ((weight_kg)::text <> ALL (ARRAY['NaN'::text, 'Infinity'::text])) AND ((volume_m3)::text <> ALL (ARRAY['NaN'::text, 'Infinity'::text])))) AND (count(*) = ( SELECT count(*) AS count
           FROM public.vw_return_collection_item_balances b
          WHERE ((b.request_id = lines.request_id) AND (b.remaining > 0)))));


--
-- Name: vw_return_trips; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_return_trips AS
 SELECT r.id AS route_id,
    r.organization_id,
    r.route_number,
    r.route_date,
    r.plan_trip_id,
    r.status AS route_status,
    r.driver_id,
    d.full_name AS driver_name,
    r.carrier_id,
    c.name AS carrier_name,
    s.country_id,
    (count(rt.id))::integer AS total_returns,
    (count(rt.id) FILTER (WHERE ((COALESCE(rt.status, 'pending'::character varying))::text = ANY (ARRAY[('received'::character varying)::text, ('completed'::character varying)::text]))))::integer AS received_returns,
    (count(rt.id) FILTER (WHERE ((COALESCE(rt.status, 'pending'::character varying))::text = ANY (ARRAY[('pending'::character varying)::text, ('approved'::character varying)::text, ('in_review'::character varying)::text]))))::integer AS pending_returns,
    max(rt.return_date) AS last_return_at,
    ( SELECT (count(*))::integer AS count
           FROM public.tbl_return_forms f
          WHERE (f.route_id = r.id)) AS forms_count,
    (count(rt.id) FILTER (WHERE ((COALESCE(rt.status, 'pending'::character varying))::text = ANY (ARRAY[('pending'::character varying)::text, ('approved'::character varying)::text]))))::integer AS open_returns,
    (count(rt.id) FILTER (WHERE ((rt.status)::text = 'in_review'::text)))::integer AS incident_returns
   FROM (((((public.tbl_routes r
     JOIN public.tbl_stores s ON ((s.id = r.store_id)))
     JOIN public.tbl_dispatch_guides g ON ((g.route_id = r.id)))
     JOIN public.tbl_returns rt ON ((rt.dispatch_guide_id = g.id)))
     LEFT JOIN public.tbl_drivers d ON ((d.id = r.driver_id)))
     LEFT JOIN public.tbl_carriers c ON ((c.id = r.carrier_id)))
  GROUP BY r.id, r.organization_id, r.route_number, r.route_date, r.plan_trip_id, r.status, r.driver_id, d.full_name, r.carrier_id, c.name, s.country_id;


--
-- Name: vw_tarifas_devoluciones; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_tarifas_devoluciones AS
 SELECT rt.id,
    g.route_id,
    rt.dispatch_guide_id,
    rt.return_number,
    rt.return_type,
    rt.reason,
    rt.product_code,
    rt.product_name,
    rt.quantity,
    rt.status
   FROM (public.tbl_returns rt
     JOIN public.tbl_dispatch_guides g ON ((g.id = rt.dispatch_guide_id)));


--
-- Name: VIEW vw_tarifas_devoluciones; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON VIEW public.vw_tarifas_devoluciones IS 'Devoluciones por viaje para precargar la liquidación (ORM: entidad tripReturn). Solo lectura.';


--
-- Name: vw_tarifas_viaje_cargas; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_tarifas_viaje_cargas AS
 WITH pedidos AS (
         SELECT DISTINCT g.route_id,
            g.order_id
           FROM public.tbl_dispatch_guides g
          WHERE ((g.order_id IS NOT NULL) AND (g.route_id IS NOT NULL))
        )
 SELECT (((p.route_id)::text || ':'::text) || COALESCE((o.customer_id)::text, 'sin-casa'::text)) AS id,
    p.route_id,
    o.customer_id,
    c.code AS customer_code,
    c.name AS customer_name,
    COALESCE(sum(o.total_amount), (0)::numeric) AS value,
    COALESCE(sum(o.total_weight), (0)::numeric) AS weight_kg,
    COALESCE(sum(o.total_volume), (0)::numeric) AS volume_m3,
    (COALESCE(sum(o.total_items), (0)::bigint))::integer AS items,
    (count(DISTINCT o.id))::integer AS orders
   FROM ((pedidos p
     JOIN public.tbl_orders o ON ((o.id = p.order_id)))
     LEFT JOIN public.tbl_customers c ON ((c.id = o.customer_id)))
  GROUP BY p.route_id, o.customer_id, c.code, c.name;


--
-- Name: vw_tarifas_viaje_pedidos; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_tarifas_viaje_pedidos AS
 SELECT g.id,
    g.route_id,
    g.guide_number,
    g.sequence_number,
    g.delivery_status,
    g.order_id,
    o.order_number,
    o.customer_id,
    c.code AS customer_code,
    c.name AS customer_name,
    COALESCE(o.total_amount, (0)::numeric) AS value,
    COALESCE(o.total_weight, (0)::numeric) AS weight_kg,
    COALESCE(o.total_volume, (0)::numeric) AS volume_m3,
    COALESCE(o.total_items, 0) AS items,
    m.mark,
    m.reason AS mark_reason
   FROM (((public.tbl_dispatch_guides g
     LEFT JOIN public.tbl_orders o ON ((o.id = g.order_id)))
     LEFT JOIN public.tbl_customers c ON ((c.id = o.customer_id)))
     LEFT JOIN public.tbl_tarifas_trip_order_marks m ON (((m.trip_id = g.route_id) AND (m.order_id = g.order_id))))
  WHERE (g.route_id IS NOT NULL);


--
-- Name: vw_tarifas_viajes; Type: VIEW; Schema: public; Owner: -
--

CREATE VIEW public.vw_tarifas_viajes AS
 SELECT r.id,
    s.country_id,
    r.route_number,
    to_char((r.route_date)::timestamp with time zone, 'YYYY-MM-DD'::text) AS route_date,
        CASE lower(btrim((COALESCE(r.status, ''::character varying))::text))
            WHEN 'completada'::text THEN 'completed'::text
            WHEN 'completado'::text THEN 'completed'::text
            WHEN 'completed'::text THEN 'completed'::text
            WHEN 'planificada'::text THEN 'planned'::text
            WHEN 'planificado'::text THEN 'planned'::text
            WHEN 'planned'::text THEN 'planned'::text
            WHEN 'en_ruta'::text THEN 'in_progress'::text
            WHEN 'en ruta'::text THEN 'in_progress'::text
            WHEN 'en tránsito'::text THEN 'in_progress'::text
            WHEN 'in_progress'::text THEN 'in_progress'::text
            WHEN 'active'::text THEN 'in_progress'::text
            WHEN 'despachado'::text THEN 'in_progress'::text
            WHEN 'anulado'::text THEN 'cancelled'::text
            WHEN 'anulada'::text THEN 'cancelled'::text
            WHEN 'cancelled'::text THEN 'cancelled'::text
            ELSE lower(btrim((COALESCE(r.status, ''::character varying))::text))
        END AS status,
    r.carrier_id,
    c.name AS carrier_name,
    c.is_flota_propia,
    r.driver_id,
    d.full_name AS driver_name,
    d.document AS driver_document,
    r.vehicle_id,
    v.plate AS vehicle_plate,
    v.vehicle_type,
    v.capacity_weight,
    v.capacity_volume,
    r.route_type_id AS dest_zone_id,
    z.code AS dest_zone_code,
    z.name AS dest_zone_name,
    r.total_distance,
    r.total_stops,
    r.completed_stops,
    r.total_weight,
    r.total_volume,
    r.actual_start_time,
    r.actual_end_time,
        CASE
            WHEN ((r.actual_start_time IS NOT NULL) AND (r.actual_end_time > r.actual_start_time)) THEN round((EXTRACT(epoch FROM (r.actual_end_time - r.actual_start_time)) / (3600)::numeric), 2)
            ELSE NULL::numeric
        END AS duration_hours,
    gc.guide_count,
    ( SELECT (count(*))::integer AS count
           FROM (public.tbl_returns rt
             JOIN public.tbl_dispatch_guides g ON ((g.id = rt.dispatch_guide_id)))
          WHERE (g.route_id = r.id)) AS return_count,
    ( SELECT st.id
           FROM public.tbl_tarifas_settlements st
          WHERE ((st.trip_id = r.id) AND (st.status <> 'Anulado'::text))
         LIMIT 1) AS settlement_id,
    gc.delivered_guides,
    ev.novedad_count,
    ev.pickup_count
   FROM (((((((public.tbl_routes r
     JOIN public.tbl_stores s ON ((s.id = r.store_id)))
     LEFT JOIN public.tbl_carriers c ON ((c.id = r.carrier_id)))
     LEFT JOIN public.tbl_drivers d ON ((d.id = r.driver_id)))
     LEFT JOIN public.tbl_vehicles v ON ((v.id = r.vehicle_id)))
     LEFT JOIN public.tbl_zones z ON ((z.id = r.route_type_id)))
     CROSS JOIN LATERAL ( SELECT (count(*))::integer AS guide_count,
            (count(*) FILTER (WHERE (lower((COALESCE(g.delivery_status, ''::character varying))::text) = 'delivered'::text)))::integer AS delivered_guides
           FROM public.tbl_dispatch_guides g
          WHERE (g.route_id = r.id)) gc)
     CROSS JOIN LATERAL ( SELECT (count(*) FILTER (WHERE ((e.event_type)::text = 'incident'::text)))::integer AS novedad_count,
            (count(*) FILTER (WHERE ((e.event_type)::text = 'pickup'::text)))::integer AS pickup_count
           FROM public.tbl_tracking_events e
          WHERE (e.route_id = r.id)) ev);


--
-- Name: VIEW vw_tarifas_viajes; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON VIEW public.vw_tarifas_viajes IS 'Viajes de guía de despacho tal como los lee el liquidador (ORM: entidad trip). Solo lectura.';


--
-- Name: tbl_events_default; Type: TABLE ATTACH; Schema: audit; Owner: -
--

ALTER TABLE ONLY audit.tbl_events ATTACH PARTITION audit.tbl_events_default DEFAULT;


--
-- Name: tbl_costos_fijos id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_costos_fijos ALTER COLUMN id SET DEFAULT nextval('public.seq_costos_fijos_id'::regclass);


--
-- Name: tbl_costos_variables id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_costos_variables ALTER COLUMN id SET DEFAULT nextval('public.seq_costos_variables_id'::regclass);


--
-- Name: tbl_events pk_events; Type: CONSTRAINT; Schema: audit; Owner: -
--

ALTER TABLE ONLY audit.tbl_events
    ADD CONSTRAINT pk_events PRIMARY KEY (id, occurred_at);


--
-- Name: tbl_tracked_tables pk_tracked_tables; Type: CONSTRAINT; Schema: audit; Owner: -
--

ALTER TABLE ONLY audit.tbl_tracked_tables
    ADD CONSTRAINT pk_tracked_tables PRIMARY KEY (table_name);


--
-- Name: tbl_events_default tbl_events_default_pkey; Type: CONSTRAINT; Schema: audit; Owner: -
--

ALTER TABLE ONLY audit.tbl_events_default
    ADD CONSTRAINT tbl_events_default_pkey PRIMARY KEY (id, occurred_at);


--
-- Name: tbl_addresses pk_addresses; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_addresses
    ADD CONSTRAINT pk_addresses PRIMARY KEY (id);


--
-- Name: tbl_app_modules pk_app_modules; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_app_modules
    ADD CONSTRAINT pk_app_modules PRIMARY KEY (key);


--
-- Name: tbl_app_users pk_app_users; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_app_users
    ADD CONSTRAINT pk_app_users PRIMARY KEY (id);


--
-- Name: tbl_auth_credentials pk_auth_credentials; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_auth_credentials
    ADD CONSTRAINT pk_auth_credentials PRIMARY KEY (auth_user_id);


--
-- Name: tbl_branches pk_branch; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_branches
    ADD CONSTRAINT pk_branch PRIMARY KEY (id);


--
-- Name: tbl_carriers pk_carriers; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_carriers
    ADD CONSTRAINT pk_carriers PRIMARY KEY (id);


--
-- Name: tbl_contacts pk_contacts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contacts
    ADD CONSTRAINT pk_contacts PRIMARY KEY (id);


--
-- Name: tbl_contract_documents pk_contract_documents; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contract_documents
    ADD CONSTRAINT pk_contract_documents PRIMARY KEY (id);


--
-- Name: tbl_contracts pk_contracts; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contracts
    ADD CONSTRAINT pk_contracts PRIMARY KEY (id);


--
-- Name: tbl_costos_fijos pk_costos_fijos; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_costos_fijos
    ADD CONSTRAINT pk_costos_fijos PRIMARY KEY (id);


--
-- Name: tbl_costos_variables pk_costos_variables; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_costos_variables
    ADD CONSTRAINT pk_costos_variables PRIMARY KEY (id);


--
-- Name: tbl_countries pk_countries; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_countries
    ADD CONSTRAINT pk_countries PRIMARY KEY (id);


--
-- Name: tbl_customers pk_customer; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_customers
    ADD CONSTRAINT pk_customer PRIMARY KEY (id);


--
-- Name: tbl_delivery_points pk_delivery_points; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_delivery_points
    ADD CONSTRAINT pk_delivery_points PRIMARY KEY (id);


--
-- Name: tbl_depreciacion pk_depreciacion; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_depreciacion
    ADD CONSTRAINT pk_depreciacion PRIMARY KEY (codigo_camion);


--
-- Name: tbl_dispatch_guides pk_dispatch_guides; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_dispatch_guides
    ADD CONSTRAINT pk_dispatch_guides PRIMARY KEY (id);


--
-- Name: tbl_driver_license_types pk_driver_license_types; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_license_types
    ADD CONSTRAINT pk_driver_license_types PRIMARY KEY (id);


--
-- Name: tbl_driver_licenses pk_driver_licenses; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_licenses
    ADD CONSTRAINT pk_driver_licenses PRIMARY KEY (id);


--
-- Name: tbl_driver_presence pk_driver_presence; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_presence
    ADD CONSTRAINT pk_driver_presence PRIMARY KEY (driver_id);


--
-- Name: tbl_drivers pk_drivers; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_drivers
    ADD CONSTRAINT pk_drivers PRIMARY KEY (id);


--
-- Name: tbl_final_customers pk_final_customer; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_final_customers
    ADD CONSTRAINT pk_final_customer PRIMARY KEY (id);


--
-- Name: tbl_mobile_refresh_tokens pk_mobile_refresh_tokens; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_mobile_refresh_tokens
    ADD CONSTRAINT pk_mobile_refresh_tokens PRIMARY KEY (id);


--
-- Name: tbl_oms_logs pk_oms_log; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_oms_logs
    ADD CONSTRAINT pk_oms_log PRIMARY KEY (id);


--
-- Name: tbl_oms_rule_configs pk_oms_rule_config; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_oms_rule_configs
    ADD CONSTRAINT pk_oms_rule_config PRIMARY KEY (id);


--
-- Name: tbl_orders pk_order; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT pk_order PRIMARY KEY (id);


--
-- Name: tbl_order_items pk_order_item; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_order_items
    ADD CONSTRAINT pk_order_item PRIMARY KEY (id);


--
-- Name: tbl_organizations pk_organizations; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_organizations
    ADD CONSTRAINT pk_organizations PRIMARY KEY (id);


--
-- Name: tbl_parametros_globales pk_parametros_globales; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_parametros_globales
    ADD CONSTRAINT pk_parametros_globales PRIMARY KEY (clave);


--
-- Name: tbl_plan_stops pk_plan_stops; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_stops
    ADD CONSTRAINT pk_plan_stops PRIMARY KEY (id);


--
-- Name: tbl_plan_trips pk_plan_trips; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_trips
    ADD CONSTRAINT pk_plan_trips PRIMARY KEY (id);


--
-- Name: tbl_rates pk_rates; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_rates
    ADD CONSTRAINT pk_rates PRIMARY KEY (id);


--
-- Name: tbl_return_form_items pk_return_form_item; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_items
    ADD CONSTRAINT pk_return_form_item PRIMARY KEY (form_id, return_id);


--
-- Name: tbl_returns pk_returns; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT pk_returns PRIMARY KEY (id);


--
-- Name: tbl_role_countries pk_role_countries; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_role_countries
    ADD CONSTRAINT pk_role_countries PRIMARY KEY (role_id, country_id);


--
-- Name: tbl_role_permissions pk_role_permissions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_role_permissions
    ADD CONSTRAINT pk_role_permissions PRIMARY KEY (role_id, module_key, action);


--
-- Name: tbl_roles pk_roles; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_roles
    ADD CONSTRAINT pk_roles PRIMARY KEY (id);


--
-- Name: tbl_route_plans pk_route_plans; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_route_plans
    ADD CONSTRAINT pk_route_plans PRIMARY KEY (id);


--
-- Name: tbl_routes pk_routes; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT pk_routes PRIMARY KEY (id);


--
-- Name: tbl_routing_runs pk_routing_runs; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routing_runs
    ADD CONSTRAINT pk_routing_runs PRIMARY KEY (id);


--
-- Name: tbl_rutas_costeo pk_rutas_costeo; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_rutas_costeo
    ADD CONSTRAINT pk_rutas_costeo PRIMARY KEY (id);


--
-- Name: tbl_settlements pk_settlements; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_settlements
    ADD CONSTRAINT pk_settlements PRIMARY KEY (id);


--
-- Name: sim_expedicionescabecera pk_sim_expedicionescabecera; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sim_expedicionescabecera
    ADD CONSTRAINT pk_sim_expedicionescabecera PRIMARY KEY ("IDALMACEN", "IDCOMPANIA", "IDSUCURSAL", "IDEXPEDICION");


--
-- Name: tbl_sku_cotizaciones pk_sku_cotizaciones; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_sku_cotizaciones
    ADD CONSTRAINT pk_sku_cotizaciones PRIMARY KEY (id);


--
-- Name: tbl_stores pk_stores; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_stores
    ADD CONSTRAINT pk_stores PRIMARY KEY (id);


--
-- Name: tbl_tarifas_audit_log pk_tarifas_audit_log; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_audit_log
    ADD CONSTRAINT pk_tarifas_audit_log PRIMARY KEY (id);


--
-- Name: tbl_tarifas_cost_structure_rows pk_tarifas_cost_structure_rows; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_cost_structure_rows
    ADD CONSTRAINT pk_tarifas_cost_structure_rows PRIMARY KEY (id);


--
-- Name: tbl_tarifas_cost_structures pk_tarifas_cost_structures; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_cost_structures
    ADD CONSTRAINT pk_tarifas_cost_structures PRIMARY KEY (id);


--
-- Name: tbl_tarifas_country_settings pk_tarifas_country_settings; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_country_settings
    ADD CONSTRAINT pk_tarifas_country_settings PRIMARY KEY (id);


--
-- Name: tbl_tarifas_margin_policies pk_tarifas_margin_policies; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_margin_policies
    ADD CONSTRAINT pk_tarifas_margin_policies PRIMARY KEY (id);


--
-- Name: tbl_tarifas_party_variables pk_tarifas_party_variables; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_party_variables
    ADD CONSTRAINT pk_tarifas_party_variables PRIMARY KEY (id);


--
-- Name: tbl_tarifas_pricing_rules pk_tarifas_pricing_rules; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_pricing_rules
    ADD CONSTRAINT pk_tarifas_pricing_rules PRIMARY KEY (id);


--
-- Name: tbl_tarifas_pricing_templates pk_tarifas_pricing_templates; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_pricing_templates
    ADD CONSTRAINT pk_tarifas_pricing_templates PRIMARY KEY (id);


--
-- Name: tbl_tarifas_proforma_claims pk_tarifas_proforma_claims; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_claims
    ADD CONSTRAINT pk_tarifas_proforma_claims PRIMARY KEY (id);


--
-- Name: tbl_tarifas_proforma_email_config pk_tarifas_proforma_email_config; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_email_config
    ADD CONSTRAINT pk_tarifas_proforma_email_config PRIMARY KEY (id);


--
-- Name: tbl_tarifas_proforma_flow_phases pk_tarifas_proforma_flow_phases; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_flow_phases
    ADD CONSTRAINT pk_tarifas_proforma_flow_phases PRIMARY KEY (id);


--
-- Name: tbl_tarifas_proforma_items pk_tarifas_proforma_items; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_items
    ADD CONSTRAINT pk_tarifas_proforma_items PRIMARY KEY (id);


--
-- Name: tbl_tarifas_proforma_phases pk_tarifas_proforma_phases; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_phases
    ADD CONSTRAINT pk_tarifas_proforma_phases PRIMARY KEY (id);


--
-- Name: tbl_tarifas_proformas pk_tarifas_proformas; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proformas
    ADD CONSTRAINT pk_tarifas_proformas PRIMARY KEY (id);


--
-- Name: tbl_tarifas_rate_table_rows pk_tarifas_rate_table_rows; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_rate_table_rows
    ADD CONSTRAINT pk_tarifas_rate_table_rows PRIMARY KEY (id);


--
-- Name: tbl_tarifas_rate_tables pk_tarifas_rate_tables; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_rate_tables
    ADD CONSTRAINT pk_tarifas_rate_tables PRIMARY KEY (id);


--
-- Name: tbl_tarifas_settlement_parties pk_tarifas_settlement_parties; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_settlement_parties
    ADD CONSTRAINT pk_tarifas_settlement_parties PRIMARY KEY (id);


--
-- Name: tbl_tarifas_settlements pk_tarifas_settlements; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_settlements
    ADD CONSTRAINT pk_tarifas_settlements PRIMARY KEY (id);


--
-- Name: tbl_tarifas_trip_order_marks pk_tarifas_trip_order_marks; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_trip_order_marks
    ADD CONSTRAINT pk_tarifas_trip_order_marks PRIMARY KEY (id);


--
-- Name: tbl_tarifas_trip_tender_awards pk_tarifas_trip_tender_awards; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_trip_tender_awards
    ADD CONSTRAINT pk_tarifas_trip_tender_awards PRIMARY KEY (id);


--
-- Name: tbl_tarifas_zone_groups pk_tarifas_zone_groups; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_zone_groups
    ADD CONSTRAINT pk_tarifas_zone_groups PRIMARY KEY (id);


--
-- Name: tbl_tariff_types pk_tariff_types; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tariff_types
    ADD CONSTRAINT pk_tariff_types PRIMARY KEY (id);


--
-- Name: tbl_tipos_camion pk_tipos_camion; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tipos_camion
    ADD CONSTRAINT pk_tipos_camion PRIMARY KEY (codigo);


--
-- Name: tbl_tracking_client_access pk_tracking_client_access; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_client_access
    ADD CONSTRAINT pk_tracking_client_access PRIMARY KEY (id);


--
-- Name: tbl_tracking_consents pk_tracking_consents; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_consents
    ADD CONSTRAINT pk_tracking_consents PRIMARY KEY (id);


--
-- Name: tbl_tracking_events pk_tracking_events; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_events
    ADD CONSTRAINT pk_tracking_events PRIMARY KEY (id);


--
-- Name: tbl_tracking_evidences pk_tracking_evidences; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_evidences
    ADD CONSTRAINT pk_tracking_evidences PRIMARY KEY (id);


--
-- Name: tbl_tracking_last_positions pk_tracking_last_positions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_last_positions
    ADD CONSTRAINT pk_tracking_last_positions PRIMARY KEY (route_id);


--
-- Name: tbl_tracking_positions pk_tracking_positions; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_positions
    ADD CONSTRAINT pk_tracking_positions PRIMARY KEY (id);


--
-- Name: tbl_tracking_reviews pk_tracking_reviews; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_reviews
    ADD CONSTRAINT pk_tracking_reviews PRIMARY KEY (route_id);


--
-- Name: tbl_tracking_stop_visits pk_tracking_stop_visits; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_stop_visits
    ADD CONSTRAINT pk_tracking_stop_visits PRIMARY KEY (id);


--
-- Name: tbl_user_scopes pk_user_scopes; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_user_scopes
    ADD CONSTRAINT pk_user_scopes PRIMARY KEY (id);


--
-- Name: tbl_vehicle_types pk_vehicle_types; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_vehicle_types
    ADD CONSTRAINT pk_vehicle_types PRIMARY KEY (id);


--
-- Name: tbl_vehicles pk_vehicles; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_vehicles
    ADD CONSTRAINT pk_vehicles PRIMARY KEY (id);


--
-- Name: tbl_warehouses pk_warehouse; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_warehouses
    ADD CONSTRAINT pk_warehouse PRIMARY KEY (id);


--
-- Name: tbl_wms_expediciones pk_wms_expediciones; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_wms_expediciones
    ADD CONSTRAINT pk_wms_expediciones PRIMARY KEY (id);


--
-- Name: tbl_wms_expediciones_detalle pk_wms_expediciones_detalle; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_wms_expediciones_detalle
    ADD CONSTRAINT pk_wms_expediciones_detalle PRIMARY KEY (id);


--
-- Name: tbl_zones pk_zones; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_zones
    ADD CONSTRAINT pk_zones PRIMARY KEY (id);


--
-- Name: tbl_return_collection_allocations tbl_return_collection_allocations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_allocations
    ADD CONSTRAINT tbl_return_collection_allocations_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_collection_assignments tbl_return_collection_assignm_allocation_id_request_item_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_assignments
    ADD CONSTRAINT tbl_return_collection_assignm_allocation_id_request_item_id_key UNIQUE (allocation_id, request_item_id);


--
-- Name: tbl_return_collection_assignments tbl_return_collection_assignments_attempt_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_assignments
    ADD CONSTRAINT tbl_return_collection_assignments_attempt_id_key UNIQUE (attempt_id);


--
-- Name: tbl_return_collection_assignments tbl_return_collection_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_assignments
    ADD CONSTRAINT tbl_return_collection_assignments_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_collection_events tbl_return_collection_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_events
    ADD CONSTRAINT tbl_return_collection_events_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_collection_results tbl_return_collection_results_delivered_event_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_delivered_event_id_key UNIQUE (delivered_event_id);


--
-- Name: tbl_return_collection_results tbl_return_collection_results_event_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_event_id_key UNIQUE (event_id);


--
-- Name: tbl_return_collection_results tbl_return_collection_results_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_pkey PRIMARY KEY (attempt_id);


--
-- Name: tbl_return_collection_results tbl_return_collection_results_return_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_return_id_key UNIQUE (return_id);


--
-- Name: tbl_return_form_sections tbl_return_form_sections_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_sections
    ADD CONSTRAINT tbl_return_form_sections_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_forms tbl_return_forms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_forms
    ADD CONSTRAINT tbl_return_forms_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_incident_resolutions tbl_return_incident_resolutions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incident_resolutions
    ADD CONSTRAINT tbl_return_incident_resolutions_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_incidents tbl_return_incidents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incidents
    ADD CONSTRAINT tbl_return_incidents_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_request_files tbl_return_request_files_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_files
    ADD CONSTRAINT tbl_return_request_files_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_request_items tbl_return_request_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_items
    ADD CONSTRAINT tbl_return_request_items_pkey PRIMARY KEY (id);


--
-- Name: tbl_return_request_origins tbl_return_request_origins_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_origins
    ADD CONSTRAINT tbl_return_request_origins_pkey PRIMARY KEY (request_id);


--
-- Name: tbl_return_requests tbl_return_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_requests
    ADD CONSTRAINT tbl_return_requests_pkey PRIMARY KEY (id);


--
-- Name: tbl_app_users uq_app_users_email; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_app_users
    ADD CONSTRAINT uq_app_users_email UNIQUE (email);


--
-- Name: tbl_auth_credentials uq_auth_credentials_email; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_auth_credentials
    ADD CONSTRAINT uq_auth_credentials_email UNIQUE (email);


--
-- Name: tbl_branches uq_branch_customer_external_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_branches
    ADD CONSTRAINT uq_branch_customer_external_code UNIQUE (customer_id, external_code);


--
-- Name: tbl_carriers uq_carriers_organization_id_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_carriers
    ADD CONSTRAINT uq_carriers_organization_id_code UNIQUE (organization_id, code);


--
-- Name: tbl_costos_fijos uq_costos_fijos_categoria_concepto; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_costos_fijos
    ADD CONSTRAINT uq_costos_fijos_categoria_concepto UNIQUE (categoria, concepto);


--
-- Name: tbl_costos_variables uq_costos_variables_componente; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_costos_variables
    ADD CONSTRAINT uq_costos_variables_componente UNIQUE (componente);


--
-- Name: tbl_countries uq_countries_organization_id_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_countries
    ADD CONSTRAINT uq_countries_organization_id_code UNIQUE (organization_id, code);


--
-- Name: tbl_customers uq_customer_organization_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_customers
    ADD CONSTRAINT uq_customer_organization_code UNIQUE (organization_id, code);


--
-- Name: tbl_dispatch_guides uq_dispatch_guides_organization_id_guide_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_dispatch_guides
    ADD CONSTRAINT uq_dispatch_guides_organization_id_guide_number UNIQUE (organization_id, guide_number);


--
-- Name: tbl_driver_licenses uq_driver_licenses_driver_id_driver_license_type_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_licenses
    ADD CONSTRAINT uq_driver_licenses_driver_id_driver_license_type_id UNIQUE (driver_id, driver_license_type_id);


--
-- Name: tbl_drivers uq_drivers_organization_id_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_drivers
    ADD CONSTRAINT uq_drivers_organization_id_code UNIQUE (organization_id, code);


--
-- Name: tbl_final_customers uq_final_customer_customer_external_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_final_customers
    ADD CONSTRAINT uq_final_customer_customer_external_code UNIQUE (customer_id, external_code);


--
-- Name: tbl_mobile_refresh_tokens uq_mobile_refresh_tokens_token_hash; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_mobile_refresh_tokens
    ADD CONSTRAINT uq_mobile_refresh_tokens_token_hash UNIQUE (token_hash);


--
-- Name: tbl_orders uq_order_eflow_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT uq_order_eflow_key UNIQUE (eflow_id_almacen, eflow_id_compania, eflow_id_sucursal, eflow_id_expedicion);


--
-- Name: tbl_order_items uq_order_item_order_line; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_order_items
    ADD CONSTRAINT uq_order_item_order_line UNIQUE (order_id, line_number);


--
-- Name: tbl_organizations uq_organizations_slug; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_organizations
    ADD CONSTRAINT uq_organizations_slug UNIQUE (slug);


--
-- Name: tbl_return_form_items uq_return_form_item_return; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_items
    ADD CONSTRAINT uq_return_form_item_return UNIQUE (return_id);


--
-- Name: tbl_return_forms uq_return_form_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_forms
    ADD CONSTRAINT uq_return_form_number UNIQUE (organization_id, form_number);


--
-- Name: tbl_return_form_sections uq_return_form_section_guide; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_sections
    ADD CONSTRAINT uq_return_form_section_guide UNIQUE (form_id, dispatch_guide_id);


--
-- Name: tbl_return_incidents uq_return_incident_attempt; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incidents
    ADD CONSTRAINT uq_return_incident_attempt UNIQUE (organization_id, return_id, reported_by, request_key);


--
-- Name: tbl_return_incident_resolutions uq_return_incident_resolution_attempt; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incident_resolutions
    ADD CONSTRAINT uq_return_incident_resolution_attempt UNIQUE (organization_id, return_id, resolved_by, request_key);


--
-- Name: tbl_return_incident_resolutions uq_return_incident_resolution_incident; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incident_resolutions
    ADD CONSTRAINT uq_return_incident_resolution_incident UNIQUE (incident_id);


--
-- Name: tbl_return_request_files uq_return_request_file_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_files
    ADD CONSTRAINT uq_return_request_file_key UNIQUE (s3_key);


--
-- Name: tbl_return_request_items uq_return_request_item_line; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_items
    ADD CONSTRAINT uq_return_request_item_line UNIQUE (request_id, line_number);


--
-- Name: tbl_return_requests uq_return_request_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_requests
    ADD CONSTRAINT uq_return_request_number UNIQUE (organization_id, request_number);


--
-- Name: tbl_returns uq_returns_organization_id_return_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT uq_returns_organization_id_return_number UNIQUE (organization_id, return_number);


--
-- Name: tbl_roles uq_roles_name; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_roles
    ADD CONSTRAINT uq_roles_name UNIQUE (name);


--
-- Name: tbl_routes uq_routes_organization_id_route_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT uq_routes_organization_id_route_number UNIQUE (organization_id, route_number);


--
-- Name: tbl_settlements uq_settlements_organization_id_settlement_number; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_settlements
    ADD CONSTRAINT uq_settlements_organization_id_settlement_number UNIQUE (organization_id, settlement_number);


--
-- Name: tbl_stores uq_stores_organization_id_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_stores
    ADD CONSTRAINT uq_stores_organization_id_code UNIQUE (organization_id, code);


--
-- Name: tbl_tarifas_country_settings uq_tarifas_country_settings_country_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_country_settings
    ADD CONSTRAINT uq_tarifas_country_settings_country_id UNIQUE (country_id);


--
-- Name: tbl_tarifas_settlement_parties uq_tarifas_settlement_parties_carrier_id; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_settlement_parties
    ADD CONSTRAINT uq_tarifas_settlement_parties_carrier_id UNIQUE (carrier_id);


--
-- Name: tbl_tariff_types uq_tariff_types_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tariff_types
    ADD CONSTRAINT uq_tariff_types_code UNIQUE (code);


--
-- Name: tbl_tracking_consents uq_tracking_consents_app_user_id_version; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_consents
    ADD CONSTRAINT uq_tracking_consents_app_user_id_version UNIQUE (app_user_id, version);


--
-- Name: tbl_vehicles uq_vehicles_organization_id_plate; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_vehicles
    ADD CONSTRAINT uq_vehicles_organization_id_plate UNIQUE (organization_id, plate);


--
-- Name: tbl_warehouses uq_warehouse_country_code; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_warehouses
    ADD CONSTRAINT uq_warehouse_country_code UNIQUE (country_id, code);


--
-- Name: idx_app_user_carrier; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_app_user_carrier ON public.tbl_app_users USING btree (carrier_id) WHERE (carrier_id IS NOT NULL);


--
-- Name: idx_app_user_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_app_user_customer ON public.tbl_app_users USING btree (customer_id) WHERE (customer_id IS NOT NULL);


--
-- Name: idx_app_users_auth_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_app_users_auth_user_id ON public.tbl_app_users USING btree (auth_user_id);


--
-- Name: idx_app_users_email; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_app_users_email ON public.tbl_app_users USING btree (email);


--
-- Name: idx_app_users_role_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_app_users_role_id ON public.tbl_app_users USING btree (role_id);


--
-- Name: idx_branch_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_branch_customer ON public.tbl_branches USING btree (customer_id);


--
-- Name: idx_carriers_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_carriers_org ON public.tbl_carriers USING btree (organization_id);


--
-- Name: idx_carriers_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_carriers_status ON public.tbl_carriers USING btree (status);


--
-- Name: idx_costos_fijos_categoria; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_costos_fijos_categoria ON public.tbl_costos_fijos USING btree (categoria) WHERE activo;


--
-- Name: idx_costos_variables_activo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_costos_variables_activo ON public.tbl_costos_variables USING btree (activo) WHERE activo;


--
-- Name: idx_countries_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_countries_code ON public.tbl_countries USING btree (code);


--
-- Name: idx_countries_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_countries_org ON public.tbl_countries USING btree (organization_id);


--
-- Name: idx_customer_country; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_customer_country ON public.tbl_customers USING btree (country_id);


--
-- Name: idx_customer_delivery_zone; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_customer_delivery_zone ON public.tbl_customers USING btree (delivery_zone);


--
-- Name: idx_customer_organization; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_customer_organization ON public.tbl_customers USING btree (organization_id);


--
-- Name: idx_customers_name_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_customers_name_trgm ON public.tbl_customers USING gin (name public.gin_trgm_ops);


--
-- Name: idx_delivery_points_final_customer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_delivery_points_final_customer_id ON public.tbl_delivery_points USING btree (final_customer_id);


--
-- Name: idx_delivery_points_zone_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_delivery_points_zone_id ON public.tbl_delivery_points USING btree (zone_id);


--
-- Name: idx_dispatch_guides_guide_number_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dispatch_guides_guide_number_trgm ON public.tbl_dispatch_guides USING gin (guide_number public.gin_trgm_ops);


--
-- Name: idx_dispatch_guides_order; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dispatch_guides_order ON public.tbl_dispatch_guides USING btree (order_id);


--
-- Name: idx_dispatch_guides_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dispatch_guides_org ON public.tbl_dispatch_guides USING btree (organization_id);


--
-- Name: idx_dispatch_guides_route; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dispatch_guides_route ON public.tbl_dispatch_guides USING btree (route_id);


--
-- Name: idx_dispatch_guides_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_dispatch_guides_status ON public.tbl_dispatch_guides USING btree (status);


--
-- Name: idx_driver_presence_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_driver_presence_org ON public.tbl_driver_presence USING btree (organization_id, status);


--
-- Name: idx_drivers_carrier; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drivers_carrier ON public.tbl_drivers USING btree (carrier_id);


--
-- Name: idx_drivers_full_name_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drivers_full_name_trgm ON public.tbl_drivers USING gin (full_name public.gin_trgm_ops);


--
-- Name: idx_drivers_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drivers_org ON public.tbl_drivers USING btree (organization_id);


--
-- Name: idx_drivers_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_drivers_status ON public.tbl_drivers USING btree (status);


--
-- Name: idx_final_customer_customer_type; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_final_customer_customer_type ON public.tbl_final_customers USING btree (customer_id, customer_type);


--
-- Name: idx_mobile_refresh_tokens_mobile_refresh_expires; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mobile_refresh_tokens_mobile_refresh_expires ON public.tbl_mobile_refresh_tokens USING btree (expires_at);


--
-- Name: idx_mobile_refresh_tokens_mobile_refresh_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_mobile_refresh_tokens_mobile_refresh_user ON public.tbl_mobile_refresh_tokens USING btree (app_user_id) WHERE (revoked_at IS NULL);


--
-- Name: idx_oms_log_corrida; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_oms_log_corrida ON public.tbl_oms_logs USING btree (corrida_id);


--
-- Name: idx_oms_log_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_oms_log_created_at ON public.tbl_oms_logs USING btree (created_at DESC);


--
-- Name: idx_oms_log_level; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_oms_log_level ON public.tbl_oms_logs USING btree (level);


--
-- Name: idx_order_branch; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_branch ON public.tbl_orders USING btree (branch_id);


--
-- Name: idx_order_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_customer ON public.tbl_orders USING btree (customer_id);


--
-- Name: idx_order_final_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_final_customer ON public.tbl_orders USING btree (final_customer_id);


--
-- Name: idx_order_handoff_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_handoff_status ON public.tbl_orders USING btree (handoff_status) WHERE (handoff_status IS NOT NULL);


--
-- Name: idx_order_item_order; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_item_order ON public.tbl_order_items USING btree (order_id);


--
-- Name: idx_order_numero_viaje; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_numero_viaje ON public.tbl_orders USING btree (numero_viaje) WHERE (oms_processed_at IS NULL);


--
-- Name: idx_order_order_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_order_date ON public.tbl_orders USING btree (order_date);


--
-- Name: idx_order_organization; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_organization ON public.tbl_orders USING btree (organization_id);


--
-- Name: idx_order_release; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_release ON public.tbl_orders USING btree (dispatch_date) WHERE ((oms_processed_at IS NULL) AND (planning_run_id IS NOT NULL));


--
-- Name: idx_order_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_status ON public.tbl_orders USING btree (status);


--
-- Name: idx_order_warehouse; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_warehouse ON public.tbl_orders USING btree (warehouse_id);


--
-- Name: idx_order_wms_situation; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_order_wms_situation ON public.tbl_orders USING btree (wms_situation);


--
-- Name: idx_orders_cliente_retira; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_orders_cliente_retira ON public.tbl_orders USING btree (es_cliente_retira) WHERE es_cliente_retira;


--
-- Name: idx_orders_cola_oms; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_orders_cola_oms ON public.tbl_orders USING btree (planning_run_id) WHERE (oms_processed_at IS NULL);


--
-- Name: idx_orders_dispatch_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_orders_dispatch_date ON public.tbl_orders USING btree (dispatch_date) WHERE (dispatch_date IS NOT NULL);


--
-- Name: idx_orders_order_number_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_orders_order_number_trgm ON public.tbl_orders USING gin (order_number public.gin_trgm_ops);


--
-- Name: idx_organizations_slug; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_organizations_slug ON public.tbl_organizations USING btree (slug);


--
-- Name: idx_organizations_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_organizations_status ON public.tbl_organizations USING btree (status);


--
-- Name: idx_plan_stops_return_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_plan_stops_return_id ON public.tbl_plan_stops USING btree (return_id);


--
-- Name: idx_plan_stops_trip; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_plan_stops_trip ON public.tbl_plan_stops USING btree (trip_id);


--
-- Name: idx_plan_trips_plan; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_plan_trips_plan ON public.tbl_plan_trips USING btree (plan_id);


--
-- Name: idx_rates_carrier; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rates_carrier ON public.tbl_rates USING btree (carrier_id);


--
-- Name: idx_rates_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rates_org ON public.tbl_rates USING btree (organization_id);


--
-- Name: idx_rates_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rates_status ON public.tbl_rates USING btree (status);


--
-- Name: idx_return_collection_events_request_77; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_collection_events_request_77 ON public.tbl_return_collection_events USING btree (request_id, accepted_at, id);


--
-- Name: idx_return_dispatch_guide_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_dispatch_guide_status ON public.tbl_returns USING btree (dispatch_guide_id, status);


--
-- Name: idx_return_form_item_form; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_form_item_form ON public.tbl_return_form_items USING btree (form_id);


--
-- Name: idx_return_form_route; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_form_route ON public.tbl_return_forms USING btree (route_id);


--
-- Name: idx_return_form_section_form; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_form_section_form ON public.tbl_return_form_sections USING btree (form_id, sort_order);


--
-- Name: idx_return_incident_history; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_incident_history ON public.tbl_return_incidents USING btree (return_id, reported_at DESC, id DESC);


--
-- Name: idx_return_incident_resolution_return; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_incident_resolution_return ON public.tbl_return_incident_resolutions USING btree (return_id, resolved_at DESC, id DESC);


--
-- Name: idx_return_order_item_76; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_order_item_76 ON public.tbl_returns USING btree (order_item_id);


--
-- Name: idx_return_request_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_request_customer ON public.tbl_return_requests USING btree (customer_id, created_at DESC);


--
-- Name: idx_return_request_file_item; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_request_file_item ON public.tbl_return_request_files USING btree (item_id);


--
-- Name: idx_return_request_origin_order_76; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_return_request_origin_order_76 ON public.tbl_return_request_origins USING btree (order_id);


--
-- Name: idx_returns_guide; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_returns_guide ON public.tbl_returns USING btree (dispatch_guide_id);


--
-- Name: idx_returns_order; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_returns_order ON public.tbl_returns USING btree (order_id);


--
-- Name: idx_returns_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_returns_org ON public.tbl_returns USING btree (organization_id);


--
-- Name: idx_returns_pickup_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_returns_pickup_date ON public.tbl_returns USING btree (pickup_date);


--
-- Name: idx_returns_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_returns_status ON public.tbl_returns USING btree (status);


--
-- Name: idx_route_plans_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_route_plans_customer ON public.tbl_route_plans USING btree (customer_id);


--
-- Name: idx_route_plans_wh_date_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_route_plans_wh_date_status ON public.tbl_route_plans USING btree (warehouse_id, plan_date, status);


--
-- Name: idx_route_types_organization; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_route_types_organization ON public.tbl_zones USING btree (organization_id);


--
-- Name: idx_route_types_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_route_types_status ON public.tbl_zones USING btree (status);


--
-- Name: idx_routes_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_date ON public.tbl_routes USING btree (route_date);


--
-- Name: idx_routes_driver; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_driver ON public.tbl_routes USING btree (driver_id);


--
-- Name: idx_routes_driver_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_driver_org ON public.tbl_routes USING btree (driver_id, organization_id) WHERE (driver_id IS NOT NULL);


--
-- Name: idx_routes_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_org ON public.tbl_routes USING btree (organization_id);


--
-- Name: idx_routes_org_sort; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_org_sort ON public.tbl_routes USING btree (organization_id, COALESCE(actual_start_time, created_at) DESC, id DESC);


--
-- Name: idx_routes_route_number_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_route_number_trgm ON public.tbl_routes USING gin (route_number public.gin_trgm_ops);


--
-- Name: idx_routes_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_status ON public.tbl_routes USING btree (status);


--
-- Name: idx_routes_status_lower; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_status_lower ON public.tbl_routes USING btree (lower((status)::text));


--
-- Name: idx_routes_store; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routes_store ON public.tbl_routes USING btree (store_id);


--
-- Name: idx_routing_runs_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routing_runs_created_at ON public.tbl_routing_runs USING btree (created_at);


--
-- Name: idx_routing_runs_planning_run_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routing_runs_planning_run_id ON public.tbl_routing_runs USING btree (planning_run_id);


--
-- Name: idx_routing_runs_warehouse_id_plan_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_routing_runs_warehouse_id_plan_date ON public.tbl_routing_runs USING btree (warehouse_id, plan_date);


--
-- Name: idx_rutas_costeo_camion; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rutas_costeo_camion ON public.tbl_rutas_costeo USING btree (codigo_camion);


--
-- Name: idx_rutas_costeo_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_rutas_costeo_user ON public.tbl_rutas_costeo USING btree (user_id, created_at DESC);


--
-- Name: idx_settlements_carrier; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_settlements_carrier ON public.tbl_settlements USING btree (carrier_id);


--
-- Name: idx_settlements_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_settlements_org ON public.tbl_settlements USING btree (organization_id);


--
-- Name: idx_settlements_route; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_settlements_route ON public.tbl_settlements USING btree (route_id);


--
-- Name: idx_settlements_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_settlements_status ON public.tbl_settlements USING btree (status);


--
-- Name: idx_sku_ruta; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sku_ruta ON public.tbl_sku_cotizaciones USING btree (ruta_id);


--
-- Name: idx_sku_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sku_user ON public.tbl_sku_cotizaciones USING btree (user_id, created_at DESC);


--
-- Name: idx_stores_country; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_stores_country ON public.tbl_stores USING btree (country_id);


--
-- Name: idx_stores_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_stores_org ON public.tbl_stores USING btree (organization_id);


--
-- Name: idx_stores_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_stores_status ON public.tbl_stores USING btree (status);


--
-- Name: idx_tarifas_audit_log_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_audit_log_created_at ON public.tbl_tarifas_audit_log USING btree (created_at);


--
-- Name: idx_tarifas_audit_log_entity; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_audit_log_entity ON public.tbl_tarifas_audit_log USING btree (entity);


--
-- Name: idx_tarifas_audit_log_entity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_audit_log_entity_id ON public.tbl_tarifas_audit_log USING btree (entity_id);


--
-- Name: idx_tarifas_cost_structure_rows_structure_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_cost_structure_rows_structure_id ON public.tbl_tarifas_cost_structure_rows USING btree (structure_id);


--
-- Name: idx_tarifas_cost_structures_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_cost_structures_country_id ON public.tbl_tarifas_cost_structures USING btree (country_id);


--
-- Name: idx_tarifas_cost_structures_party_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_cost_structures_party_id ON public.tbl_tarifas_cost_structures USING btree (party_id);


--
-- Name: idx_tarifas_margin_policies_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_margin_policies_country_id ON public.tbl_tarifas_margin_policies USING btree (country_id);


--
-- Name: idx_tarifas_party_variables_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_party_variables_key ON public.tbl_tarifas_party_variables USING btree (key);


--
-- Name: idx_tarifas_party_variables_party_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_party_variables_party_id ON public.tbl_tarifas_party_variables USING btree (party_id);


--
-- Name: idx_tarifas_pricing_rules_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_pricing_rules_country_id ON public.tbl_tarifas_pricing_rules USING btree (country_id);


--
-- Name: idx_tarifas_pricing_rules_party_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_pricing_rules_party_id ON public.tbl_tarifas_pricing_rules USING btree (party_id);


--
-- Name: idx_tarifas_pricing_templates_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_pricing_templates_country_id ON public.tbl_tarifas_pricing_templates USING btree (country_id);


--
-- Name: idx_tarifas_proforma_claims_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_claims_country_id ON public.tbl_tarifas_proforma_claims USING btree (country_id);


--
-- Name: idx_tarifas_proforma_claims_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_claims_created_at ON public.tbl_tarifas_proforma_claims USING btree (created_at);


--
-- Name: idx_tarifas_proforma_claims_proforma_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_claims_proforma_id ON public.tbl_tarifas_proforma_claims USING btree (proforma_id);


--
-- Name: idx_tarifas_proforma_claims_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_claims_status ON public.tbl_tarifas_proforma_claims USING btree (status);


--
-- Name: idx_tarifas_proforma_flow_phases_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_flow_phases_country_id ON public.tbl_tarifas_proforma_flow_phases USING btree (country_id);


--
-- Name: idx_tarifas_proforma_items_proforma_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_items_proforma_id ON public.tbl_tarifas_proforma_items USING btree (proforma_id);


--
-- Name: idx_tarifas_proforma_items_settlement_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_items_settlement_id ON public.tbl_tarifas_proforma_items USING btree (settlement_id);


--
-- Name: idx_tarifas_proforma_phases_proforma_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_phases_proforma_id ON public.tbl_tarifas_proforma_phases USING btree (proforma_id);


--
-- Name: idx_tarifas_proforma_phases_state; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proforma_phases_state ON public.tbl_tarifas_proforma_phases USING btree (state);


--
-- Name: idx_tarifas_proformas_carrier_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proformas_carrier_id ON public.tbl_tarifas_proformas USING btree (carrier_id);


--
-- Name: idx_tarifas_proformas_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proformas_country_id ON public.tbl_tarifas_proformas USING btree (country_id);


--
-- Name: idx_tarifas_proformas_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_proformas_status ON public.tbl_tarifas_proformas USING btree (status);


--
-- Name: idx_tarifas_rate_table_rows_table_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_rate_table_rows_table_id ON public.tbl_tarifas_rate_table_rows USING btree (table_id);


--
-- Name: idx_tarifas_rate_tables_code; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_rate_tables_code ON public.tbl_tarifas_rate_tables USING btree (code);


--
-- Name: idx_tarifas_rate_tables_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_rate_tables_country_id ON public.tbl_tarifas_rate_tables USING btree (country_id);


--
-- Name: idx_tarifas_rate_tables_party_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_rate_tables_party_id ON public.tbl_tarifas_rate_tables USING btree (party_id);


--
-- Name: idx_tarifas_settlements_country_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_settlements_country_date ON public.tbl_tarifas_settlements USING btree (country_id, settlement_date DESC, number DESC);


--
-- Name: idx_tarifas_settlements_party_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_settlements_party_id ON public.tbl_tarifas_settlements USING btree (party_id);


--
-- Name: idx_tarifas_settlements_superseded_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_settlements_superseded_by ON public.tbl_tarifas_settlements USING btree (superseded_by);


--
-- Name: idx_tarifas_settlements_trip_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_settlements_trip_id ON public.tbl_tarifas_settlements USING btree (trip_id);


--
-- Name: idx_tarifas_settlements_trip_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_settlements_trip_number ON public.tbl_tarifas_settlements USING btree (trip_number);


--
-- Name: idx_tarifas_trip_order_marks_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_trip_order_marks_country_id ON public.tbl_tarifas_trip_order_marks USING btree (country_id);


--
-- Name: idx_tarifas_trip_order_marks_trip_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_trip_order_marks_trip_id ON public.tbl_tarifas_trip_order_marks USING btree (trip_id);


--
-- Name: idx_tarifas_trip_tender_awards_carrier_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_trip_tender_awards_carrier_id ON public.tbl_tarifas_trip_tender_awards USING btree (carrier_id);


--
-- Name: idx_tarifas_trip_tender_awards_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_trip_tender_awards_country_id ON public.tbl_tarifas_trip_tender_awards USING btree (country_id);


--
-- Name: idx_tarifas_trip_tender_awards_trip_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_trip_tender_awards_trip_id ON public.tbl_tarifas_trip_tender_awards USING btree (trip_id);


--
-- Name: idx_tarifas_zone_groups_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tarifas_zone_groups_country_id ON public.tbl_tarifas_zone_groups USING btree (country_id);


--
-- Name: idx_tracking_consents_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_consents_org ON public.tbl_tracking_consents USING btree (organization_id);


--
-- Name: idx_tracking_events_route_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_events_route_time ON public.tbl_tracking_events USING btree (route_id, event_time DESC);


--
-- Name: idx_tracking_evidence_order; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_evidence_order ON public.tbl_tracking_evidences USING btree (order_id) WHERE (order_id IS NOT NULL);


--
-- Name: idx_tracking_evidence_order_number; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_evidence_order_number ON public.tbl_tracking_evidences USING btree (order_number) WHERE (order_number IS NOT NULL);


--
-- Name: idx_tracking_evidences_guide; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_evidences_guide ON public.tbl_tracking_evidences USING btree (dispatch_guide_id);


--
-- Name: idx_tracking_evidences_route; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_evidences_route ON public.tbl_tracking_evidences USING btree (route_id);


--
-- Name: idx_tracking_guide; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_guide ON public.tbl_tracking_events USING btree (dispatch_guide_id);


--
-- Name: idx_tracking_last_positions_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_last_positions_org ON public.tbl_tracking_last_positions USING btree (organization_id);


--
-- Name: idx_tracking_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_org ON public.tbl_tracking_events USING btree (organization_id);


--
-- Name: idx_tracking_positions_route_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_positions_route_time ON public.tbl_tracking_positions USING btree (route_id, recorded_at DESC);


--
-- Name: idx_tracking_positions_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_positions_time ON public.tbl_tracking_positions USING brin (recorded_at);


--
-- Name: idx_tracking_reviews_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_reviews_org ON public.tbl_tracking_reviews USING btree (organization_id);


--
-- Name: idx_tracking_route; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_route ON public.tbl_tracking_events USING btree (route_id);


--
-- Name: idx_tracking_stop_visits_route_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_stop_visits_route_id ON public.tbl_tracking_stop_visits USING btree (route_id);


--
-- Name: idx_tracking_time; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_tracking_time ON public.tbl_tracking_events USING btree (event_time);


--
-- Name: idx_user_scopes_app_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_scopes_app_user_id ON public.tbl_user_scopes USING btree (app_user_id);


--
-- Name: idx_user_scopes_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_scopes_country_id ON public.tbl_user_scopes USING btree (country_id);


--
-- Name: idx_user_scopes_customer_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_scopes_customer_id ON public.tbl_user_scopes USING btree (customer_id);


--
-- Name: idx_user_scopes_warehouse_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_scopes_warehouse_id ON public.tbl_user_scopes USING btree (warehouse_id);


--
-- Name: idx_vehicles_carrier; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vehicles_carrier ON public.tbl_vehicles USING btree (carrier_id);


--
-- Name: idx_vehicles_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vehicles_country_id ON public.tbl_vehicles USING btree (country_id);


--
-- Name: idx_vehicles_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vehicles_org ON public.tbl_vehicles USING btree (organization_id);


--
-- Name: idx_vehicles_plate_trgm; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vehicles_plate_trgm ON public.tbl_vehicles USING gin (plate public.gin_trgm_ops);


--
-- Name: idx_vehicles_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_vehicles_status ON public.tbl_vehicles USING btree (status);


--
-- Name: idx_wms_expediciones_detalle_wms_exp_detalle_articulo; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wms_expediciones_detalle_wms_exp_detalle_articulo ON public.tbl_wms_expediciones_detalle USING btree (id_articulo);


--
-- Name: idx_wms_expediciones_detalle_wms_exp_detalle_expedicion; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wms_expediciones_detalle_wms_exp_detalle_expedicion ON public.tbl_wms_expediciones_detalle USING btree (expedicion_id);


--
-- Name: idx_wms_expediciones_detalle_wms_exp_detalle_prioridad; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wms_expediciones_detalle_wms_exp_detalle_prioridad ON public.tbl_wms_expediciones_detalle USING btree (prioridad);


--
-- Name: idx_wms_expediciones_id_compania; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wms_expediciones_id_compania ON public.tbl_wms_expediciones USING btree (id_compania);


--
-- Name: idx_wms_expediciones_situacion; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wms_expediciones_situacion ON public.tbl_wms_expediciones USING btree (situacion);


--
-- Name: idx_wms_expediciones_warehouse_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_wms_expediciones_warehouse_id ON public.tbl_wms_expediciones USING btree (warehouse_id);


--
-- Name: idx_zones_country_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_zones_country_id ON public.tbl_zones USING btree (country_id);


--
-- Name: uidx_customer_source_external_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_customer_source_external_code ON public.tbl_customers USING btree (source_system, external_code) WHERE (external_code IS NOT NULL);


--
-- Name: uidx_customer_warehouse_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_customer_warehouse_code ON public.tbl_customers USING btree (warehouse_id, code);


--
-- Name: uidx_delivery_points_final_customer_external_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_delivery_points_final_customer_external_code ON public.tbl_delivery_points USING btree (final_customer_id, external_code) WHERE (external_code IS NOT NULL);


--
-- Name: uidx_delivery_points_one_default_per_final_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_delivery_points_one_default_per_final_customer ON public.tbl_delivery_points USING btree (final_customer_id) WHERE is_default;


--
-- Name: uidx_driver_license_types_country_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_driver_license_types_country_code ON public.tbl_driver_license_types USING btree (country_id, code);


--
-- Name: uidx_drivers_app_user; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_drivers_app_user ON public.tbl_drivers USING btree (app_user_id) WHERE (app_user_id IS NOT NULL);


--
-- Name: uidx_oms_rule_config_country; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_oms_rule_config_country ON public.tbl_oms_rule_configs USING btree (country_id) WHERE (scope_type = 'country'::text);


--
-- Name: uidx_oms_rule_config_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_oms_rule_config_customer ON public.tbl_oms_rule_configs USING btree (customer_id) WHERE (scope_type = 'customer'::text);


--
-- Name: uidx_oms_rule_config_global; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_oms_rule_config_global ON public.tbl_oms_rule_configs USING btree ((true)) WHERE (scope_type = 'global'::text);


--
-- Name: uidx_oms_rule_config_warehouse; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_oms_rule_config_warehouse ON public.tbl_oms_rule_configs USING btree (warehouse_id) WHERE (scope_type = 'warehouse'::text);


--
-- Name: uidx_routes_plan_trip; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_routes_plan_trip ON public.tbl_routes USING btree (plan_trip_id) WHERE (plan_trip_id IS NOT NULL);


--
-- Name: uidx_tarifas_proforma_email_config_country_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tarifas_proforma_email_config_country_uq ON public.tbl_tarifas_proforma_email_config USING btree (country_id);


--
-- Name: uidx_tarifas_proforma_items_settlement_incluida_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tarifas_proforma_items_settlement_incluida_uq ON public.tbl_tarifas_proforma_items USING btree (settlement_id) WHERE (state <> 'excluded'::text);


--
-- Name: uidx_tarifas_proformas_country_number_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tarifas_proformas_country_number_uq ON public.tbl_tarifas_proformas USING btree (country_id, number);


--
-- Name: uidx_tarifas_settlements_country_number_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tarifas_settlements_country_number_uq ON public.tbl_tarifas_settlements USING btree (country_id, number);


--
-- Name: uidx_tarifas_settlements_trip_vigente_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tarifas_settlements_trip_vigente_uq ON public.tbl_tarifas_settlements USING btree (trip_id) WHERE (status <> 'Anulado'::text);


--
-- Name: uidx_tarifas_trip_order_marks_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tarifas_trip_order_marks_uq ON public.tbl_tarifas_trip_order_marks USING btree (trip_id, order_id);


--
-- Name: uidx_tarifas_trip_tender_awards_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tarifas_trip_tender_awards_uq ON public.tbl_tarifas_trip_tender_awards USING btree (trip_id);


--
-- Name: uidx_tracking_client_access_customer; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tracking_client_access_customer ON public.tbl_tracking_client_access USING btree (app_user_id, final_customer_id) WHERE (final_customer_id IS NOT NULL);


--
-- Name: uidx_tracking_client_access_point; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tracking_client_access_point ON public.tbl_tracking_client_access USING btree (app_user_id, delivery_point_id) WHERE (delivery_point_id IS NOT NULL);


--
-- Name: uidx_tracking_events_client; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tracking_events_client ON public.tbl_tracking_events USING btree (client_id) WHERE (client_id IS NOT NULL);


--
-- Name: uidx_tracking_evidences_client; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tracking_evidences_client ON public.tbl_tracking_evidences USING btree (client_id) WHERE (client_id IS NOT NULL);


--
-- Name: uidx_tracking_evidences_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tracking_evidences_key ON public.tbl_tracking_evidences USING btree (storage_key);


--
-- Name: uidx_tracking_positions_client; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tracking_positions_client ON public.tbl_tracking_positions USING btree (client_id);


--
-- Name: uidx_tracking_stop_visits_guide_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_tracking_stop_visits_guide_id ON public.tbl_tracking_stop_visits USING btree (guide_id);


--
-- Name: uidx_warehouse_source_external_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_warehouse_source_external_code ON public.tbl_warehouses USING btree (source_system, external_code) WHERE (external_code IS NOT NULL);


--
-- Name: uidx_wms_expediciones_detalle_wms_exp_detalle_natural; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_wms_expediciones_detalle_wms_exp_detalle_natural ON public.tbl_wms_expediciones_detalle USING btree (expedicion_id, id_linea);


--
-- Name: uidx_wms_expediciones_natural; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_wms_expediciones_natural ON public.tbl_wms_expediciones USING btree (warehouse_id, id_compania, id_sucursal, expedicion);


--
-- Name: uidx_zones_country_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uidx_zones_country_code ON public.tbl_zones USING btree (country_id, code) WHERE (code IS NOT NULL);


--
-- Name: uq_return_collection_active_77; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_return_collection_active_77 ON public.tbl_return_collection_allocations USING btree (request_id) WHERE (state = ANY (ARRAY['planned'::text, 'executing'::text]));


--
-- Name: uq_return_collection_guide_77; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_return_collection_guide_77 ON public.tbl_return_collection_allocations USING btree (dispatch_guide_id) WHERE (dispatch_guide_id IS NOT NULL);


--
-- Name: uq_return_collection_plan_stop_77; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_return_collection_plan_stop_77 ON public.tbl_return_collection_allocations USING btree (plan_stop_id) WHERE (plan_stop_id IS NOT NULL);


--
-- Name: uq_returns_request_item_guide_67; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_returns_request_item_guide_67 ON public.tbl_returns USING btree (request_item_id, dispatch_guide_id) WHERE (request_item_id IS NOT NULL);


--
-- Name: tbl_events_default_pkey; Type: INDEX ATTACH; Schema: audit; Owner: -
--

ALTER INDEX audit.pk_events ATTACH PARTITION audit.tbl_events_default_pkey;


--
-- Name: tbl_return_collection_allocations tr_return_collection_allocation_77; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_collection_allocation_77 BEFORE INSERT OR DELETE OR UPDATE ON public.tbl_return_collection_allocations FOR EACH ROW EXECUTE FUNCTION public.guard_return_collection_allocation_77();


--
-- Name: tbl_return_collection_assignments tr_return_collection_assignment_77; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_collection_assignment_77 BEFORE INSERT OR DELETE OR UPDATE ON public.tbl_return_collection_assignments FOR EACH ROW EXECUTE FUNCTION public.guard_return_collection_assignment_77();


--
-- Name: tbl_return_collection_results tr_return_collection_close_77; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_collection_close_77 AFTER INSERT ON public.tbl_return_collection_results FOR EACH ROW EXECUTE FUNCTION public.close_return_collection_pickup_77();


--
-- Name: tbl_return_collection_allocations tr_return_collection_complete_77; Type: TRIGGER; Schema: public; Owner: -
--

CREATE CONSTRAINT TRIGGER tr_return_collection_complete_77 AFTER INSERT ON public.tbl_return_collection_allocations DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_return_collection_complete_77();


--
-- Name: tbl_return_collection_events tr_return_collection_event_77; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_collection_event_77 BEFORE INSERT OR DELETE OR UPDATE ON public.tbl_return_collection_events FOR EACH ROW EXECUTE FUNCTION public.guard_return_collection_event_77();


--
-- Name: tbl_return_collection_results tr_return_collection_result_77; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_collection_result_77 BEFORE INSERT OR DELETE OR UPDATE ON public.tbl_return_collection_results FOR EACH ROW EXECUTE FUNCTION public.guard_return_collection_result_77();


--
-- Name: tbl_return_incidents tr_return_incident_history_70; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_incident_history_70 BEFORE INSERT OR DELETE OR UPDATE ON public.tbl_return_incidents FOR EACH ROW EXECUTE FUNCTION public.guard_return_incident_history_70();


--
-- Name: tbl_return_incident_resolutions tr_return_incident_resolution_75; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_incident_resolution_75 BEFORE INSERT OR DELETE OR UPDATE ON public.tbl_return_incident_resolutions FOR EACH ROW EXECUTE FUNCTION public.guard_return_incident_resolution_75();


--
-- Name: tbl_return_incident_resolutions tr_return_incident_resolution_check_75; Type: TRIGGER; Schema: public; Owner: -
--

CREATE CONSTRAINT TRIGGER tr_return_incident_resolution_check_75 AFTER INSERT ON public.tbl_return_incident_resolutions DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_return_incident_resolution_75();


--
-- Name: tbl_return_incidents tr_return_incident_review_70; Type: TRIGGER; Schema: public; Owner: -
--

CREATE CONSTRAINT TRIGGER tr_return_incident_review_70 AFTER INSERT ON public.tbl_return_incidents DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION public.check_return_incident_review_70();


--
-- Name: tbl_returns tr_return_leaves_review_75; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_leaves_review_75 BEFORE UPDATE OF status ON public.tbl_returns FOR EACH ROW EXECUTE FUNCTION public.guard_return_leaves_review_75();


--
-- Name: tbl_return_request_origins tr_return_origin_76; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_origin_76 BEFORE DELETE OR UPDATE ON public.tbl_return_request_origins FOR EACH ROW EXECUTE FUNCTION public.guard_return_origin_76();


--
-- Name: tbl_return_requests tr_return_request_approval_mode_69; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_request_approval_mode_69 BEFORE UPDATE OF approval_mode ON public.tbl_return_requests FOR EACH ROW EXECUTE FUNCTION public.guard_return_request_approval_mode_69();


--
-- Name: tbl_return_requests tr_return_request_decision_67; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_request_decision_67 BEFORE INSERT OR UPDATE ON public.tbl_return_requests FOR EACH ROW EXECUTE FUNCTION public.guard_return_request_decision_67();


--
-- Name: tbl_returns tr_return_request_link_67; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER tr_return_request_link_67 BEFORE INSERT OR UPDATE ON public.tbl_returns FOR EACH ROW EXECUTE FUNCTION public.guard_return_request_link_67();


--
-- Name: tbl_addresses trg_addresses_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_addresses_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_addresses FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_addresses trg_addresses_reassign_point; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_addresses_reassign_point AFTER UPDATE OF latitude, longitude, country_id ON public.tbl_addresses FOR EACH ROW WHEN (((old.latitude IS DISTINCT FROM new.latitude) OR (old.longitude IS DISTINCT FROM new.longitude) OR (old.country_id IS DISTINCT FROM new.country_id))) EXECUTE FUNCTION public.addresses_reassign_point();


--
-- Name: tbl_app_modules trg_app_modules_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_app_modules_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_app_modules FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_app_users trg_app_users_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_app_users_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_app_users FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_auth_credentials trg_auth_credentials_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_auth_credentials_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_auth_credentials FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_branches trg_branches_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_branches_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_branches FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_carriers trg_carriers_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_carriers_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_carriers FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_contacts trg_contacts_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_contacts_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_contacts FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_contract_documents trg_contract_documents_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_contract_documents_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_contract_documents FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_contracts trg_contracts_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_contracts_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_contracts FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_costos_fijos trg_costos_fijos_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_costos_fijos_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_costos_fijos FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_costos_fijos trg_costos_fijos_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_costos_fijos_updated BEFORE UPDATE ON public.tbl_costos_fijos FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: tbl_costos_variables trg_costos_variables_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_costos_variables_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_costos_variables FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_costos_variables trg_costos_variables_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_costos_variables_updated BEFORE UPDATE ON public.tbl_costos_variables FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: tbl_countries trg_countries_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_countries_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_countries FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_customers trg_customers_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_customers_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_customers FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_delivery_points trg_delivery_points_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_delivery_points_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_delivery_points FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_delivery_points trg_delivery_points_zone_source; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_delivery_points_zone_source BEFORE INSERT OR UPDATE OF zone_id, zone_source, address_id ON public.tbl_delivery_points FOR EACH ROW EXECUTE FUNCTION public.delivery_points_zone_source();


--
-- Name: tbl_depreciacion trg_depreciacion_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_depreciacion_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_depreciacion FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_depreciacion trg_depreciacion_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_depreciacion_updated BEFORE UPDATE ON public.tbl_depreciacion FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: tbl_dispatch_guides trg_dispatch_guides_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_dispatch_guides_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_dispatch_guides FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_driver_license_types trg_driver_license_types_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_driver_license_types_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_driver_license_types FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_driver_licenses trg_driver_licenses_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_driver_licenses_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_driver_licenses FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_drivers trg_drivers_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_drivers_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_drivers FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_final_customers trg_final_customers_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_final_customers_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_final_customers FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_order_items trg_order_items_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_order_items_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_order_items FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_orders trg_orders_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_orders_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_orders FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_orders trg_orders_tms_zone; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_orders_tms_zone BEFORE INSERT OR UPDATE OF delivery_latitude, delivery_longitude, warehouse_id ON public.tbl_orders FOR EACH ROW EXECUTE FUNCTION public.fn_orders_set_tms_zone();


--
-- Name: tbl_organizations trg_organizations_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_organizations_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_organizations FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_parametros_globales trg_parametros_globales_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_parametros_globales_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_parametros_globales FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_parametros_globales trg_parametros_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_parametros_updated BEFORE UPDATE ON public.tbl_parametros_globales FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: tbl_rates trg_rates_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_rates_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_rates FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_returns trg_returns_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_returns_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_returns FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_role_countries trg_role_countries_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_role_countries_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_role_countries FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_role_permissions trg_role_permissions_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_role_permissions_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_role_permissions FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_roles trg_roles_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_roles_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_roles FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_routes trg_routes_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_routes_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_routes FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_rutas_costeo trg_rutas_costeo_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_rutas_costeo_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_rutas_costeo FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_rutas_costeo trg_rutas_costeo_updated; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_rutas_costeo_updated BEFORE UPDATE ON public.tbl_rutas_costeo FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();


--
-- Name: tbl_settlements trg_settlements_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_settlements_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_settlements FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_sku_cotizaciones trg_sku_cotizaciones_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sku_cotizaciones_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_sku_cotizaciones FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_stores trg_stores_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_stores_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_stores FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_audit_log trg_tarifas_audit_log_append_only; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_audit_log_append_only BEFORE DELETE OR UPDATE ON public.tbl_tarifas_audit_log FOR EACH ROW EXECUTE FUNCTION public.tarifas_forbid_change();


--
-- Name: tbl_tarifas_cost_structure_rows trg_tarifas_cost_structure_rows_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_cost_structure_rows_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_cost_structure_rows FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_cost_structures trg_tarifas_cost_structures_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_cost_structures_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_cost_structures FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_country_settings trg_tarifas_country_settings_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_country_settings_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_country_settings FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_margin_policies trg_tarifas_margin_policies_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_margin_policies_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_margin_policies FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_party_variables trg_tarifas_party_variables_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_party_variables_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_party_variables FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_pricing_rules trg_tarifas_pricing_rules_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_pricing_rules_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_pricing_rules FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_pricing_templates trg_tarifas_pricing_templates_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_pricing_templates_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_pricing_templates FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_proforma_claims trg_tarifas_proforma_claims_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_proforma_claims_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_proforma_claims FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_proforma_email_config trg_tarifas_proforma_email_config_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_proforma_email_config_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_proforma_email_config FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_proforma_flow_phases trg_tarifas_proforma_flow_phases_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_proforma_flow_phases_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_proforma_flow_phases FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_proforma_items trg_tarifas_proforma_items_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_proforma_items_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_proforma_items FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_proforma_phases trg_tarifas_proforma_phases_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_proforma_phases_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_proforma_phases FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_proformas trg_tarifas_proformas_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_proformas_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_proformas FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_rate_table_rows trg_tarifas_rate_table_rows_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_rate_table_rows_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_rate_table_rows FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_rate_tables trg_tarifas_rate_tables_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_rate_tables_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_rate_tables FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_settlement_parties trg_tarifas_settlement_parties_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_settlement_parties_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_settlement_parties FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_settlements trg_tarifas_settlements_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_settlements_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_settlements FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_trip_order_marks trg_tarifas_trip_order_marks_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_trip_order_marks_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_trip_order_marks FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tarifas_zone_groups trg_tarifas_zone_groups_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tarifas_zone_groups_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tarifas_zone_groups FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tariff_types trg_tariff_types_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tariff_types_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tariff_types FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tipos_camion trg_tipos_camion_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tipos_camion_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tipos_camion FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tracking_events trg_tracking_events_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tracking_events_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tracking_events FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tracking_evidences trg_tracking_evidences_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tracking_evidences_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tracking_evidences FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_tracking_reviews trg_tracking_reviews_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_tracking_reviews_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_tracking_reviews FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_user_scopes trg_user_scopes_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_user_scopes_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_user_scopes FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_vehicle_types trg_vehicle_types_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_vehicle_types_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_vehicle_types FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_vehicles trg_vehicles_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_vehicles_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_vehicles FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_warehouses trg_warehouses_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_warehouses_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_warehouses FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_wms_expediciones trg_wms_expediciones_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_wms_expediciones_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_wms_expediciones FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_zones trg_zones_audit_row_change; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_zones_audit_row_change AFTER INSERT OR DELETE OR UPDATE ON public.tbl_zones FOR EACH ROW EXECUTE FUNCTION audit.capture_row_change();


--
-- Name: tbl_zones trg_zones_reassign_points; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_zones_reassign_points AFTER INSERT OR DELETE OR UPDATE OF geofence, status, country_id ON public.tbl_zones FOR EACH ROW EXECUTE FUNCTION public.zones_reassign_points();


--
-- Name: tbl_addresses fk_addresses_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_addresses
    ADD CONSTRAINT fk_addresses_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_app_users fk_app_user_carrier; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_app_users
    ADD CONSTRAINT fk_app_user_carrier FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE RESTRICT;


--
-- Name: tbl_app_users fk_app_user_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_app_users
    ADD CONSTRAINT fk_app_user_customer FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id) ON DELETE SET NULL;


--
-- Name: tbl_app_users fk_app_users_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_app_users
    ADD CONSTRAINT fk_app_users_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_app_users fk_app_users_role_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_app_users
    ADD CONSTRAINT fk_app_users_role_id FOREIGN KEY (role_id) REFERENCES public.tbl_roles(id);


--
-- Name: tbl_branches fk_branch_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_branches
    ADD CONSTRAINT fk_branch_customer FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id);


--
-- Name: tbl_carriers fk_carriers_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_carriers
    ADD CONSTRAINT fk_carriers_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_carriers fk_carriers_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_carriers
    ADD CONSTRAINT fk_carriers_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_contacts fk_contacts_delivery_point_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contacts
    ADD CONSTRAINT fk_contacts_delivery_point_id FOREIGN KEY (delivery_point_id) REFERENCES public.tbl_delivery_points(id);


--
-- Name: tbl_contacts fk_contacts_final_customer_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contacts
    ADD CONSTRAINT fk_contacts_final_customer_id FOREIGN KEY (final_customer_id) REFERENCES public.tbl_final_customers(id);


--
-- Name: tbl_contract_documents fk_contract_documents_contract_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contract_documents
    ADD CONSTRAINT fk_contract_documents_contract_id FOREIGN KEY (contract_id) REFERENCES public.tbl_contracts(id) ON DELETE CASCADE;


--
-- Name: tbl_contract_documents fk_contract_documents_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contract_documents
    ADD CONSTRAINT fk_contract_documents_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_contracts fk_contracts_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_contracts
    ADD CONSTRAINT fk_contracts_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_countries fk_countries_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_countries
    ADD CONSTRAINT fk_countries_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_customers fk_customer_country; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_customers
    ADD CONSTRAINT fk_customer_country FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE CASCADE;


--
-- Name: tbl_customers fk_customer_organization; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_customers
    ADD CONSTRAINT fk_customer_organization FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_customers fk_customer_warehouse; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_customers
    ADD CONSTRAINT fk_customer_warehouse FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_delivery_points fk_delivery_points_address_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_delivery_points
    ADD CONSTRAINT fk_delivery_points_address_id FOREIGN KEY (address_id) REFERENCES public.tbl_addresses(id);


--
-- Name: tbl_delivery_points fk_delivery_points_final_customer_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_delivery_points
    ADD CONSTRAINT fk_delivery_points_final_customer_id FOREIGN KEY (final_customer_id) REFERENCES public.tbl_final_customers(id);


--
-- Name: tbl_delivery_points fk_delivery_points_zone_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_delivery_points
    ADD CONSTRAINT fk_delivery_points_zone_id FOREIGN KEY (zone_id) REFERENCES public.tbl_zones(id);


--
-- Name: tbl_depreciacion fk_depreciacion_codigo_camion; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_depreciacion
    ADD CONSTRAINT fk_depreciacion_codigo_camion FOREIGN KEY (codigo_camion) REFERENCES public.tbl_tipos_camion(codigo) ON DELETE CASCADE;


--
-- Name: tbl_dispatch_guides fk_dispatch_guides_order_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_dispatch_guides
    ADD CONSTRAINT fk_dispatch_guides_order_id FOREIGN KEY (order_id) REFERENCES public.tbl_orders(id) ON DELETE CASCADE;


--
-- Name: tbl_dispatch_guides fk_dispatch_guides_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_dispatch_guides
    ADD CONSTRAINT fk_dispatch_guides_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_dispatch_guides fk_dispatch_guides_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_dispatch_guides
    ADD CONSTRAINT fk_dispatch_guides_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE CASCADE;


--
-- Name: tbl_driver_license_types fk_driver_license_types_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_license_types
    ADD CONSTRAINT fk_driver_license_types_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_driver_licenses fk_driver_licenses_driver_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_licenses
    ADD CONSTRAINT fk_driver_licenses_driver_id FOREIGN KEY (driver_id) REFERENCES public.tbl_drivers(id);


--
-- Name: tbl_driver_licenses fk_driver_licenses_driver_license_type_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_licenses
    ADD CONSTRAINT fk_driver_licenses_driver_license_type_id FOREIGN KEY (driver_license_type_id) REFERENCES public.tbl_driver_license_types(id);


--
-- Name: tbl_driver_presence fk_driver_presence_driver_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_presence
    ADD CONSTRAINT fk_driver_presence_driver_id FOREIGN KEY (driver_id) REFERENCES public.tbl_drivers(id) ON DELETE CASCADE;


--
-- Name: tbl_driver_presence fk_driver_presence_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_driver_presence
    ADD CONSTRAINT fk_driver_presence_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_drivers fk_drivers_app_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_drivers
    ADD CONSTRAINT fk_drivers_app_user_id FOREIGN KEY (app_user_id) REFERENCES public.tbl_app_users(id);


--
-- Name: tbl_drivers fk_drivers_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_drivers
    ADD CONSTRAINT fk_drivers_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE SET NULL;


--
-- Name: tbl_drivers fk_drivers_license_type_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_drivers
    ADD CONSTRAINT fk_drivers_license_type_id FOREIGN KEY (license_type_id) REFERENCES public.tbl_driver_license_types(id);


--
-- Name: tbl_drivers fk_drivers_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_drivers
    ADD CONSTRAINT fk_drivers_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_final_customers fk_final_customer_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_final_customers
    ADD CONSTRAINT fk_final_customer_customer FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id);


--
-- Name: tbl_mobile_refresh_tokens fk_mobile_refresh_tokens_app_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_mobile_refresh_tokens
    ADD CONSTRAINT fk_mobile_refresh_tokens_app_user_id FOREIGN KEY (app_user_id) REFERENCES public.tbl_app_users(id) ON DELETE CASCADE;


--
-- Name: tbl_oms_rule_configs fk_oms_rule_config_country; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_oms_rule_configs
    ADD CONSTRAINT fk_oms_rule_config_country FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_oms_rule_configs fk_oms_rule_config_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_oms_rule_configs
    ADD CONSTRAINT fk_oms_rule_config_customer FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id);


--
-- Name: tbl_oms_rule_configs fk_oms_rule_config_warehouse; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_oms_rule_configs
    ADD CONSTRAINT fk_oms_rule_config_warehouse FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_orders fk_order_branch; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_branch FOREIGN KEY (branch_id) REFERENCES public.tbl_branches(id);


--
-- Name: tbl_orders fk_order_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_customer FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id) ON DELETE CASCADE;


--
-- Name: tbl_orders fk_order_delivery_date_changed_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_delivery_date_changed_by FOREIGN KEY (delivery_date_changed_by) REFERENCES public.tbl_app_users(id) ON DELETE SET NULL;


--
-- Name: tbl_orders fk_order_delivery_point; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_delivery_point FOREIGN KEY (delivery_point_id) REFERENCES public.tbl_delivery_points(id);


--
-- Name: tbl_orders fk_order_destination_warehouse; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_destination_warehouse FOREIGN KEY (destination_warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_orders fk_order_final_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_final_customer FOREIGN KEY (final_customer_id) REFERENCES public.tbl_final_customers(id);


--
-- Name: tbl_order_items fk_order_item_order; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_order_items
    ADD CONSTRAINT fk_order_item_order FOREIGN KEY (order_id) REFERENCES public.tbl_orders(id) ON DELETE CASCADE;


--
-- Name: tbl_orders fk_order_organization; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_organization FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_orders fk_order_warehouse; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_order_warehouse FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_orders fk_orders_tms_zone; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_orders
    ADD CONSTRAINT fk_orders_tms_zone FOREIGN KEY (tms_zone_id) REFERENCES public.tbl_zones(id);


--
-- Name: tbl_plan_stops fk_plan_stops_order_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_stops
    ADD CONSTRAINT fk_plan_stops_order_id FOREIGN KEY (order_id) REFERENCES public.tbl_orders(id);


--
-- Name: tbl_plan_stops fk_plan_stops_return_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_stops
    ADD CONSTRAINT fk_plan_stops_return_id FOREIGN KEY (return_id) REFERENCES public.tbl_returns(id) ON DELETE CASCADE;


--
-- Name: tbl_plan_stops fk_plan_stops_trip_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_stops
    ADD CONSTRAINT fk_plan_stops_trip_id FOREIGN KEY (trip_id) REFERENCES public.tbl_plan_trips(id) ON DELETE CASCADE;


--
-- Name: tbl_plan_trips fk_plan_trips_driver_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_trips
    ADD CONSTRAINT fk_plan_trips_driver_id FOREIGN KEY (driver_id) REFERENCES public.tbl_drivers(id);


--
-- Name: tbl_plan_trips fk_plan_trips_plan_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_trips
    ADD CONSTRAINT fk_plan_trips_plan_id FOREIGN KEY (plan_id) REFERENCES public.tbl_route_plans(id) ON DELETE CASCADE;


--
-- Name: tbl_plan_trips fk_plan_trips_vehicle_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_plan_trips
    ADD CONSTRAINT fk_plan_trips_vehicle_id FOREIGN KEY (vehicle_id) REFERENCES public.tbl_vehicles(id);


--
-- Name: tbl_rates fk_rates_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_rates
    ADD CONSTRAINT fk_rates_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE CASCADE;


--
-- Name: tbl_rates fk_rates_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_rates
    ADD CONSTRAINT fk_rates_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE CASCADE;


--
-- Name: tbl_rates fk_rates_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_rates
    ADD CONSTRAINT fk_rates_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_rates fk_rates_tariff_type_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_rates
    ADD CONSTRAINT fk_rates_tariff_type_id FOREIGN KEY (tariff_type_id) REFERENCES public.tbl_tariff_types(id);


--
-- Name: tbl_return_forms fk_return_form_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_forms
    ADD CONSTRAINT fk_return_form_created_by FOREIGN KEY (created_by) REFERENCES public.tbl_app_users(id) ON DELETE SET NULL;


--
-- Name: tbl_return_form_items fk_return_form_item_form; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_items
    ADD CONSTRAINT fk_return_form_item_form FOREIGN KEY (form_id) REFERENCES public.tbl_return_forms(id) ON DELETE CASCADE;


--
-- Name: tbl_return_form_items fk_return_form_item_return; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_items
    ADD CONSTRAINT fk_return_form_item_return FOREIGN KEY (return_id) REFERENCES public.tbl_returns(id) ON DELETE CASCADE;


--
-- Name: tbl_return_forms fk_return_form_organization; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_forms
    ADD CONSTRAINT fk_return_form_organization FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_return_forms fk_return_form_route; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_forms
    ADD CONSTRAINT fk_return_form_route FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE CASCADE;


--
-- Name: tbl_return_form_sections fk_return_form_section_form; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_sections
    ADD CONSTRAINT fk_return_form_section_form FOREIGN KEY (form_id) REFERENCES public.tbl_return_forms(id) ON DELETE CASCADE;


--
-- Name: tbl_return_form_sections fk_return_form_section_guide; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_form_sections
    ADD CONSTRAINT fk_return_form_section_guide FOREIGN KEY (dispatch_guide_id) REFERENCES public.tbl_dispatch_guides(id) ON DELETE SET NULL;


--
-- Name: tbl_returns fk_return_received_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT fk_return_received_by FOREIGN KEY (received_by) REFERENCES public.tbl_app_users(id) ON DELETE SET NULL;


--
-- Name: tbl_returns fk_return_rejected_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT fk_return_rejected_by FOREIGN KEY (rejected_by) REFERENCES public.tbl_app_users(id) ON DELETE SET NULL;


--
-- Name: tbl_return_requests fk_return_request_customer; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_requests
    ADD CONSTRAINT fk_return_request_customer FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id);


--
-- Name: tbl_return_request_files fk_return_request_file_item; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_files
    ADD CONSTRAINT fk_return_request_file_item FOREIGN KEY (item_id) REFERENCES public.tbl_return_request_items(id) ON DELETE CASCADE;


--
-- Name: tbl_return_request_items fk_return_request_item_request; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_items
    ADD CONSTRAINT fk_return_request_item_request FOREIGN KEY (request_id) REFERENCES public.tbl_return_requests(id) ON DELETE CASCADE;


--
-- Name: tbl_return_requests fk_return_request_user; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_requests
    ADD CONSTRAINT fk_return_request_user FOREIGN KEY (requested_by) REFERENCES public.tbl_app_users(id);


--
-- Name: tbl_returns fk_returns_dispatch_guide_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT fk_returns_dispatch_guide_id FOREIGN KEY (dispatch_guide_id) REFERENCES public.tbl_dispatch_guides(id) ON DELETE SET NULL;


--
-- Name: tbl_returns fk_returns_order_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT fk_returns_order_id FOREIGN KEY (order_id) REFERENCES public.tbl_orders(id) ON DELETE CASCADE;


--
-- Name: tbl_returns fk_returns_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT fk_returns_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_role_countries fk_role_countries_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_role_countries
    ADD CONSTRAINT fk_role_countries_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE CASCADE;


--
-- Name: tbl_role_countries fk_role_countries_role_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_role_countries
    ADD CONSTRAINT fk_role_countries_role_id FOREIGN KEY (role_id) REFERENCES public.tbl_roles(id) ON DELETE CASCADE;


--
-- Name: tbl_role_permissions fk_role_permissions_module_key; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_role_permissions
    ADD CONSTRAINT fk_role_permissions_module_key FOREIGN KEY (module_key) REFERENCES public.tbl_app_modules(key) ON DELETE CASCADE;


--
-- Name: tbl_role_permissions fk_role_permissions_role_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_role_permissions
    ADD CONSTRAINT fk_role_permissions_role_id FOREIGN KEY (role_id) REFERENCES public.tbl_roles(id) ON DELETE CASCADE;


--
-- Name: tbl_route_plans fk_route_plans_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_route_plans
    ADD CONSTRAINT fk_route_plans_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_route_plans fk_route_plans_created_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_route_plans
    ADD CONSTRAINT fk_route_plans_created_by FOREIGN KEY (created_by) REFERENCES public.tbl_app_users(id);


--
-- Name: tbl_route_plans fk_route_plans_customer_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_route_plans
    ADD CONSTRAINT fk_route_plans_customer_id FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id);


--
-- Name: tbl_route_plans fk_route_plans_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_route_plans
    ADD CONSTRAINT fk_route_plans_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_route_plans fk_route_plans_warehouse_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_route_plans
    ADD CONSTRAINT fk_route_plans_warehouse_id FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_routes fk_routes_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT fk_routes_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE SET NULL;


--
-- Name: tbl_routes fk_routes_driver_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT fk_routes_driver_id FOREIGN KEY (driver_id) REFERENCES public.tbl_drivers(id) ON DELETE SET NULL;


--
-- Name: tbl_routes fk_routes_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT fk_routes_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_routes fk_routes_plan_trip_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT fk_routes_plan_trip_id FOREIGN KEY (plan_trip_id) REFERENCES public.tbl_plan_trips(id);


--
-- Name: tbl_routes fk_routes_route_type_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT fk_routes_route_type_id FOREIGN KEY (route_type_id) REFERENCES public.tbl_zones(id);


--
-- Name: tbl_routes fk_routes_store_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT fk_routes_store_id FOREIGN KEY (store_id) REFERENCES public.tbl_stores(id) ON DELETE CASCADE;


--
-- Name: tbl_routes fk_routes_vehicle_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routes
    ADD CONSTRAINT fk_routes_vehicle_id FOREIGN KEY (vehicle_id) REFERENCES public.tbl_vehicles(id) ON DELETE SET NULL;


--
-- Name: tbl_routing_runs fk_routing_runs_customer_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routing_runs
    ADD CONSTRAINT fk_routing_runs_customer_id FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id);


--
-- Name: tbl_routing_runs fk_routing_runs_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routing_runs
    ADD CONSTRAINT fk_routing_runs_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_routing_runs fk_routing_runs_warehouse_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_routing_runs
    ADD CONSTRAINT fk_routing_runs_warehouse_id FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_rutas_costeo fk_rutas_costeo_codigo_camion; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_rutas_costeo
    ADD CONSTRAINT fk_rutas_costeo_codigo_camion FOREIGN KEY (codigo_camion) REFERENCES public.tbl_tipos_camion(codigo);


--
-- Name: tbl_settlements fk_settlements_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_settlements
    ADD CONSTRAINT fk_settlements_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE SET NULL;


--
-- Name: tbl_settlements fk_settlements_driver_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_settlements
    ADD CONSTRAINT fk_settlements_driver_id FOREIGN KEY (driver_id) REFERENCES public.tbl_drivers(id) ON DELETE SET NULL;


--
-- Name: tbl_settlements fk_settlements_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_settlements
    ADD CONSTRAINT fk_settlements_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_settlements fk_settlements_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_settlements
    ADD CONSTRAINT fk_settlements_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE CASCADE;


--
-- Name: tbl_sku_cotizaciones fk_sku_cotizaciones_ruta_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_sku_cotizaciones
    ADD CONSTRAINT fk_sku_cotizaciones_ruta_id FOREIGN KEY (ruta_id) REFERENCES public.tbl_rutas_costeo(id) ON DELETE CASCADE;


--
-- Name: tbl_stores fk_stores_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_stores
    ADD CONSTRAINT fk_stores_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE CASCADE;


--
-- Name: tbl_stores fk_stores_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_stores
    ADD CONSTRAINT fk_stores_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_stores fk_stores_warehouse_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_stores
    ADD CONSTRAINT fk_stores_warehouse_id FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_tarifas_cost_structure_rows fk_tarifas_cost_structure_rows_structure_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_cost_structure_rows
    ADD CONSTRAINT fk_tarifas_cost_structure_rows_structure_id FOREIGN KEY (structure_id) REFERENCES public.tbl_tarifas_cost_structures(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_cost_structures fk_tarifas_cost_structures_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_cost_structures
    ADD CONSTRAINT fk_tarifas_cost_structures_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_cost_structures fk_tarifas_cost_structures_party_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_cost_structures
    ADD CONSTRAINT fk_tarifas_cost_structures_party_id FOREIGN KEY (party_id) REFERENCES public.tbl_tarifas_settlement_parties(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_country_settings fk_tarifas_country_settings_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_country_settings
    ADD CONSTRAINT fk_tarifas_country_settings_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_margin_policies fk_tarifas_margin_policies_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_margin_policies
    ADD CONSTRAINT fk_tarifas_margin_policies_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_party_variables fk_tarifas_party_variables_party_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_party_variables
    ADD CONSTRAINT fk_tarifas_party_variables_party_id FOREIGN KEY (party_id) REFERENCES public.tbl_tarifas_settlement_parties(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_pricing_rules fk_tarifas_pricing_rules_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_pricing_rules
    ADD CONSTRAINT fk_tarifas_pricing_rules_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_pricing_rules fk_tarifas_pricing_rules_party_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_pricing_rules
    ADD CONSTRAINT fk_tarifas_pricing_rules_party_id FOREIGN KEY (party_id) REFERENCES public.tbl_tarifas_settlement_parties(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_pricing_templates fk_tarifas_pricing_templates_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_pricing_templates
    ADD CONSTRAINT fk_tarifas_pricing_templates_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_proforma_claims fk_tarifas_proforma_claims_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_claims
    ADD CONSTRAINT fk_tarifas_proforma_claims_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_proforma_claims fk_tarifas_proforma_claims_proforma_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_claims
    ADD CONSTRAINT fk_tarifas_proforma_claims_proforma_id FOREIGN KEY (proforma_id) REFERENCES public.tbl_tarifas_proformas(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_proforma_email_config fk_tarifas_proforma_email_config_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_email_config
    ADD CONSTRAINT fk_tarifas_proforma_email_config_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_proforma_flow_phases fk_tarifas_proforma_flow_phases_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_flow_phases
    ADD CONSTRAINT fk_tarifas_proforma_flow_phases_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_proforma_items fk_tarifas_proforma_items_proforma_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_items
    ADD CONSTRAINT fk_tarifas_proforma_items_proforma_id FOREIGN KEY (proforma_id) REFERENCES public.tbl_tarifas_proformas(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_proforma_items fk_tarifas_proforma_items_settlement_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_items
    ADD CONSTRAINT fk_tarifas_proforma_items_settlement_id FOREIGN KEY (settlement_id) REFERENCES public.tbl_tarifas_settlements(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_proforma_phases fk_tarifas_proforma_phases_proforma_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proforma_phases
    ADD CONSTRAINT fk_tarifas_proforma_phases_proforma_id FOREIGN KEY (proforma_id) REFERENCES public.tbl_tarifas_proformas(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_proformas fk_tarifas_proformas_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proformas
    ADD CONSTRAINT fk_tarifas_proformas_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_proformas fk_tarifas_proformas_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_proformas
    ADD CONSTRAINT fk_tarifas_proformas_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_rate_table_rows fk_tarifas_rate_table_rows_table_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_rate_table_rows
    ADD CONSTRAINT fk_tarifas_rate_table_rows_table_id FOREIGN KEY (table_id) REFERENCES public.tbl_tarifas_rate_tables(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_rate_tables fk_tarifas_rate_tables_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_rate_tables
    ADD CONSTRAINT fk_tarifas_rate_tables_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_rate_tables fk_tarifas_rate_tables_party_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_rate_tables
    ADD CONSTRAINT fk_tarifas_rate_tables_party_id FOREIGN KEY (party_id) REFERENCES public.tbl_tarifas_settlement_parties(id) ON DELETE CASCADE;


--
-- Name: tbl_tarifas_settlement_parties fk_tarifas_settlement_parties_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_settlement_parties
    ADD CONSTRAINT fk_tarifas_settlement_parties_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_settlements fk_tarifas_settlements_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_settlements
    ADD CONSTRAINT fk_tarifas_settlements_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_settlements fk_tarifas_settlements_party_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_settlements
    ADD CONSTRAINT fk_tarifas_settlements_party_id FOREIGN KEY (party_id) REFERENCES public.tbl_tarifas_settlement_parties(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_settlements fk_tarifas_settlements_trip_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_settlements
    ADD CONSTRAINT fk_tarifas_settlements_trip_id FOREIGN KEY (trip_id) REFERENCES public.tbl_routes(id) ON DELETE RESTRICT;


--
-- Name: tbl_tarifas_trip_order_marks fk_tarifas_trip_order_marks_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_trip_order_marks
    ADD CONSTRAINT fk_tarifas_trip_order_marks_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_tarifas_trip_order_marks fk_tarifas_trip_order_marks_trip_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_trip_order_marks
    ADD CONSTRAINT fk_tarifas_trip_order_marks_trip_id FOREIGN KEY (trip_id) REFERENCES public.tbl_routes(id);


--
-- Name: tbl_tarifas_trip_tender_awards fk_tarifas_trip_tender_awards_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_trip_tender_awards
    ADD CONSTRAINT fk_tarifas_trip_tender_awards_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id);


--
-- Name: tbl_tarifas_trip_tender_awards fk_tarifas_trip_tender_awards_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_trip_tender_awards
    ADD CONSTRAINT fk_tarifas_trip_tender_awards_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_tarifas_trip_tender_awards fk_tarifas_trip_tender_awards_trip_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_trip_tender_awards
    ADD CONSTRAINT fk_tarifas_trip_tender_awards_trip_id FOREIGN KEY (trip_id) REFERENCES public.tbl_routes(id);


--
-- Name: tbl_tarifas_zone_groups fk_tarifas_zone_groups_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tarifas_zone_groups
    ADD CONSTRAINT fk_tarifas_zone_groups_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id) ON DELETE RESTRICT;


--
-- Name: tbl_tracking_client_access fk_tracking_client_access_app_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_client_access
    ADD CONSTRAINT fk_tracking_client_access_app_user_id FOREIGN KEY (app_user_id) REFERENCES public.tbl_app_users(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_client_access fk_tracking_client_access_delivery_point_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_client_access
    ADD CONSTRAINT fk_tracking_client_access_delivery_point_id FOREIGN KEY (delivery_point_id) REFERENCES public.tbl_delivery_points(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_client_access fk_tracking_client_access_final_customer_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_client_access
    ADD CONSTRAINT fk_tracking_client_access_final_customer_id FOREIGN KEY (final_customer_id) REFERENCES public.tbl_final_customers(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_client_access fk_tracking_client_access_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_client_access
    ADD CONSTRAINT fk_tracking_client_access_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_tracking_consents fk_tracking_consents_app_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_consents
    ADD CONSTRAINT fk_tracking_consents_app_user_id FOREIGN KEY (app_user_id) REFERENCES public.tbl_app_users(id);


--
-- Name: tbl_tracking_consents fk_tracking_consents_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_consents
    ADD CONSTRAINT fk_tracking_consents_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_tracking_events fk_tracking_events_dispatch_guide_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_events
    ADD CONSTRAINT fk_tracking_events_dispatch_guide_id FOREIGN KEY (dispatch_guide_id) REFERENCES public.tbl_dispatch_guides(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_events fk_tracking_events_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_events
    ADD CONSTRAINT fk_tracking_events_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_events fk_tracking_events_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_events
    ADD CONSTRAINT fk_tracking_events_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_evidences fk_tracking_evidence_order; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_evidences
    ADD CONSTRAINT fk_tracking_evidence_order FOREIGN KEY (order_id) REFERENCES public.tbl_orders(id) ON DELETE SET NULL;


--
-- Name: tbl_tracking_evidences fk_tracking_evidences_dispatch_guide_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_evidences
    ADD CONSTRAINT fk_tracking_evidences_dispatch_guide_id FOREIGN KEY (dispatch_guide_id) REFERENCES public.tbl_dispatch_guides(id);


--
-- Name: tbl_tracking_evidences fk_tracking_evidences_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_evidences
    ADD CONSTRAINT fk_tracking_evidences_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_tracking_evidences fk_tracking_evidences_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_evidences
    ADD CONSTRAINT fk_tracking_evidences_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id);


--
-- Name: tbl_tracking_last_positions fk_tracking_last_positions_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_last_positions
    ADD CONSTRAINT fk_tracking_last_positions_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_tracking_last_positions fk_tracking_last_positions_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_last_positions
    ADD CONSTRAINT fk_tracking_last_positions_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_positions fk_tracking_positions_driver_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_positions
    ADD CONSTRAINT fk_tracking_positions_driver_id FOREIGN KEY (driver_id) REFERENCES public.tbl_drivers(id);


--
-- Name: tbl_tracking_positions fk_tracking_positions_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_positions
    ADD CONSTRAINT fk_tracking_positions_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_tracking_positions fk_tracking_positions_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_positions
    ADD CONSTRAINT fk_tracking_positions_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id);


--
-- Name: tbl_tracking_positions fk_tracking_positions_vehicle_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_positions
    ADD CONSTRAINT fk_tracking_positions_vehicle_id FOREIGN KEY (vehicle_id) REFERENCES public.tbl_vehicles(id);


--
-- Name: tbl_tracking_reviews fk_tracking_reviews_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_reviews
    ADD CONSTRAINT fk_tracking_reviews_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_tracking_reviews fk_tracking_reviews_reviewed_by; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_reviews
    ADD CONSTRAINT fk_tracking_reviews_reviewed_by FOREIGN KEY (reviewed_by) REFERENCES public.tbl_app_users(id);


--
-- Name: tbl_tracking_reviews fk_tracking_reviews_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_reviews
    ADD CONSTRAINT fk_tracking_reviews_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_stop_visits fk_tracking_stop_visits_guide_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_stop_visits
    ADD CONSTRAINT fk_tracking_stop_visits_guide_id FOREIGN KEY (guide_id) REFERENCES public.tbl_dispatch_guides(id) ON DELETE CASCADE;


--
-- Name: tbl_tracking_stop_visits fk_tracking_stop_visits_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_stop_visits
    ADD CONSTRAINT fk_tracking_stop_visits_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_tracking_stop_visits fk_tracking_stop_visits_route_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_tracking_stop_visits
    ADD CONSTRAINT fk_tracking_stop_visits_route_id FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE CASCADE;


--
-- Name: tbl_user_scopes fk_user_scopes_app_user_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_user_scopes
    ADD CONSTRAINT fk_user_scopes_app_user_id FOREIGN KEY (app_user_id) REFERENCES public.tbl_app_users(id);


--
-- Name: tbl_user_scopes fk_user_scopes_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_user_scopes
    ADD CONSTRAINT fk_user_scopes_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_user_scopes fk_user_scopes_customer_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_user_scopes
    ADD CONSTRAINT fk_user_scopes_customer_id FOREIGN KEY (customer_id) REFERENCES public.tbl_customers(id);


--
-- Name: tbl_user_scopes fk_user_scopes_role_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_user_scopes
    ADD CONSTRAINT fk_user_scopes_role_id FOREIGN KEY (role_id) REFERENCES public.tbl_roles(id);


--
-- Name: tbl_user_scopes fk_user_scopes_warehouse_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_user_scopes
    ADD CONSTRAINT fk_user_scopes_warehouse_id FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_vehicle_types fk_vehicle_types_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_vehicle_types
    ADD CONSTRAINT fk_vehicle_types_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_vehicles fk_vehicles_carrier_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_vehicles
    ADD CONSTRAINT fk_vehicles_carrier_id FOREIGN KEY (carrier_id) REFERENCES public.tbl_carriers(id) ON DELETE SET NULL;


--
-- Name: tbl_vehicles fk_vehicles_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_vehicles
    ADD CONSTRAINT fk_vehicles_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_vehicles fk_vehicles_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_vehicles
    ADD CONSTRAINT fk_vehicles_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_warehouses fk_warehouse_country; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_warehouses
    ADD CONSTRAINT fk_warehouse_country FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_warehouses fk_warehouse_organization; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_warehouses
    ADD CONSTRAINT fk_warehouse_organization FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_wms_expediciones_detalle fk_wms_expediciones_detalle_expedicion_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_wms_expediciones_detalle
    ADD CONSTRAINT fk_wms_expediciones_detalle_expedicion_id FOREIGN KEY (expedicion_id) REFERENCES public.tbl_wms_expediciones(id) ON DELETE CASCADE;


--
-- Name: tbl_wms_expediciones fk_wms_expediciones_final_customer_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_wms_expediciones
    ADD CONSTRAINT fk_wms_expediciones_final_customer_id FOREIGN KEY (final_customer_id) REFERENCES public.tbl_final_customers(id);


--
-- Name: tbl_wms_expediciones fk_wms_expediciones_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_wms_expediciones
    ADD CONSTRAINT fk_wms_expediciones_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id);


--
-- Name: tbl_wms_expediciones fk_wms_expediciones_warehouse_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_wms_expediciones
    ADD CONSTRAINT fk_wms_expediciones_warehouse_id FOREIGN KEY (warehouse_id) REFERENCES public.tbl_warehouses(id);


--
-- Name: tbl_zones fk_zones_country_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_zones
    ADD CONSTRAINT fk_zones_country_id FOREIGN KEY (country_id) REFERENCES public.tbl_countries(id);


--
-- Name: tbl_zones fk_zones_organization_id; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_zones
    ADD CONSTRAINT fk_zones_organization_id FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE CASCADE;


--
-- Name: tbl_return_collection_allocations tbl_return_collection_allocations_dispatch_guide_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_allocations
    ADD CONSTRAINT tbl_return_collection_allocations_dispatch_guide_id_fkey FOREIGN KEY (dispatch_guide_id) REFERENCES public.tbl_dispatch_guides(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_allocations tbl_return_collection_allocations_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_allocations
    ADD CONSTRAINT tbl_return_collection_allocations_id_fkey FOREIGN KEY (id) REFERENCES public.tbl_return_collection_events(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_allocations tbl_return_collection_allocations_plan_stop_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_allocations
    ADD CONSTRAINT tbl_return_collection_allocations_plan_stop_id_fkey FOREIGN KEY (plan_stop_id) REFERENCES public.tbl_plan_stops(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_allocations tbl_return_collection_allocations_plan_trip_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_allocations
    ADD CONSTRAINT tbl_return_collection_allocations_plan_trip_id_fkey FOREIGN KEY (plan_trip_id) REFERENCES public.tbl_plan_trips(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_allocations tbl_return_collection_allocations_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_allocations
    ADD CONSTRAINT tbl_return_collection_allocations_request_id_fkey FOREIGN KEY (request_id) REFERENCES public.tbl_return_requests(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_allocations tbl_return_collection_allocations_route_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_allocations
    ADD CONSTRAINT tbl_return_collection_allocations_route_id_fkey FOREIGN KEY (route_id) REFERENCES public.tbl_routes(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_assignments tbl_return_collection_assignments_allocation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_assignments
    ADD CONSTRAINT tbl_return_collection_assignments_allocation_id_fkey FOREIGN KEY (allocation_id) REFERENCES public.tbl_return_collection_allocations(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_assignments tbl_return_collection_assignments_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_assignments
    ADD CONSTRAINT tbl_return_collection_assignments_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.tbl_return_collection_events(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_assignments tbl_return_collection_assignments_request_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_assignments
    ADD CONSTRAINT tbl_return_collection_assignments_request_item_id_fkey FOREIGN KEY (request_item_id) REFERENCES public.tbl_return_request_items(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_events tbl_return_collection_events_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_events
    ADD CONSTRAINT tbl_return_collection_events_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.tbl_app_users(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_events tbl_return_collection_events_causation_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_events
    ADD CONSTRAINT tbl_return_collection_events_causation_id_fkey FOREIGN KEY (causation_id) REFERENCES public.tbl_return_collection_events(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_events tbl_return_collection_events_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_events
    ADD CONSTRAINT tbl_return_collection_events_request_id_fkey FOREIGN KEY (request_id) REFERENCES public.tbl_return_requests(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_results tbl_return_collection_results_attempt_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_attempt_id_fkey FOREIGN KEY (attempt_id) REFERENCES public.tbl_return_collection_assignments(attempt_id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_results tbl_return_collection_results_delivered_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_delivered_event_id_fkey FOREIGN KEY (delivered_event_id) REFERENCES public.tbl_return_collection_events(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_results tbl_return_collection_results_event_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_event_id_fkey FOREIGN KEY (event_id) REFERENCES public.tbl_return_collection_events(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_results tbl_return_collection_results_photo_evidence_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_photo_evidence_id_fkey FOREIGN KEY (photo_evidence_id) REFERENCES public.tbl_tracking_evidences(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_results tbl_return_collection_results_return_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_return_id_fkey FOREIGN KEY (return_id) REFERENCES public.tbl_returns(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_collection_results tbl_return_collection_results_signature_evidence_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_collection_results
    ADD CONSTRAINT tbl_return_collection_results_signature_evidence_id_fkey FOREIGN KEY (signature_evidence_id) REFERENCES public.tbl_tracking_evidences(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_incident_resolutions tbl_return_incident_resolutions_incident_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incident_resolutions
    ADD CONSTRAINT tbl_return_incident_resolutions_incident_id_fkey FOREIGN KEY (incident_id) REFERENCES public.tbl_return_incidents(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_incident_resolutions tbl_return_incident_resolutions_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incident_resolutions
    ADD CONSTRAINT tbl_return_incident_resolutions_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_incident_resolutions tbl_return_incident_resolutions_resolved_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incident_resolutions
    ADD CONSTRAINT tbl_return_incident_resolutions_resolved_by_fkey FOREIGN KEY (resolved_by) REFERENCES public.tbl_app_users(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_incident_resolutions tbl_return_incident_resolutions_return_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incident_resolutions
    ADD CONSTRAINT tbl_return_incident_resolutions_return_id_fkey FOREIGN KEY (return_id) REFERENCES public.tbl_returns(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_incidents tbl_return_incidents_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incidents
    ADD CONSTRAINT tbl_return_incidents_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.tbl_organizations(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_incidents tbl_return_incidents_reported_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incidents
    ADD CONSTRAINT tbl_return_incidents_reported_by_fkey FOREIGN KEY (reported_by) REFERENCES public.tbl_app_users(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_incidents tbl_return_incidents_return_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_incidents
    ADD CONSTRAINT tbl_return_incidents_return_id_fkey FOREIGN KEY (return_id) REFERENCES public.tbl_returns(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_request_items tbl_return_request_items_order_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_items
    ADD CONSTRAINT tbl_return_request_items_order_item_id_fkey FOREIGN KEY (order_item_id) REFERENCES public.tbl_order_items(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_request_origins tbl_return_request_origins_delivery_point_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_origins
    ADD CONSTRAINT tbl_return_request_origins_delivery_point_id_fkey FOREIGN KEY (delivery_point_id) REFERENCES public.tbl_delivery_points(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_request_origins tbl_return_request_origins_order_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_origins
    ADD CONSTRAINT tbl_return_request_origins_order_id_fkey FOREIGN KEY (order_id) REFERENCES public.tbl_orders(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_request_origins tbl_return_request_origins_request_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_request_origins
    ADD CONSTRAINT tbl_return_request_origins_request_id_fkey FOREIGN KEY (request_id) REFERENCES public.tbl_return_requests(id) ON DELETE RESTRICT;


--
-- Name: tbl_return_requests tbl_return_requests_decided_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_return_requests
    ADD CONSTRAINT tbl_return_requests_decided_by_fkey FOREIGN KEY (decided_by) REFERENCES public.tbl_app_users(id) ON DELETE RESTRICT;


--
-- Name: tbl_returns tbl_returns_order_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT tbl_returns_order_item_id_fkey FOREIGN KEY (order_item_id) REFERENCES public.tbl_order_items(id) ON DELETE RESTRICT;


--
-- Name: tbl_returns tbl_returns_request_item_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tbl_returns
    ADD CONSTRAINT tbl_returns_request_item_id_fkey FOREIGN KEY (request_item_id) REFERENCES public.tbl_return_request_items(id) ON DELETE RESTRICT;


--
-- PostgreSQL database dump complete
--

