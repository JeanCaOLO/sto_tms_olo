// Paginación del PDF: calcula bloques A4 antes de renderizar, para no cortar filas con jsPDF.

import type { ProformaDocumentModel } from './proformaDocumentModel';

export interface ProformaPageModel {
  rows: ProformaDocumentModel['rows'];
  exclusions: ProformaDocumentModel['exclusions'];
  houses: ProformaDocumentModel['houses'];
  showSummary: boolean;
  showTotal: boolean;
}

export const PROFORMA_PAGE_AVAILABLE_HEIGHT = 1023;
const FIRST_PAGE_BASE = 300;
const CONTINUATION_BASE = 90;
const TABLE_HEADER = 34;
const ROW_HEIGHT = 32;
const TOTAL_HEIGHT = 48;
const EXCLUSIONS_HEADER = 36;
const EXCLUSION_ROW = 24;
const EXTRA_HOUSE_ROW = 24;

function extraHouseRows(model: ProformaDocumentModel): number {
  return Math.max(0, model.houses.length - 2);
}

function baseHeight(page: Pick<ProformaPageModel, 'showSummary'>, model: ProformaDocumentModel): number {
  return page.showSummary
    ? FIRST_PAGE_BASE + extraHouseRows(model) * EXTRA_HOUSE_ROW
    : CONTINUATION_BASE;
}

function rowCapacity(
  page: Pick<ProformaPageModel, 'showSummary'>,
  model: ProformaDocumentModel,
  reserveTotal: boolean,
): number {
  const available = PROFORMA_PAGE_AVAILABLE_HEIGHT - baseHeight(page, model) - TABLE_HEADER
    - (reserveTotal ? TOTAL_HEIGHT : 0);
  return Math.max(1, Math.floor(available / ROW_HEIGHT));
}

/** Alto estimado en px, usado por las pruebas para garantizar que ningún bloque se salga de A4. */
export function estimateProformaPageHeight(
  page: ProformaPageModel,
  model: ProformaDocumentModel,
): number {
  let height = baseHeight(page, model);
  if (page.showSummary || page.rows.length > 0) height += TABLE_HEADER;
  height += page.rows.length * ROW_HEIGHT;
  if (page.showTotal) height += TOTAL_HEIGHT;
  if (page.exclusions.length > 0) height += EXCLUSIONS_HEADER + page.exclusions.length * EXCLUSION_ROW;
  return height;
}

/** Divide la proforma en páginas A4. La primera lleva resumen; las demás repiten tabla. */
export function paginateProforma(model: ProformaDocumentModel): ProformaPageModel[] {
  const pages: ProformaPageModel[] = [];
  let remainingRows = [...model.rows];

  while (remainingRows.length > 0 || pages.length === 0) {
    const showSummary = pages.length === 0;
    const fullCapacity = rowCapacity({ showSummary }, model, false);
    const finalCapacity = rowCapacity({ showSummary }, model, true);
    let take: number;
    if (remainingRows.length <= finalCapacity) take = remainingRows.length;
    else if (remainingRows.length <= fullCapacity) take = finalCapacity;
    else take = fullCapacity;

    pages.push({
      rows: remainingRows.slice(0, take),
      exclusions: [],
      houses: showSummary ? model.houses : [],
      showSummary,
      showTotal: false,
    });
    remainingRows = remainingRows.slice(take);
  }

  const last = pages[pages.length - 1]!;
  last.showTotal = true;

  let remainingExclusions = [...model.exclusions];
  const exclusionsOnLastPage = estimateProformaPageHeight(last, model)
    + EXCLUSIONS_HEADER + remainingExclusions.length * EXCLUSION_ROW;
  if (remainingExclusions.length > 0 && exclusionsOnLastPage <= PROFORMA_PAGE_AVAILABLE_HEIGHT) {
    last.exclusions = remainingExclusions;
    return pages;
  }

  const exclusionCapacity = Math.max(
    1,
    Math.floor((PROFORMA_PAGE_AVAILABLE_HEIGHT - CONTINUATION_BASE - EXCLUSIONS_HEADER) / EXCLUSION_ROW),
  );
  while (remainingExclusions.length > 0) {
    pages.push({
      rows: [],
      exclusions: remainingExclusions.slice(0, exclusionCapacity),
      houses: [],
      showSummary: false,
      showTotal: false,
    });
    remainingExclusions = remainingExclusions.slice(exclusionCapacity);
  }
  return pages;
}