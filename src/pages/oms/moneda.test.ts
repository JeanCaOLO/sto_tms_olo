import { describe, expect, it } from 'vitest';
import { formatoMonto, paisDesdeCodigo } from './moneda';

const dos = { minimumFractionDigits: 2, maximumFractionDigits: 2 };

describe('formatoMonto', () => {
  it('Costa Rica: antepone ₡ y escribe el número como en CR', () => {
    expect(formatoMonto(882, 'CR')).toBe('₡882,00');
    expect(formatoMonto(2132185, 'CR')).toBe(`₡${(2132185).toLocaleString('es-CR', dos)}`);
  });

  it('Venezuela: antepone Bs. con un espacio y escribe el número como en VE', () => {
    expect(formatoMonto(882.5, 'VE')).toBe('Bs. 882,50');
    expect(formatoMonto(2132185, 'VE')).toBe(`Bs. ${(2132185).toLocaleString('es-VE', dos)}`);
  });

  it('redondea a dos decimales y muestra el cero con su moneda', () => {
    expect(formatoMonto(397.984, 'CR')).toBe('₡397,98');
    expect(formatoMonto(0, 'CR')).toBe('₡0,00');
  });
});

describe('paisDesdeCodigo', () => {
  it('reconoce Costa Rica y Venezuela (VN en la base, VE en ISO)', () => {
    expect(paisDesdeCodigo('CR', 'VE')).toBe('CR');
    expect(paisDesdeCodigo('VN', 'CR')).toBe('VE');
    expect(paisDesdeCodigo('ve', 'CR')).toBe('VE');
  });

  it('sin código o con uno desconocido usa el país por defecto', () => {
    expect(paisDesdeCodigo(null, 'CR')).toBe('CR');
    expect(paisDesdeCodigo(undefined, 'VE')).toBe('VE');
    expect(paisDesdeCodigo('CO', 'CR')).toBe('CR');
  });
});
