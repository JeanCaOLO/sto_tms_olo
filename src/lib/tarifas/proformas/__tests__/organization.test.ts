import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getProformaOrganization } from '../organization';

const api = vi.hoisted(() => ({
  from: vi.fn(),
  select: vi.fn(),
  eq: vi.fn(),
  maybeSingle: vi.fn(),
}));

vi.mock('../../../api-client', () => ({ apiClient: { from: api.from } }));

beforeEach(() => {
  api.from.mockReset();
  api.select.mockReset();
  api.eq.mockReset();
  api.maybeSingle.mockReset();
  api.from.mockReturnValue({ select: api.select });
  api.select.mockReturnValue({ eq: api.eq });
  api.eq.mockReturnValue({ maybeSingle: api.maybeSingle });
});

describe('getProformaOrganization', () => {
  it('no consulta sin organization_id', async () => {
    expect(await getProformaOrganization(null)).toBeNull();
    expect(api.from).not.toHaveBeenCalled();
  });

  it('lee y limpia los campos del membrete', async () => {
    api.maybeSingle.mockResolvedValue({
      data: { name: ' O Logistics ', address: null, phone: ' 123 ', email: 'ops@example.test' }, error: null,
    });

    expect(await getProformaOrganization('org-1')).toEqual({
      name: 'O Logistics', address: '', phone: '123', email: 'ops@example.test',
    });
    expect(api.from).toHaveBeenCalledWith('organizations');
    expect(api.eq).toHaveBeenCalledWith('id', 'org-1');
  });

  it('devuelve null si la consulta falla', async () => {
    api.maybeSingle.mockResolvedValue({ data: null, error: { message: 'sin conexión' } });
    expect(await getProformaOrganization('org-1')).toBeNull();
  });
});