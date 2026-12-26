// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import type { ProformaDocumentModel } from '../lib/proformaDocumentModel';
import ProformaDocumento from './ProformaDocumento';

afterEach(cleanup);

function model(extra: Partial<ProformaDocumentModel> = {}): ProformaDocumentModel {
  return {
    number: 'PRO-CR-001', carrierName: 'Transportes QA', currency: 'CRC', issuedAt: '2026-12-21',
    periodFrom: '2026-12-01', periodTo: '2026-12-10', settlementCount: 2, totalAmount: '2000.75',
    rows: [
      { id: 'r1', settlementId: 's1', number: 'LIQ-1', tripNumber: 'V-1', date: '2026-12-02', amount: '1200.50' },
      { id: 'r2', settlementId: 's2', number: 'LIQ-2', tripNumber: 'V-2', date: '2026-12-10', amount: '800.25' },
    ],
    houses: [
      { key: 'epa', brand: 'epa', name: 'EPA', amount: '1500.75' },
      { key: 'cof', brand: 'cofersa', name: 'Cofersa', amount: '500.00' },
    ],
    exclusions: [{ id: 'e1', number: 'LIQ-3', reason: 'Monto revisado' }],
    ...extra,
  };
}

describe('ProformaDocumento', () => {
  it('muestra emisor, transportista, liquidaciones, casas y total', () => {
    render(<ProformaDocumento model={model()} />);

    expect(screen.getByText('Overseas Logistics Operations')).toBeTruthy();
    expect(screen.getByText(/Bodega 100A/)).toBeTruthy();
    expect(screen.getByText(/2205 2525.*Olo@Olo.com/)).toBeTruthy();
    expect(screen.getByText(/15 días calendario/)).toBeTruthy();
    expect(screen.getByText('Transportes QA')).toBeTruthy();
    expect(screen.getByText('Pagar a · Empresa transportista')).toBeTruthy();
    expect(screen.getAllByText(/PRO-CR-001/).length).toBeGreaterThan(0);
    expect(screen.getByText('LIQ-1')).toBeTruthy();
    expect(screen.getByText('LIQ-2')).toBeTruthy();
    expect(screen.getByText('EPA')).toBeTruthy();
    expect(screen.getByText('Cofersa')).toBeTruthy();
    expect(screen.getByText('Monto revisado')).toBeTruthy();
    expect(document.querySelectorAll('[data-proforma-page]')).toHaveLength(1);
    const logos = [...document.querySelectorAll('img')].map((image) => image.getAttribute('src'));
    expect(logos).toEqual(['/logos/proformas/ologistics.png', '/logos/proformas/epa.png', '/logos/proformas/cofersa.png']);
  });

  it('mantiene el membrete cuando no hay reparto', () => {
    render(<ProformaDocumento model={model({ houses: [], exclusions: [] })} />);

    expect(screen.getByText('Overseas Logistics Operations')).toBeTruthy();
    expect(screen.queryByText('EPA')).toBeNull();
    expect(screen.getAllByRole('img').map((image) => image.getAttribute('alt'))).toEqual(['O Logistics']);
    expect(document.querySelectorAll('[data-proforma-page]')).toHaveLength(1);
  });

  it('muestra el vencimiento en el pie y conserva el subtotal de otros cargos', () => {
    const documentModel = model({ expiresAt: '2027-01-05', generatedAt: '2026-12-21 14:20 UTC' });
    documentModel.rows[0]!.charges = {
      base: '1180.50', discount: null, clientFreight: null, insurance: null, tax: null, other: '20.00',
    };
    const { container } = render(<ProformaDocumento model={documentModel} />);
    expect(screen.getByText(/Vencimiento: 2027-01-05/).closest('footer')).toBeTruthy();
    expect(container.querySelector('header')?.textContent).not.toContain('2027-01-05');
    expect(screen.getAllByText('Otros cargos')).toHaveLength(2);
    expect(screen.getByText('₡20.00')).toBeTruthy();
    expect(screen.queryByText('Detalle de otros cargos')).toBeNull();
  });
});
