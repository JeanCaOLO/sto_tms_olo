import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { hrefViaje, type AlertaSinCamion } from '../../hooks/use-notifications';

interface Props {
  alertas: AlertaSinCamion[];
}

// Aviso emergente de viajes sin camión o sin chofer (reunión 2026-12-17): "que estorbe hasta que lo
// solventen". No se va solo: se cierra con clic y vuelve a salir al recargar mientras siga
// habiendo viajes sin camión. Rojo si alguno sale hoy (o ya debió salir); si no, amarillo.
export default function AvisoSinCamion({ alertas }: Props) {
  const navigate = useNavigate();
  const [cerrado, setCerrado] = useState(false);
  if (cerrado || alertas.length === 0) return null;

  const rojo = alertas.some((a) => a.nivel === 'rojo');
  const sinCamion = alertas.filter((a) => a.falta === 'camion').length;
  const sinChofer = alertas.length - sinCamion;
  const resumen = [
    sinCamion && `${sinCamion} sin camión`,
    sinChofer && `${sinChofer} sin chofer`,
  ].filter(Boolean).join(' · ');
  const color = rojo ? 'border-red-300 bg-red-50 text-red-800' : 'border-amber-300 bg-amber-50 text-amber-800';
  return (
    <div role="alertdialog" aria-label="Viajes sin camión o sin chofer"
      className={`fixed bottom-4 right-4 z-[1200] w-96 max-w-[calc(100vw-2rem)] rounded-xl border-2 shadow-xl p-4 ${color}`}>
      <p className="font-semibold flex items-center gap-2">
        <i className="ri-alert-line text-lg"></i>
        {alertas.length === 1 ? '1 viaje por asignar' : `${alertas.length} viajes por asignar`}
      </p>
      <p className="text-xs mt-1">
        {resumen}. {rojo ? 'Hay viajes que salen hoy así: sin chofer no le aparecen a nadie en la app.' : 'Son de los próximos días: revísalos en Planificación.'}
      </p>
      <ul className="mt-2 space-y-1 max-h-40 overflow-y-auto text-xs">
        {alertas.map((a) => (
          <li key={a.trip_id}>
            <button type="button" onClick={() => navigate(hrefViaje(a))}
              className="w-full flex items-center gap-2 text-left hover:underline cursor-pointer">
              <span className={`w-2 h-2 rounded-full shrink-0 ${a.nivel === 'rojo' ? 'bg-red-600' : 'bg-amber-500'}`}></span>
              <span className="font-mono">{a.numero_viaje ?? a.trip_id.slice(0, 8)}</span>
              <span className="opacity-75">· sin {a.falta === 'camion' ? 'camión' : 'chofer'} · salida {a.salida}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="flex justify-end gap-2 mt-3">
        <button type="button" onClick={() => setCerrado(true)}
          className="text-xs px-3 py-1.5 rounded-lg border border-current/30 bg-white cursor-pointer">
          Entendido
        </button>
        <button type="button" onClick={() => { setCerrado(true); navigate('/oms/planificacion'); }}
          className={`text-xs px-3 py-1.5 rounded-lg text-white cursor-pointer ${rojo ? 'bg-red-600 hover:bg-red-700' : 'bg-amber-600 hover:bg-amber-700'}`}>
          Ir a Planificación
        </button>
      </div>
    </div>
  );
}
