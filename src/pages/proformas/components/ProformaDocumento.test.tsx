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
    organization: null, logos: ['epa', 'cofersa'],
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
    render(<ProformaDocumento model={model({
      organization: { name: 'O Logistics', address: 'San José', phone: '123', email: 'ops@example.test' },
    })} />);

    expect(screen.getByText('O Logistics')).toBeTruthy();
    expect(screen.getByText('Transportes QA')).toBeTruthy();
    expect(screen.getAllByText(/PRO-CR-001/).length).toBeGreaterThan(0);
    expect(screen.getByText('LIQ-1')).toBeTruthy();
    expect(screen.getByText('LIQ-2')).toBeTruthy();
    expect(screen.getByText('EPA')).toBeTruthy();
    expect(screen.getByText('Cofersa')).toBeTruthy();
    expect(screen.getByText('Monto revisado')).toBeTruthy();
    expect(document.querySelectorAll('[data-proforma-page]')).toHaveLength(1);
    const logos = [...document.querySelectorAll('img')].map((image) => image.getAttribute('src'));
    expect(logos).toContain('/logos/proformas/epa.png');
    expect(logos).toContain('/logos/proformas/cofersa.png');
  });

  it('mantiene el documento usable sin organización ni reparto', () => {
    render(<ProformaDocumento model={model({ organization: null, logos: [], houses: [], exclusions: [] })} />);

    expect(screen.getByText('O Logistics')).toBeTruthy();
    expect(screen.queryByText('EPA')).toBeNull();
    expect(document.querySelectorAll('[data-proforma-page]')).toHaveLength(1);
  });
});