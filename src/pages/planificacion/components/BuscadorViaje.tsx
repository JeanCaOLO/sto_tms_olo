import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { buscarViajes, type ViajeEncontrado } from '../planes-api';

interface Props {
  /** Ubica el viaje en la matriz: fecha de entrega y zona (abre su detalle). */
  onIr: (fechaISO: string, zona: string | null) => void;
}

// Buscador de viajes: nº del TMS (o parte) o el código VJ- que se ve en tracking/liquidación.
export default function BuscadorViaje({ onIr }: Props) {
  const { t } = useTranslation();
  const [texto, setTexto] = useState('');
  const [resultados, setResultados] = useState<ViajeEncontrado[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  function ir(v: ViajeEncontrado) {
    setResultados(null);
    onIr(v.delivery_date, v.delivery_zone);
  }

  async function buscar(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const vs = await buscarViajes(texto.trim());
      if (vs.length === 1) ir(vs[0]);
      else setResultados(vs);
    } catch (err) {
      setError((err as Error).message);
      setResultados(null);
    }
  }

  return (
    <form onSubmit={buscar} className="relative">
      <div className="flex items-center border border-slate-200 rounded-lg px-2 focus-within:border-teal-400">
        <i className="ri-search-line text-slate-400"></i>
        <input
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder={t('planning.searchTrip')}
          aria-label={t('planning.searchTrip')}
          className="px-2 py-1.5 text-sm outline-none w-56 bg-transparent"
        />
      </div>
      {(error || resultados) && (
        <div className="absolute right-0 z-20 mt-1 w-72 bg-white border border-slate-200 rounded-lg shadow-lg text-sm">
          {error && <p className="px-3 py-2 text-red-600" role="alert">{error}</p>}
          {resultados && resultados.length === 0 && <p className="px-3 py-2 text-slate-500">{t('planning.tripNotFound')}</p>}
          {resultados?.map((v) => (
            <button
              key={v.trip_id}
              type="button"
              onClick={() => ir(v)}
              className="w-full text-left px-3 py-2 hover:bg-teal-50 flex justify-between gap-2 cursor-pointer"
            >
              <span className="font-mono">{v.numero_viaje ?? v.trip_id.slice(0, 8)}</span>
              <span className="text-xs text-slate-500">{v.delivery_date} · {v.delivery_zone ?? 'S/R'}</span>
            </button>
          ))}
        </div>
      )}
    </form>
  );
}
