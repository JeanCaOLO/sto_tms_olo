import { createContext, useContext } from 'react';
import type { ToastVariant } from '../components/base/ToastStack';

interface ToastContextType {
  showToast: (message: string, variant?: ToastVariant) => void;
}


export const ToastContext = createContext<ToastContextType | undefined>(undefined);

export function useToast(): ToastContextType {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error('useToast debe usarse dentro de ToastProvider');
  }
  return context;
}
