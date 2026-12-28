import { useCallback, useEffect, useMemo, useState } from 'react';
import { apiFetch } from '../lib/api-client';

export interface AppNotification {
  id: string;
  icon: string;
  iconColor: string;
  title: string;
  detail: string;
  time: string;
  read: boolean;
  /** A dónde lleva el clic (p. ej. el detalle del viaje en Planificación). */
  href?: string;
}

/** Link a Planificación que abre el detalle del día y la zona del viaje (CalendarioPlanificacion). */
export function hrefViaje(a: Pick<AlertaSinCamion, 'delivery_date' | 'delivery_zone'>): string {
  const q = new URLSearchParams({ fecha: a.delivery_date });
  if (a.delivery_zone) q.set('zona', a.delivery_zone);
  return `/oms/planificacion?${q}`;
}

// Alerta de vencimiento del backend (GET /api/v1/alerts/expirations). Ya viene
// filtrada por lo que el usuario puede ver (su país y sus módulos).
interface ExpirationAlert {
  type: 'carrier_contract' | 'driver_license';
  entity_id: string;
  name: string;
  code?: string | null;
  carrier_name?: string | null;
  license_number?: string | null;
  country_id?: string | null;
  expiry_date: string; // YYYY-MM-DD
  days_left: number; // < 0 = vencido hace N días; 0 = vence hoy
  status: 'expired' | 'due_soon';
}

// Viaje sin camión o sin chofer que sale pronto (GET /api/v1/planificacion/alertas/sin-camion,
// reunión 2026-12-17): amarillo antes del día de salida, rojo el día de salida o si ya pasó.
export interface AlertaSinCamion {
  trip_id: string;
  numero_viaje: string | null;
  delivery_zone: string | null;
  delivery_date: string;
  falta: 'camion' | 'chofer';
  salida: string;
  dias: number;
  pedidos: number;
  nivel: 'amarillo' | 'rojo';
}

const POLL_SIN_CAMION_MS = 5 * 60 * 1000;

const READ_KEY = 'sto_notif_read';

function loadReadIds(): Set<string> {
  try {
    const raw = localStorage.getItem(READ_KEY);
    return new Set(raw ? (JSON.parse(raw) as string[]) : []);
  } catch {
    return new Set();
  }
}

function saveReadIds(ids: Set<string>): void {
  try {
    localStorage.setItem(READ_KEY, JSON.stringify([...ids]));
  } catch {
    // localStorage no disponible (modo privado / SSR): degradar a solo-memoria.
  }
}

/** Texto de "cuánto falta/hace" a partir de days_left. */
function whenText(daysLeft: number): string {
  if (daysLeft < 0) return `Venció hace ${Math.abs(daysLeft)} día${Math.abs(daysLeft) === 1 ? '' : 's'}`;
  if (daysLeft === 0) return 'Vence hoy';
  return `Vence en ${daysLeft} día${daysLeft === 1 ? '' : 's'}`;
}

/** Mapea una alerta de vencimiento a la notificación de la campana. */
function toNotification(a: ExpirationAlert, read: boolean): AppNotification {
  const expired = a.status === 'expired';
  const esContrato = a.type === 'carrier_contract';
  const title = esContrato
    ? (expired ? 'Contrato vencido' : 'Contrato por vencer')
    : (expired ? 'Licencia vencida' : 'Licencia por vencer');
  const quien = esContrato
    ? a.name
    : `${a.name}${a.carrier_name ? ` (${a.carrier_name})` : ''}`;
  return {
    // id estable por entidad+fecha: el "leído" sobrevive mientras siga vigente;
    // si la fecha cambia (se renovó), es una alerta nueva y vuelve a avisar.
    id: `exp:${a.type}:${a.entity_id}:${a.expiry_date}`,
    icon: esContrato ? 'ri-file-text-line' : 'ri-bank-card-line',
    iconColor: expired ? 'red' : 'amber',
    title,
    detail: `${quien} · ${whenText(a.days_left)}`,
    time: a.expiry_date,
    read,
  };
}

function salidaText(dias: number): string {
  if (dias < 0) return `debió salir hace ${-dias} día${dias === -1 ? '' : 's'}`;
  if (dias === 0) return 'sale hoy';
  return `sale en ${dias} día${dias === 1 ? '' : 's'}`;
}

/** Mapea un viaje sin camión a la notificación de la campana; el id cambia al pasar a rojo. */
function sinCamionANotificacion(a: AlertaSinCamion, readIds: Set<string>): AppNotification {
  const id = `sincamion:${a.trip_id}:${a.falta}:${a.nivel}`;
  return {
    id,
    icon: a.falta === 'camion' ? 'ri-truck-line' : 'ri-user-unfollow-line',
    iconColor: a.nivel === 'rojo' ? 'red' : 'amber',
    title: a.falta === 'camion' ? 'Viaje sin camión' : 'Viaje sin chofer',
    detail: `${a.numero_viaje ?? a.trip_id.slice(0, 8)} · ${a.pedidos} pedidos · ${salidaText(a.dias)}`,
    time: a.salida,
    read: readIds.has(id),
    href: hrefViaje(a),
  };
}

export function useNotifications(canViewPlanning: boolean) {
  const [alerts, setAlerts] = useState<ExpirationAlert[]>([]);
  const [sinCamion, setSinCamion] = useState<AlertaSinCamion[]>([]);
  const [readIds, setReadIds] = useState<Set<string>>(() => loadReadIds());

  useEffect(() => {
    let alive = true;
    apiFetch('/v1/alerts/expirations')
      .then(({ ok, body }) => {
        if (alive && ok && Array.isArray(body?.data)) setAlerts(body.data as ExpirationAlert[]);
      })
      .catch(() => { /* la campana no debe romper el header si el endpoint falla */ });
    return () => { alive = false; };
  }, []);

  // Viajes sin camión: se repite cada 5 min porque es algo del día que hay que resolver ya.
  useEffect(() => {
    if (!canViewPlanning) return;
    let alive = true;
    const cargar = () =>
      apiFetch('/v1/planificacion/alertas/sin-camion')
        .then(({ ok, body }) => {
          if (alive && ok && Array.isArray(body?.data)) setSinCamion(body.data as AlertaSinCamion[]);
        })
        .catch(() => { /* idem: la campana no rompe el header */ });
    cargar();
    const id = setInterval(cargar, POLL_SIN_CAMION_MS);
    return () => { alive = false; clearInterval(id); };
  }, [canViewPlanning]);

  const items = useMemo(
    () => [
      ...(canViewPlanning ? sinCamion.map((a) => sinCamionANotificacion(a, readIds)) : []),
      ...alerts.map((a) => toNotification(a, readIds.has(`exp:${a.type}:${a.entity_id}:${a.expiry_date}`))),
    ],
    [alerts, sinCamion, readIds, canViewPlanning],
  );

  const unreadCount = useMemo(() => items.filter((n) => !n.read).length, [items]);

  const persist = useCallback((next: Set<string>) => {
    saveReadIds(next);
    setReadIds(new Set(next));
  }, []);

  const markAllRead = useCallback(() => {
    persist(new Set(items.map((n) => n.id)));
  }, [items, persist]);

  const markRead = useCallback((id: string) => {
    const next = loadReadIds();
    next.add(id);
    persist(next);
  }, [persist]);

  return { items, unreadCount, markAllRead, markRead, sinCamion: canViewPlanning ? sinCamion : [] };
}
