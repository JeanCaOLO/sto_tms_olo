// Bitácora de proformas (solo lectura). Con `proformaId` muestra solo el historial de esa proforma.
// Se consulta al montar: la pestaña o la sección se abre cuando el usuario la pide.

import { useTranslation } from 'react-i18next';
import { useCallback, useEffect, useRef, useState } from 'react';
import DataTable, { type DataTableColumn } from '../../../components/base/DataTable';
import { tr } from '../../../i18n/tr';
import { listProformaEvents, type DateRange, type ProformaEvent } from '../../../lib/tarifas/proformas';

const ACTIONS: Record<string, string> = {
  CREATE: 'proformas.eventCreate', UPDATE: 'proformas.eventUpdate', AUTHORIZE: 'proformas.eventAuthorize',
  approve: 'proformas.eventApprove', reject: 'proformas.eventReject', skip: 'proformas.eventSkip', resubmit: 'proformas.eventResubmit',
  annul: 'proformas.eventAnnul', appeal: 'proformas.eventAppeal', restart: 'proformas.eventRestart',
};

const detailOf = (ev: ProformaEvent) => JSON.stringify({ antes: ev.before, despues: ev.after, motivo: ev.reason }, null, 2);

interface Props {
  proformaId?: string;
  /** id de proforma → número (PRO-…), para mostrar algo legible en la lista general. */
  numbers?: Map<string, string>;
  /** Solo eventos de ese rango de fechas. */
  range?: DateRange;
}

export default function ProformaBitacora({ proformaId, numbers, range }: Props) {
  const { t, i18n } = useTranslation();
  const when = (iso: string) => new Date(iso).toLocaleString(i18n.language);
  const [events, setEvents] = useState<ProformaEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const seq = useRef(0); // solo vale la respuesta de la última carga

  const load = useCallback(async () => {
    const mine = ++seq.current;
    setLoading(true);
    setError(null);
    try {
      const data = await listProformaEvents(proformaId, range);
      if (mine === seq.current) setEvents(data);
    } catch (e) {
      if (mine === seq.current) setError(e instanceof Error ? e.message : tr('proformas.logFailed'));
    } finally {
      if (mine === seq.current) setLoading(false);
    }
  }, [proformaId, range]);

  useEffect(() => { void load(); }, [load]);

  const label = (ev: ProformaEvent) => (ev.entity_id.startsWith('config:') ? t('proformas.settings') : numbers?.get(ev.entity_id) ?? '—');

  const columns: DataTableColumn<ProformaEvent>[] = [
    { key: 'date', header: t('proformas.date'), sortable: true, accessor: (ev) => ev.created_at, render: (ev) => <span className="text-slate-600">{when(ev.created_at)}</span>, exportValue: (ev) => when(ev.created_at) },
    { key: 'user', header: t('proformas.user'), sortable: true, filterable: true, accessor: (ev) => ev.user_name },
    { key: 'role', header: t('proformas.role'), filterable: true, accessor: (ev) => ev.role },
    ...(proformaId ? [] : [{
      key: 'proforma', header: t('proformas.singular'), sortable: true, accessor: (ev: ProformaEvent) => label(ev),
      render: (ev: ProformaEvent) => <span className="font-mono text-xs text-teal-700">{label(ev)}</span>,
    }]),
    { key: 'action', header: t('proformas.action'), filterable: true, accessor: (ev) => ACTIONS[ev.action] ? t(ACTIONS[ev.action]) : ev.action },
    { key: 'reason', header: t('proformas.reason'), accessor: (ev) => ev.reason ?? '' },
    {
      key: 'detail', header: t('proformas.beforeAfter'), accessor: detailOf, cellClassName: 'text-xs text-slate-500 max-w-md',
      render: (ev) => (
        <details>
          <summary className="cursor-pointer text-teal-700">{t('proformas.seeDetails')}</summary>
          <pre className="mt-1 whitespace-pre-wrap break-all rounded border border-slate-200 bg-slate-50 p-2">{detailOf(ev)}</pre>
        </details>
      ),
    },
  ];

  if (error) return <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>;
  return (
    <DataTable
      data={events}
      columns={columns}
      getRowId={(ev) => String(ev.id)}
      loading={loading}
      maxVisibleRows={5}
      pageSize={25}
      searchPlaceholder={t('proformas.findEvent')}
      exportFileName={proformaId ? 'historial_proforma' : 'bitacora_proformas'}
      columnsKey={proformaId ? 'proformas.historial' : 'proformas.bitacora'}
      emptyMessage={t('proformas.emptyLog')}
    />
  );
}
