// Datos del emisor para documentos. Se leen al generar el PDF: no se guardan en la proforma.

import { apiClient } from '../../api-client';
import type { ProformaOrganization } from './types';

interface OrganizationRow {
  name?: unknown;
  address?: unknown;
  phone?: unknown;
  email?: unknown;
}

function text(value: unknown): string {
  return value === null || value === undefined ? '' : String(value).trim();
}

/** Devuelve null si no hay organización o falla la lectura: el documento usa su fallback. */
export async function getProformaOrganization(
  organizationId: string | null | undefined,
): Promise<ProformaOrganization | null> {
  if (!organizationId) return null;
  try {
    const { data, error } = await apiClient
      .from('organizations')
      .select('name,address,phone,email')
      .eq('id', organizationId)
      .maybeSingle();
    if (error || !data) return null;
    const row = data as OrganizationRow;
    return { name: text(row.name), address: text(row.address), phone: text(row.phone), email: text(row.email) };
  } catch {
    return null;
  }
}