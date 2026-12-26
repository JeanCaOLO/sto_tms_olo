import { describe, expect, it } from 'vitest';
import type { ProformaDocumentModel } from '../proformaDocumentModel';
import {
  estimateProformaPageHeight, paginateProforma, PROFORMA_PAGE_AVAILABLE_HEIGHT,
} from '../proformaPagination';

function model(rows: number, exclusions = 0, houses = 0): ProformaDocumentModel {
  return {
    number: 'PRO-CR-001', carrierName: 'Transportes QA', currency: 'CRC', issuedAt: '2026-12-21',
    periodFrom: '2026-12-01', periodTo: '2026-12-21', settlementCount: rows, totalAmount: '100.00',
    rows: Array.from({ length: rows }, (_, i) => ({
      id: `r${i}`, settlementId: `s${i}`, number: `LIQ-${i}`, tripNumber: `V-${i}`,
      date: '2026-12-01', amount: '1.00',
    })),
    houses: Array.from({ length: houses }, (_, i) => ({
      key: `h${i}`, brand: null, name: `Casa ${i}`, amount: '1.00',
    })),
    exclusions: Array.from({ length: exclusions }, (_, i) => ({
      id: `e${i}`, number: `LIQ-X-${i}`, reason: 'Revisión de monto',
    })),
  };
}

describe('paginación del documento de proforma', () => {
  it('una proforma breve ocupa una página con total', () => {
    const pages = paginateProforma(model(2));
    expect(pages).toHaveLength(1);
    expect(pages[0]).toMatchObject({ showSummary: true, showTotal: true });
    expect(pages[0]!.rows).toHaveLength(2);
  });

  it('muchas liquidaciones se reparten sin perder ni duplicar filas', () => {
    const pages = paginateProforma(model(100));
    expect(pages.length).toBeGreaterThan(2);
    expect(pages[0]!.showSummary).toBe(true);
    expect(pages.slice(1).every((page) => !page.showSummary)).toBe(true);
    expect(pages.flatMap((page) => page.rows.map((row) => row.id))).toEqual(
      Array.from({ length: 100 }, (_, i) => `r${i}`),
    );
    expect(pages.filter((page) => page.showTotal)).toHaveLength(1);
  });

  it('reserva espacio para el total y para casas adicionales', () => {
    for (const fixture of [model(100, 0, 2), model(100, 0, 80)]) {
      const pages = paginateProforma(fixture);
      expect(pages.flatMap((page) => page.houses)).toEqual(fixture.houses);
      for (const page of pages) {
        expect(estimateProformaPageHeight(page)).toBeLessThanOrEqual(PROFORMA_PAGE_AVAILABLE_HEIGHT);
      }
    }
  });

  it('mantiene exclusiones dentro del documento sin modificar liquidaciones', () => {
    const pages = paginateProforma(model(20, 40));
    expect(pages.flatMap((page) => page.exclusions.map((item) => item.id))).toEqual(
      Array.from({ length: 40 }, (_, i) => `e${i}`),
    );
    expect(pages.flatMap((page) => page.rows)).toHaveLength(20);
  });

});
