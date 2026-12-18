// Capa de datos de los planes de rutas persistidos (contrato §4, prefijo
// /api/v1/planificacion). El backend Aurora corre el motor y persiste; si no
// responde, se cae al store mock (planes-mock.ts) para poder ver/editar la UI
// sin backend.
//
//   POST   /planes                 {plan_date}      → arma y persiste draft
//   GET    /planes?status=&fecha=                    → lista para la pestaña
//   GET    /planes/{id}                              → un plan con trips+stops
//   PUT    /planes/{id}            {trips:[...]}      → editar (solo draft)
//   POST   /planes/{id}/confirmar                    → draft→confirmed
//   POST   /planes/{id}/completar                    → confirmed→completed
//   POST   /planes/{id}/cancelar                     → →cancelled
//
// Envoltura {data,error} vía apiFetch. País/almacén salen del contexto operativo.

import { apiFetch } from '../../lib/api-client';
import type { Conductor, Pedido, Vehiculo } from './types';
import type { PlanEditPayload, PlanStatus, RoutePlan } from './planes-types';
import {
  construirDraft,
  editarMock,
  listarMock,
  obtenerMock,
  transicionarMock,
} from './planes-mock';

const BASE = '/v1/planificacion/planes';

// Contexto local para el fallback mock: cuando el backend no está, el motor
// cliente necesita los pedidos del día + la flota para armar el draft.
export interface MockContext {
  pedidos: Pedido[];
  vehiculos: Vehiculo[];
  conductores: Conductor[];
  countryId: string | null;
  warehouseId: string | null;
}

function esPlan(v: unknown): v is RoutePlan {
  return Boolean(v) && typeof v === 'object' && 'id' in (v as object) && 'trips' in (v as object);
}

export async function generarPlan(planDate: string, ctx: MockContext): Promise<RoutePlan> {
  try {
    const { ok, body } = await apiFetch(BASE, {
      method: 'POST',
      body: JSON.stringify({ plan_date: planDate }),
    });
    if (ok && esPlan(body?.data)) return body.data;
  } catch {
    // cae al mock
  }
  return construirDraft(planDate, ctx);
}

// Replanifica TODOS los días pendientes (ingesta eFlow + arma cada día). Devuelve
// qué días se planificaron y cuáles se saltaron por estar ya despachados.
export async function replanificarTodo(): Promise<{ planificados: string[]; bloqueados: string[] } | null> {
  try {
    const { ok, body } = await apiFetch(`${BASE}/replanificar`, { method: 'POST' });
    if (ok) return (body?.data as { planificados: string[]; bloqueados: string[] }) ?? null;
  } catch {
    // sin backend: no hay replan
  }
  return null;
}

export async function listarPlanes(status?: PlanStatus, fecha?: string): Promise<RoutePlan[]> {
  const qs = new URLSearchParams();
  if (status) qs.set('status', status);
  if (fecha) qs.set('fecha', fecha);
  const suffix = qs.toString() ? `?${qs}` : '';
  try {
    const { ok, body } = await apiFetch(`${BASE}${suffix}`);
    const data = body?.data as RoutePlan[] | undefined;
    // Si el backend respondió, esa es la verdad — una lista vacía es válida (no
    // caer a mock, que dejaba planes stale tras completar/cancelar). El mock
    // solo aplica cuando el backend NO respondió.
    if (ok && Array.isArray(data)) return data;
    return listarMock(status, fecha);
  } catch {
    return listarMock(status, fecha);
  }
}

export async function obtenerPlan(id: string): Promise<RoutePlan | null> {
  try {
    const { ok, body } = await apiFetch(`${BASE}/${id}`);
    if (ok && esPlan(body?.data)) return body.data;
  } catch {
    // cae al mock
  }
  return obtenerMock(id) ?? null;
}

export async function editarPlan(id: string, payload: PlanEditPayload): Promise<RoutePlan | null> {
  try {
    const { ok, body } = await apiFetch(`${BASE}/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
    if (ok && esPlan(body?.data)) return body.data;
  } catch {
    // cae al mock
  }
  return editarMock(id, payload) ?? null;
}

async function transicionar(id: string, accion: string, destino: PlanStatus): Promise<RoutePlan | null> {
  try {
    const { ok, body } = await apiFetch(`${BASE}/${id}/${accion}`, { method: 'POST' });
    if (ok && esPlan(body?.data)) return body.data;
  } catch {
    // cae al mock
  }
  return transicionarMock(id, destino) ?? null;
}

export const confirmarPlan = (id: string) => transicionar(id, 'confirmar', 'confirmed');
export const completarPlan = (id: string) => transicionar(id, 'completar', 'completed');
export const cancelarPlan = (id: string) => transicionar(id, 'cancelar', 'cancelled');

// Transición de un VIAJE (plan_trip), independiente del plan. Devuelve el plan
// actualizado (con el viaje en su nuevo estado) o null si el backend no respondió.
async function transicionarViaje(tripId: string, accion: 'completar' | 'cancelar' | 'reabrir'): Promise<RoutePlan | null> {
  try {
    const { ok, body } = await apiFetch(`/v1/planificacion/viajes/${tripId}/${accion}`, { method: 'POST' });
    if (ok && esPlan(body?.data)) return body.data;
  } catch {
    // sin backend no hay transición de viaje (el mock no modela estado por viaje)
  }
  return null;
}

export const completarViaje = (tripId: string) => transicionarViaje(tripId, 'completar');
export const cancelarViaje = (tripId: string) => transicionarViaje(tripId, 'cancelar');
export const reabrirViaje = (tripId: string) => transicionarViaje(tripId, 'reabrir');

// Asignación manual de camión (reunión 2026-12-17): camiones del país con sus viajes de ese día,
// y la asignación con el código de 4 dígitos del coordinador.
export interface CamionAsignable {
  id: string;
  plate: string;
  cw: number;
  cv: number;
  propio: boolean;
  transportista: string | null;
  vehicle_type: string | null;
  viajes_del_dia: number;
}

export async function camionesDelViaje(tripId: string): Promise<CamionAsignable[]> {
  const { ok, body } = await apiFetch(`/v1/planificacion/viajes/${tripId}/camiones`);
  if (!ok) throw new Error(body?.error?.message ?? 'No se pudieron cargar los camiones');
  return body?.data?.camiones ?? [];
}

/** driverId: el chofer elegido; null = sin chofer por ahora; sin pasar = uno libre automático. */
export async function asignarCamion(tripId: string, vehicleId: string, codigo: string, driverId?: string | null): Promise<void> {
  const datos = driverId === undefined ? { vehicle_id: vehicleId, codigo } : { vehicle_id: vehicleId, codigo, driver_id: driverId };
  const { ok, body } = await apiFetch(`/v1/planificacion/viajes/${tripId}/camion`, {
    method: 'POST',
    body: JSON.stringify(datos),
  });
  if (!ok) throw new Error(body?.error?.message ?? 'No se pudo asignar el camión');
}

export interface ChoferAsignable {
  id: string;
  full_name: string;
  code: string | null;
  con_app: boolean;
  viajes_del_dia: number;
}

/** Choferes que pueden ir en el camión (el del viaje, o vehicleId si se está eligiendo camión). */
export async function choferesDelViaje(tripId: string, vehicleId?: string): Promise<ChoferAsignable[]> {
  const q = vehicleId ? `?vehicle_id=${encodeURIComponent(vehicleId)}` : '';
  const { ok, body } = await apiFetch(`/v1/planificacion/viajes/${tripId}/choferes${q}`);
  if (!ok) throw new Error(body?.error?.message ?? 'No se pudieron cargar los choferes');
  return body?.data ?? [];
}

export async function asignarChofer(tripId: string, driverId: string, codigo: string): Promise<void> {
  const { ok, body } = await apiFetch(`/v1/planificacion/viajes/${tripId}/chofer`, {
    method: 'POST',
    body: JSON.stringify({ driver_id: driverId, codigo }),
  });
  if (!ok) throw new Error(body?.error?.message ?? 'No se pudo asignar el chofer');
}

export interface ViajeEncontrado {
  trip_id: string;
  numero_viaje: string | null;
  delivery_zone: string | null;
  delivery_date: string;
  status: string;
}

/** Busca viajes por nº del TMS (o parte) o por el código VJ- de tracking/liquidación. */
export async function buscarViajes(texto: string): Promise<ViajeEncontrado[]> {
  const { ok, body } = await apiFetch(`/v1/planificacion/viajes/buscar?q=${encodeURIComponent(texto)}`);
  if (!ok) throw new Error(body?.error?.message ?? 'No se pudo buscar el viaje');
  return body?.data ?? [];
}
