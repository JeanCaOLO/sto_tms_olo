import { chromium } from '@playwright/test';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';

const here = path.dirname(fileURLToPath(import.meta.url));
const sim = path.join(process.env.TEMP, 'corrector-r02-20261201-sim');
const controlPath = path.join(sim, 'mock-control.json');
const original = await fs.readFile(controlPath);
const control = JSON.parse(original);
const stop = control.stop_ids['QA Normal'];
const browser = await chromium.launch({ channel: 'chrome', headless: true });
const context = await browser.newContext({ locale: 'es-VE' });
const page = await context.newPage();
const report = { session: crypto.randomUUID(), origin: 'http://localhost:8086', requests: [], errors: [], checks: [] };
report.bundles = [];
const bundleReads = [];
page.on('response', response => {
  if (/entry\.bundle|worker\.bundle/.test(response.url())) bundleReads.push((async () => {
    report.bundles.push({ url: response.url().replace(/\?.*/, ''), status: response.status(), sha256: createHash('sha256').update(await response.body()).digest('hex') });
  })());
});
report.businessPosts = [];
page.on('request', request => {
  if (request.method() === 'POST' && request.url().includes('/api/mobile/') && !/auth\/|presencia\/heartbeat/.test(request.url())) report.businessPosts.push(request.url());
});
report.network = [];
page.on('response', response => report.network.push({ url: response.url().replace(/\?.*/, ''), status: response.status() }));
page.on('requestfailed', request => report.errors.push(`${request.url()}: ${request.failure()?.errorText}`));
page.on('response', response => {
  if (response.url().includes('/articulos')) report.requests.push({ at: new Date().toISOString(), url: response.url(), status: response.status() });
});
page.on('console', message => { if (['warning', 'error'].includes(message.type())) report.errors.push(message.text()); });
page.on('pageerror', error => report.errors.push(error.message));
try {
  await page.goto(report.origin, { timeout: 60000 });
  await page.getByRole('textbox').first().waitFor({ timeout: 60000 });
  await page.getByRole('textbox').first().fill('qa-retest@example.invalid');
  await page.locator('input[type="password"]').fill('QA-simulation-only');
  await page.getByRole('button', { name: 'Ingresar', exact: true }).click();
  const later = page.getByRole('button', { name: 'Ahora no', exact: true });
  await later.waitFor({ timeout: 15000 });
  await later.press('Enter');
  await page.getByText('QA Normal', { exact: true }).click();
  await page.waitForURL(/\/parada\//);
  const heading = page.getByText('Parada 1 de 4', { exact: true });
  await heading.waitFor();
  const trigger = heading.locator('..').locator('..').getByRole('button', { name: 'Devoluciones', exact: true });
  await trigger.press('Enter');
  await page.getByRole('dialog').waitFor();
  assert.equal(await page.evaluate(() => document.activeElement?.getAttribute('aria-label')), 'Volver');
  for (const key of [...Array(12).fill('Tab'), ...Array(12).fill('Shift+Tab')]) {
    await page.keyboard.press(key);
    assert(await page.evaluate(() => !!document.activeElement?.closest('[role="dialog"]')), key);
  }
  await page.getByRole('checkbox', { name: 'QA Pintura · A-1', exact: true }).click();
  await page.getByRole('button', { name: 'Aumentar cantidad', exact: true }).click();
  assert.equal(await page.locator('[aria-label="Cantidad: 2"]').count(), 1);
  assert(await page.getByRole('checkbox', { name: 'QA Agotado · B-0', exact: true }).isDisabled());
  await page.getByRole('button', { name: 'Continuar', exact: true }).click();
  report.checks.push({ phase: 'baseline', selected: 'A-1', units: 2 });
  async function refetch(status) {
    const response = page.waitForResponse(r => r.url().includes('/articulos') && r.status() === status, { timeout: 15000 });
    await context.setOffline(true);
    await page.waitForTimeout(200);
    await context.setOffline(false);
    await response;
  }
  control.status[stop] = 503;
  await fs.writeFile(controlPath, JSON.stringify(control));
  await refetch(503);
  await page.getByRole('dialog').getByRole('button', { name: 'Volver', exact: true }).click();
  assert.equal(await page.locator('[aria-label="Cantidad: 2"]').count(), 1);
  assert.equal(await page.getByRole('checkbox', { name: 'QA Pintura · A-1', exact: true }).getAttribute('aria-checked'), 'true');
  report.checks.push({ phase: '503', selected: 'A-1', units: 2 });
  await fs.writeFile(controlPath, original);
  report.controlRestored = (await fs.readFile(controlPath)).equals(original);
  assert(report.controlRestored);
  report.controlSha256 = createHash('sha256').update(original).digest('hex');
  await Promise.all(bundleReads);
  await fs.writeFile(path.join(here, `browser-mobile-${report.session}.json`), JSON.stringify(report, null, 2));
  await refetch(200);
  assert.equal(await page.locator('[aria-label="Cantidad: 2"]').count(), 1);
  assert.equal(await page.getByRole('checkbox', { name: 'QA Pintura · A-1', exact: true }).getAttribute('aria-checked'), 'true');
  report.checks.push({ phase: 'recovered', selected: 'A-1', units: 2 });
  await page.keyboard.press('Escape');
  await page.getByRole('dialog').waitFor({ state: 'detached' });
  assert.equal(await trigger.evaluate(element => element === document.activeElement), true);
  const box = await trigger.boundingBox();
  assert(box);
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await page.getByRole('dialog').waitFor();
  assert.equal(await page.evaluate(() => document.activeElement?.getAttribute('aria-label')), 'Volver');
  const back = await page.getByRole('dialog').getByRole('button', { name: 'Volver', exact: true }).boundingBox();
  assert(back);
  await page.mouse.click(back.x + back.width / 2, back.y + back.height / 2);
  await page.getByRole('dialog').waitFor({ state: 'detached' });
  assert.equal(await trigger.evaluate(element => element === document.activeElement), true);
  assert.deepEqual(report.businessPosts, []);
  assert(!report.errors.some(text => /Blocked aria-hidden/i.test(text)), report.errors.join('\n'));
  report.checks.push({ modal: 'keyboard/mouse open/close, initial focus, Tab/Shift+Tab, Escape, trigger returned; no aria-hidden warning' });
  console.log(JSON.stringify(report.checks));
  await page.screenshot({ path: path.join(here, 'browser-mobile-initial.png') });
} catch (error) {
  report.failure = error.message;
  await page.screenshot({ path: path.join(here, 'browser-mobile-failure.png') });
  report.ancestors = await page.getByRole('button', { name: 'Devoluciones', exact: true }).evaluate(element => {
    const rows = [];
    for (let node = element; node && rows.length < 12; node = node.parentElement) {
      const style = getComputedStyle(node), rect = node.getBoundingClientRect();
      rows.push({ tag: node.tagName, width: rect.width, height: rect.height, display: style.display, visibility: style.visibility, opacity: style.opacity });
    }
    return rows;
  }).catch(() => []);
  console.error((await page.locator('body').innerText()).slice(0, 3500));
  throw error;
} finally {
  await fs.writeFile(controlPath, original);
  await fs.writeFile(path.join(here, 'browser-mobile.json'), JSON.stringify(report, null, 2));
  await browser.close();
}
