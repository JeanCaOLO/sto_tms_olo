import { describe, expect, it } from 'vitest';
import type { ProformaDetail } from '../../../../lib/tarifas/proformas/proformaQueries';
import type { SettlementRecord } from '../../../../lib/tarifas/types';
import { buildProformaDocumentModel, proformaHouseBrand } from '../proformaDocumentModel';

function settlement(id: string, extra: Partial<SettlementRecord> = {}): SettlementRecord {
  return {
    id,
    number: `LIQ-${id}`,
    tripNumber: `V-${id}`,
    settlementDate: '2026-12-01',
    totalAmount: '0',
    allocation: null,
    ...extra,
  } as SettlementRecord;
}

function detail(settlements: SettlementRecord[]): ProformaDetail {
  return {
    proforma: {
      id: 'p1', countryId: 'cr', number: 'PRO-CR-001', carrierId: 'c1', carrierName: 'Transportes QA',
      status: 'Aprobado', currency: 'CRC', totalAmount: 0, createdBy: 'QA', createdAt: '2026-12-21T10:00:00Z',
      emailSentAt: null,
    },
    phases: [],
    items: settlements.map((s, index) => ({
      id: `i${index}`, proformaId: 'p1', settlementId: s.id, included: true, exclusionReason: null,
      amount: Number(s.totalAmount),
    })),
    settlements: new Map(settlements.map((s) => [s.id, s])),
  };
}

const allocation = (shares: Array<{ id: string; code: string; name: string; amount: string }>) => ({
  criterion: 'VALUE' as const,
  basis: 'VALUE' as const,
  total: '0',
  currency: 'CRC',
  shares: shares.map((s) => ({
    customerId: s.id, code: s.code, name: s.name, share: '0.5', amount: s.amount,
    value: '0', weightKg: 0, volumeM3: 0, orders: 1,
  })),
});

describe('modelo del documento de proforma', () => {
  it('detecta EPA y Cofersa sin distinguir mayúsculas', () => {
    expect(proformaHouseBrand('epa', 'EPA')).toBe('epa');
    expect(proformaHouseBrand('COFERSA', 'Cofersa')).toBe('cofersa');
    expect(proformaHouseBrand('COF', 'Cofersa')).toBe('cofersa');
    expect(proformaHouseBrand('OTRA', 'Otra casa')).toBeNull();
  });

  it('resume periodo, cantidad, total y casas comerciales', () => {
    const rows = [
      settlement('1', {
        settlementDate: '2026-12-02', totalAmount: '1200.50',
        allocation: allocation([
          { id: 'epa', code: 'EPA', name: 'EPA', amount: '700.50' },
          { id: 'cof', code: 'COFERSA', name: 'Cofersa', amount: '500.00' },
        ]),
      }),
      settlement('2', {
        settlementDate: '2026-12-10', totalAmount: '800.25',
        allocation: allocation([{ id: 'epa', code: 'EPA', name: 'EPA', amount: '800.25' }]),
      }),
    ];
    const model = buildProformaDocumentModel(detail(rows));

    expect(model.periodFrom).toBe('2026-12-02');
    expect(model.periodTo).toBe('2026-12-10');
    expect(model.settlementCount).toBe(2);
    expect(model.totalAmount).toBe('2000.75');
    expect(model.logos).toEqual(['epa', 'cofersa']);
    expect(model.houses).toEqual([
      { key: 'epa', brand: 'epa', name: 'EPA', amount: '1500.75' },
      { key: 'cof', brand: 'cofersa', name: 'Cofersa', amount: '500.00' },
    ]);
  });

  it('omite reparto ausente y separa exclusiones sin alterar el total', () => {
    const data = detail([
      settlement('1', { totalAmount: '100.00' }),
      settlement('2', { totalAmount: '50.00' }),
    ]);
    data.items[1]!.included = false;
    data.items[1]!.exclusionReason = 'Monto revisado';
    data.proforma.totalAmount = 100;

    const model = buildProformaDocumentModel(data);

    expect(model.houses).toEqual([]);
    expect(model.logos).toEqual([]);
    expect(model.totalAmount).toBe('100.00');
    expect(model.exclusions).toEqual([{ id: 'i1', number: 'LIQ-2', reason: 'Monto revisado' }]);
  });

  it('usa O Logistics como emisor de respaldo y conserva los datos disponibles', () => {
    expect(buildProformaDocumentModel(detail([])).organization).toBeNull();
    const model = buildProformaDocumentModel(detail([]), {
      name: 'O Logistics', address: '', phone: '123', email: 'ops@example.test',
    });
    expect(model.organization).toEqual({
      name: 'O Logistics', address: '', phone: '123', email: 'ops@example.test',
    });
  });
});