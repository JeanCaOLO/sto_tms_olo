import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import AdminModal from '../../configuracion/components/AdminModal';
import { asignarCamion, camionesDelViaje, type CamionAsignable } from '../planes-api';
import type { PlanTrip } from '../planes-types';

interface Props {
  trip: PlanTrip;
  onClose: () => void;
  onAsignado: () => void | Promise<void>;
}

// Asignar camión a mano a UN viaje (reunión 2026-12-17): lista los camiones del país con cuántos
// viajes tienen ese día (libres primero) y pide el código de 4 dígitos del coordinador.
export default function AsignarCamionModal({ trip, onClose, onAsignado }: Props) {
  const { t } = useTranslation();
  const [camiones, setCamiones] = useState<CamionAsignable[] | null>(null);
  const [elegido, setElegido] = useState('');
  const [codigo, setCodigo] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [guardando, setGuardando] = useState(false);

  useEffect(() => {
    camionesDelViaje(trip.id).then(setCamiones).catch((e: Error) => setError(e.message));
  }, [trip.id]);

  async function confirmar() {
    setGuardando(true);
    setError(null);
    try {
      await asignarCamion(trip.id, elegido, codigo);
      await onAsignado();
      onClose();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setGuardando(false);
    }
  }

  const peso = trip.total_weight ?? 0;
  return (
    <AdminModal title={t('planning.assignTruck')} onClose={onClose} wide>
      <div className="px-6 py-4 space-y-4">
        <p className="text-xs text-slate-500">
          {t('planning.assignTruckHelp')} · {trip.stops.length} {t('planning.ordersWord')}
          {peso > 0 && ` · ${peso} kg`}
        </p>
        {camiones === null && !error && <p className="text-sm text-slate-400">{t('planning.loading')}</p>}
        {camiones && camiones.length === 0 && <p className="text-sm text-slate-500">{t('planning.noTrucks')}</p>}
        {camiones && camiones.length > 0 && (
          <ul className="divide-y divide-slate-100 border border-slate-100 rounded-lg max-h-72 overflow-y-auto">
            {camiones.map((c) => (
              <li key={c.id}>
                <label className="flex items-center gap-3 px-3 py-2 text-sm cursor-pointer hover:bg-teal-50/60">
                  <input type="radio" name="camion" value={c.id} checked={elegido === c.id} onChange={() => setElegido(c.id)} />
                  <span className="font-mono font-semibold text-slate-700">{c.plate}</span>
                  <span className="text-xs text-slate-500 truncate">
                    {c.propio ? t('planning.ownFleet') : c.transportista}
                    {c.vehicle_type ? ` · ${c.vehicle_type}` : ''} · {c.cw} kg
                  </span>
                  <span className={`ml-auto text-[11px] font-medium ${c.viajes_del_dia ? 'text-amber-700' : 'text-emerald-700'}`}>
                    {c.viajes_del_dia ? `${c.viajes_del_dia} ${t('planning.tripsThatDay')}` : t('planning.freeThatDay')}
                  </span>
                  {peso > c.cw && <span className="text-[11px] text-red-600">{t('planning.overCapacity')}</span>}
                </label>
              </li>
            ))}
          </ul>
        )}
        <label className="block text-sm text-slate-700">
          {t('planning.coordinatorCode')}
          <input
            type="password"
            inputMode="numeric"
            autoComplete="off"
            maxLength={4}
            value={codigo}
            onChange={(e) => setCodigo(e.target.value.replace(/\D/g, ''))}
            className="mt-1 block w-32 border border-slate-300 rounded-lg px-3 py-1.5 font-mono tracking-widest"
          />
        </label>
        {error && <p className="text-sm text-red-600" role="alert">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className="text-sm px-3 py-1.5 border border-slate-200 rounded-lg cursor-pointer">
            {t('planning.cancel')}
          </button>
          <button
            type="button"
            onClick={confirmar}
            disabled={!elegido || codigo.length !== 4 || guardando}
            className="text-sm px-3 py-1.5 bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white rounded-lg cursor-pointer"
          >
            {t('planning.assignTruck')}
          </button>
        </div>
      </div>
    </AdminModal>
  );
}
