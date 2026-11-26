import { expect, test, type BrowserContext, type Page } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';

test.describe.configure({ mode: 'serial' });
let context: BrowserContext;
let page: Page;
const uiErrors: string[] = [];
const evidence = resolve(process.env.LIQVA_E2E_EVIDENCE ?? 'test-results/evidence');
test.beforeAll(async ({ browser }) => {
  mkdirSync(evidence, { recursive: true });
  context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  page = await context.newPage();
  page.on('pageerror', error => uiErrors.push(error.message));
  const failures: string[] = [];
  page.on('pageerror', error => failures.push(error.message));
  await page.goto('/bootstrap#token=' + process.env.LIQVA_E2E_TOKEN);
  await expect(page.getByRole('heading', { name: 'Дані та імпорт' })).toBeVisible();
  expect(page.url()).not.toContain('#');
  await expect(page.getByRole('button', { name: 'Імпортувати Spot raw' }).first()).toBeVisible();
  expect(failures).toEqual([]);
  await page.screenshot({ path: resolve(evidence, 'data-catalogue.png'), fullPage: true });
});
test.afterAll(async () => { await context?.close(); });
test.afterEach(() => expect(uiErrors).toEqual([]));

async function importFile(name: string) {
  await page.getByRole('button', { name: 'Дані', exact: true }).click();
  const source = page.locator('.source').filter({ hasText: name });
  await source.getByRole('button', { name: /Імпортувати/ }).click();
  await expect(page.locator('.job h3')).toContainText('Імпорт завершено', { timeout: 15000 });
}
async function setRange(start: string, end: string, tf = '1m') {
  await page.getByLabel('Від UTC', { exact: true }).fill(start);
  await page.getByLabel('До UTC (не включно)').fill(end);
  await page.getByLabel('TF', { exact: true }).selectOption(tf);
  await page.getByRole('button', { name: 'Застосувати', exact: true }).click();
}
test('actual import → exact API → independent screen and tri-state pair', async () => {
  await importFile('source_spot_raw.zip');
  await page.getByRole('button', { name: 'Lab', exact: true }).click();
  const spot = page.getByTestId('market-spot'), perp = page.getByTestId('market-usd_m_perpetual');
  await expect(spot.getByTestId('exact-spot')).toContainText('0.70000000');
  await expect(perp).toContainText('Імпортуйте dataset Perpetual');
  await page.screenshot({ path: resolve(evidence, 'one-market.png'), fullPage: true });
  await importFile('source_perp_raw.zip');
  await page.getByRole('button', { name: 'Lab', exact: true }).click();
  await expect(page.getByTestId('exact-usd_m_perpetual')).toContainText('-0.20000000');
  await page.getByLabel('Paired comparison').check();
  await expect(page.getByTestId('opposite')).toContainText('так');
  await page.getByRole('button', { name: 'Наступний бар', exact: true }).click();
  await expect(page.getByTestId('opposite')).toContainText('ні');
  await page.getByRole('button', { name: 'Наступний бар', exact: true }).click();
  await expect(page.getByTestId('opposite')).toContainText('недоступно');
  await expect(page.getByTestId('exact-spot')).toContainText('Невідоме покриття');
  await page.getByRole('button', { name: 'Наступний бар', exact: true }).click();
  await page.getByLabel('Kyiv display').check();
  await expect(page.getByTestId('utc-cursor')).toContainText('2026-11-17T00:03:00Z');
  await expect(page.getByTestId('exact-spot')).toContainText('-0.10000000');
  await expect(page.getByTestId('exact-usd_m_perpetual')).toContainText('Kyiv');
  await page.screenshot({ path: resolve(evidence, 'paired-lab.png'), fullPage: true });
  await setRange('2026-11-17T00:00', '2026-11-17T00:15', '5m');
  await expect(spot.getByTestId('exact-spot')).toContainText('Невідоме покриття');
  await expect(page.getByTestId('chart-spot')).toHaveAttribute('data-slots', '3');
});

test('2 × 1440 slots, resize/DPR/pan/zoom and physical CVD gaps', async ({ browser }) => {
  test.setTimeout(90000);
  await importFile('chart_spot_raw.zip');
  await importFile('chart_perp_raw.zip');
  await page.getByRole('button', { name: 'Lab', exact: true }).click();
  await setRange('2026-11-18T00:00', '2026-11-19T00:00');
  await expect(page.getByTestId('chart-spot')).toHaveAttribute('data-slots', '1440');
  await expect(page.getByTestId('chart-usd_m_perpetual')).toHaveAttribute('data-slots', '1440');
  await expect(page.getByTestId('chart-usd_m_perpetual')).toHaveAttribute('data-segments', '3');
  const storage = await context.storageState();
  const measurements: object[] = [];
  for (const width of [1280, 1600]) for (const dpr of [1, 2]) {
    const view = await browser.newContext({ storageState: storage, viewport: { width, height: 1000 }, deviceScaleFactor: dpr });
    const p = await view.newPage(); const errors: string[] = [];
    p.on('pageerror', e => errors.push(e.message));
    const started = Date.now();
    await p.goto('/');
    await p.getByRole('button', { name: 'Lab', exact: true }).click();
    await p.getByLabel('Від UTC', { exact: true }).fill('2026-11-18T00:00');
    await p.getByLabel('До UTC (не включно)').fill('2026-11-19T00:00');
    await p.getByRole('button', { name: 'Застосувати', exact: true }).click();
    await expect(p.getByTestId('chart-usd_m_perpetual')).toHaveAttribute('data-slots', '1440');
    await expect.poll(async () => {
      const chart = p.getByTestId('chart-spot').locator('.chart');
      const from = await chart.getAttribute('data-range-from'), to = await chart.getAttribute('data-range-to');
      return from !== null && to !== null && Number(to) - Number(from) > 1400;
    }).toBe(true);
    const canvas = p.getByTestId('chart-spot');
    const box = (await canvas.boundingBox())!;
    await p.mouse.move(box.x + box.width * .5, box.y + 100);
    await p.mouse.wheel(0, -150);
    // wheel() dispatches without waiting for chart handlers; finish that gesture before dragging.
    await expect.poll(async () => {
      const left = await p.getByTestId('chart-spot').locator('.chart').getAttribute('data-range-from');
      const right = await p.getByTestId('chart-usd_m_perpetual').locator('.chart').getAttribute('data-range-from');
      return left !== null && right !== null && Math.abs(Number(left) - Number(right)) < .05;
    }).toBe(true);
    await p.mouse.down(); await p.mouse.move(box.x + box.width * .6, box.y + 100, { steps: 15 }); await p.mouse.up();
    await expect.poll(async () => {
      const left = await p.getByTestId('chart-spot').locator('.chart').getAttribute('data-range-from');
      const right = await p.getByTestId('chart-usd_m_perpetual').locator('.chart').getAttribute('data-range-from');
      return left !== null && right !== null && Math.abs(Number(left) - Number(right)) < .05;
    }).toBe(true);
    await p.getByLabel('Зв’язати pan/zoom').uncheck();
    await p.mouse.move(box.x + box.width * .5, box.y + 100); await p.mouse.wheel(0, 100);
    await p.getByLabel('Зв’язати pan/zoom').check();
    await p.getByRole('button', { name: 'Наступний бар', exact: true }).click();
    const cursor = await p.getByTestId('utc-cursor').innerText();
    await expect(p.getByTestId('exact-spot')).toContainText(cursor.replace('UTC cursor: ', ''));
    await expect(p.getByTestId('exact-usd_m_perpetual')).toContainText(cursor.replace('UTC cursor: ', ''));
    await p.setViewportSize({ width: width - 80, height: 900 });
    await expect(p.getByTestId('chart-spot')).toBeVisible();
    await p.screenshot({ path: resolve(evidence, `chart-${width}-dpr${dpr}.png`), fullPage: true });
    expect(errors).toEqual([]);
    measurements.push({ width, dpr, elapsed_ms: Date.now() - started, slots_per_market: 1440, errors });
    await view.close();
  }
  await setRange('2026-11-18T12:00', '2026-11-18T12:05');
  await expect(page.getByTestId('exact-spot')).toContainText('Покриття перевірено');
  await expect(page.getByTestId('exact-usd_m_perpetual')).toContainText('Невідоме покриття');
  await page.setViewportSize({ width: 1000, height: 900 });
  const first = (await page.getByTestId('market-spot').boundingBox())!;
  const second = (await page.getByTestId('market-usd_m_perpetual').boundingBox())!;
  expect(second.y).toBeGreaterThan(first.y + first.height);
  await page.screenshot({ path: resolve(evidence, 'stacked-1000.png'), fullPage: true });
  await page.setViewportSize({ width: 1600, height: 1000 });
  writeFileSync(resolve(evidence, 'chart-smoke.json'), JSON.stringify({ input: 'synthetic-chart-v1', measurements,
    scope: 'functional smoke; not DEV-17A performance qualification' }, null, 2) + '\n');
});

test('unknown, busy, failed panel, stale response and reload recovery', async () => {
  test.setTimeout(60000);
  const perpId = await page.getByLabel('Dataset Perpetual').inputValue();
  let busy = true;
  await page.route('**/api/v1/series/*/bars?**', async route => {
    if (busy && route.request().url().includes('/' + perpId + '/bars')) {
      busy = false;
      await route.fulfill({ status: 429, contentType: 'application/json', body: JSON.stringify({ error: { code: 'capacity_busy' } }) });
    } else await route.continue();
  });
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.getByTestId('market-usd_m_perpetual').getByRole('alert')).toContainText('worker зайнятий');
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.getByTestId('chart-usd_m_perpetual')).toBeVisible();
  await page.unrouteAll();
  await page.route('**/api/v1/series/*/bars?**', async route => {
    if (route.request().url().includes('/' + perpId + '/bars')) {
      await route.fulfill({ status: 410, contentType: 'application/json', body: JSON.stringify({ error: { code: 'revision_unavailable' } }) });
    } else await route.continue();
  });
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.getByTestId('market-usd_m_perpetual').getByRole('alert')).toContainText('Повторний імпорт у цей store не відновлює');
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await page.unrouteAll();
  await page.reload();
  await page.getByRole('button', { name: 'Lab', exact: true }).click();
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await expect(page.getByTestId('chart-usd_m_perpetual')).toBeVisible();
  // Deliver a complete old response after a newer query; it must not replace selection/metrics.
  const spotId = await page.getByLabel('Dataset Spot').inputValue();
  let delayed = false, releaseOld!: () => void, requested!: () => void;
  const oldGate = new Promise<void>(resolve => { releaseOld = resolve; });
  const requestGate = new Promise<void>(resolve => { requested = resolve; });
  await page.route('**/api/v1/series/*/bars?**', async route => {
    const url = route.request().url();
    if (!delayed && url.includes('/' + spotId + '/bars') && url.includes('from_us=1794873600000000')) {
      delayed = true;
      const response = await context.request.get(url), body = await response.body(); requested();
      await oldGate;
      await route.fulfill({ status: 200, contentType: 'application/json', body }).catch(() => {});
    } else await route.continue();
  });
  await setRange('2026-11-17T00:00', '2026-11-17T00:05');
  await requestGate;
  await setRange('2026-11-17T00:03', '2026-11-17T00:06');
  await expect(page.getByTestId('exact-spot')).toContainText('2026-11-17T00:03:00Z');
  releaseOld();
  await page.waitForTimeout(100);
  await expect(page.getByTestId('exact-spot')).toContainText('-0.10000000');
  await expect(page.getByTestId('utc-cursor')).toContainText('2026-11-17T00:03:00Z');
  await page.unrouteAll();
  await page.reload();
  await expect(page.getByTestId('utc-cursor')).toContainText('2026-11-17T00:03:00Z');
  await expect(page.getByTestId('exact-spot')).toContainText('-0.10000000');
  await setRange('2026-11-17T00:01', '2026-11-17T00:05', '5m');
  await expect(page.getByRole('alert')).toContainText('на межах TF');
  await page.route('**/api/v1/series/*/bars?**', async route => {
    const response = await context.request.get(route.request().url());
    const body = await response.json();
    if (route.request().url().includes('/' + spotId + '/bars')) {
      Object.assign(body.data[0], { open: '1000000000.00000002', high: '1000000001.00000000',
        low: '999999999.00000000', close: '1000000000.00000001' });
    }
    await route.fulfill({ status: response.status(), contentType: 'application/json', body: JSON.stringify(body) });
  });
  await setRange('2026-11-17T00:03', '2026-11-17T00:05');
  await expect(page.getByTestId('market-spot').getByRole('status')).toContainText('точність координат');
  await expect(page.getByTestId('exact-spot')).toContainText('1000000000.00000002');
  await expect(page.getByTestId('chart-spot')).toHaveCount(0);
  await page.screenshot({ path: resolve(evidence, 'precision-fallback.png'), fullPage: true });
  await page.unrouteAll();
  await page.getByRole('button', { name: 'Дані', exact: true }).click();
  await page.route('**/api/v1/imports', route => route.fulfill({ status: 202, contentType: 'application/json',
    body: JSON.stringify({ data: { job_id: '00000000-0000-4000-8000-000000000001', state: 'failed', phase: 'failed',
      progress_rows: '0', error_code: 'revision_unavailable', revision_id: null, cancellation_requested: false } }) }));
  await page.getByRole('button', { name: 'Імпортувати Spot raw' }).first().click();
  await expect(page.locator('.job').getByRole('alert')).toContainText('окремий новий LIQVA_DATA_ROOT');
  await expect(page.locator('.job').getByRole('button', { name: 'Нова спроба' })).toHaveCount(0);
  await page.screenshot({ path: resolve(evidence, 'unavailable-recovery-guidance.png'), fullPage: true });
  await page.unrouteAll();
  await context.clearCookies();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Потрібна локальна сесія' })).toBeVisible();
});
