import { tr } from '../../../i18n/tr';
import Badge from '../../../components/base/Badge';
import type { DataTableColumn } from '../../../components/base/DataTable';
import { formatMoney } from '../../../lib/tarifas/format';
import { phaseLabel, proformaStatusLabel, type ProformaWithPhases } from '../../../lib/tarifas/proformas';
import type { SettlementStatus } from '../../../lib/tarifas/types';

const STATUS_VARIANT: Record<SettlementStatus, 'default' | 'warning' | 'success' | 'info' | 'danger'> = {
  'Borrador': 'default',
  'En Revisión': 'warning',
  'Aprobado': 'success',
  'Pagado': 'info',
  'Anulado': 'danger',
};

const shortDate = (iso: string | null) => (iso ? iso.slice(0, 10) : '');

export function getProformaColumns(): DataTableColumn<ProformaWithPhases>[] {
  return [
    {
      key: 'number', header: tr('proformas.number'), sortable: true, accessor: (r) => r.proforma.number,
      render: (r) => <span className="font-mono text-xs text-teal-700">{r.proforma.number}</span>,
    },
    { key: 'carrier', header: tr('proformas.carrier'), sortable: true, filterable: true, accessor: (r) => r.proforma.carrierName },
    {
      key: 'total', header: tr('proformas.total'), sortable: true, align: 'right', accessor: (r) => r.proforma.totalAmount,
      render: (r) => <span className="font-medium text-slate-900">{formatMoney(String(r.proforma.totalAmount), r.proforma.currency)}</span>,
    },
    {
      key: 'status', header: tr('proformas.status'), sortable: true, filterable: true, accessor: (r) => proformaStatusLabel(r.proforma.status),
      render: (r) => (
        <div className="space-y-0.5">
          <Badge variant={STATUS_VARIANT[r.proforma.status]} size="sm">{proformaStatusLabel(r.proforma.status)}</Badge>
          {r.proforma.status === 'En Revisión' && (
            <div className="text-[11px] text-slate-500">{phaseLabel(r.proforma.status, r.phases)}</div>
          )}
        </div>
      ),
      exportValue: (r) => phaseLabel(r.proforma.status, r.phases),
    },
    { key: 'created', header: tr('proformas.created'), sortable: true, accessor: (r) => shortDate(r.proforma.createdAt) },
    {
      key: 'sent', header: tr('proformas.email'), filterable: true,
      accessor: (r) => (r.proforma.emailSentAt ? tr('proformas.sent') : r.proforma.status === 'Aprobado' ? tr('proformas.toSend') : '—'),
    },
  ];
}
