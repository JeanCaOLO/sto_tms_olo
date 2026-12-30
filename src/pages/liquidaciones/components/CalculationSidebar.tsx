// Right sidebar with breakdown and totals for settlement calculation.

import { useRef, useState } from 'react';
import CalcBreakdownPanel, { AllocationBlock } from '../../../components/tarifas/CalcBreakdownPanel';
import { formatMoney } from '../../../lib/tarifas/format';
import { ruleHref } from '../parts/emission';
import type { TripCalculation } from '../../../lib/tarifas/tripSettlement';
import type { CalcIssue, CalcResult } from '../../../lib/tarifas/types';
import type { SettlementTotals } from '../../../lib/tarifas/settlementTotals';

interface Props {
  simple: boolean;
  pending: boolean;
  blocking: CalcIssue[];
  calculation: TripCalculation | null;
  totals: SettlementTotals | null;
  effectiveResult: CalcResult | null;
  excludedSeqs: Set<number>;
  onToggleExcluded: (seq: number) => void;
  currency: string;
}

export function CalculationSidebar({
  simple,
  pending,
  blocking,
  calculation,
  totals,
  effectiveResult,
  excludedSeqs,
  onToggleExcluded,
  currency,
}: Props) {
  // Siempre arranca apagado; no se persiste.
  const [verMargen, setVerMargen] = useState(false);
  const detailRef = useRef<HTMLElement>(null);
  const breakdown = calculation && totals && !simple ? {
    result: effectiveResult ?? calculation.result,
    ctx: {
      rules: calculation.input.rules,
      customLabels: Object.fromEntries((calculation.input.partyVariables ?? []).map((v) => [v.key, v.label])),
    },
    excludedSeqs,
    hrefFor: ruleHref,
    total: totals.total,
    onToggleLine: onToggleExcluded,
  } : null;
  const allocationMessage = pending
    ? 'Cargando cálculo y reparto por casa comercial…'
    : calculation?.ordersReadError
      ? 'No se pudieron leer los pedidos del viaje: el reparto no está disponible. Vuelve a cargar el cálculo.'
      : calculation && calculation.orders.length === 0
        ? 'El viaje no tiene pedidos cargados: no se puede repartir por casa comercial.'
        : blocking.length > 0
          ? 'El reparto no está disponible: revisa los requisitos indicados para calcular el viaje.'
          : undefined;
  return (
    <>
      <div className={simple ? 'min-w-0' : 'min-w-0 self-start rounded-xl border border-slate-200 bg-slate-50 p-3 sm:p-4 lg:col-span-2'}>
        <div className="min-w-0 space-y-4 break-words">
          {simple ? (
            pending && <p className="text-xs text-slate-400"><i className="ri-loader-4-line animate-spin mr-1" />Recalculando…</p>
          ) : (
            <h3 className="text-sm font-semibold text-slate-700">
              ¿Por qué este total?
              {pending && <i className="ri-loader-4-line animate-spin ml-2 text-slate-400" />}
            </h3>
          )}

          {!simple && (
            <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer w-fit">
              <input
                type="checkbox"
                checked={verMargen}
                onChange={(e) => setVerMargen(e.target.checked)}
                className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
              />
              Ver margen y detalles
            </label>
          )}

          {blocking.length > 0 && (
            <div className="bg-red-50 border border-red-200 text-red-700 text-xs rounded-lg px-4 py-3">
              <p className="font-medium mb-1">No se puede emitir:</p>
              <ul className="space-y-0.5">
                {blocking.map((p, i) => (
                  <li key={i}>• {p.message}</li>
                ))}
              </ul>
            </div>
          )}

          {calculation && totals && simple && (
            <div className="rounded-lg bg-teal-50 border border-teal-200 px-4 py-3">
              <div className="text-xs text-teal-700">Total a pagar</div>
              <div className="text-2xl font-bold text-teal-800">{formatMoney(totals.total, currency)}</div>
            </div>
          )}

          {breakdown && calculation && totals && (
            <>
              <CalcBreakdownPanel {...breakdown} fixedLevel="resumen" />
              {verMargen && (
                <button
                  type="button"
                  className="text-sm font-medium text-teal-700 hover:underline"
                  onClick={() => {
                    detailRef.current?.scrollIntoView({ block: 'start' });
                    detailRef.current?.focus({ preventScroll: true });
                  }}
                >
                  Ir al margen y al detalle
                </button>
              )}
              {totals.excludedCount > 0 && (
                <p className="text-xs text-amber-700">
                  {totals.excludedCount} línea{totals.excludedCount === 1 ? '' : 's'} excluida
                  {totals.excludedCount === 1 ? '' : 's'}: {formatMoney(totals.excludedAmount, currency)} menos.
                </p>
              )}
              {calculation.warnings.length > 0 && (
                <ul className="text-xs text-amber-700 space-y-0.5">
                  {calculation.warnings.map((w, i) => (
                    <li key={i}>• {w}</li>
                  ))}
                </ul>
              )}
            </>
          )}
          <AllocationBlock
            allocation={pending ? null : effectiveResult?.allocation ?? null}
            unavailableMessage={allocationMessage}
          />
        </div>
      </div>
      {verMargen && breakdown && (
        <section ref={detailRef} tabIndex={-1} className="min-w-0 space-y-3 rounded-xl border border-slate-200 p-3 focus-visible:outline-teal-600 sm:p-4 lg:col-span-full">
          <h3 className="text-sm font-semibold text-slate-700">Margen y detalles</h3>
          <CalcBreakdownPanel {...breakdown} fixedLevel="auditoria" showSummary={false} />
        </section>
      )}
    </>
  );
}
