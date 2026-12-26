// Modal footer with action buttons and total.

import Button from '../../../components/base/Button';
import Input from '../../../components/base/Input';
import { formatMoney } from '../../../lib/tarifas/format';
import type { SettlementTotals } from '../../../lib/tarifas/settlementTotals';

interface Props {
  reliquidando: boolean;
  saving: boolean;
  puedeEmitir: boolean;
  totals: SettlementTotals | null;
  currency: string;
  reason: string;
  onSetReason: (reason: string) => void;
  onCancel: () => void;
  onEmit: () => Promise<void>;
}

export function ModalFooter({
  reliquidando,
  saving,
  puedeEmitir,
  totals,
  currency,
  reason,
  onSetReason,
  onCancel,
  onEmit,
}: Props) {
  return (
    <div className="shrink-0 bg-white flex flex-col gap-3 px-4 py-4 sm:px-6 border-t border-slate-200">
      {reliquidando && (
        <Input
          label="Motivo de la re-liquidación *"
          value={reason}
          onChange={(e) => onSetReason(e.target.value)}
          placeholder="Por qué se vuelve a liquidar este viaje"
          className="w-full"
        />
      )}
      <div className="flex flex-wrap items-center gap-3">
        {totals && (
          <p className="min-w-0 text-sm text-slate-600 [overflow-wrap:anywhere]">
            Total a pagar: <strong className="text-teal-700">{formatMoney(totals.total, currency)}</strong>
          </p>
        )}
        <div className="ml-auto flex max-w-full flex-wrap justify-end gap-2">
          <Button variant="secondary" onClick={onCancel} disabled={saving}>Cancelar</Button>
          <Button onClick={() => void onEmit()} disabled={!puedeEmitir}>
            <i className="ri-save-line mr-1" />
            {saving ? 'Guardando…' : reliquidando ? 'Re-liquidar' : 'Emitir liquidación'}
          </Button>
        </div>
      </div>
    </div>
  );
}
