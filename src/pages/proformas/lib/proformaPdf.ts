// PDF de la proforma en el navegador: cada página A4 se renderiza con html2canvas y se agrega a
// jsPDF. Las librerías se cargan solo al pedir un PDF.

import { createElement } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import type { ProformaDetail } from '../../../lib/tarifas/proformas/proformaQueries';
import type { ProformaOrganization } from '../../../lib/tarifas/proformas/types';
import ProformaDocumento from '../components/ProformaDocumento';
import { buildProformaDocumentModel } from './proformaDocumentModel';

const A4_WIDTH_MM = 210;
const A4_HEIGHT_MM = 297;
const RENDER_SCALE = 2;

/** Espera imágenes locales antes de fotografiar; si una falla, su fallback de texto ya está en el DOM. */
export async function waitForImages(root: HTMLElement): Promise<void> {
  const images = [...root.querySelectorAll('img')];
  await Promise.all(images.map((image) => {
    if (image.complete) return Promise.resolve();
    return new Promise<void>((resolve) => {
      let settled = false;
      const done = () => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        image.removeEventListener('load', done);
        image.removeEventListener('error', done);
        resolve();
      };
      const timer = setTimeout(done, 1000);
      image.addEventListener('load', done, { once: true });
      image.addEventListener('error', done, { once: true });
    });
  }));
}

export async function renderProformaPdf(
  detail: ProformaDetail,
  organization: ProformaOrganization | null = null,
): Promise<Blob> {
  const model = buildProformaDocumentModel(detail, organization);
  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;left:-10000px;top:0;background:#fff';
  document.body.appendChild(host);
  const root = createRoot(host);
  try {
    flushSync(() => root.render(createElement(ProformaDocumento, { model })));
    const [{ default: html2canvas }, { jsPDF }] = await Promise.all([import('html2canvas'), import('jspdf')]);
    await waitForImages(host);
    if (document.fonts) await document.fonts.ready;
    const pages = [...host.querySelectorAll<HTMLElement>('[data-proforma-page]')];
    if (pages.length === 0) throw new Error('No se pudo componer el documento de la proforma.');

    const pdf = new jsPDF({ unit: 'mm', format: 'a4', compress: true });
    for (const [index, page] of pages.entries()) {
      const canvas = await html2canvas(page, { scale: RENDER_SCALE, backgroundColor: '#ffffff', logging: false });
      if (index > 0) pdf.addPage();
      pdf.addImage(canvas.toDataURL('image/png'), 'PNG', 0, 0, A4_WIDTH_MM, A4_HEIGHT_MM, `proforma-${index}`, 'FAST');
    }
    return pdf.output('blob');
  } finally {
    root.unmount();
    host.remove();
  }
}

export function downloadBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}