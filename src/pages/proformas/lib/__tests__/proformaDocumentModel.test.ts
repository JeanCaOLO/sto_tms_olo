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
    expect(model.houses).toEqual([
      { key: 'epa', brand: 'epa', name: 'EPA', amount: '1500.75', cargoValue: '0.00', orders: 2 },
      { key: 'cof', brand: 'cofersa', name: 'Cofersa', amount: '500.00', cargoValue: '0.00', orders: 1 },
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
    expect(model.totalAmount).toBe('100.00');
    expect(model.exclusions).toEqual([{ id: 'i1', number: 'LIQ-2', reason: 'Monto revisado' }]);
  });

  it('usa datos congelados y excluye los cargos descartados al reconciliar el total', () => {
    const data = detail([settlement('1', {
      totalAmount: '105.00', cargoValue: '720.00', excludedSeqs: [5],
      tripInfo: {
        actualStartTime: '2026-12-03T08:00:00Z', originZoneName: 'San José', destZoneName: 'Cartago',
        driverName: 'Ana Ruiz', vehiclePlate: 'QA123', guideCount: 4,
      } as SettlementRecord['tripInfo'],
      trip: { clientCount: 2 } as SettlementRecord['trip'],
      trace: [
        { seq: 1, stage: 'BASE', final: '100', label: 'Flete' },
        { seq: 2, stage: 'ADJUSTMENT', final: '-10', label: 'Descuento' },
        { seq: 3, stage: 'VARIABLE', final: '1.50', label: 'Seguro' },
        { seq: 4, stage: 'TAX', final: '10.00', label: 'IVA' },
        { seq: 5, stage: 'VARIABLE', final: '6.00', label: 'Peaje excluido' },
        { seq: 6, stage: 'VARIABLE', final: '3.50', label: 'Seguro técnico',
          documentCharge: { key: 'other', label: 'Espera en andén' } },
      ] as SettlementRecord['trace'],
    })]);
    const model = buildProformaDocumentModel(data);
    expect(model.expiresAt).toBe('2027-01-05');
    expect(model.rows[0]).toMatchObject({
      date: '2026-12-03', route: 'San José → Cartago', driver: 'Ana Ruiz', plate: 'QA123',
      orders: 4, clients: 2, cargoValue: '720.00',
      charges: { base: '100.00', discount: '-10.00', insurance: '1.50', tax: '10.00', other: '3.50' },
    });
    expect(model.financialSummary).toEqual({ subtotal: '105.00', discount: '-10.00', tax: '10.00' });
    data.items[0]!.amount = 150;
    expect(buildProformaDocumentModel(data).rows[0]?.charges).toBeUndefined();
  });

});
