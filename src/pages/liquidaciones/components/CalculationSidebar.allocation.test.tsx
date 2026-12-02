// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { CalculationSidebar } from './CalculationSidebar';
import { calculateTrip, type TripCalculation } from '../../../lib/tarifas/tripSettlement';
import * as trips from '../../../lib/tarifas/tripsDataSource';

beforeEach(() => localStorage.clear());
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

async function calculation(change = {}) {
  const trip = await trips.getTrip('TRIP_RT_VE_A1');
  if (!trip) throw new Error('Falta el viaje de la semilla');
  const result = await calculateTrip({ ...trip, ...change });
  if (result.status !== 'ok') throw new Error(result.message);
  return result.calculation;
}

function sidebar(c: TripCalculation | null, pending = false) {
  return <MemoryRouter><CalculationSidebar simple pending={pending}
    blocking={c?.blockingIssues ?? []} calculation={c} totals={null}
    effectiveResult={c?.result ?? null} excludedSeqs={new Set()}
    onToggleExcluded={() => {}} currency="USD" /></MemoryRouter>;
}

describe('Reparto: ausencia, lectura y cálculo son estados distintos', () => {
  it.each([
    ['zona', { destZoneId: null, destZoneCode: null }],
    ['forma de cobro', { carrierId: null, isOwnFleet: false }],
  ])('con pedidos y sin %s conserva pedidos y bloqueo, sin declarar viaje vacío', async (_, change) => {
    const c = await calculation(change);
    expect(c.orders.length).toBeGreaterThan(0);
    expect(c.result.allocation).toBeNull();
    expect(c.blockingIssues.length).toBeGreaterThan(0);
    render(sidebar(c));
    expect(screen.getByText(/reparto no está disponible.*requisitos/i)).toBeTruthy();
    expect(screen.getByText('No se puede emitir:')).toBeTruthy();
    expect(screen.queryByText(/no tiene pedidos cargados/i)).toBeNull();
  });

  it('solo afirma vacío tras una lectura exitosa sin pedidos', async () => {
    vi.spyOn(trips, 'listTripOrders').mockResolvedValue([]);
    render(sidebar(await calculation()));
    expect(screen.getByText(/no tiene pedidos cargados/i)).toBeTruthy();
  });

  it('distingue error de lectura en vista simple sin alterar lo pagado', async () => {
    const valid = await calculation();
    vi.spyOn(trips, 'listTripOrders').mockRejectedValue(new Error('Lectura QA fallida'));
    const failed = await calculation();
    expect(failed.result.totalLiquidado).toBe(valid.result.totalLiquidado);
    render(sidebar(failed));
    expect(screen.getByText(/no se pudieron leer los pedidos/i)).toBeTruthy();
    expect(screen.queryByText(/no tiene pedidos cargados/i)).toBeNull();
  });

  it('muestra carga inicial y al recalcular, recupera reparto y reabre sin estado obsoleto', async () => {
    const c = await calculation();
    expect(c.result.allocation).not.toBeNull();
    const view = render(sidebar(null, true));
    expect(screen.getByText(/cargando.*reparto/i)).toBeTruthy();
    view.rerender(sidebar(c, true));
    expect(screen.getByText(/cargando.*reparto/i)).toBeTruthy();
    view.rerender(sidebar(c));
    expect(screen.queryByText(/cargando.*reparto/i)).toBeNull();
    expect(screen.getByText('Reparto por casa comercial')).toBeTruthy();
    expect(screen.queryByText(/no tiene pedidos cargados/i)).toBeNull();
    view.unmount();
    render(sidebar(null, true));
    expect(screen.getByText(/cargando.*reparto/i)).toBeTruthy();
  });
});
