import { describe, expect, it } from 'vitest';
import { BADGE_RECURSOS, diasMes, estadoRecursos, diasSemana, isoDe, numeroDeViaje, totalesDelDia, viajesDeCelda, zonasPresentes } from './calendario';
import type { PlanTrip, RoutePlan } from './planes-types';

function trip(id: string, zona: string, seq: number): PlanTrip {
  return {
    id, status: 'pending', vehicle_id: 'v', driver_id: null, delivery_zone: zona,
    sequence_order: seq, total_weight: null, total_volume: null, vehicle_plate: 'P',
    vehicle_label: 'L', vehicle_capacity_weight: 1, vehicle_capacity_volume: 1,
    is_flota_propia: true, stops: [],
  };
}
function plan(fecha: string, trips: PlanTrip[]): RoutePlan {
  return {
    id: `plan-${fecha}`, country_id: null, warehouse_id: null, plan_date: fecha,
    status: 'confirmed', notes: null, created_at: '', updated_at: '', trips,
    unassigned_order_numbers: [],
  };
}

// Pizarrón del cliente: Z1/lunes = V1; Z2/martes = V2, V3.
const PLANES = [
  plan('2026-10-12', [trip('a', 'Z1', 1)]),
  plan('2026-10-13', [trip('b', 'Z2', 1), trip('c', 'Z2', 2)]),
];
const SEMANA = diasSemana(new Date('2026-10-13T12:00:00')).map(isoDe);

describe('calendario', () => {
  it('la semana arranca en lunes y trae 7 días (L..D)', () => {
    expect(SEMANA[0]).toBe('2026-10-12'); // lunes
    expect(SEMANA).toHaveLength(7);
    expect(SEMANA[6]).toBe('2026-10-18'); // domingo
  });

  it('el mes cubre semanas completas (múltiplo de 7)', () => {
    expect(diasMes(new Date('2026-10-13T12:00:00')).length % 7).toBe(0);
  });

  it('viajesDeCelda filtra por fecha + zona', () => {
    expect(viajesDeCelda(PLANES, '2026-10-13', 'Z2').map((t) => t.id)).toEqual(['b', 'c']);
    expect(viajesDeCelda(PLANES, '2026-10-13', 'Z1')).toEqual([]);
  });

  it('zonasPresentes devuelve las filas ordenadas', () => {
    expect(zonasPresentes(PLANES, SEMANA)).toEqual(['Z1', 'Z2']);
  });

  it('numeroDeViaje numera global (fecha, zona, secuencia): V1 en Z1/lun, V2/V3 en Z2/mar', () => {
    const n = numeroDeViaje(PLANES, SEMANA);
    expect(n.get('a')).toBe(1);
    expect(n.get('b')).toBe(2);
    expect(n.get('c')).toBe(3);
  });
});

describe('totalesDelDia', () => {
  const parada = (order_id: string, stop_type: 'delivery' | 'collection' = 'delivery') =>
    ({ id: order_id, order_id, stop_order: 1, order_number: order_id, customer_name: null, delivery_address: null,
       delivery_city: null, delivery_zone: null, delivery_latitude: null, delivery_longitude: null,
       total_weight: null, total_volume: null, stop_type });

  it('cuenta viajes, pedidos con viaje (sin recolectas) y viajes sin camión (sin contar cliente retira)', () => {
    const conCamion = { ...trip('a', '01', 1), stops: [parada('p1'), parada('p2'), parada('p1', 'collection')] };
    const sinCamion = { ...trip('b', 'S/R', 2), vehicle_plate: null as unknown as string, stops: [parada('p3')] };
    const retira = { ...trip('c', 'RETIRA', 3), vehicle_plate: null as unknown as string, stops: [parada('p4')] };
    const planes = [plan('2026-12-17', [conCamion, sinCamion, retira]), plan('2026-12-18', [trip('d', '01', 1)])];
    expect(totalesDelDia(planes, '2026-12-17')).toEqual({ viajes: 3, pedidos: 4, sinCamion: 1 });
    expect(totalesDelDia(planes, '2026-12-19')).toEqual({ viajes: 0, pedidos: 0, sinCamion: 0 });
  });
});

describe('estadoRecursos', () => {
  const v = (zona: string, placa: string | null, chofer: string | null) =>
    ({ delivery_zone: zona, vehicle_plate: placa, driver_id: chofer }) as unknown as PlanTrip;
  it('rojo sin camión, amarillo con camión y sin chofer, ok con ambos o cliente retira', () => {
    expect(estadoRecursos(v('01', null, null))).toBe('sinCamion');
    expect(estadoRecursos(v('01', 'CL1', null))).toBe('sinChofer');
    expect(estadoRecursos(v('01', 'CL1', 'd1'))).toBe('ok');
    expect(estadoRecursos(v('RETIRA', null, null))).toBe('ok');
    expect(BADGE_RECURSOS.sinChofer.clase).toContain('amber');
  });
});
