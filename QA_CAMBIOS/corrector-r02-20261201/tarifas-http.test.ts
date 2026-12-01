import { readFile, writeFile } from 'node:fs/promises';
import { afterAll, beforeAll, expect, it } from 'vitest';
import { setDataSource } from '../../src/lib/tarifas/data';
import { HttpDataSource } from '../../src/lib/tarifas/data/http-datasource';
import { calculateTrip } from '../../src/lib/tarifas/tripSettlement';
import { emitSettlement, getSettlement, listTripSettlements } from '../../src/lib/tarifas/settlementsDataSource';
import { snapshotOrders } from '../../src/lib/tarifas/tripOrders';

const here = new URL('./', import.meta.url);
const fixture = JSON.parse(await readFile(new URL('tarifas-fixture.json', here), 'utf8'));
const report: object[] = [];
beforeAll(async () => {
  const access = JSON.parse(await readFile(new URL('../../../.test/corrector-r02-20261201/qa-access.local.json', here), 'utf8'));
  const response = await fetch('http://127.0.0.1:4105/api/auth/login', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email: access.admin, password: access.password }),
  });
  expect(response.status).toBe(200);
  const body = await response.json();
  const token = (body.data ?? body).access_token ?? (body.data ?? body).token;
  expect(token).toBeTruthy();
  setDataSource(new HttpDataSource({ baseUrl: 'http://127.0.0.1:4105/api', headers: () => ({ Authorization: `Bearer ${token}` }), retries: 0 }));
});
afterAll(async () => {
  setDataSource(null);
  await writeFile(new URL('tarifas-http-results.json', here), JSON.stringify(report, null, 2));
});

it.each(fixture.cases.filter((row: any) => row.lane === 'CLI'))('calcula/emite/reabre una sola liquidación $currency', async (row) => {
  const result = await calculateTrip(row.route, undefined, { fresh: true, allowSettled: true });
  expect(result.status, JSON.stringify(result)).toBe('ok');
  if (result.status !== 'ok') throw new Error(result.message);
  const c = result.calculation;
  expect(c.blockingIssues).toEqual([]);
  expect(c.result.currency).toBe(row.currency);
  expect(c.result.totalLiquidado).toBe(row.expected);
  expect(c.orders).toHaveLength(1);
  expect(c.result.allocation?.shares).toHaveLength(1);
  const input = { trip: c.trip, partyId: c.partyId, edits: { customVars: {} }, status: 'Borrador' as const,
    notes: 'QA R02 CLI exclusivo', marginReason: null, context: c.context, calc: c.result,
    totalAmount: c.result.totalLiquidado, orders: snapshotOrders(c.orders) };
  let current = (await listTripSettlements(row.route)).filter((s) => s.status !== 'Anulado');
  if (current.length === 0) {
    const saved = await emitSettlement(input);
    expect(saved.status, JSON.stringify(saved)).toBe('saved');
    current = (await listTripSettlements(row.route)).filter((s) => s.status !== 'Anulado');
  }
  expect(current).toHaveLength(1);
  expect((await emitSettlement(input)).status).not.toBe('saved');
  expect(await listTripSettlements(row.route)).toHaveLength(1);
  const reopened = await getSettlement(current[0].id);
  expect(reopened).toMatchObject({ id: current[0].id, currency: row.currency, totalAmount: row.expected });
  expect(reopened?.orders?.[0].orderId).toBe(row.order);
  report.push({ ...row, settlement: current[0].id, total: reopened?.totalAmount, records: 1 });
});
