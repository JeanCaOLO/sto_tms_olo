// Documento A4 de la proforma que se convierte en PDF. Cada página se renderiza por separado para
// evitar cortes de fila. Estilos en línea: html2canvas no entiende todo el CSS moderno.

import type { CSSProperties, SyntheticEvent } from 'react';
import { tr } from '../../../i18n/tr';
import { formatMoney } from '../../../lib/tarifas/format';
import { CHARGE_KEYS, type ProformaDocumentModel } from '../lib/proformaDocumentModel';
import { paginateProforma, type ProformaPageModel } from '../lib/proformaPagination';

const TEAL = '#00a785';
const INK = '#172033';
const MUTED = '#64748b';
const LINE = '#dbe3ec';
const SOFT = '#f3f6f9';
const STRIPE = '#fbfcfd';
const TABLE_COLUMNS = '24% 13% 21% 20% 9% 13%';
const OLO_NAME = 'Overseas Logistics Operations';
const OLO_CONTACT = [
  'Centro logístico IRO (CLIRO), Bodega 100A',
  '200 mts al oeste de la Iglesia Católica El Coyol, Alajuela',
  'Tel: 2205 2525 | Email: Olo@Olo.com',
];
const CELL: CSSProperties = {
  height: 32, padding: '0 8px', borderBottom: `1px solid ${LINE}`, fontSize: 11,
  overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
};
const SINGLE_LINE: CSSProperties = { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' };

const PAGE: CSSProperties = {
  width: 794, height: 1123, boxSizing: 'border-box', padding: '36px 40px 56px', position: 'relative',
  background: '#ffffff', color: INK, fontFamily: 'Arial, sans-serif', overflow: 'hidden',
};

function logoUrl(file: string): string {
  const base = import.meta.env.BASE_URL || '/';
  return `${base}${base.endsWith('/') ? '' : '/'}logos/proformas/${file}`;
}

function hideBrokenImage(event: SyntheticEvent<HTMLImageElement>) {
  event.currentTarget.style.display = 'none';
}

function IssuerLogo({ compact = false }: { compact?: boolean }) {
  const width = compact ? 50 : 87;
  return (
    <img src={logoUrl('ologistics.png')} alt="O Logistics" onError={hideBrokenImage}
      style={{ width, height: width * 355 / 770, flexShrink: 0 }}
    />
  );
}

function shorten(value: string, limit: number) {
  return value.length > limit ? value.slice(0, limit - 1) + '…' : value;
}

function SummaryCard({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ background: SOFT, borderRadius: 4, padding: '9px 10px', minWidth: 0 }}>
      <div style={{ color: MUTED, fontSize: 9, textTransform: 'uppercase', letterSpacing: 0.4 }}>{label}</div>
      <div style={{ marginTop: 4, fontSize: 12, fontWeight: 700, lineHeight: '18px', overflowWrap: 'anywhere' }}>
        {value || '—'}
      </div>
    </div>
  );
}

function FirstPageHeader({ model }: { model: ProformaDocumentModel }) {
  return (
    <header>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 20 }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 14, minWidth: 0 }}>
          <IssuerLogo />
          <div style={{ minWidth: 0 }}>
            <h1 style={{ margin: 0, fontWeight: 700, fontSize: 18, lineHeight: 1.2 }}>{OLO_NAME}</h1>
            {OLO_CONTACT.map((line) => (
              <div key={line} style={{ marginTop: 3, color: MUTED, fontSize: 11, overflowWrap: 'anywhere' }}>{line}</div>
            ))}
          </div>
        </div>
        <div style={{ textAlign: 'right', flexShrink: 0 }}>
          <div style={{ color: TEAL, fontSize: 23, fontWeight: 700 }}>{tr('proformas.documentHeading')}</div>
          <div style={{ marginTop: 6, color: MUTED, fontSize: 11 }}>
            {tr('proformas.documentDate', { date: model.issuedAt })}
          </div>
          <div style={{ marginTop: 3, fontSize: 13, fontWeight: 700 }}>{model.number}</div>
        </div>
      </div>
      <div style={{ height: 2, marginTop: 16, background: TEAL }} />
      <div style={{ display: 'grid', gridTemplateColumns: '1.65fr 1fr', gap: 8, marginTop: 14 }}>
        <div style={{ borderRadius: 4, background: SOFT, padding: '10px 12px' }}>
          <div style={{ fontSize: 9, color: MUTED, textTransform: 'uppercase', letterSpacing: 0.4 }}>{tr('proformas.documentCarrier')}</div>
          <div style={{ marginTop: 4, fontSize: 17, fontWeight: 700, lineHeight: '22px', overflowWrap: 'anywhere' }}>
            {shorten(model.carrierName || '—', 66)}
          </div>
          <div style={{ marginTop: 2, fontSize: 10, lineHeight: '15px', overflowWrap: 'anywhere' }}>
            {model.recipient?.tax_id && <div>{tr('proformas.documentTaxId')} {model.recipient.tax_id}</div>}
            {model.recipient?.address && <div>{shorten(model.recipient.address, 120)}</div>}
            {model.recipient?.phone && <div>{model.recipient.phone}</div>}
            {model.recipient?.email && <div>{model.recipient.email}</div>}
          </div>
        </div>
        <div style={{ display: 'grid' }}>
          <SummaryCard label={tr('proformas.documentStatus')} value={model.status ? tr('proformas.documentStatus.' + model.status) : '—'} />
        </div>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '1.15fr .6fr .65fr', gap: 8, marginTop: 8 }}>
        <SummaryCard
          label={tr('proformas.documentPeriod')}
          value={model.periodFrom === model.periodTo ? model.periodFrom : `${model.periodFrom} – ${model.periodTo}`}
        />
        <SummaryCard label={tr('proformas.documentCurrency')} value={model.currency} />
        <SummaryCard label={tr('proformas.documentSettlementCount')} value={String(model.settlementCount)} />
      </div>
    </header>
  );
}

function CompactHeader({ model }: { model: ProformaDocumentModel }) {
  return (
    <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderBottom: `2px solid ${TEAL}`, paddingBottom: 10 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <IssuerLogo compact />
        <strong style={{ fontSize: 13 }}>{tr('proformas.documentTitle', { number: model.number })}</strong>
      </div>
      <span style={{ color: MUTED, fontSize: 10 }}>{model.carrierName}</span>
    </header>
  );
}

function HouseTotals({ model, page }: { model: ProformaDocumentModel; page: ProformaPageModel }) {
  if (page.houses.length === 0) return null;
  return (
    <section style={{ marginTop: 14 }}>
      <h2 style={{ margin: '0 0 6px', fontSize: 11, textTransform: 'uppercase', letterSpacing: 0.4, color: MUTED }}>
        {tr('proformas.documentHouses')}
      </h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '6px 10px' }}>
        {page.houses.map((house) => (
          <div key={house.key} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, background: STRIPE, borderBottom: `1px solid ${LINE}`, height: 56, padding: '0 8px', fontSize: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
              {house.brand && Number(house.amount) > 0 && (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', flex: '0 0 92px', height: 38, borderRadius: 4, background: '#fff', border: `1px solid ${LINE}` }}>
                  <img
                    src={logoUrl(house.brand + '.png')} alt={house.brand === 'epa' ? 'EPA' : 'Cofersa'}
                    onError={hideBrokenImage} style={house.brand === 'epa'
                      ? { width: 63, height: 63 * 124 / 300 }
                      : { width: 80, height: 80 * 256 / 918 }}
                  />
                </div>
              )}
              <div style={{ minWidth: 0 }}>
                <div style={{ lineHeight: '13px', fontWeight: 700, overflowWrap: 'anywhere' }}>{shorten(house.name, 38)}</div>
                {house.orders != null && <div style={{ color: MUTED, fontSize: 8 }}>{tr('proformas.documentOrders')} {house.orders}</div>}
              </div>
            </div>
            <div style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
              <strong>{formatMoney(house.amount, model.currency)}</strong>
              {house.cargoValue != null && <div style={{ color: MUTED, fontSize: 8 }}>{tr('proformas.documentCharge.cargo')} {formatMoney(house.cargoValue, model.currency)}</div>}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

function ItemsTable({ model, page }: { model: ProformaDocumentModel; page: ProformaPageModel }) {
  return (
    <section style={{ marginTop: 14 }}>
      <div style={{ display: 'grid', gridTemplateColumns: TABLE_COLUMNS, background: SOFT, borderBottom: `1px solid ${LINE}`, boxSizing: 'border-box', height: 30, alignItems: 'center', padding: '0 8px', fontSize: 10, fontWeight: 700 }}>
        {['trip', 'documentDeparture', 'documentRoute', 'documentDriver', 'documentOrders', 'total'].map((key, index) => (
          <span key={key} style={{ textAlign: index > 3 ? 'right' : 'left' }}>{tr(`proformas.${key}`)}</span>
        ))}
      </div>
      {page.rows.length === 0 && <div style={{ ...CELL, color: MUTED }}>{tr('proformas.noItems')}</div>}
      {page.rows.map((row, index) => {
        const cargo = row.cargoValue;
        return (
          <div key={row.id} style={{ background: index % 2 === 0 ? '#fff' : STRIPE, borderBottom: `1px solid ${LINE}`, height: 94, boxSizing: 'border-box' }}>
            <div style={{ display: 'grid', gridTemplateColumns: TABLE_COLUMNS, padding: '6px 8px', height: 50, boxSizing: 'border-box', fontSize: 10, lineHeight: '13px' }}>
              <div style={{ overflowWrap: 'anywhere', paddingRight: 5 }}><strong>{row.tripNumber || '—'}</strong><br /><span style={{ color: MUTED }}>{row.number}</span></div>
              <div>{row.date || '—'}</div>
              <div style={{ overflowWrap: 'anywhere', paddingRight: 5 }}>{shorten(row.route || '—', 58)}</div>
              <div style={{ overflowWrap: 'anywhere', paddingRight: 5 }}>
                {shorten(row.driver || '—', 39)}{row.plate && <><br /><span style={{ color: MUTED }}>{row.plate}</span></>}
              </div>
              <div style={{ textAlign: 'right' }}>{row.orders ?? '—'}<br /><span style={{ color: MUTED }}>{tr('proformas.documentClientCount', { count: row.clients ?? '—' })}</span></div>
              <strong style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>{formatMoney(row.amount, model.currency)}</strong>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(7, minmax(0, 1fr))', margin: '0 8px 4px', borderLeft: `2px solid ${TEAL}`, background: SOFT, padding: '5px 8px', height: 38, boxSizing: 'border-box' }}>
              {([['cargo', cargo], ...CHARGE_KEYS.map((key) => [key, row.charges?.[key]])] as const).map(([key, value]) => (
                <div key={key} style={{ minWidth: 0, paddingRight: 3 }}>
                  <div style={{ color: MUTED, fontSize: 8, whiteSpace: 'nowrap' }}>{tr('proformas.documentCharge.' + key)}</div>
                  <div style={{ marginTop: 2, fontSize: 9, whiteSpace: 'nowrap' }}>{value == null ? '—' : formatMoney(value, model.currency)}</div>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </section>
  );
}

function TotalBlock({ model }: { model: ProformaDocumentModel }) {
  const summary = model.financialSummary;
  return (
    <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 12 }}>
      <div style={{ width: 282, boxSizing: 'border-box', borderRadius: 4, background: SOFT, padding: '9px 12px' }}>
        {summary && (['subtotal', 'discount', 'tax'] as const).map((key) => (
          <div key={key} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, fontSize: 10, lineHeight: '17px' }}>
            <span>{tr('proformas.documentCharge.' + key)}</span><strong>{formatMoney(summary[key], model.currency)}</strong>
          </div>
        ))}
        <div style={{ borderTop: `2px solid ${TEAL}`, marginTop: 4, paddingTop: 6, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
          <strong style={{ fontSize: 11 }}>{tr('proformas.documentTotalLabel')}</strong>
          <strong style={{ fontSize: 16 }}>{formatMoney(model.totalAmount, model.currency)}</strong>
        </div>
      </div>
    </div>
  );
}

function Exclusions({ page }: { page: ProformaPageModel }) {
  if (page.exclusions.length === 0) return null;
  return (
    <section style={{ marginTop: 14 }}>
      <h2 style={{ margin: '0 0 5px', color: MUTED, fontSize: 10, textTransform: 'uppercase', letterSpacing: 0.4 }}>
        {tr('proformas.documentExcluded')}
      </h2>
      <div style={{ border: `1px solid ${LINE}`, borderRadius: 3 }}>
        {page.exclusions.map((item) => (
          <div key={item.id} style={{ display: 'grid', gridTemplateColumns: '150px minmax(0, 1fr)', gap: 10, height: 24, boxSizing: 'border-box', padding: '4px 8px', fontSize: 10, borderBottom: `1px solid ${LINE}` }}>
            <span style={SINGLE_LINE}>{item.number}</span>
            <span style={{ ...SINGLE_LINE, color: MUTED }}>{item.reason}</span>
          </div>
        ))}
      </div>
    </section>
  );
}

export function ProformaDocumentPage({
  model, page, pageNumber, totalPages,
}: {
  model: ProformaDocumentModel;
  page: ProformaPageModel;
  pageNumber: number;
  totalPages: number;
}) {
  return (
    <section data-proforma-page data-page-number={pageNumber} style={PAGE}>
      {page.showSummary ? <FirstPageHeader model={model} /> : <CompactHeader model={model} />}
      {(page.showSummary || page.rows.length > 0) && <ItemsTable model={model} page={page} />}
      <HouseTotals model={model} page={page} />
      {page.showTotal && <TotalBlock model={model} />}
      <Exclusions page={page} />
      <footer style={{
        position: 'absolute', left: 40, right: 40, bottom: 20, display: 'flex', justifyContent: 'space-between',
        borderTop: `1px solid ${LINE}`, paddingTop: 7, color: MUTED, fontSize: 9,
      }}>
        <div>
          <div>
            {model.expiresAt ? tr('proformas.documentDueFooter', { date: model.expiresAt }) : tr('proformas.documentValidity')}
          </div>
          {pageNumber === totalPages && model.generatedAt && (
            <div style={{ marginTop: 3 }}>{tr('proformas.documentGenerated', { date: model.generatedAt })}</div>
          )}
        </div>
        <span>{tr('proformas.documentPage', { page: pageNumber, total: totalPages })}</span>
      </footer>
    </section>
  );
}

export default function ProformaDocumento({ model }: { model: ProformaDocumentModel }) {
  const pages = paginateProforma(model);
  return (
    <div>
      {pages.map((page, index) => (
        <ProformaDocumentPage
          key={index} model={model} page={page} pageNumber={index + 1} totalPages={pages.length}
        />
      ))}
    </div>
  );
}
