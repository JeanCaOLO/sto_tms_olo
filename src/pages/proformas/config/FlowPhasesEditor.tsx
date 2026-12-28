// Fases de aprobación del país: cuántas hay, en qué orden y quién aprueba cada una (un rol o un usuario).

import { useTranslation } from 'react-i18next';
import Button from '../../../components/base/Button';
import Card from '../../../components/base/Card';
import type { FlowPhaseDraft } from '../../../lib/tarifas/proformas';
import { CARRIER_ROLE, isCarrierRole } from '../../../lib/tarifas/proformas/isCarrierRole';
import { EMPTY_DRAFT, move, useFlowEditor } from './useFlowEditor';

const FIELD = 'rounded-lg border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500';

export default function FlowPhasesEditor({ countryId }: { countryId: string }) {
  const { t } = useTranslation();
  const { drafts, setDrafts, roles, users, error, notice, saving, loading, save } = useFlowEditor(countryId);
  const hasCarrier = drafts.some((draft) => draft.approverType === 'role' && isCarrierRole(draft.roleName));
  const patch = (index: number, change: Partial<FlowPhaseDraft>) =>
    setDrafts((list) => list.map((d, i) => (i === index ? { ...d, ...change } : d)));

  return (
    <Card>
      <div className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-800">{t('proformas.approvalPhases')}</h2>
          <p className="text-sm text-slate-500">
            {t('proformas.flowIntro')}
          </p>
        </div>
        {error && <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
        {notice && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">{notice}</div>}

        <ol className="space-y-2">
          {drafts.map((d, i) => {
            const carrierPhase = d.approverType === 'role' && isCarrierRole(d.roleName);
            return (
              <li key={i} className="grid grid-cols-1 items-center gap-2 rounded-lg border border-slate-200 p-3 md:grid-cols-[2rem_1.2fr_9rem_1.2fr_auto_auto]">
                <span className="text-sm font-semibold text-slate-500">{i + 1}</span>
                <input className={FIELD} placeholder={t('proformas.phaseName')} aria-label={t('proformas.phaseNameIndex', { index: i + 1 })} value={d.name} onChange={(e) => patch(i, { name: e.target.value })} />
                {carrierPhase ? (
                  <span className="text-sm font-medium text-slate-700 md:col-span-2">{t('proformas.assignedCarrier')}</span>
                ) : (<>
                  <select className={FIELD} aria-label={t('proformas.approverTypeIndex', { index: i + 1 })} value={d.approverType} onChange={(e) => patch(i, { approverType: e.target.value as FlowPhaseDraft['approverType'] })}>
                    <option value="role">{t('proformas.aRole')}</option>
                    <option value="user">{t('proformas.aUser')}</option>
                  </select>
                  {d.approverType === 'role' ? (
                    <select className={FIELD} aria-label={t('proformas.phaseRoleIndex', { index: i + 1 })} value={d.roleName ?? ''} onChange={(e) => patch(i, { roleName: e.target.value || null })}>
                      <option value="">{t('proformas.chooseRole')}</option>
                      {roles.filter((role) => !isCarrierRole(role.name)).map((r) => <option key={r.id} value={r.name}>{r.name}</option>)}
                    </select>
                  ) : (
                    <select className={FIELD} aria-label={t('proformas.phaseUserIndex', { index: i + 1 })} value={d.userId ?? ''} onChange={(e) => patch(i, { userId: e.target.value || null })}>
                      <option value="">{t('proformas.chooseUser')}</option>
                      {users.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
                    </select>
                  )}
                </>)}
                <label className="flex items-center gap-1.5 text-xs text-slate-600">
                  <input type="checkbox" checked={d.active} onChange={(e) => patch(i, { active: e.target.checked })} /> {t('proformas.active')}
                </label>
                <div className="flex items-center gap-1">
                  <Button variant="ghost" size="sm" aria-label={t('proformas.moveUp')} disabled={i === 0} onClick={() => setDrafts((l) => move(l, i, i - 1))}><i className="ri-arrow-up-line" /></Button>
                  <Button variant="ghost" size="sm" aria-label={t('proformas.moveDown')} disabled={i === drafts.length - 1} onClick={() => setDrafts((l) => move(l, i, i + 1))}><i className="ri-arrow-down-line" /></Button>
                  <Button variant="ghost" size="sm" aria-label={t('proformas.skipPhase')} onClick={() => setDrafts((l) => l.filter((_, j) => j !== i))}><i className="ri-delete-bin-line text-red-600" /></Button>
                </div>
                {carrierPhase && (
                  <p className="text-xs text-slate-600 md:col-start-2 md:col-span-5">{t('proformas.carrierPhaseHint')}</p>
                )}
              </li>
            );
          })}
        </ol>
        {loading && <div className="py-3 text-center text-slate-500"><i className="ri-loader-4-line animate-spin text-xl" /></div>}
        {!loading && drafts.length === 0 && <div className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-800">{t('proformas.emptyFlow')}</div>}

        <div className="flex flex-wrap justify-between gap-2">
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" disabled={loading} icon={<i className="ri-add-line" />} onClick={() => setDrafts((l) => [...l, { ...EMPTY_DRAFT }])}>{t('proformas.addPhase')}</Button>
            {!hasCarrier && (
              <Button variant="secondary" disabled={loading} onClick={() => setDrafts((list) => [...list, {
                ...EMPTY_DRAFT,
                name: t('proformas.carrierPhaseName'),
                roleName: roles.find((role) => isCarrierRole(role.name))?.name ?? CARRIER_ROLE,
              }])}>{t('proformas.addCarrierPhase')}</Button>
            )}
          </div>
          <Button disabled={saving || loading} onClick={() => void save()}>{saving ? t('proformas.saving') : t('proformas.savePhases')}</Button>
        </div>
      </div>
    </Card>
  );
}
