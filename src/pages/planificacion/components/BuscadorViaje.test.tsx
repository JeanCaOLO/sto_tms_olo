// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

const buscarViajes = vi.fn();
vi.mock('../planes-api', () => ({ buscarViajes: (q: string) => buscarViajes(q) }));
import BuscadorViaje from './BuscadorViaje';

const v = (n: string, fecha: string, zona: string | null) =>
  ({ trip_id: n, numero_viaje: n, delivery_date: fecha, delivery_zone: zona, status: 'pending' });

function buscar(texto: string) {
  const onIr = vi.fn();
  render(<BuscadorViaje onIr={onIr} />);
  const input = screen.getByRole('textbox');
  fireEvent.change(input, { target: { value: texto } });
  fireEvent.submit(input.closest('form')!);
  return onIr;
}

describe('BuscadorViaje', () => {
  afterEach(() => { cleanup(); buscarViajes.mockReset(); });

  it('con un solo resultado va directo a su día y zona', async () => {
    buscarViajes.mockResolvedValue([v('20261217-0029-002', '2026-12-17', 'T003 ESCAZU')]);
    const onIr = buscar(' VJ-20261217-B5F738BC ');
    await waitFor(() => expect(onIr).toHaveBeenCalledWith('2026-12-17', 'T003 ESCAZU'));
    expect(buscarViajes).toHaveBeenCalledWith('VJ-20261217-B5F738BC');
  });

  it('con varios los lista y al elegir uno va a él', async () => {
    buscarViajes.mockResolvedValue([v('A-001', '2026-12-17', '01'), v('A-002', '2026-12-18', null)]);
    const onIr = buscar('A-00');
    fireEvent.click(await screen.findByText('A-002'));
    expect(onIr).toHaveBeenCalledWith('2026-12-18', null);
  });
});
