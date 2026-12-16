import { useTranslation } from 'react-i18next';
import { totalesDelDia } from '../calendario';
import type { RoutePlan } from '../planes-types';

interface Props {
  planes: RoutePlan[];
  fechaISO: string;
  className?: string;
}

// "10 viajes · 70 pedidos con viaje · 1 sin camión" de un día (vacío si no hay viajes).
export default function TotalesDia({ planes, fechaISO, className = '' }: Props) {
  const { t } = useTranslation();
  const { viajes, pedidos, sinCamion } = totalesDelDia(planes, fechaISO);
  if (viajes === 0) return null;
  return (
    <span className={`text-[11px] font-medium ${className}`}>
      {viajes} {viajes === 1 ? t('planning.tripWord') : t('planning.tripsWord')} · {pedidos}{' '}
      {pedidos === 1 ? t('planning.orderWithTrip') : t('planning.ordersWithTrip')}
      {sinCamion > 0 && (
        <span className="text-red-600 font-semibold"> · {sinCamion} {t('planning.noTruckShort')}</span>
      )}
    </span>
  );
}
