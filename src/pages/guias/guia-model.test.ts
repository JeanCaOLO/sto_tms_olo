import { describe, expect, it } from 'vitest';
import { nombreArchivoGuia } from './guia-model';

describe('nombreArchivoGuia', () => {
  it('usa el nº de viaje y la zona, y cambia los caracteres que no van en un nombre de archivo', () => {
    expect(nombreArchivoGuia({ numero_viaje: '20261223/ALA-COF/01', guide_number: 'G-2026-12-23-01', zona: 'Alajuela' }))
      .toBe('Guia 20261223-ALA-COF-01 Alajuela');
  });

  it('sin nº de viaje cae al nº de guía', () => {
    expect(nombreArchivoGuia({ numero_viaje: '', guide_number: 'G-2026-12-23-01', zona: '' })).toBe('Guia G-2026-12-23-01');
  });
});
