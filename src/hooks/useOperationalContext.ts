import { createContext, useContext } from 'react';

export interface Country { id: string; code: string; name: string; timezone: string | null }
export interface Warehouse { id: string; country_id: string; code: string; name: string }
export interface Customer { id: string; warehouse_id: string; code: string; name: string }

export interface Scope {
  id: string;
  roleId: string | null;
  countryId: string | null;
  warehouseId: string | null;
  customerId: string | null;
}

interface OperationalContextValue {
  scopes: Scope[];
  isGlobal: boolean;
  loading: boolean;

  countries: Country[];
  warehouses: Warehouse[];
  customers: Customer[];

  selectedCountryId: string | null;
  selectedWarehouseId: string | null;
  selectedCustomerId: string | null;

  selectCountry: (countryId: string | null) => void;
  selectWarehouse: (warehouseId: string | null) => void;
  selectCustomer: (customerId: string | null) => void;
}


export const OperationalContext = createContext<OperationalContextValue | undefined>(undefined);

export function useOperationalContext(): OperationalContextValue {
  const context = useContext(OperationalContext);
  if (!context) {
    throw new Error('useOperationalContext debe usarse dentro de OperationalContextProvider');
  }
  return context;
}
