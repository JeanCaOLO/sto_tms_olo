import { tr } from '../../../i18n/tr';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { formatMoney } from '../../../lib/tarifas/format';
import {
  blobToBase64, buildRecipients, fillTemplate, getCarrierEmail, getEmailConfig, getProformaDocumentDetail,
  getProformaOrganization, gmailComposeUrl, markEmailSent, sendProformaDirect, type EmailConfig,
  type ProformaDetail, type ProformaOrganization,
} from '../../../lib/tarifas/proformas';
import { downloadBlob, renderProformaPdf } from '../lib/proformaPdf';

/** Prepara el correo de una proforma (destinatarios, asunto, mensaje) y las acciones para enviarlo. */
export function useEnviarProforma(detail: ProformaDetail, onSent: () => void, organizationId?: string | null) {
  const { proforma } = detail;
  const [config, setConfig] = useState<EmailConfig | null>(null);
  const [organization, setOrganization] = useState<ProformaOrganization | null>(null);
  const [to, setTo] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [carrierEmail, setCarrierEmail] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState<'edit' | 'opened'>('edit');
  // El correo YA salió por Gmail (envío directo) y falta solo dejar constancia. Desde ahí no se puede
  // volver a enviar: solo reintentar el registro. Sin esto, si fallaba el registro, "Enviar" se
  // reactivaba y un segundo clic mandaba el mismo correo otra vez al transportista.
  const [sent, setSent] = useState(false);
  const sendingRef = useRef(false);

  // Se arma una vez por proforma: depender del objeto `proforma` volvía a rellenar el correo (y borraba lo editado)
  // cada vez que el detalle se recargaba.
  useEffect(() => {
    let cancelled = false;
    setOrganization(null);
    (async () => {
      try {
        const [cfg, email, issuer] = await Promise.all([
          getEmailConfig(proforma.countryId),
          getCarrierEmail(proforma.carrierId),
          getProformaOrganization(organizationId),
        ]);
        if (cancelled) return;
        const vars = { number: proforma.number, carrier: proforma.carrierName, total: formatMoney(String(proforma.totalAmount), proforma.currency) };
        setConfig(cfg);
        setOrganization(issuer);
        setCarrierEmail(email);
        setTo(buildRecipients(cfg.recipients, cfg.includeCarrierEmail, email).join(', '));
        setSubject(fillTemplate(cfg.subjectTemplate, vars));
        setBody(fillTemplate(cfg.bodyTemplate, vars));
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : tr('proformas.prepareEmailError'));
      }
    })();
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [proforma.id, organizationId]);

  const recipients = useMemo(() => buildRecipients(to.split(/[\s,;]+/), true, null), [to]);
  const fileName = `Proforma-${proforma.number}.pdf`;

  /** El PDF necesita el reparto completo; el detalle de pantalla mantiene resúmenes livianos. */
  const renderPdf = useCallback(async (): Promise<Blob> => {
    const documentDetail = await getProformaDocumentDetail(proforma.id);
    return renderProformaPdf(documentDetail ?? detail, organization);
  }, [detail, organization, proforma.id]);

  /** true = el PDF se generó y se descargó. */
  const downloadPdf = useCallback(async (): Promise<boolean> => {
    setBusy(true); setError(null);
    try {
      downloadBlob(await renderPdf(), fileName);
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : tr('proformas.generatePdfError'));
      return false;
    } finally {
      setBusy(false);
    }
  }, [fileName, renderPdf]);

  /** Manual: descarga el PDF y abre Gmail con el correo armado; el usuario lo adjunta y lo envía. */
  const openInGmail = useCallback(async () => {
    // Sin PDF no se abre Gmail ni se dice "se descargó": el usuario vería un correo sin nada que adjuntar.
    if (!(await downloadPdf())) return;
    window.open(gmailComposeUrl({ to: recipients, subject, body }), '_blank', 'noopener');
    setStep('opened');
  }, [downloadPdf, recipients, subject, body]);

  /** Directo: el PDF viaja al servidor, que envía por Gmail con la cuenta conectada del usuario. */
  const sendDirect = useCallback(async () => {
    // El ref cierra la ventana entre el clic y el re-render; `sent` impide reenviar un correo que ya salió.
    if (sendingRef.current || sent) return;
    sendingRef.current = true;
    setBusy(true); setError(null);
    try {
      const pdfBase64 = await blobToBase64(await renderPdf());
      await sendProformaDirect({ proformaId: proforma.id, to: recipients, subject, body, pdfBase64, fileName });
    } catch (e) {
      setError(e instanceof Error ? e.message : tr('proformas.sendEmailError'));
      setBusy(false);
      sendingRef.current = false;
      return;
    }
    // El correo ya salió: si falla dejar constancia, se avisa sin ocultar que se envió.
    setSent(true);
    const marked = await markEmailSent(proforma.id, recipients);
    setBusy(false);
    sendingRef.current = false;
    if (marked.error) setError(tr('proformas.recordEmailError', { error: marked.error }));
    else onSent();
  }, [renderPdf, proforma.id, recipients, subject, body, fileName, onSent, sent]);

  const confirmSent = useCallback(async () => {
    setBusy(true);
    const result = await markEmailSent(proforma.id, recipients);
    setBusy(false);
    if (result.error) setError(result.error);
    else onSent();
  }, [proforma.id, recipients, onSent]);

  return {
    config, carrierEmail, to, setTo, subject, setSubject, body, setBody, recipients,
    busy, error, step, sent, fileName, openInGmail, sendDirect, confirmSent,
  };
}
