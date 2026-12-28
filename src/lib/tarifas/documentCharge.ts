import type { DocumentChargeKey, TraceLine } from './types/trace';

type ChargeLine = Pick<TraceLine, 'stage' | 'ruleCode' | 'label' | 'inputs'>;

/** Clasifica el resultado monetario de la regla. Sus parámetros no son cargos. */
export function inferDocumentCharge(line: ChargeLine, negative: boolean): DocumentChargeKey {
  const name = [line.ruleCode, line.label].join(' ').normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '').replace(/_/g, ' ').toUpperCase();
  if (line.stage === 'TAX') return 'tax';
  if (negative) return 'discount';
  if (/\b(?:SEGURO|INSURANCE)\b/.test(name)) return 'insurance';
  if (line.stage === 'BASE') return 'base';
  if (line.inputs?.clientCount != null && line.inputs.rate != null) return 'clientFreight';
  return 'other';
}
