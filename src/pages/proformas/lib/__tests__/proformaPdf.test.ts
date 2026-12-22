// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ProformaDetail } from '../../../../lib/tarifas/proformas/proformaQueries';
import { renderProformaPdf } from '../proformaPdf';

const pdf = vi.hoisted(() => ({
  addImage: vi.fn(),
  addPage: vi.fn(),
  output: vi.fn(() => new Blob(['pdf'], { type: 'application/pdf' })),
}));

vi.mock('jspdf', () => ({ jsPDF: vi.fn(function () { return pdf; }) }));
vi.mock('html2canvas', () => ({
  default: vi.fn(async () => ({ toDataURL: () => 'data:image/png;base64,AA==' })),
}));

function detail(rows: number): ProformaDetail {
  const settlements = new Map();
  const items = Array.from({ length: rows }, (_, index) => {
    const id = `s${index}`;
    settlements.set(id, {
      id, number: `LIQ-${index}`, tripNumber: `V-${index}`, settlementDate: '2026-12-01', totalAmount: '10.00',
      allocation: null,
    });
    return {
      id: `i${index}`, proformaId: 'p1', settlementId: id, included: true, exclusionReason: null, amount: 10,
    };
  });
  return {
    proforma: {
      id: 'p1', countryId: 'cr', number: 'PRO-CR-001', carrierId: 'c1', carrierName: 'Transportes QA',
      status: 'Aprobado', currency: 'CRC', totalAmount: rows * 10, createdBy: 'QA',
      createdAt: '2026-12-21T10:00:00Z', emailSentAt: null,
    },
    phases: [],
    items,
    settlements,
  } as unknown as ProformaDetail;
}

beforeEach(() => {
  pdf.addImage.mockClear();
  pdf.addPage.mockClear();
  pdf.output.mockClear();
});

describe('renderProformaPdf', () => {
  it('genera una página A4 para una proforma breve', async () => {
    const blob = await renderProformaPdf(detail(2), {
      name: 'O Logistics', address: 'San José', phone: '123', email: 'ops@example.test',
    });

    expect(blob).toBeInstanceOf(Blob);
    expect(pdf.addImage).toHaveBeenCalledTimes(1);
    expect(pdf.addPage).not.toHaveBeenCalled();
    expect(pdf.addImage.mock.calls[0]!.slice(1, 5)).toEqual(['PNG', 0, 0, 210]);
  });

  it('agrega una imagen por página sin recortar una imagen continua', async () => {
    await renderProformaPdf(detail(100));

    expect(pdf.addImage.mock.calls.length).toBeGreaterThan(1);
    expect(pdf.addPage).toHaveBeenCalledTimes(pdf.addImage.mock.calls.length - 1);
    const aliases = pdf.addImage.mock.calls.map((call) => call[6]);
    expect(new Set(aliases).size).toBe(aliases.length);
  });
});