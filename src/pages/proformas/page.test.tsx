// @vitest-environment jsdom
//
// La tarjeta "En revisión" cuenta todo lo vigente y la pestaña "En proceso" solo el periodo elegido (por defecto, hoy):
// cuando no coinciden, la pantalla lo dice y ofrece ver todas.
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { DateRange, ProformaScope, ProformaWithPhases } from '../../lib/tarifas/proformas';

const qa = vi.hoisted(() => ({
  actor: null as { roleName: string; userId: string } | null,
  activeLoading: false,
  catalog: vi.fn((_enabled: boolean) => ({ country: { local_currency: 'CRC' }, countryId: 'CR', problem: null, selectedName: 'Costa Rica', loading: false })),
}));

vi.mock('../../hooks/useActiveCountry', () => ({
  useActiveCountry: qa.catalog,
}));
vi.mock('../../hooks/useOperationalContext', () => ({
  useOperationalContext: () => ({ countries: [{ id: 'CR-operativo', name: 'Costa Rica' }], selectedCountryId: 'CR-operativo', loading: false }),
}));
vi.mock('../../hooks/use-module-permissions', () => ({
  useModulePermissions: () => ({ canView: true, canCreate: true, canEdit: true, canDelete: true }),
}));
vi.mock('../../hooks/usePermissions', () => ({
  usePermissions: () => ({ can: () => true }),
}));
vi.mock('../../hooks/useTarifasActor', () => ({ useTarifasActor: () => undefined }));
vi.mock('./hooks/useProformaActor', () => ({ useProformaActor: () => qa.actor }));
vi.mock('./hooks/useGoogleReturn', () => ({ useGoogleReturn: () => ({ notice: null, dismiss: vi.fn() }) }));
vi.mock('./hooks/useClaims', () => ({ useClaims: () => ({ rows: [], loading: false, error: null, reload: vi.fn() }) }));
vi.mock('../../components/feature/CountryScopeBar', () => ({ default: () => null }));
vi.mock('./components/DetalleProformaModal', () => ({ default: () => null }));
vi.mock('./components/ProformaBitacora', () => ({ default: () => null }));
vi.mock('./config/EmailConfigForm', () => ({ default: () => null }));
vi.mock('./config/FlowPhasesEditor', () => ({ default: () => null }));
vi.mock('./parts/ClaimsTable', () => ({ default: () => null }));
vi.mock('./parts/CarrierGroupsTable', () => ({ default: () => <div data-testid="grupos" /> }));

const calls = vi.hoisted(() => ({ list: [] as { country: string; sweep: boolean; scope: ProformaScope; range?: DateRange }[] }));
const row = (id: string, status: string) => ({
  proforma: { id, number: `PF-${id}`, status, totalAmount: 100, carrierId: 'C', carrierName: 'T', currency: 'CRC', emailSentAt: null },
  phases: [],
}) as unknown as ProformaWithPhases;

vi.mock('./hooks/useProformaList', () => ({
  useProformaList: (country: string, sweep: boolean, scope: ProformaScope, range?: DateRange) => {
    calls.list.push({ country, sweep, scope, range });
    // Lo vigente: 5 en revisión. La sección "En proceso" del periodo (hoy): solo 1.
    const rows = scope === 'active'
      ? [row('1', 'En Revisión'), row('2', 'En Revisión'), row('3', 'En Revisión'), row('4', 'En Revisión'), row('5', 'En Revisión')]
      : range?.preset === 'all'
        ? [row('1', 'En Revisión'), row('2', 'En Revisión'), row('3', 'En Revisión'), row('4', 'En Revisión'), row('5', 'En Revisión')]
        : [row('1', 'En Revisión')];
    return { rows, loading: scope === 'active' && qa.activeLoading, error: null, noPhases: false, reload: vi.fn() };
  },
}));

import ProformasPage from './page';

beforeEach(() => {
  calls.list.length = 0;
  qa.actor = { roleName: 'SuperAdministrador', userId: 'u1' };
  qa.activeLoading = false;
  qa.catalog.mockClear();
});
afterEach(cleanup);

const open = () => render(<MemoryRouter><ProformasPage /></MemoryRouter>);

it('espera el rol antes de consultar países o agrupar proformas', () => {
  qa.actor = null;
  open();
  expect(qa.catalog).toHaveBeenCalledWith(false);
  expect(calls.list.every(({ country }) => country === '')).toBe(true);
});

it('usa el país del contexto para Transportista y suprime el catálogo y la agrupación', () => {
  qa.actor = { roleName: 'Transportista', userId: 'chofer-qa' };
  open();
  expect(qa.catalog).toHaveBeenCalledWith(false);
  expect(calls.list).toContainEqual(expect.objectContaining({ country: 'CR-operativo', sweep: false, scope: 'active' }));
  expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(['Por aprobar (0)', 'En proceso', 'Completadas']);
});

it('oculta el conteo de pendientes mientras se carga la primera consulta', () => {
  qa.actor = { roleName: 'Gerente', userId: 'gerente-qa' };
  qa.activeLoading = true;
  open();
  expect(screen.getByRole('tab', { name: /^Por aprobar$/ })).toBeTruthy();
  expect(screen.queryByRole('tab', { name: /Por aprobar \(/ })).toBeNull();
});

describe('Proformas · tarjeta "En revisión" y pestaña "En proceso"', () => {
  it('la tarjeta dice que cuenta todas', () => {
    open();
    expect(screen.getByText('En revisión (todas)')).toBeTruthy();
  });

  it('en "En proceso" avisa que hay más en revisión que las del periodo y ofrece verlas todas', () => {
    open();
    fireEvent.click(screen.getByRole('tab', { name: 'En proceso' }));
    expect(screen.getByText(/Hay 5 en revisión en total; este periodo muestra 1\./)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Ver todas' }));
    expect(calls.list.some((c) => c.scope === 'review' && c.range?.preset === 'all')).toBe(true);
    // Con todas a la vista ya coinciden: el aviso desaparece.
    expect(screen.queryByText(/Hay 5 en revisión en total/)).toBeNull();
  });

  it('en otras pestañas no muestra ese aviso', () => {
    open();
    expect(screen.queryByText(/en revisión en total/)).toBeNull();
  });
});
