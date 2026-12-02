// DataTable columns for pending trips in settlements module.

import Badge from '../../../components/base/Badge';
import { type DataTableColumn } from '../../../components/base/DataTable';
import { tripAlerts } from '../../../lib/tarifas/tripAlerts';
import { tripProgress } from '../../../lib/tarifas/tripOrders';
import type { TripRecord } from '../../../lib/tarifas/types';
import IrregularBadge from '../../proformas/components/IrregularBadge';

export const tripColumns: DataTableColumn<TripRecord>[] = [
  {
    key: 'routeNumber',
    header: 'Viaje',
    cellClassName: 'whitespace-nowrap',
    sortable: true,
    accessor: (t) => t.routeNumber,
    render: (t) => (
      <span className="inline-flex items-center gap-1.5">
        <span className="font-mono text-xs text-teal-700">{t.routeNumber}</span>
        {t.claimVoidReason ? (
          <span title={`Reclamo: ${t.claimVoidReason}`}><Badge variant="danger" size="sm">Anulada por reclamo</Badge></span>
        ) : t.hadAnnulledSettlement && (
          <span title="Este viaje ya tuvo una liquidación y se anuló"><Badge variant="warning" size="sm">Anulada antes</Badge></span>
        )}
        <IrregularBadge flags={tripAlerts(t)} summary="Este viaje trae:" />
      </span>
    ),
  },
  { key: 'routeDate', header: 'Fecha', sortable: true, cellClassName: 'whitespace-nowrap', accessor: (t) => t.routeDate },
  {
    key: 'progress',
    header: 'Avance',
    sortable: true,
    filterable: true,
    accessor: (t) => tripProgress(t).label,
    render: (t) => {
      const p = tripProgress(t);
      return <Badge variant={p.complete ? 'success' : 'warning'} size="sm">{p.label}</Badge>;
    },
  },
  {
    key: 'carrier',
    header: 'Transportista',
    sortable: true,
    filterable: true,
    accessor: (t) => t.carrierName ?? '',
    cellClassName: 'max-w-[160px] truncate',
    render: (t) => <span title={t.carrierName ?? ''}>{t.carrierName ?? '—'}</span>,
  },
  {
    key: 'fleet',
    header: 'Flota',
    filterable: true,
    accessor: (t) => (t.isOwnFleet ? 'Propia' : 'Externa'),
  },
  {
    key: 'driver',
    header: 'Conductor',
    sortable: true,
    filterable: true,
    accessor: (t) => t.driverName ?? '',
    cellClassName: 'max-w-[160px] truncate',
    render: (t) => <span title={t.driverName ?? ''}>{t.driverName ?? '—'}</span>,
  },
  {
    key: 'vehicle',
    header: 'Vehículo',
    sortable: true,
    accessor: (t) => `${t.vehiclePlate ?? ''} ${t.vehicleType ?? ''}`.trim(),
    cellClassName: 'max-w-[150px] truncate',
    render: (t) => {
      const v = `${t.vehiclePlate ?? '—'} · ${t.vehicleType ?? '—'}`;
      return <span title={v}>{v}</span>;
    },
  },
  {
    key: 'zone',
    header: 'Zona destino',
    sortable: true,
    filterable: true,
    accessor: (t) => (t.destZoneCode ? `${t.destZoneCode} · ${t.destZoneName ?? ''}` : ''),
    cellClassName: 'max-w-[160px] truncate',
    render: (t) => {
      const z = t.destZoneCode ? `${t.destZoneCode} · ${t.destZoneName ?? ''}` : '—';
      return <span title={z}>{z}</span>;
    },
  },
  { key: 'km', header: 'Km', sortable: true, align: 'right', accessor: (t) => t.km },
  {
    key: 'stops',
    header: 'Paradas',
    sortable: true,
    align: 'right',
    accessor: (t) => t.completedStops,
    render: (t) => `${t.completedStops} / ${t.totalStops}`,
  },
  { key: 'weight', header: 'Peso (kg)', sortable: true, align: 'right', accessor: (t) => t.weightKg },
];
