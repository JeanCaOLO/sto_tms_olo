// Documento A4 de la proforma que se convierte en PDF. Cada página se renderiza por separado para
// evitar cortes de fila. Estilos en línea: html2canvas no entiende todo el CSS moderno.

import type { CSSProperties, SyntheticEvent } from 'react';
import { tr } from '../../../i18n/tr';
import { formatMoney } from '../../../lib/tarifas/format';
import type { ProformaDocumentModel } from '../lib/proformaDocumentModel';
import { paginateProforma, type ProformaPageModel } from '../lib/proformaPagination';

const TEAL = '#00a785';
const INK = '#172033';
const MUTED = '#64748b';
const LINE = '#dbe3ec';
const SOFT = '#f3f6f9';
const CELL: CSSProperties = {
  height: 32, padding: '0 8px', borderBottom: `1px solid ${LINE}`, fontSize: 11,
  overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
};
const TABLE_HEAD_HEIGHT = 34;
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

function SummaryCard({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ background: SOFT, borderRadius: 4, padding: '9px 10px', minWidth: 0 }}>
      <div style={{ color: MUTED, fontSize: 9, textTransform: 'uppercase', letterSpacing: 0.4 }}>{label}</div>
      <div style={{ marginTop: 4, fontSize: 12, fontWeight: 700, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
        {value || '—'}
      </div>
    </div>
  );
}

function FirstPageHeader({ model }: { model: ProformaDocumentModel }) {
  const organization = model.organization;
  const name = organization?.name || 'O Logistics';
  const contact = [organization?.address, organization?.phone, organization?.email].filter(Boolean);
  return (
    <header>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 20 }}>
        <div style={{ display: 'flex', gap: 12, minWidth: 0 }}>
          <img
            src={logoUrl('ologistics.png')} alt="O Logistics" onError={hideBrokenImage}
            style={{ width: 86, height: 40, objectFit: 'contain', objectPosition: 'left center' }}
          />
          <div style={{ minWidth: 0 }}>
            <h1 style={{ ...SINGLE_LINE, margin: 0, fontSize: 18, lineHeight: 1.2 }}>{name}</h1>
            {contact.map((line, index) => (
              <div key={`${index}-${line}`} style={{ ...SINGLE_LINE, marginTop: 3, color: MUTED, fontSize: 10 }}>{line}</div>
            ))}
          </div>
        </div>
        <div style={{ textAlign: 'right', flexShrink: 0 }}>
          <div style={{ color: TEAL, fontSize: 23, fontWeight: 700 }}>{tr('proformas.documentTitle', { number: model.number })}</div>
          <div style={{ marginTop: 6, color: MUTED, fontSize: 11 }}>
            {tr('proformas.documentDate', { date: model.issuedAt })}
          </div>
        </div>
      </div>
      <div style={{ height: 2, marginTop: 16, background: TEAL }} />
      <div style={{ display: 'grid', gridTemplateColumns: '1.35fr 1.15fr .6fr .65fr', gap: 8, marginTop: 14 }}>
        <SummaryCard label={tr('proformas.documentCarrier')} value={model.carrierName} />
        <SummaryCard
          label={tr('proformas.documentPeriod')}
          value={model.periodFrom === model.periodTo ? model.periodFrom : `${model.periodFrom} – ${model.periodTo}`}
        />
        <SummaryCard label={tr('proformas.documentCurrency')} value={model.currency} />
        <SummaryCard label={tr('proformas.documentSettlementCount')} value={String(model.settlementCount)} />
      </div>
      {model.logos.length > 0 && (
        <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 12, marginTop: 10 }}>
          {model.logos.map((brand) => (
            <img
              key={brand} src={logoUrl(`${brand}.png`)} alt={brand === 'epa' ? 'EPA' : 'Cofersa'}
              onError={hideBrokenImage} style={{ height: 25, maxWidth: 100, objectFit: 'contain' }}
            />
          ))}
        </div>
      )}
    </header>
  );
}

function CompactHeader({ model }: { model: ProformaDocumentModel }) {
  return (
    <header style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderBottom: `2px solid ${TEAL}`, paddingBottom: 10 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <img src={logoUrl('ologistics.png')} alt="O Logistics" onError={hideBrokenImage} style={{ width: 56, height: 26, objectFit: 'contain' }} />
        <strong style={{ fontSize: 13 }}>{tr('proformas.documentTitle', { number: model.number })}</strong>
      </div>
      <span style={{ color: MUTED, fontSize: 10 }}>{model.carrierName}</span>
    </header>
  );
}

function HouseTotals({ model }: { model: ProformaDocumentModel }) {
  if (model.houses.length === 0) return null;
  return (
    <section style={{ marginTop: 14 }}>
      <h2 style={{ margin: '0 0 6px', fontSize: 11, textTransform: 'uppercase', letterSpacing: 0.4, color: MUTED }}>
        {tr('proformas.documentHouses')}
      </h2>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '3px 20px' }}>
        {model.houses.map((house) => (
          <div key={house.key} style={{ display: 'flex', justifyContent: 'space-between', gap: 10, borderBottom: `1px solid ${LINE}`, padding: '3px 0', fontSize: 11 }}>
            <span>{house.name}</span>
            <strong>{formatMoney(house.amount, model.currency)}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}

function ItemsTable({ model, page }: { model: ProformaDocumentModel; page: ProformaPageModel }) {
  return (
    <table style={{ width: '100%', marginTop: 14, borderCollapse: 'collapse', tableLayout: 'fixed' }}>
      <colgroup>
        <col style={{ width: '27%' }} /><col style={{ width: '25%' }} /><col style={{ width: '22%' }} /><col style={{ width: '26%' }} />
      </colgroup>
      <thead>
        <tr style={{ height: TABLE_HEAD_HEIGHT, background: SOFT, textAlign: 'left' }}>
          <th style={CELL}>{tr('proformas.settlement')}</th>
          <th style={CELL}>{tr('proformas.trip')}</th>
          <th style={CELL}>{tr('proformas.date')}</th>
          <th style={{ ...CELL, textAlign: 'right' }}>{tr('proformas.total')}</th>
        </tr>
      </thead>
      <tbody>
        {page.rows.length === 0 && (
          <tr><td colSpan={4} style={{ ...CELL, color: MUTED }}>{tr('proformas.noItems')}</td></tr>
        )}
        {page.rows.map((row, index) => (
          <tr key={row.id} style={{ background: index % 2 === 0 ? '#ffffff' : '#fbfcfd' }}>
            <td style={CELL}>{row.number}</td>
            <td style={CELL}>{row.tripNumber || '—'}</td>
            <td style={CELL}>{row.date || '—'}</td>
            <td style={{ ...CELL, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
              {formatMoney(row.amount, model.currency)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function TotalBlock({ model }: { model: ProformaDocumentModel }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 10 }}>
      <div style={{ minWidth: 280, borderTop: `2px solid ${INK}`, paddingTop: 8, display: 'flex', justifyContent: 'space-between', gap: 20 }}>
        <span style={{ fontSize: 12, fontWeight: 700 }}>{tr('proformas.documentTotalLabel')}</span>
        <strong style={{ fontSize: 18, fontVariantNumeric: 'tabular-nums' }}>{formatMoney(model.totalAmount, model.currency)}</strong>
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
      {page.showSummary && <HouseTotals model={model} />}
      {(page.showSummary || page.rows.length > 0) && <ItemsTable model={model} page={page} />}
      {page.showTotal && <TotalBlock model={model} />}
      <Exclusions page={page} />
      <footer style={{
        position: 'absolute', left: 40, right: 40, bottom: 20, display: 'flex', justifyContent: 'space-between',
        borderTop: `1px solid ${LINE}`, paddingTop: 7, color: MUTED, fontSize: 9,
      }}>
        <span>O Logistics · {model.number}</span>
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
