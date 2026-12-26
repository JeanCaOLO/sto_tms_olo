import { describe, expect, it } from 'vitest';
import { etiquetaZonaTms, SIN_ZONA } from './zona';

describe('etiquetaZonaTms', () => {
  it('muestra código y nombre de la zona del TMS', () => {
    expect(etiquetaZonaTms({ code: '04', name: 'Z4 · Alajuela' })).toBe('04 · Z4 · Alajuela');
  });

  it('usa solo el código cuando no hay nombre o el nombre es igual al código', () => {
    expect(etiquetaZonaTms({ code: '07', name: null })).toBe('07');
    expect(etiquetaZonaTms({ code: '07', name: '07' })).toBe('07');
  });

  it('usa el nombre cuando la zona no tiene código', () => {
    expect(etiquetaZonaTms({ code: '', name: 'Casco Central' })).toBe('Casco Central');
  });

  it('marca sin zona cuando el pedido no tiene zona del TMS', () => {
    expect(etiquetaZonaTms(null)).toBe(SIN_ZONA);
    expect(etiquetaZonaTms(undefined)).toBe(SIN_ZONA);
    expect(etiquetaZonaTms({ code: '  ', name: '' })).toBe(SIN_ZONA);
  });
});
