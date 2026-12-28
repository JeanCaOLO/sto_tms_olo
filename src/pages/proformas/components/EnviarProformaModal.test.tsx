// @vitest-environment jsdom
//
// Mientras el correo se está enviando el modal no se puede cerrar (ni con Esc ni con Cancelar): cerrarlo dejaba el envío
// en curso sin que el usuario viera cómo terminaba.
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { ProformaDetail } from '../../../lib/tarifas/proformas';
import EnviarProformaModal from './EnviarProformaModal';

const model = vi.hoisted(() => ({ value: {} as Record<string, unknown> }));
const mail = vi.hoisted(() => ({ useGlobal: false, preview: vi.fn(), queue: vi.fn() }));
vi.mock('../../../lib/tarifas/correspondencia', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../../lib/tarifas/correspondencia')>(),
  get globalMailEnabled() { return mail.useGlobal; },
  previewGlobalProforma: mail.preview,
  queueGlobalProforma: mail.queue,
}));
vi.mock('../hooks/useEnviarProforma', () => ({ useEnviarProforma: () => model.value }));
vi.mock('../config/GoogleConnection', () => ({ default: () => null }));
vi.mock('../../../hooks/useAuth', () => ({ useAuth: () => ({ appUser: { organization_id: 'org-1' } }) }));

const detail = { proforma: { id: 'P1', number: 'PF-001', carrierName: 'Transportes SA' } } as unknown as ProformaDetail;

const base = () => ({
  config: { includeCarrierEmail: false }, carrierEmail: null, to: 'a@b.com', setTo: vi.fn(), subject: 'Asunto',
  setSubject: vi.fn(), body: 'Cuerpo', setBody: vi.fn(), recipients: ['a@b.com'], busy: false, error: null,
  step: 'edit', sent: false, fileName: 'p.pdf', openInGmail: vi.fn(), sendDirect: vi.fn(), confirmSent: vi.fn(),
});

const onClose = vi.fn();
const open = () => render(<EnviarProformaModal detail={detail} onClose={onClose} onSent={vi.fn()} />);
const escape = () => fireEvent.keyDown(document, { key: 'Escape' });

beforeEach(() => {
  onClose.mockReset();
  model.value = base();
  mail.useGlobal = false;
  mail.preview.mockReset();
  mail.queue.mockReset();
});
afterEach(cleanup);

describe('EnviarProformaModal · cierre', () => {
  it('con un envío en curso ni Esc ni Cancelar lo cierran', () => {
    model.value = { ...base(), busy: true };
    open();
    escape();
    expect(onClose).not.toHaveBeenCalled();
    const cancelar = screen.getByRole('button', { name: 'Cancelar' }) as HTMLButtonElement;
    expect(cancelar.disabled).toBe(true);
    fireEvent.click(cancelar);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('sin envío en curso se cierra con Esc y con Cancelar', () => {
    open();
    escape();
    expect(onClose).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it.each(['no-reply-tms@ologistics.com', null])('en localhost previsualiza con remitente %s y bloquea encolar', async (from) => {
    mail.useGlobal = true;
    mail.preview.mockResolvedValue({
      version: 1, from, localPreview: true,
      message: { to: ['qa@example.test'], cc: [], bcc: [], subject: 'Proforma', body: 'Vista previa',
        format: 'text', fileName: 'proforma.pdf', language: 'es' },
    });
    open();
    const send = await screen.findByRole('button', { name: 'Encolar envío' }) as HTMLButtonElement;
    expect(screen.getByText(from ?? 'Remitente sin configurar', { exact: false })).toBeTruthy();
    expect(send.disabled).toBe(true);
    fireEvent.submit(send.closest('form')!);
    expect(mail.queue).not.toHaveBeenCalled();
  });
});
