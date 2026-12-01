// Encabezado de Liquidaciones: título, "ver como" y el interruptor de vista extendida (solo quien configura).

import ViewAsToggle from '../../../components/feature/ViewAsToggle';
import type { ReactNode } from 'react';
import { InterruptorVista } from '../components/InterruptorVista';

interface Props {
  puedeConfigurar: boolean;
  extendida: boolean;
  onChange: (extendida: boolean) => void;
  scope?: ReactNode;
}

export function PageHeader({ puedeConfigurar, extendida, onChange, scope }: Props) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-slate-800">Liquidaciones</h1>
        {scope}
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <ViewAsToggle />
        {puedeConfigurar && (
          <details className="text-sm">
            <summary className="cursor-pointer rounded-lg px-3 py-2 text-slate-600 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500">
              {extendida ? 'Vista extendida' : 'Vista simple'}
            </summary>
            <div className="pt-2">
              <InterruptorVista extendida={extendida} onChange={onChange} />
            </div>
          </details>
        )}
      </div>
    </div>
  );
}
