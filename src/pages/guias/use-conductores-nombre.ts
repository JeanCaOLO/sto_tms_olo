import { useEffect, useState } from 'react';
import { apiClient } from '../../lib/api-client';

// Nombre del conductor por id, desde Aurora (tbl_drivers): el driver_id de los viajes
// apunta ahí. No depende del módulo de eFlow.
export function useConductoresNombre() {
  const [conductorNombre, setConductorNombre] = useState<Map<string, string>>(new Map());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .from('drivers')
      .select('id, full_name')
      .then(({ data, error: err }: { data: { id: string; full_name: string }[] | null; error: unknown }) => {
        if (err || !data) {
          setError('No se pudo cargar la lista de conductores.');
          return;
        }
        setConductorNombre(new Map(data.map((c) => [c.id, c.full_name])));
      });
  }, []);

  return { conductorNombre, error };
}
