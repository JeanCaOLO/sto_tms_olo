// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it } from 'vitest';
import AvisoSinCamion from './AvisoSinCamion';
import type { AlertaSinCamion } from '../../hooks/use-notifications';

const alerta = (nivel: 'rojo' | 'amarillo', id = 't1'): AlertaSinCamion => ({
  trip_id: id, numero_viaje: `20261217-0109-${id}`, delivery_zone: '01', delivery_date: '2026-12-18', falta: 'camion',
  salida: '2026-12-17', dias: nivel === 'rojo' ? 0 : 1, pedidos: 3, nivel,
});
const pintar = (a: AlertaSinCamion[]) => render(<MemoryRouter><AvisoSinCamion alertas={a} /></MemoryRouter>);

describe('AvisoSinCamion', () => {
  afterEach(cleanup);

  it('sin viajes sin camión no muestra nada', () => {
    pintar([]);
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('sale en rojo si alguno sale hoy, y solo se cierra con clic', () => {
    pintar([alerta('amarillo', 'a'), alerta('rojo', 'b')]);
    const aviso = screen.getByRole('alertdialog');
    expect(aviso.className).toContain('bg-red-50');
    expect(screen.getByText('2 viajes por asignar')).toBeTruthy();
    fireEvent.click(screen.getByText('Entendido'));
    expect(screen.queryByRole('alertdialog')).toBeNull();
  });

  it('solo amarillos: aviso amarillo', () => {
    pintar([alerta('amarillo')]);
    expect(screen.getByRole('alertdialog').className).toContain('bg-amber-50');
  });
});
