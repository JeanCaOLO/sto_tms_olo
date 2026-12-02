// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, expect, it } from 'vitest';
import { TripsTable } from './TripsTable';

afterEach(() => {
  cleanup();
  localStorage.clear();
});

it('carga las columnas guardadas de cada vista al cambiar entre simple y extendida', () => {
  localStorage.setItem('datatable.columns.liquidaciones.viajes.simple', JSON.stringify({
    order: [], hidden: ['driver', 'vehicle'],
  }));
  localStorage.setItem('datatable.columns.liquidaciones.viajes.extendida', JSON.stringify({
    order: [], hidden: ['fleet'],
  }));

  const view = (extendida: boolean) => (
    <MemoryRouter>
      <TripsTable trips={[]} loading={false} extendida={extendida} canCreate={false} currency="CRC"
        prefetchProps={() => ({})} onLiquidar={() => {}} onLiquidarLote={() => {}} />
    </MemoryRouter>
  );
  const { rerender } = render(view(false));
  expect(screen.queryByRole('columnheader', { name: /Conductor/ })).toBeNull();
  expect(screen.getByRole('columnheader', { name: /Flota/ })).toBeTruthy();

  rerender(view(true));
  expect(screen.getByRole('columnheader', { name: /Conductor/ })).toBeTruthy();
  expect(screen.queryByRole('columnheader', { name: /Flota/ })).toBeNull();

  rerender(view(false));
  expect(screen.queryByRole('columnheader', { name: /Conductor/ })).toBeNull();
  expect(screen.getByRole('columnheader', { name: /Flota/ })).toBeTruthy();
});
