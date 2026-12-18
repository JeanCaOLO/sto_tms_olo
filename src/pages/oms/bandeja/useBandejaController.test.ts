import { describe, expect, it } from 'vitest';
import type { BandejaOrder } from './bandeja-api';
import { filtrarBandeja, type BandejaFilters } from './useBandejaController';

const pedido = (id: string, dispatchDate: string, tmsStatus: BandejaOrder['tmsStatus'], trip = ''): BandejaOrder =>
  ({ id, ref: id, orderNumber: `TMS-${id}`, trip, tmsStatus, dispatchDate, kind: 'delivery', branchId: '01',
     route: 'Z1', customer: 'C', observations: '' }) as BandejaOrder;

const TODO: BandejaFilters = { kind: 'todos', branch: 'todos', route: 'todos', query: '', desde: '', hasta: '', tmsStatus: 'todos' };
const ids = (r: BandejaOrder[]) => r.map((o) => o.id);

describe('filtrarBandeja', () => {
  const pedidos = [
    pedido('a', '2026-12-16', 'sin_planificar'),
    pedido('b', '2026-12-17', 'planificado', '20261217-0109-014'),
    pedido('c', '2026-12-19', 'planificado', '20261219-0109-001'),
  ];

  it('filtra por rango de fecha de entrega, con los dos extremos incluidos', () => {
    expect(ids(filtrarBandeja(pedidos, { ...TODO, desde: '2026-12-17' }))).toEqual(['b', 'c']);
    expect(ids(filtrarBandeja(pedidos, { ...TODO, hasta: '2026-12-17' }))).toEqual(['a', 'b']);
    expect(ids(filtrarBandeja(pedidos, { ...TODO, desde: '2026-12-17', hasta: '2026-12-17' }))).toEqual(['b']);
  });

  it('filtra por estado TMS y busca por nº de pedido o de viaje', () => {
    expect(ids(filtrarBandeja(pedidos, { ...TODO, tmsStatus: 'sin_planificar' }))).toEqual(['a']);
    expect(ids(filtrarBandeja(pedidos, { ...TODO, query: '0109-014' }))).toEqual(['b']);
    expect(ids(filtrarBandeja(pedidos, { ...TODO, query: 'tms-c' }))).toEqual(['c']);
  });
});
