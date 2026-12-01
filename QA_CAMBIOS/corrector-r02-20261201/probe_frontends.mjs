import { chromium } from '@playwright/test';
import fs from 'node:fs/promises';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';

const here = new URL('./', import.meta.url);
const access = JSON.parse(await fs.readFile(new URL('../../../.test/corrector-r02-20261201/qa-access.local.json', here), 'utf8'));
const browser = await chromium.launch({ channel: 'chrome', headless: true });
const report = { at: new Date().toISOString(), checks: [] };
try {
  for (const [origin, email, mobile] of [['http://localhost:3005', access.admin, false], ['http://localhost:8085', access.driver, true]]) {
    const context = await browser.newContext({ locale: 'es-VE' });
    const page = await context.newPage();
    const bundles = [];
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('response', async response => {
      if (response.url().includes('entry.bundle') || response.url().includes('worker.bundle')) {
        const body = await response.body().catch(() => Buffer.from(''));
        bundles.push({ url: response.url().replace(/\?.*/, ''), status: response.status(), sha256: createHash('sha256').update(body).digest('hex') });
      }
    });
    await page.goto(origin, { timeout: 60000 });
    await page.getByRole('textbox').first().fill(email);
    await page.locator('input[type="password"]').fill(access.password);
    if (mobile) {
      await page.getByRole('button', { name: 'Ingresar', exact: true }).click();
      await page.getByRole('button', { name: 'Ahora no', exact: true }).waitFor();
      await page.getByRole('button', { name: 'Ahora no', exact: true }).press('Enter');
      await page.getByText('QA destinatario', { exact: true }).first().waitFor();
      assert(await page.getByText('Recolección', { exact: true }).count() > 0);
    } else {
      console.log('TMS login buttons:', await page.getByRole('button').allTextContents());
      await page.getByRole('button', { name: /iniciar sesi[oó]n|ingresar/i }).click();
      await page.waitForURL(url => !url.pathname.includes('login'));
      await page.goto(origin + '/liquidaciones');
      await page.getByText('Liquidaciones', { exact: true }).first().waitFor();
    }
    await page.screenshot({ path: fileURLToPath(new URL(mobile ? 'frontend-mobile-ready.png' : 'frontend-tms-ready.png', here)) });
    report.checks.push({ origin, url: page.url(), errors, bundles, text: (await page.locator('body').innerText()).slice(0, 3500) });
    await context.close();
  }
  assert(report.checks.every(check => check.errors.length === 0), JSON.stringify(report));
} catch (error) {
  report.failure = error.message;
  throw error;
} finally {
  await fs.writeFile(new URL('frontends-probe.json', here), JSON.stringify(report, null, 2));
  await browser.close();
}
