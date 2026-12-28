import { tr } from '../../../i18n/tr';
import { useCallback, useEffect, useState } from 'react';
import { listRoles, listUsers, type AdminRole, type AdminUser } from '../../configuracion/admin/admin-api';
import { assignPendingSettlements, listFlowPhases, saveFlowPhases, type FlowPhaseDraft } from '../../../lib/tarifas/proformas';
import { isCarrierRole } from '../../../lib/tarifas/proformas/isCarrierRole';

export const EMPTY_DRAFT: FlowPhaseDraft = {
  name: '', approverType: 'role', roleName: null, userId: null, approverLabel: '', active: true,
};

/** Un borrador con el aprobador ya resuelto a su etiqueta legible (nombre del rol o del usuario). */
export function withApprover(draft: FlowPhaseDraft, roles: AdminRole[], users: AdminUser[]): FlowPhaseDraft {
  if (draft.approverType === 'role') return { ...draft, userId: null, approverLabel: draft.roleName ?? '' };
  const user = users.find((u) => u.id === draft.userId);
  return { ...draft, roleName: null, approverLabel: user?.full_name ?? draft.approverLabel };
}

export function move<T>(list: T[], from: number, to: number): T[] {
  if (to < 0 || to >= list.length) return list;
  const next = [...list];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item!);
  return next;
}

/** Carga la plantilla de fases del país junto con los roles y usuarios elegibles; guarda todo o nada. */
export function useFlowEditor(countryId: string) {
  const [drafts, setDrafts] = useState<FlowPhaseDraft[]>([]);
  const [roles, setRoles] = useState<AdminRole[]>([]);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  // Hasta que llega la plantilla guardada no se puede editar: la carga pisaba lo que el usuario ya había agregado.
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    let cancelled = false;
    (async () => {
      try {
        const [phases, roleList, userList] = await Promise.all([listFlowPhases(countryId), listRoles(), listUsers()]);
        if (cancelled) return;
        setDrafts(phases.map(({ id: _id, countryId: _c, position: _p, ...rest }) => rest));
        setRoles(roleList);
        setUsers(userList.filter((user) => user.status === 'active' && !user.carrier_id && !isCarrierRole(user.role_name)));
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : tr('proformas.flowLoadError'));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [countryId]);

  const save = useCallback(async () => {
    if (drafts.some((draft) => draft.active && draft.approverType === 'user' && !users.some((user) => user.id === draft.userId))) {
      setError(tr('proformas.internalApproverRequired'));
      setNotice(null);
      return;
    }
    setSaving(true);
    setError(null);
    setNotice(null);
    const result = await saveFlowPhases(countryId, drafts.map((d) => withApprover(d, roles, users)));
    setSaving(false);
    if (result.error) setError(result.error);
    else {
      // Con fases configuradas, las liquidaciones que esperaban sin proforma se agrupan ya.
      const swept = await assignPendingSettlements(countryId);
      const made = swept.created + swept.added;
      const base = tr('proformas.flowSaved');
      if (swept.error) {
        // Las fases sí se guardaron; lo que falló es agrupar las pendientes: no se anuncia como hecho.
        setNotice(base);
        setError(tr('proformas.sweepError', { error: swept.error }));
      } else {
        setNotice(`${base}${made > 0 ? ' ' + tr('proformas.sweepCount', { count: made }) : ''}`);
      }
    }
  }, [countryId, drafts, roles, users]);

  return { drafts, setDrafts, roles, users, error, notice, saving, loading, save };
}
