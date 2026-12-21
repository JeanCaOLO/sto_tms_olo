// Cuenta de Google desde la que el usuario envía las proformas. Se conecta una vez; queda guardada.
// Cada usuario conecta la suya: se muestra en la configuración y también al enviar.

import { useTranslation } from 'react-i18next';
import { useCallback, useEffect, useState } from 'react';
import Button from '../../../components/base/Button';
import { tr } from '../../../i18n/tr';
import {
  disconnectGoogle, getGoogleStatus, startGoogleConnect, type GoogleStatus,
} from '../../../lib/tarifas/proformas';

interface Props {
  /** Avisa cuando cambia el estado de la conexión (el modal de envío lo usa para habilitar "Enviar"). */
  onStatus?: (status: GoogleStatus) => void;
}

export default function GoogleConnection({ onStatus }: Props) {
  const { t } = useTranslation();
  const [status, setStatus] = useState<GoogleStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const apply = useCallback((next: GoogleStatus) => { setStatus(next); onStatus?.(next); }, [onStatus]);

  useEffect(() => {
    getGoogleStatus().then(apply).catch((e) => setError(e instanceof Error ? e.message : tr('proformas.googleStatusFailed')));
  }, [apply]);

  async function connect() {
    setBusy(true); setError(null);
    try {
      window.location.assign(await startGoogleConnect());
    } catch (e) {
      setError(e instanceof Error ? e.message : t('proformas.googleConnectFailed'));
      setBusy(false);
    }
  }

  async function disconnect() {
    setBusy(true); setError(null);
    try {
      apply(await disconnectGoogle());
    } catch (e) {
      setError(e instanceof Error ? e.message : t('proformas.googleDisconnectFailed'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm">
          <div className="font-medium text-slate-800">{t('proformas.googleAccountToSend')}</div>
          <div className="text-slate-500">
            {status === null ? t('proformas.checking') : status.connected ? t('proformas.googleConnected', { email: status.email ?? t('proformas.googleAccount') }) : t('proformas.googleDisconnected')}
          </div>
        </div>
        {status?.connected
          ? <Button variant="secondary" disabled={busy} onClick={() => void disconnect()}>{t('proformas.disconnect')}</Button>
          : <Button disabled={busy || status === null} icon={<i className="ri-google-fill" />} onClick={() => void connect()}>{t('proformas.connectGoogle')}</Button>}
      </div>
      {error && <div className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</div>}
      <p className="text-xs text-slate-400">{t('proformas.googleSendOnly')}</p>
    </div>
  );
}
