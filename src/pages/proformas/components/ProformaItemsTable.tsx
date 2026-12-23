// Liquidaciones de la proforma: se pueden excluir las que no convencen y aprobar el resto.

import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import Badge from '../../../components/base/Badge';
import Button from '../../../components/base/Button';
import DataTable, { type DataTableColumn } from '../../../components/base/DataTable';
import { formatMoney } from '../../../lib/tarifas/format';
import { apiFetch } from '../../../lib/api-client';
import type { IrregularFlag, ProformaDetail } from '../../../lib/tarifas/proformas';
import IrregularBadge from './IrregularBadge';

type Item = ProformaDetail['items'][number];

interface Props {
  detail: ProformaDetail;
  canToggle: boolean;
  busy: boolean;
  onInclude: (settlementId: string) => void;
  onExclude: (settlementId: string) => void;
  /** Clic en una línea: abre el desglose de esa liquidación. */
  onOpen: (settlementId: string) => void;
  /** Alertas de irregularidad por liquidación (vacío = típica). */
  flags?: Map<string, IrregularFlag[]>;
}

export default function ProformaItemsTable({ detail, canToggle, busy, onInclude, onExclude, onOpen, flags }: Props) {
  const { t } = useTranslation();
  const currency = detail.proforma.currency;
  const trip = (item: Item) => detail.settlements.get(item.settlementId)?.tripInfo;
  const [resolvedOrigins, setResolvedOrigins] = useState<{ id: string; zones: Record<string, string> }>();
  const proformaId = detail.proforma.id;
  const hasItems = detail.items.length > 0;
  useEffect(() => {
    if (!hasItems) return;
    const request = new AbortController();
    void apiFetch(`/tarifas/proformas/${encodeURIComponent(proformaId)}/trip-origins`, { signal: request.signal })
      .then(({ ok, body }) => {
        if (ok && !request.signal.aborted) setResolvedOrigins({ id: proformaId, zones: body.data });
      }).catch(() => undefined);
    return () => request.abort();
  }, [hasItems, proformaId]);
  const zones = resolvedOrigins?.id === proformaId ? resolvedOrigins.zones : undefined;
  const columns: DataTableColumn<Item>[] = [
    {
      key: 'number', header: t('proformas.settlement'), sortable: true,
      accessor: (i) => detail.settlements.get(i.settlementId)?.number ?? i.settlementId,
      render: (i) => (
        <span className="inline-flex items-center gap-2">
          <span className="font-mono text-xs text-teal-700">{detail.settlements.get(i.settlementId)?.number ?? i.settlementId}</span>
          <IrregularBadge flags={flags?.get(i.settlementId) ?? []} />
        </span>
      ),
    },
    { key: 'trip', header: t('proformas.trip'), sortable: true, accessor: (i) => detail.settlements.get(i.settlementId)?.tripNumber ?? '' },
    { key: 'destination', header: t('proformas.tripDestination'), sortable: true, accessor: (i) => trip(i)?.destZoneName || trip(i)?.destZoneCode || '—' },
    { key: 'origin', header: t('proformas.tripOrigin'), sortable: true, accessor: (i) => trip(i)?.originZoneName || zones?.[i.settlementId] || '—' },
    { key: 'plate', header: t('proformas.tripPlate'), sortable: true, accessor: (i) => trip(i)?.vehiclePlate || '—' },
    { key: 'driver', header: t('proformas.tripDriver'), sortable: true, accessor: (i) => trip(i)?.driverName || '—' },
    { key: 'orders', header: t('proformas.tripOrders'), sortable: true, align: 'right',
      accessor: (i) => detail.settlements.get(i.settlementId)?.orders?.length ?? trip(i)?.guideCount ?? '—' },
    { key: 'date', header: t('proformas.date'), sortable: true, accessor: (i) => detail.settlements.get(i.settlementId)?.settlementDate ?? '' },
    {
      key: 'amount', header: t('proformas.total'), sortable: true, align: 'right', accessor: (i) => i.amount,
      render: (i) => <span className={i.included ? 'font-medium' : 'text-slate-400 line-through'}>{formatMoney(String(i.amount), currency)}</span>,
    },
    {
      key: 'state', header: t('proformas.inProforma'), filterable: true, accessor: (i) => (i.included ? t('proformas.included') : t('proformas.excluded')),
      render: (i) => (
        <div>
          <Badge variant={i.included ? 'success' : 'danger'} size="sm">{i.included ? t('proformas.included') : t('proformas.excluded')}</Badge>
          {i.exclusionReason && <div className="text-[11px] text-slate-500">{i.exclusionReason}</div>}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-2">
      {detail.items.length > 0 && (
        <p className="text-xs text-slate-600 sm:hidden">{t('proformas.scrollItems')}</p>
      )}
      <DataTable
        data={detail.items}
        columns={columns}
        columnsKey="proformas.liquidaciones"
        getRowId={(i) => i.id}
        maxVisibleRows={6}
        pageSize={10}
        emptyMessage={t('proformas.noItems')}
        exportFileName={`proforma_${detail.proforma.number}`}
        onRowClick={(i) => onOpen(i.settlementId)}
        actions={(i) => (
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="sm" title={t('proformas.viewBreakdown')} onClick={() => onOpen(i.settlementId)}>
              <i className="ri-eye-line" />
            </Button>
            {canToggle && (
              <Button
                variant="ghost" size="sm" disabled={busy}
                title={i.included ? t('proformas.excludeFromProforma') : t('proformas.includeAgain')}
                onClick={() => (i.included ? onExclude(i.settlementId) : onInclude(i.settlementId))}
              >
                {i.included ? t('proformas.exclude') : t('proformas.include')}
              </Button>
            )}
          </div>
        )}
      />
    </div>
  );
}
