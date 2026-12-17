// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { PlanTrip } from '../planes-types';

vi.mock('./TripMapa', () => ({ default: () => null })); // el mapa (OSRM/leaflet) no hace falta aquí
import PlanTripCard from './PlanTripCard';

function viaje(zona: string, placa: string | null): PlanTrip {
  return {
    id: 't1', status: 'pending', vehicle_id: placa ?? '', driver_id: null, delivery_zone: zona, sequence_order: 1,
    total_weight: null, total_volume: null, vehicle_plate: placa as string, vehicle_label: 'Nissan',
    vehicle_capacity_weight: 0, vehicle_capacity_volume: 0, is_flota_propia: true, stops: [],
  };
}

const pintar = (t: PlanTrip) =>
  render(<PlanTripCard trip={t} indice={0} editable={false} destinos={[]} onMover={() => {}} />);

describe('PlanTripCard', () => {
  afterEach(cleanup);

  it('un viaje sin camión (se acabó la flota) avisa que transporte debe asignarlo, no dice "cliente retira"', () => {
    pintar(viaje('S/R', null));
    expect(screen.getByText(/Sin camión asignado/)).toBeTruthy();
    expect(screen.queryByText('Cliente retira en almacén')).toBeNull();
  });

  it('el viaje sin camión ofrece "Asignar camión"; con camión o retira no', () => {
    pintar(viaje('S/R', null));
    expect(screen.getByRole('button', { name: /Asignar camión/ })).toBeTruthy();
    cleanup();
    pintar(viaje('01', 'CL1'));
    expect(screen.queryByRole('button', { name: /Asignar camión/ })).toBeNull();
    cleanup();
    pintar(viaje('RETIRA', null));
    expect(screen.queryByRole('button', { name: /Asignar camión/ })).toBeNull();
  });

  it('con camión pero sin chofer marca "sin chofer"; con chofer no', () => {
    pintar(viaje('01', 'CL1'));
    expect(screen.getByText(/sin chofer/)).toBeTruthy();
    cleanup();
    pintar({ ...viaje('01', 'CL1'), driver_id: 'd1' });
    expect(screen.queryByText(/sin chofer/)).toBeNull();
  });

  it('muestra chofer, transportista y camión en ese orden', () => {
    const { container } = pintar({ ...viaje('01', 'CL1'), driver_id: 'd1', driver_name: 'Ana Pérez', carrier_name: 'Trans X', is_flota_propia: false });
    const texto = container.textContent ?? '';
    expect(texto.indexOf('Ana Pérez')).toBeLessThan(texto.indexOf('Trans X'));
    expect(texto.indexOf('Trans X')).toBeLessThan(texto.indexOf('CL1'));
  });

  it('con camión y sin chofer ofrece "Asignar chofer"; con chofer o sin camión no', () => {
    pintar(viaje('01', 'CL1'));
    expect(screen.getByRole('button', { name: /Asignar chofer/ })).toBeTruthy();
    cleanup();
    pintar({ ...viaje('01', 'CL1'), driver_id: 'd1' });
    expect(screen.queryByRole('button', { name: /Asignar chofer/ })).toBeNull();
    cleanup();
    pintar(viaje('S/R', null));
    expect(screen.queryByRole('button', { name: /Asignar chofer/ })).toBeNull();
  });

  it('cliente retira sigue saliendo como retiro, sin el aviso', () => {
    pintar(viaje('RETIRA', null));
    expect(screen.getByText('Cliente retira en almacén')).toBeTruthy();
    expect(screen.queryByText(/Sin camión asignado/)).toBeNull();
  });
});
