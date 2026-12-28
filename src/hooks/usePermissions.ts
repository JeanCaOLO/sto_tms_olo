import { createContext, useContext } from 'react';
import type { ViewAs } from '../lib/viewAs';
import type { MyPermissions, PermAction } from '../pages/configuracion/admin/admin-api';

export type { ViewAs } from '../lib/viewAs';

interface PermissionsContextType {
  loading: boolean;
  isAdmin: boolean;
  // can(modulo, accion): un admin puede todo. El backend no exige `view` para
  // leer, pero el front oculta módulos/acciones sin permiso.
  can: (modulo: string, accion: PermAction) => boolean;
  // Vista de demostración: quien puede configurar el tarifador (admin / desarrollador) puede ver el
  // sistema como lo vería un Liquidador. Solo cambia lo que se muestra; el backend sigue usando los
  // permisos reales del usuario.
  canPreview: boolean;
  viewAs: ViewAs;
  setViewAs: (view: ViewAs) => void;
  countries: { all: boolean; ids: string[] };
  permissions: MyPermissions | null;
  // Falló la carga de permisos: fail-closed (menú vacío) PERO con aviso + reintento,
  // en vez de un menú vacío mudo.
  error: boolean;
  reload: () => void;
}

export const PermissionsContext = createContext<PermissionsContextType | undefined>(undefined);

export function usePermissions(): PermissionsContextType {
  const context = useContext(PermissionsContext);
  if (!context) {
    throw new Error('usePermissions debe usarse dentro de PermissionsProvider');
  }
  return context;
}
