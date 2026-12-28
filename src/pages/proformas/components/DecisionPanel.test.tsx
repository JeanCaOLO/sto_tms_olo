// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { PhaseActor, ProformaDetail } from '../../../lib/tarifas/proformas';
import DecisionPanel from './DecisionPanel';

afterEach(cleanup);

const actor: PhaseActor = { userId: 'qa-user', userName: 'QA', roleName: 'Liquidador' };
const detail = (): ProformaDetail => ({
  proforma: {
    id: 'qa-proforma', countryId: 'qa-country', number: 'QA-003', carrierId: 'qa-carrier',
    carrierName: 'QA', status: 'En Revisión', currency: 'USD', totalAmount: 10,
    createdBy: 'QA', createdAt: '2026-12-01T00:00:00Z', emailSentAt: null,
  },
  items: [],
  settlements: new Map(),
  phases: [{
    id: 'qa-phase', proformaId: 'qa-proforma', position: 1, name: 'Revisión', approverType: 'role',
    roleName: 'Liquidador', userId: null, approverLabel: 'Liquidador', state: 'pendiente',
    decidedBy: null, decidedAt: null, comment: null, removedBy: null,
  }],
});

it('el responsable puede aprobar y rechazar sin edición general, pero no anular', () => {
  const onAsk = vi.fn();
  render(<DecisionPanel detail={detail()} actor={actor} canEdit={false} busy={false} onAsk={onAsk} />);
  fireEvent.click(screen.getByRole('button', { name: 'Aprobar fase' }));
  fireEvent.click(screen.getByRole('button', { name: 'Rechazar' }));
  expect(onAsk.mock.calls).toEqual([['approve'], ['reject']]);
  expect(screen.queryByRole('button', { name: 'Anular proforma' })).toBeNull();
});

it('una asignación por usuario también permite decidir sin edición general', () => {
  const data = detail();
  data.phases[0] = { ...data.phases[0]!, approverType: 'user', roleName: null, userId: actor.userId };
  render(<DecisionPanel detail={data} actor={{ ...actor, roleName: 'Auditor' }} canEdit={false} busy={false} onAsk={vi.fn()} />);
  expect(screen.getByRole('button', { name: 'Aprobar fase' })).toBeTruthy();
});

it('la edición general no permite aprobar una fase de otro rol', () => {
  render(<DecisionPanel detail={detail()} actor={{ ...actor, roleName: 'Gerente' }} canEdit busy={false} onAsk={vi.fn()} />);
  expect(screen.queryByRole('button', { name: 'Aprobar fase' })).toBeNull();
  expect(screen.queryByRole('button', { name: 'Rechazar' })).toBeNull();
});

it('el aprobador espera mientras una fase anterior siga pendiente', () => {
  const data = detail();
  data.phases.unshift({ ...data.phases[0]!, id: 'qa-previous', position: 0, roleName: 'Gerente', approverLabel: 'Gerente' });
  render(<DecisionPanel detail={data} actor={actor} canEdit={false} busy={false} onAsk={vi.fn()} />);
  expect(screen.queryByRole('button', { name: 'Aprobar fase' })).toBeNull();
  expect(screen.getByText('Esperando a: Gerente')).toBeTruthy();
});

it('solo muestra la aceptación con factura a la cuenta de la empresa asignada', () => {
  const data = detail();
  data.phases[0] = { ...data.phases[0]!, roleName: 'Transportista', approverLabel: 'Transportista' };
  const carrier = { ...actor, roleName: 'Transportista' };
  const panel = (company?: string) => (
    <DecisionPanel detail={data} actor={{ ...carrier, carrierId: company }} canEdit={false} busy={false} onAsk={vi.fn()} />
  );
  const view = render(panel('otra-empresa'));
  expect(screen.getByText('Esperando a: QA')).toBeTruthy();
  expect(screen.queryByRole('button', { name: /factura/i })).toBeNull();
  view.rerender(panel());
  expect(screen.queryByRole('button', { name: /factura/i })).toBeNull();
  view.rerender(panel(data.proforma.carrierId));
  expect(screen.getByRole('button', { name: /factura/i })).toBeTruthy();
});
