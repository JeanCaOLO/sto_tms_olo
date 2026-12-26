// Modal header for Liquidar Viaje Modal (title + close button).

import { InterruptorVista } from './InterruptorVista';

interface Props {
  reliquidando: boolean;
  tripNumber: string | undefined;
  puedeConfigurar: boolean;
  extendida: boolean;
  onExtendidaChange: (val: boolean) => void;
  onClose: () => void;
}

export function ModalHeader({
  reliquidando,
  tripNumber,
  puedeConfigurar,
  extendida,
  onExtendidaChange,
  onClose,
}: Props) {
  return (
    <div className="shrink-0 bg-white grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2 px-4 py-4 sm:flex sm:items-center sm:px-6 border-b border-slate-200">
      <div className="min-w-0 flex-1">
        <h2 className="text-lg font-semibold text-slate-800">
          {reliquidando ? 'Re-liquidar viaje' : 'Liquidar viaje'}
          {tripNumber && <span className="ml-2 text-sm font-normal text-slate-500 [overflow-wrap:anywhere]">{tripNumber}</span>}
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">
          {reliquidando
            ? 'Reemplaza a la anterior: queda anulada y enlazada a la nueva.'
            : 'Revise los datos del viaje. El total se calcula solo.'}
        </p>
      </div>
      {puedeConfigurar && (
        <div className="col-span-2 row-start-2">
          <InterruptorVista extendida={extendida} onChange={onExtendidaChange} />
        </div>
      )}
      <button onClick={onClose} className="col-start-2 row-start-1 shrink-0 text-slate-400 hover:text-slate-600 cursor-pointer" aria-label="Cerrar">
        <i className="ri-close-line text-xl" />
      </button>
    </div>
  );
}
