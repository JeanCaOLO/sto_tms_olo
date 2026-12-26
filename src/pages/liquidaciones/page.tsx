// Liquidaciones de viajes (settlements).
// El liquidador consume los viajes COMPLETADOS de guía de despacho.

import { useMemo, useState } from 'react';
import TabBar from '../../components/base/TabBar';
import { tabPanelProps } from '../../components/base/tabPanelProps';
import Button from '../../components/base/Button';
import Input from '../../components/base/Input';
import DataTable from '../../components/base/DataTable';
import CountryScopeBar from '../../components/feature/CountryScopeBar';
import LiquidarViajeModal from './components/LiquidarViajeModal';
import DetalleLiquidacionModal from './components/DetalleLiquidacionModal';
import { PageHeader } from './parts/PageHeader';
import LiquidarLoteModal from './components/lote/LiquidarLoteModal';
import { useActiveCountry } from '../../hooks/useActiveCountry';
import { useModulePermissions } from '../../hooks/use-module-permissions';
import { useTarifasActor } from '../../hooks/useTarifasActor';
import { useLiquidacionesController } from './hooks/useLiquidacionesController';
import { useLiquidadorVista } from './hooks/useLiquidadorVista';
import { TripsTable } from './parts/TripsTable';
import { getSettlementColumns, getSettlementColumnsExtended } from './parts/settlementColumns';
import { PedidosEmitidos } from './parts/PedidosEmitidos';
import { LoadMoreBar, TruncatedNotice } from './parts/ListNotices';
import { ALCANCES, getTabClass } from './parts/pageHelpers';
import type { SettlementRecord, TripRecord } from '../../lib/tarifas/types';
import styles from './parts/LiquidacionesTable.module.css';

export default function LiquidacionesPage() {
  const { country: activeCountry, countryId, problem, selectedName, loading: loadingCountries } = useActiveCountry();
  const moneda = activeCountry?.local_currency ?? '';
  const { canCreate, canEdit } = useModulePermissions('tarifas');
  useTarifasActor();
  const { extendida, puedeConfigurar, setExtendida } = useLiquidadorVista();

  const {
    tab, setTab, from, setFrom, to, setTo, error, trips, loadingTrips, settlements,
    loadingSettlements, changeStatus, listos, incompletos, kpis,
    tripsRecortados, siguiente, cargandoMas, loadMore, openFull, prefetchProps, onEmitted, onBatchEmitted, emitida,
  } = useLiquidacionesController(countryId, moneda);

  const [alcance, setAlcance] = useState<'ready' | 'incomplete' | 'all'>('ready');
  const [modal, setModal] = useState<{ trip: TripRecord | null; settlement: SettlementRecord | null } | null>(null);
  const [lote, setLote] = useState<TripRecord[] | null>(null);
  const [detalle, setDetalle] = useState<SettlementRecord | null>(null);

  const visibles = useMemo(
    () => (alcance === 'ready' ? listos : alcance === 'incomplete' ? incompletos : trips),
    [alcance, listos, incompletos, trips],
  );

  const numeroDe = useMemo(
    () => new Map(settlements.map((s) => [s.id, s.number])),
    [settlements],
  );


  if (loadingCountries) {
    return <div className="p-6 text-center text-slate-500"><i className="ri-loader-4-line animate-spin text-2xl" /></div>;
  }

  const settlementCols = extendida
    ? getSettlementColumnsExtended(numeroDe, canEdit, changeStatus)
    : getSettlementColumns(numeroDe, canEdit, changeStatus);

  return (
    <div className="min-w-0 p-4 sm:p-6 space-y-5">
      <PageHeader
        puedeConfigurar={puedeConfigurar}
        extendida={extendida}
        onChange={setExtendida}
        scope={activeCountry && (
          <p className="mt-1 text-sm text-slate-600" aria-label="Ámbito de liquidaciones">
            {activeCountry.name} · {moneda}
          </p>
        )}
      />

      {problem && <CountryScopeBar country={activeCountry} problem={problem} selectedName={selectedName} loading={loadingCountries} />}

      {tab === 'trips' && tripsRecortados && <TruncatedNotice />}

      {error && (
        <div role="alert" className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg px-4 py-3">
          {error}
        </div>
      )}

      <section aria-label="Consulta de liquidaciones" className="min-w-0 space-y-4">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <TabBar<'trips' | 'history'>
            tabs={[{ key: 'trips', label: 'Por Liquidar' }, { key: 'history', label: 'Historial' }]}
            value={tab}
            onChange={setTab}
            ariaLabel="Secciones de liquidaciones"
            idBase="liquidaciones"
            className="flex border-b border-slate-200"
            tabClassName={getTabClass}
          />
          <div className="grid w-full min-w-0 grid-cols-1 gap-3 min-[400px]:grid-cols-2 lg:w-auto">
            <Input label="Desde" type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
            <Input label="Hasta" type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          </div>
        </div>

        <div {...tabPanelProps('liquidaciones', tab)}>
          {tab === 'trips' && (
            <div role="group" aria-label="Viajes por estado" className="flex flex-wrap items-center gap-1 mb-3">
              {ALCANCES.map((a) => (
                <button
                  key={a.value}
                  type="button"
                  aria-pressed={alcance === a.value}
                  title={a.hint}
                  onClick={() => setAlcance(a.value)}
                  className={`min-h-10 px-3 py-2 text-sm font-medium rounded-lg cursor-pointer transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 ${
                    alcance === a.value
                      ? 'bg-teal-50 text-teal-800'
                      : 'text-slate-600 hover:bg-slate-100'}`}
                >
                  {a.label}{' '}
                  <span className="ml-2 tabular-nums">
                    {a.value === 'ready' ? listos.length : a.value === 'incomplete' ? incompletos.length : trips.length}
                  </span>
                </button>
              ))}
            </div>
          )}

          {tab === 'trips' ? (
            <TripsTable
              trips={visibles}
              loading={loadingTrips}
              extendida={extendida}
              canCreate={canCreate}
              currency={moneda}
              prefetchProps={prefetchProps}
              onLiquidar={(t) => setModal({ trip: t, settlement: null })}
              onLiquidarLote={setLote}
            />
          ) : (
            <div className={`space-y-3 ${styles.table}`}>
              <dl className="flex flex-wrap gap-x-8 gap-y-3 py-1">
                <div>
                  <dt className="text-xs text-slate-600">{siguiente ? 'Total liquidado (cargadas)' : 'Total liquidado'}</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-slate-900">{kpis.total}</dd>
                </div>
                <div>
                  <dt className="text-xs text-slate-600">{siguiente ? 'Sin aprobar (cargadas)' : 'Sin aprobar'}</dt>
                  <dd className="mt-1 text-lg font-semibold tabular-nums text-slate-900">{kpis.pendiente}</dd>
                </div>
              </dl>
              <DataTable
                key={extendida ? 'extendida' : 'simple'}
                maxVisibleRows={8}
                data={settlements}
                columns={settlementCols}
                getRowId={(s) => s.id} selectedRowId={emitida}
                loading={loadingSettlements}
                columnsKey={`liquidaciones.historial.${extendida ? 'extendida' : 'simple'}`}
                renderExpanded={(s) => <PedidosEmitidos orders={s.orders} currency={s.currency} />}
                searchPlaceholder="Buscar por LIQ-, viaje o transportista"
                exportFileName="liquidaciones_historial"
                emptyMessage="No hay liquidaciones emitidas"
                pageSize={25}
                actions={(s) => (
                  <div className="flex items-center justify-end gap-1">
                    <Button variant="ghost" size="sm" onClick={() => void openFull(s, setDetalle)} title="Ver el desglose" aria-label="Ver el desglose">
                      <i className="ri-eye-line" />
                    </Button>
                    {canEdit && !s.supersededBy && s.status !== 'Anulado' && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => void openFull(s, (full) => setModal({ trip: null, settlement: full }))}
                        title="Re-liquidar el viaje"
                        aria-label="Re-liquidar el viaje"
                      >
                        <i className="ri-refresh-line" />
                      </Button>
                    )}
                  </div>
                )}
              />
              {siguiente && <LoadMoreBar shown={settlements.length} loading={cargandoMas} onLoadMore={() => void loadMore()} />}
            </div>
          )}
        </div>
      </section>

      <LiquidarViajeModal
        isOpen={!!modal}
        trip={modal?.trip ?? null}
        settlement={modal?.settlement ?? null}
        onClose={() => setModal(null)}
        onSaved={onEmitted}
      />

      {lote && <LiquidarLoteModal trips={lote} onClose={() => setLote(null)} onEmitted={onBatchEmitted} />}

      <DetalleLiquidacionModal settlement={detalle} onClose={() => setDetalle(null)} />
    </div>
  );
}
