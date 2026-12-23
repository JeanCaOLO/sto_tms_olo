// Modelo de presentación del PDF de proforma: no consulta datos ni decide el layout.
// Congela lo necesario para que frontend y backend muestren los mismos importes y casas.

import { sumMoney, toDecimal, tryDecimal } from '../../../lib/tarifas/money';
import { formatLocalDate } from '../../../lib/tarifas/localDate';
import type { ProformaDetail } from '../../../lib/tarifas/proformas/proformaQueries';
import type { ProformaOrganization } from '../../../lib/tarifas/proformas/types';
import type { AllocationShare } from '../../../lib/tarifas/types';

export type { ProformaOrganization } from '../../../lib/tarifas/proformas/types';
export type ProformaHouseBrand = 'epa' | 'cofersa';

export interface ProformaDocumentRow {
  id: string;
  settlementId: string;
  number: string;
  tripNumber: string;
  date: string;
  amount: string;
}

export interface ProformaHouseTotal {
  key: string;
  brand: ProformaHouseBrand | null;
  name: string;
  amount: string;
}

export interface ProformaExclusion {
  id: string;
  number: string;
  reason: string;
}

export interface ProformaDocumentModel {
  number: string;
  carrierName: string;
  currency: string;
  issuedAt: string;
  periodFrom: string;
  periodTo: string;
  settlementCount: number;
  totalAmount: string;
  organization: ProformaOrganization | null;
  logos: ProformaHouseBrand[];
  rows: ProformaDocumentRow[];
  houses: ProformaHouseTotal[];
  exclusions: ProformaExclusion[];
}

const BRAND_ORDER: Record<ProformaHouseBrand, number> = { epa: 0, cofersa: 1 };

function normalized(value: unknown): string {
  return String(value ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toUpperCase()
    .trim();
}

/** Marca de una casa por código o nombre. Solo EPA y Cofersa tienen logo en este proyecto. */
export function proformaHouseBrand(code: unknown, name: unknown): ProformaHouseBrand | null {
  const tokens = new Set(
    [normalized(code), normalized(name)].flatMap((value) => value.split(/[^A-Z0-9]+/)).filter(Boolean),
  );
  if (tokens.has('EPA')) return 'epa';
  if (tokens.has('COFERSA') || tokens.has('COF')) return 'cofersa';
  return null;
}

function houseKey(share: AllocationShare, brand: ProformaHouseBrand | null): string {
  return share.customerId ?? `${brand ?? 'other'}|${normalized(share.code)}|${normalized(share.name)}`;
}

function buildHouses(detail: ProformaDetail, included: ProformaDetail['items']): ProformaHouseTotal[] {
  const totals = new Map<string, { brand: ProformaHouseBrand | null; name: string; amount: ReturnType<typeof toDecimal> }>();
  for (const item of included) {
    const shares = detail.settlements.get(item.settlementId)?.allocation?.shares ?? [];
    for (const share of shares) {
      const amount = tryDecimal(share.amount);
      if (!amount) continue;
      const brand = proformaHouseBrand(share.code, share.name);
      const key = houseKey(share, brand);
      const current = totals.get(key);
      if (current) current.amount = current.amount.plus(amount);
      else totals.set(key, { brand, name: share.name || share.code || 'Casa comercial', amount });
    }
  }
  return [...totals.entries()]
    .map(([key, value]) => ({ key, brand: value.brand, name: value.name, amount: value.amount.toFixed(2) }))
    .sort((a, b) => {
      const aRank = a.brand ? BRAND_ORDER[a.brand] : 2;
      const bRank = b.brand ? BRAND_ORDER[b.brand] : 2;
      return aRank - bRank || a.name.localeCompare(b.name, 'es');
    });
}

function cleanOrganization(organization: ProformaOrganization | null): ProformaOrganization | null {
  if (!organization) return null;
  return {
    name: organization.name?.trim() ?? '',
    address: organization.address?.trim() ?? '',
    phone: organization.phone?.trim() ?? '',
    email: organization.email?.trim() ?? '',
  };
}

/** Construye una foto de presentación a partir de la proforma y sus liquidaciones. */
export function buildProformaDocumentModel(
  detail: ProformaDetail,
  organization: ProformaOrganization | null = null,
): ProformaDocumentModel {
  const { proforma } = detail;
  const included = detail.items.filter((item) => item.included);
  const excluded = detail.items.filter((item) => !item.included);
  const dates = included
    .map((item) => detail.settlements.get(item.settlementId)?.settlementDate ?? '')
    .filter(Boolean)
    .sort();
  const houses = buildHouses(detail, included);
  const logos = (['epa', 'cofersa'] as const).filter((brand) => houses.some((house) => house.brand === brand));

  return {
    number: proforma.number,
    carrierName: proforma.carrierName,
    currency: proforma.currency,
    issuedAt: formatLocalDate(proforma.createdAt),
    periodFrom: dates[0] ?? '',
    periodTo: dates[dates.length - 1] ?? '',
    settlementCount: included.length,
    totalAmount: sumMoney(included.map((item) => String(item.amount))).toFixed(2),
    organization: cleanOrganization(organization),
    logos,
    rows: included.map((item) => {
      const settlement = detail.settlements.get(item.settlementId);
      return {
        id: item.id,
        settlementId: item.settlementId,
        number: settlement?.number ?? item.settlementId,
        tripNumber: settlement?.tripNumber ?? '',
        date: settlement?.settlementDate ?? '',
        amount: toDecimal(item.amount).toFixed(2),
      };
    }),
    houses,
    exclusions: excluded.map((item) => ({
      id: item.id,
      number: detail.settlements.get(item.settlementId)?.number ?? item.settlementId,
      reason: item.exclusionReason?.trim() || '—',
    })),
  };
}