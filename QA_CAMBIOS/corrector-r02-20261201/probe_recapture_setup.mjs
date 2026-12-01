import { chromium } from '@playwright/test';
import fs from 'node:fs/promises';
import assert from 'node:assert/strict';

const here = new URL('./', import.meta.url);
const access = JSON.parse(await fs.readFile(new URL('../../../.test/corrector-r02-20261201/qa-access.local.json', here), 'utf8'));
const script = await fs.readFile(new URL('prepare-recapture.browser.js', here), 'utf8');
const browser = await chromium.launch({ channel: 'chrome', headless: true });
const context = await browser.newContext({ locale: 'es-VE' });
const page = await context.newPage();
const report = { checks: [], businessPosts: [] };
page.on('request', request => {
  if (request.method() === 'POST' && request.url().includes('/api/mobile/') && !/auth\/|presencia\/heartbeat/.test(request.url())) report.businessPosts.push(request.url());
});
async function login() {
  await page.getByRole('textbox').first().fill(access.recapture_driver);
  await page.locator('input[type="password"]').fill(access.password);
  await page.getByRole('button', { name: 'Ingresar', exact: true }).click();
  await page.getByRole('button', { name: 'Ahora no', exact: true }).waitFor();
  await page.getByRole('button', { name: 'Ahora no', exact: true }).press('Enter');
}
try {
  await page.goto('http://127.0.0.1:8085');
  await login();
  await page.getByText('QA-R02-RECAPTURE', { exact: false }).first().waitFor();
  const rows = await page.evaluate(script);
  assert.equal(rows.length, 3);
  assert(rows.every(row => row.status === 'failed'));
  await page.reload();
  await login(); // Sesión web en memoria, por contrato.
  await page.getByText('QA-R02-RECAPTURE', { exact: false }).first().waitFor();
  const reloaded = await page.evaluate(script);
  assert.deepEqual(reloaded, rows);
  assert.deepEqual(report.businessPosts, []);
  report.checks.push({ case: 'preparación de recaptura', rows, reloadPreserved: true, businessPosts: 0 });
  console.log('3 acciones fallidas conservadas tras recarga; sin POST de negocio');
} catch (error) {
  report.failure = error.message;
  console.error((await page.locator('body').innerText()).slice(0, 2500));
  throw error;
} finally {
  await fs.writeFile(new URL('recapture-setup-probe.json', here), JSON.stringify(report, null, 2));
  await browser.close();
}
