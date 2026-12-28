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
const FIRST_PAGE_BASE = 370;
const CONTINUATION_BASE = 90;
const TABLE_HEADER = 44;
const ROW_HEIGHT = 94;
const TOTAL_HEIGHT = 118;
const EXCLUSIONS_HEADER = 36;
const EXCLUSION_ROW = 24;
const HOUSES_HEADER = 34;
const HOUSE_ROW = 64;

/** Alto estimado en px, usado por las pruebas para garantizar que ningún bloque se salga de A4. */
export function estimateProformaPageHeight(
  page: ProformaPageModel,
): number {
  let height = page.showSummary ? FIRST_PAGE_BASE : CONTINUATION_BASE;
  if (page.showSummary || page.rows.length > 0) height += TABLE_HEADER;
  height += page.rows.length * ROW_HEIGHT;
  if (page.houses.length > 0) height += HOUSES_HEADER + Math.ceil(page.houses.length / 2) * HOUSE_ROW;
  if (page.showTotal) height += TOTAL_HEIGHT;
  if (page.exclusions.length > 0) height += EXCLUSIONS_HEADER + page.exclusions.length * EXCLUSION_ROW;
  return height;
}

/** Divide la proforma en páginas A4. La primera lleva resumen; las demás repiten tabla. */
export function paginateProforma(model: ProformaDocumentModel): ProformaPageModel[] {
  const pages: ProformaPageModel[] = [];
  function addPage() {
    const page: ProformaPageModel = { rows: [], houses: [], exclusions: [], showSummary: !pages.length, showTotal: false };
    pages.push(page);
    return page;
  }
  let last = addPage();
  for (const row of model.rows) {
    const needed = ROW_HEIGHT + (last.showSummary || last.rows.length > 0 ? 0 : TABLE_HEADER);
    if (estimateProformaPageHeight(last) + needed > PROFORMA_PAGE_AVAILABLE_HEIGHT) last = addPage();
    last.rows.push(row);
  }
  for (let index = 0; index < model.houses.length; index += 2) {
    const needed = HOUSE_ROW + (last.houses.length > 0 ? 0 : HOUSES_HEADER);
    const isFinal = index + 2 >= model.houses.length;
    if (estimateProformaPageHeight(last) + needed + (isFinal ? TOTAL_HEIGHT : 0) > PROFORMA_PAGE_AVAILABLE_HEIGHT) {
      last = addPage();
    }
    last.houses.push(...model.houses.slice(index, index + 2));
  }
  if (estimateProformaPageHeight(last) + TOTAL_HEIGHT > PROFORMA_PAGE_AVAILABLE_HEIGHT) last = addPage();
  last.showTotal = true;

  let remainingExclusions = [...model.exclusions];
  const exclusionsOnLastPage = estimateProformaPageHeight(last)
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
