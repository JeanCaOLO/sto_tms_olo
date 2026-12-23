// Monto con la moneda del país del pedido: ₡ en Costa Rica, Bs. en Venezuela.
//
// orders.total_amount es solo un número, sin moneda. La moneda sale del país del
// almacén de cada pedido (orders.warehouse_id → warehouses.country_id → countries),
// no del filtro de arriba: con "Todos los países" la tabla mezcla pedidos de los dos.
// countries.currency no sirve (hoy dice USD en los dos países): se decide por el
// código del país. El número se escribe como en ese país (coma decimal en los dos).
import type { Country } from './types';

const MONEDA: Record<Country, { simbolo: string; espacio: string; locale: string }> = {
  CR: { simbolo: '₡', espacio: '', locale: 'es-CR' },
  VE: { simbolo: 'Bs.', espacio: ' ', locale: 'es-VE' },
};

export function formatoMonto(monto: number, country: Country): string {
  const { simbolo, espacio, locale } = MONEDA[country] ?? MONEDA.CR;
  const numero = monto.toLocaleString(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${simbolo}${espacio}${numero}`;
}

/**
 * País del pedido a partir del código de `countries` de su almacén. En la base
 * Venezuela es `VN` (no el ISO `VE`); se aceptan los dos. Sin código o con uno
 * desconocido, devuelve `porDefecto`.
 */
export function paisDesdeCodigo(code: string | null | undefined, porDefecto: Country): Country {
  const c = code?.trim().toUpperCase();
  if (c === 'CR') return 'CR';
  if (c === 'VN' || c === 'VE') return 'VE';
  return porDefecto;
}
