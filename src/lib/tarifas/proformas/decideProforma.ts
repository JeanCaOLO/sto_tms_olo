// Decidir una fase de la proforma (aprobar, rechazar, quitar, reenviar) o anularla.
// Va por el endpoint del servidor: ahí se valida quién puede decidir. El navegador no escribe fases ni estado.

import { apiFetch } from '../../api-client';

export type DecisionAction = 'approve' | 'reject' | 'skip' | 'resubmit' | 'annul' | 'appeal' | 'restart';

export interface DecisionInput {
  action: DecisionAction;
  phaseId?: string;
  comment?: string;
  invoicePdf?: string;
}

export const invoiceMaxBytes = 2 * 1024 * 1024;

export function readCarrierInvoice(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('No se pudo leer la factura.'));
    reader.onload = () => resolve(String(reader.result).split(',')[1] ?? '');
    reader.readAsDataURL(file);
  });
}

export async function downloadCarrierInvoice(proformaId: string, number: string): Promise<void> {
  const response = await apiFetch(`/tarifas/proformas/${encodeURIComponent(proformaId)}/invoice`);
  if (!response.ok) throw new Error(response.body.error?.message ?? 'No se pudo leer la factura.');
  const bytes = Uint8Array.from(atob(response.body.data.pdf), (char) => char.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], { type: 'application/pdf' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `Factura-${number.replace(/[^a-z0-9_-]/gi, '-')}.pdf`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function decideProforma(proformaId: string, input: DecisionInput): Promise<{ error: string | null }> {
  try {
    const res = await apiFetch(`/tarifas/proformas/${encodeURIComponent(proformaId)}/decision`, {
      method: 'POST',
      body: JSON.stringify(input),
    });
    if (res.ok) return { error: null };
    return { error: res.body.error?.message ?? `No se pudo registrar la decisión (${res.status}).` };
  } catch (error) {
    return { error: error instanceof Error ? error.message : String(error) };
  }
}
