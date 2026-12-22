// Barra de ámbito del tarifador: muestra EN QUÉ país se está trabajando.
//
// El país no se elige acá: es el selector global del TMS (barra superior). Esta barra solo lo
// refleja y avisa cuando no hay un país con el que el tarifador pueda trabajar.

import { useTranslation } from 'react-i18next';
import Badge from '../base/Badge';
import type { ActiveCountryState } from '../../hooks/useActiveCountry';

type Props = Pick<ActiveCountryState, 'problem' | 'selectedName' | 'loading'> & {
  country: { name: string; local_currency?: string } | null;
};

const MESSAGES: Record<NonNullable<ActiveCountryState['problem']>, string> = {
  'load-failed': 'tarifas.scope.loadFailed',
  'none-selected': 'tarifas.scope.noneSelected',
  'not-available': 'tarifas.scope.notAvailable',
  'not-configured': 'tarifas.scope.notConfigured',
};

export default function CountryScopeBar({ country, problem, selectedName, loading }: Props) {
  const { t } = useTranslation();
  if (loading) {
    return <div className="h-[46px] bg-slate-50 border border-slate-200 rounded-lg animate-pulse" />;
  }

  if (problem) {
    return (
      <div className="flex items-start gap-2 bg-amber-50 border border-amber-200 text-amber-800 text-sm rounded-lg px-4 py-3">
        <i className="ri-error-warning-line mt-0.5 shrink-0"></i>
        <span>{t(MESSAGES[problem], { name: selectedName ?? t(problem === 'not-available' ? 'tarifas.scope.selectedCountry' : 'tarifas.scope.country') })}</span>
      </div>
    );
  }

  if (!country) return null;

  return (
    <div className="flex flex-wrap items-center gap-3 bg-slate-50 border border-slate-200 rounded-lg px-4 py-2.5">
      <i className="ri-global-line text-teal-600"></i>
      <span className="text-sm font-medium text-slate-700">{t('tarifas.scope.operatingIn')}</span>
      <span className="text-sm font-semibold text-slate-900">{country.name}</span>
      {country.local_currency && <Badge variant="info" size="sm">{country.local_currency}</Badge>}
      <span className="ml-auto text-xs text-slate-500">
        {t('tarifas.scope.countryHint')}
      </span>
    </div>
  );
}
