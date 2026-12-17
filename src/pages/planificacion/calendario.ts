// Lógica pura de la vista Calendario de planificación (sin React, testeable).
// La matriz es ZONAS (filas) × DÍAS (columnas); en cada celda van los viajes de
// esa fecha+zona. Día/Semana/Mes solo cambian el rango de fechas visible.
// El modelo que se renderiza es RoutePlan[] (plan_date = columna, trip.delivery_zone
// = fila); ver planes-types.ts. El contenido de cada celda lo dibuja PlanTripCard.

import {
  addDays,
  eachDayOfInterval,
  endOfMonth,
  endOfWeek,
  format,
  startOfMonth,
  startOfWeek,
} from 'date-fns';
import type { PlanTrip, RoutePlan } from './planes-types';

export type VistaCalendario = 'dia' | 'semana' | 'mes';

// Semana que arranca en lunes (como el pizarrón del cliente: L M M J V …).
const OPC_SEMANA = { weekStartsOn: 1 as const };

export function isoDe(d: Date): string {
  return format(d, 'yyyy-MM-dd');
}

// Columnas de la vista semana: lunes..domingo (7). No se planifica en fin de semana,
// pero si la fecha de entrega cae sábado o domingo, el viaje tiene que verse
// (reunión 2026-11-03).
export function diasSemana(ancla: Date): Date[] {
  const inicio = startOfWeek(ancla, OPC_SEMANA);
  return Array.from({ length: 7 }, (_, i) => addDays(inicio, i));
}

// Celdas de la vista mes: semanas completas (lun..dom) que cubren el mes.
export function diasMes(ancla: Date): Date[] {
  const inicio = startOfWeek(startOfMonth(ancla), OPC_SEMANA);
  const fin = endOfWeek(endOfMonth(ancla), OPC_SEMANA);
  return eachDayOfInterval({ start: inicio, end: fin });
}

// Todos los viajes de una fecha (de todos los planes de ese día).
export function viajesDeFecha(planes: RoutePlan[], fechaISO: string): PlanTrip[] {
  return planes.filter((p) => p.plan_date === fechaISO).flatMap((p) => p.trips);
}

// Viajes de una celda = una fecha + una zona.
export function viajesDeCelda(planes: RoutePlan[], fechaISO: string, zonaCodigo: string): PlanTrip[] {
  return viajesDeFecha(planes, fechaISO).filter((t) => t.delivery_zone === zonaCodigo);
}

// Filtra los planes a un subconjunto de zonas: deja fuera los viajes de otras
// zonas y los planes que quedan sin viajes. Set vacío = sin filtro (todo).
export function filtrarPorZonas(planes: RoutePlan[], zonas: Set<string>): RoutePlan[] {
  if (zonas.size === 0) return planes;
  return planes
    .map((p) => ({ ...p, trips: p.trips.filter((t) => zonas.has(t.delivery_zone)) }))
    .filter((p) => p.trips.length > 0);
}

// Zonas (códigos) presentes en el rango visible, ordenadas. Son las filas.
export function zonasPresentes(planes: RoutePlan[], fechasISO: string[]): string[] {
  const visibles = new Set(fechasISO);
  const zonas = new Set<string>();
  for (const p of planes) {
    if (!visibles.has(p.plan_date)) continue;
    for (const t of p.trips) zonas.add(t.delivery_zone);
  }
  // Coerción defensiva: una expedición sin RUTA (EPA/0029) puede dejar zona
  // vacía; sin esto, null.localeCompare tumbaba el calendario al ordenar.
  return [...zonas].sort((a, b) => (a ?? '').localeCompare(b ?? '', 'es', { numeric: true }));
}

// ¿Alguno de estos viajes lleva pedidos aún NO despachados (fuera de CARCA)?
// La vista lo usa para marcar una advertencia (reunión Antonio 2026-10-15).
export function hayPendientesCarca(trips: PlanTrip[]): boolean {
  return trips.some((t) => t.stops.some((s) => s.en_carca === false));
}

// Numeración global de viajes (V1, V2…) en el rango visible, en orden
// (fecha asc, zona asc, sequence_order asc) — tal como el pizarrón del cliente.
export function numeroDeViaje(planes: RoutePlan[], fechasISO: string[]): Map<string, number> {
  const zonas = zonasPresentes(planes, fechasISO);
  const fechas = [...new Set(fechasISO)].sort();
  const mapa = new Map<string, number>();
  let n = 0;
  for (const f of fechas) {
    for (const z of zonas) {
      const viajes = viajesDeCelda(planes, f, z).sort((a, b) => a.sequence_order - b.sequence_order);
      for (const v of viajes) mapa.set(v.id, ++n);
    }
  }
  return mapa;
}

// Totales de un día para la cabecera ("miércoles 10 viajes · 70 pedidos", reunión 2026-12-15).
// pedidos = pedidos con viaje (paradas de entrega, sin recolectas); sinCamion = viajes que
// transporte todavía tiene que asignar (no cuenta cliente retira).
export function totalesDelDia(planes: RoutePlan[], fechaISO: string): { viajes: number; pedidos: number; sinCamion: number } {
  const viajes = viajesDeFecha(planes, fechaISO);
  const pedidos = new Set(viajes.flatMap((t) => t.stops.filter((s) => s.stop_type !== 'collection').map((s) => s.order_id)));
  const sinCamion = viajes.filter((t) => t.delivery_zone !== 'RETIRA' && !t.vehicle_plate).length;
  return { viajes: viajes.length, pedidos: pedidos.size, sinCamion };
}

// Qué le falta a un viaje para salir (reunión 2026-12-17): rojo sin camión, amarillo con camión
// y sin chofer (no le aparece a nadie en la app). Cliente retira no lleva ni camión ni chofer.
export type EstadoRecursos = 'ok' | 'sinCamion' | 'sinChofer';

export function estadoRecursos(t: PlanTrip): EstadoRecursos {
  if (t.delivery_zone === 'RETIRA') return 'ok';
  if (!t.vehicle_plate) return 'sinCamion';
  return t.driver_id ? 'ok' : 'sinChofer';
}

// Clases e ícono del badge de viaje según lo que le falta (vistas Semana y Tabla).
export const BADGE_RECURSOS: Record<EstadoRecursos, { clase: string; icono: string }> = {
  ok: { clase: 'bg-teal-600 hover:bg-teal-700', icono: 'ri-truck-line' },
  sinCamion: { clase: 'bg-red-600 hover:bg-red-700', icono: 'ri-alert-line' },
  sinChofer: { clase: 'bg-amber-500 hover:bg-amber-600', icono: 'ri-user-unfollow-line' },
};
