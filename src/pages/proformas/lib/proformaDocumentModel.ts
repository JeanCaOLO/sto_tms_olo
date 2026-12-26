// Modelo de presentación del PDF de proforma: no consulta datos ni decide el layout.
// Congela lo necesario para que frontend y backend muestren los mismos importes y casas.

import { sumMoney, toDecimal, tryDecimal } from '../../../lib/tarifas/money';
import { inferDocumentCharge } from '../../../lib/tarifas/documentCharge';
import { DOCUMENT_CHARGE_KEYS, type DocumentChargeKey } from '../../../lib/tarifas/types/trace';
import type { ProformaDetail } from '../../../lib/tarifas/proformas/proformaQueries';
import type { AllocationShare, SettlementRecord } from '../../../lib/tarifas/types';

export type ProformaHouseBrand = 'epa' | 'cofersa';
export const CHARGE_KEYS = DOCUMENT_CHARGE_KEYS;
type ChargeKey = DocumentChargeKey;

export interface ProformaDocumentRow {
  id: string;
  settlementId: string;
  number: string;
  tripNumber: string;
  date: string;
  amount: string;
  route?: string;
  driver?: string;
  plate?: string;
  orders?: number;
  clients?: number;
  cargoValue?: string | null;
  charges?: Record<ChargeKey, string | null>;
}

export interface ProformaHouseTotal {
  key: string;
  brand: ProformaHouseBrand | null;
  name: string;
  amount: string;
  cargoValue?: string;
  orders?: number;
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
  expiresAt?: string;
  generatedAt?: string;
  status?: string;
  recipient?: ProformaDetail['recipient'];
  financialSummary?: { subtotal: string; discount: string; tax: string };
  periodFrom: string;
  periodTo: string;
  settlementCount: number;
  totalAmount: string;
  rows: ProformaDocumentRow[];
  houses: ProformaHouseTotal[];
  exclusions: ProformaExclusion[];
}

const BRAND_ORDER: Record<ProformaHouseBrand, number> = { epa: 0, cofersa: 1 };

function chargesFor(settlement: SettlementRecord | undefined, total: string) {
  const groups = new Map<ChargeKey, ReturnType<typeof toDecimal>>();
  const excluded = new Set(settlement?.excludedSeqs ?? []);
  for (const line of settlement?.trace ?? []) {
    if (excluded.has(line.seq)) continue;
    const amount = tryDecimal(line.final);
    if (!amount) continue;
    const frozen = line.documentCharge;
    const key = frozen && CHARGE_KEYS.includes(frozen.key)
      ? frozen.key : inferDocumentCharge(line, amount.lt(0));
    const displayedAmount = amount.toDecimalPlaces(2);
    groups.set(key, (groups.get(key) ?? toDecimal(0)).plus(displayedAmount));
  }
  if (!groups.size || !sumMoney([...groups.values()].map((amount) => amount.toFixed())).eq(total)) {
    return undefined;
  }
  return Object.fromEntries(CHARGE_KEYS.map((key) => [key, groups.get(key)?.toFixed(2) ?? null])) as
    Record<ChargeKey, string | null>;
}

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
  const totals = new Map<string, {
    brand: ProformaHouseBrand | null; name: string; amount: ReturnType<typeof toDecimal>;
    cargoValue?: ReturnType<typeof toDecimal>; orders?: number;
  }>();
  for (const item of included) {
    const shares = detail.settlements.get(item.settlementId)?.allocation?.shares ?? [];
    for (const share of shares) {
      const amount = tryDecimal(share.amount);
      if (!amount) continue;
      const brand = proformaHouseBrand(share.code, share.name);
      const key = houseKey(share, brand);
      const current = totals.get(key);
      const cargo = tryDecimal(share.value);
      totals.set(key, {
        brand, name: current?.name ?? (share.name || share.code || 'Casa comercial'),
        amount: current ? current.amount.plus(amount) : amount,
        cargoValue: cargo ? (current?.cargoValue ?? toDecimal(0)).plus(cargo) : current?.cargoValue,
        orders: share.orders == null ? current?.orders : (current?.orders ?? 0) + share.orders,
      });
    }
  }
  return [...totals.entries()]
    .map(([key, value]) => ({
      key, brand: value.brand, name: value.name, amount: value.amount.toFixed(2),
      cargoValue: value.cargoValue?.toFixed(2), orders: value.orders,
    }))
    .sort((a, b) => {
      const aRank = a.brand ? BRAND_ORDER[a.brand] : 2;
      const bRank = b.brand ? BRAND_ORDER[b.brand] : 2;
      return aRank - bRank || a.name.localeCompare(b.name, 'es');
    });
}

/** Construye una foto de presentación a partir de la proforma y sus liquidaciones. */
export function buildProformaDocumentModel(detail: ProformaDetail): ProformaDocumentModel {
  const { proforma } = detail;
  const included = detail.items.filter((item) => item.included);
  const excluded = detail.items.filter((item) => !item.included);
  const dates = included
    .map((item) => detail.settlements.get(item.settlementId)?.settlementDate ?? '')
    .filter(Boolean)
    .sort();
  const houses = buildHouses(detail, included);
  const issuedAt = proforma.createdAt.slice(0, 10);
  const expiry = new Date(`${issuedAt}T00:00:00Z`);
  expiry.setUTCDate(expiry.getUTCDate() + 15);
  const rows = included.map((item) => {
    const settlement = detail.settlements.get(item.settlementId);
    const trip = settlement?.tripInfo;
    const amount = toDecimal(item.amount).toFixed(2);
    const destination = trip?.destZoneName || trip?.destZoneCode;
    return {
      id: item.id, settlementId: item.settlementId,
      number: settlement?.number ?? item.settlementId, tripNumber: settlement?.tripNumber ?? '',
      date: trip?.actualStartTime?.slice(0, 10) || settlement?.settlementDate || '',
      route: [trip?.originZoneName, destination].filter(Boolean).join(' → '),
      driver: trip?.driverName ?? '', plate: trip?.vehiclePlate ?? '',
      orders: trip?.guideCount, clients: settlement?.trip?.clientCount,
      cargoValue: settlement?.cargoValue, amount, charges: chargesFor(settlement, amount),
    };
  });
  const total = sumMoney(rows.map((row) => row.amount));
  const discount = sumMoney(rows.map((row) => row.charges?.discount ?? '0'));
  const tax = sumMoney(rows.map((row) => row.charges?.tax ?? '0'));

  return {
    number: proforma.number,
    carrierName: proforma.carrierName,
    currency: proforma.currency,
    issuedAt,
    expiresAt: Number.isNaN(expiry.getTime()) ? '' : expiry.toISOString().slice(0, 10),
    generatedAt: new Date().toISOString().slice(0, 16).replace('T', ' ') + ' UTC',
    status: proforma.status,
    recipient: detail.recipient,
    periodFrom: dates[0] ?? '',
    periodTo: dates[dates.length - 1] ?? '',
    settlementCount: included.length,
    totalAmount: total.toFixed(2),
    financialSummary: rows.length > 0 && rows.every((row) => row.charges) ? {
      subtotal: total.minus(discount).minus(tax).toFixed(2), discount: discount.toFixed(2), tax: tax.toFixed(2),
    } : undefined,
    rows,
    houses,
    exclusions: excluded.map((item) => ({
      id: item.id,
      number: detail.settlements.get(item.settlementId)?.number ?? item.settlementId,
      reason: item.exclusionReason?.trim() || '—',
    })),
  };
}
