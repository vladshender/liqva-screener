import { expect, test, type BrowserContext, type Page, type Route } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { readabilityEvidence } from './readabilityEvidence';

test.describe.configure({ mode: 'serial' });
let context: BrowserContext;
let page: Page;
const uiErrors: string[] = [];
const readPaths = new Set<string>();

async function selectedV2(market: 'Spot' | 'Perpetual'): Promise<string> {
  const legacy = await page.getByLabel('Dataset ' + market).inputValue();
  const response = await context.request.get('/api/v2/datasets');
  const body = await response.json();
  return body.data.find((s: {legacy: {series_id: string}}) => s.legacy.series_id === legacy).series_id;
}

const evidence = resolve(process.env.LIQVA_E2E_EVIDENCE ?? 'test-results/evidence');
test.beforeAll(async ({ browser }) => {
  mkdirSync(evidence, { recursive: true });
  context = await browser.newContext({ viewport: { width: 1600, height: 1000 } });
  page = await context.newPage();
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (/\/api\/v[12]\/(instruments|datasets|series|pairs)/.test(path)) readPaths.add(path);
  });
  page.on('pageerror', error => uiErrors.push(error.message));
  const failures: string[] = [];
  page.on('pageerror', error => failures.push(error.message));
  // The workspace renders after bootstrap and both initial catalog reads.
  const [bootstrap, instruments, datasets] = await Promise.all([
    page.waitForResponse('**/api/v1/session/bootstrap'),
    page.waitForResponse('**/api/v2/instruments'),
    page.waitForResponse('**/api/v2/datasets'),
    page.goto('/bootstrap#token=' + process.env.LIQVA_E2E_TOKEN),
  ]);
  for (const response of [bootstrap, instruments, datasets]) {
    expect(response.ok(), new URL(response.url()).pathname).toBe(true);
  }
  await expect(page.getByRole('heading', { name: 'Локальний імпорт' })).toBeVisible();
  expect(page.url()).not.toContain('#');
  await expect(page.getByRole('button', { name: 'Імпортувати Spot raw' }).first()).toBeVisible();
  expect(failures).toEqual([]);
  await page.screenshot({ path: resolve(evidence, 'data-catalogue.png'), fullPage: true });
  const empty = await context.newPage();
  try {
    await empty.goto('/?view=lab');
    await expect(empty.getByTestId('market-spot')).toContainText('Імпортуйте dataset Spot');
    await expect(empty.locator('.chart')).toHaveCount(0);
    await expect(empty.locator('.inspector-capability')).toContainText('FX-графіки очікують підключення історичних Bid/Ask котирувань');
    await empty.screenshot({ path: resolve(evidence, 'ui-1-empty.png'), fullPage: true });
    await empty.getByTestId('market-spot').getByRole('button', { name: 'Перейти до Даних →' }).click();
    await expect(empty.getByRole('heading', { name: 'Локальний імпорт' })).toBeVisible();
  } finally { await empty.close(); }
});
test.afterAll(async () => { await context?.close(); });
test.afterEach(() => expect(uiErrors).toEqual([]));

async function importFile(name: string) {
  await page.getByRole('button', { name: 'Дані', exact: true }).click();
  const source = page.locator('.source').filter({ hasText: name });
  const accepted = page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/imports' && response.request().method() === 'POST');
  await source.getByRole('button', { name: /Імпортувати/ }).click();
  const response = await accepted;
  expect(response.status()).toBe(202);
  const { data: job } = await response.json();
  await expect(page.locator('.job')).toContainText('Job ' + job.job_id);
  await expect(page.locator('.job h3')).toContainText('Імпорт завершено', { timeout: 15000 });
  const revision = (await page.locator('.job').textContent())?.match(/Revision ([0-9a-f-]{36})/)?.[1];
  expect(revision).toBeDefined();
  await expect(page.locator('.dataset').filter({ hasText: revision! })).toHaveCount(1);
  await expect.poll(async () => (await (await context.request.get('/api/v1/diagnostics')).json()).data.heavy_busy).toBe(false);
}
async function setRange(start: string, end: string, tf = '1m', allowPending = false) {
  if (!allowPending) await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  await page.getByLabel('Від UTC', { exact: true }).fill(start);
  await page.getByLabel('До UTC (не включно)').fill(end);
  await page.getByLabel('TF', { exact: true }).selectOption(tf);
  await page.getByRole('button', { name: 'Застосувати', exact: true }).click();
}
test('actual import → exact API → independent screen and tri-state pair', {tag: '@smoke'}, async () => {
  await test.step('late catalog refresh preserves the imported series and its selection', async () => {
    const datasetsUrl = '**/api/v2/datasets';
    const oldCatalog = await context.request.get('/api/v2/datasets');
    const {data, meta} = await oldCatalog.json();
    expect(data).toEqual([]);
    const releaseOld = Promise.withResolvers<void>();
    const oldRequested = Promise.withResolvers<void>();
    const serveOldCatalog = async (route: Route) => {
      oldRequested.resolve();
      await releaseOld.promise;
      await route.fulfill({ response: oldCatalog });
    };
    await page.route(datasetsUrl, serveOldCatalog, { times: 1 });
    const refresh = page.getByRole('button', { name: 'Оновити список', exact: true });
    try {
      await refresh.click();
      await oldRequested.promise;
      await importFile('source_spot_raw.zip');
      await expect(page.locator('.dataset[data-selected=true]')).toContainText('BTCUSDT · Spot / RAW');
      const delivered = page.waitForResponse(async response =>
        new URL(response.url()).pathname === '/api/v2/datasets' &&
        (await response.json()).meta.request_id === meta.request_id);
      releaseOld.resolve();
      expect(await (await delivered).finished()).toBeNull();
    } finally {
      releaseOld.resolve();
    }
    await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
    await expect(page.getByLabel('Dataset Spot')).toHaveValue(/^[0-9a-f-]{36}$/);
    await page.getByRole('button', { name: 'Дані', exact: true }).click();
    await expect(page.locator('.dataset[data-selected=true]')).toContainText('BTCUSDT · Spot / RAW');
  });
  await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
  const spot = page.getByTestId('market-spot'), perp = page.getByTestId('market-usd_m_perpetual');
  await expect(spot.getByTestId('exact-spot')).toContainText('0.70000000');
  await expect(perp).toContainText('Імпортуйте dataset Perpetual');
  await page.screenshot({ path: resolve(evidence, 'one-market.png'), fullPage: true });
  await importFile('source_perp_raw.zip');
  await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
  await expect(page.getByTestId('exact-usd_m_perpetual')).toContainText('-0.20000000');
  await page.getByLabel('Парне порівняння').check();
  await expect(page.getByTestId('opposite')).toContainText('так');
  await page.getByRole('button', { name: 'Наступний бар', exact: true }).click();
  await expect(page.getByTestId('opposite')).toContainText('ні');
  await page.getByRole('button', { name: 'Наступний бар', exact: true }).click();
  await expect(page.getByTestId('opposite')).toContainText('Парні метрики недоступні');
  await expect(page.getByTestId('quality-spot')).toContainText('Невідоме покриття');
  await page.getByRole('button', { name: 'Наступний бар', exact: true }).click();
  await page.getByLabel('Час Києва').check();
  await expect(page.getByTestId('utc-cursor')).toContainText('2026-11-17T00:03:00Z');
  await expect(page.getByTestId('exact-spot')).toContainText('-0.10000000');
  await expect(page.getByTestId('quality-usd_m_perpetual')).toContainText('Kyiv');
  await page.screenshot({ path: resolve(evidence, 'paired-lab.png'), fullPage: true });
  await setRange('2026-11-17T00:00', '2026-11-17T00:15', '5m');
  await expect(spot.getByTestId('quality-spot')).toContainText('Невідоме покриття');
  await expect(page.getByTestId('chart-spot')).toHaveAttribute('data-slots', '3');
});

test('MT5 files → import → the new year in the form of a hypothesis', {tag: '@smoke'}, async () => {
  const own = await context.newPage();
  try {
    await own.goto('/');
    const card = own.getByRole('region', { name: 'Хвилинні бари MT5' });
    const file = (year: number) => card.getByRole('checkbox', { name: new RegExp(`EURUSD · .*${year}`) });
    const start = card.getByRole('button', { name: 'Імпортувати', exact: true });
    await expect(card.getByLabel('Сервер MT5')).toHaveValue('MetaQuotes-Demo');
    await expect(file(2024)).toBeChecked();
    await expect(file(2025)).toBeChecked();
    await expect(file(2026)).not.toBeChecked();
    await expect(card.getByText('2026 рік відкладено для фінальної перевірки')).toBeVisible();
    await expect(card.getByText('Невідома пара')).toBeVisible();
    const years = own.getByRole('group', { name: 'Роки', exact: true });
    const openForm = async () => {
      await own.getByRole('button', { name: 'Дослідження', exact: true }).click();
      await own.getByRole('tab', { name: 'Гіпотеза' }).click();
    };
    await file(2025).uncheck();
    await start.click();
    await expect(card.getByText('Готово: імпортовано 1 файл')).toBeVisible();
    await expect(card.getByText('Додано 120 барів · збіглися з наявними: 0')).toBeVisible();
    await expect(card.getByRole('row', { name: /EURUSD MetaQuotes-Demo частково 2024$/ })).toBeVisible();
    await openForm();
    await expect(years.getByRole('button', { name: /^2024/ })).toBeVisible();
    await expect(years.getByRole('button', { name: /^2025/ })).toHaveCount(0);
    await own.getByRole('button', { name: 'Дані', exact: true }).click();
    await card.getByRole('button', { name: 'Вибрати нові' }).click();
    await expect(card.getByText('Вибрано 1 файл')).toBeVisible();
    await start.click();
    await expect(card.getByRole('row', { name: /частково 2024–2025$/ })).toBeVisible();
    await openForm();
    // The page was not reloaded: the form asks for the years again.
    await expect(years.getByRole('button', { name: /^2025/ })).toHaveAttribute('aria-pressed', 'true');
  } finally { await own.close(); }
});

test('2 × 1440 slots, resize/DPR/pan/zoom and physical CVD gaps', async ({ browser }) => {
  test.setTimeout(90000);
  await importFile('chart_spot_raw.zip');
  await importFile('chart_perp_raw.zip');
  await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
  await setRange('2026-11-18T00:00', '2026-11-19T00:00');
  await expect(page.getByTestId('chart-spot')).toHaveAttribute('data-slots', '1440');
  await expect(page.getByTestId('chart-usd_m_perpetual')).toHaveAttribute('data-slots', '1440');
  await expect(page.getByTestId('chart-usd_m_perpetual')).toHaveAttribute('data-segments', '3');
  await expect(page.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
  const storage = await context.storageState();
  const measurements: object[] = [];
  for (const width of [1440, 1024]) for (const dpr of [1, 2]) {
    const view = await browser.newContext({ storageState: storage, viewport: { width, height: 1000 }, deviceScaleFactor: dpr });
    const p = await view.newPage(); const errors: string[] = [];
    p.on('pageerror', e => errors.push(e.message));
    const started = Date.now();
    await p.goto('/');
    await p.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
    await expect(p.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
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
    const spanBeforeWheel = await canvas.locator('.chart').evaluate(el => Number((el as HTMLElement).dataset.rangeTo) - Number((el as HTMLElement).dataset.rangeFrom));
    await p.mouse.move(box.x + box.width * .5, box.y + 100);
    await p.mouse.wheel(0, -150);
    // wheel() dispatches without waiting for chart handlers; finish that gesture before dragging.
    await expect.poll(async () => {
      const left = await p.getByTestId('chart-spot').locator('.chart').getAttribute('data-range-from');
      const right = await p.getByTestId('chart-usd_m_perpetual').locator('.chart').getAttribute('data-range-from');
      const end = await p.getByTestId('chart-spot').locator('.chart').getAttribute('data-range-to');
      return left !== null && right !== null && end !== null && Number(end) - Number(left) < spanBeforeWheel - 1 && Math.abs(Number(left) - Number(right)) < .05;
    }).toBe(true);
    await p.mouse.down(); await p.mouse.move(box.x + box.width * .6, box.y + 100, { steps: 15 }); await p.mouse.up();
    await expect.poll(async () => {
      const left = await p.getByTestId('chart-spot').locator('.chart').getAttribute('data-range-from');
      const right = await p.getByTestId('chart-usd_m_perpetual').locator('.chart').getAttribute('data-range-from');
      return left !== null && right !== null ? Math.abs(Number(left) - Number(right)) : Infinity;
    }).toBeLessThan(.05);
    await p.getByLabel('Зв’язати pan/zoom').uncheck();
    await p.mouse.move(box.x + box.width * .5, box.y + 100); await p.mouse.wheel(0, 100);
    await p.getByLabel('Зв’язати pan/zoom').check();
    await p.getByRole('button', { name: 'Наступний бар', exact: true }).click();
    const cursor = await p.getByTestId('utc-cursor').innerText();
    await expect(p.getByTestId('exact-spot')).toContainText(cursor);
    await expect(p.getByTestId('exact-usd_m_perpetual')).toContainText(cursor);
    await p.setViewportSize({ width: width - 80, height: 900 });
    await expect(p.getByTestId('chart-spot')).toBeVisible();
    await expect.poll(async () => (await canvas.boundingBox())?.width).not.toBe(box.width);
    expect(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await p.screenshot({ path: resolve(evidence, `chart-${width}-dpr${dpr}.png`), fullPage: true });
    expect(errors).toEqual([]);
    measurements.push({ width, dpr, elapsed_ms: Date.now() - started, slots_per_market: 1440, errors });
    await view.close();
  }
  await setRange('2026-11-18T12:00', '2026-11-18T12:05');
  await expect(page.getByTestId('market-spot').locator('.bar-status')).toHaveText('Бар: перевірено');
  await expect(page.getByTestId('quality-usd_m_perpetual')).toContainText('Невідоме покриття');
  await page.setViewportSize({ width: 1000, height: 900 });
  const first = (await page.getByTestId('market-spot').boundingBox())!;
  const second = (await page.getByTestId('market-usd_m_perpetual').boundingBox())!;
  expect(second.y).toBeGreaterThan(first.y + first.height);
  await page.screenshot({ path: resolve(evidence, 'stacked-1000.png'), fullPage: true });
  await page.setViewportSize({ width: 1600, height: 1000 });
  writeFileSync(resolve(evidence, 'chart-smoke.json'), JSON.stringify({ input: 'synthetic-chart-v1', measurements,
    scope: 'functional smoke; not DEV-17A performance qualification' }, null, 2) + '\n');
});

test('UI-R01 approved viewports, exact copy, keyboard, range identity and state presentation', async ({ browser }) => {
  test.setTimeout(90000);
  await page.getByLabel('Час Києва').uncheck();
  await setRange('2026-11-18T11:50', '2026-11-18T12:20');
  await expect(page.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
  const queryURL = page.url(), storage = await context.storageState();
  const measurements: object[] = [];
  for (const width of [1440, 1280, 1024]) for (const dpr of [1, 2]) {
    const view = await browser.newContext({ storageState: storage, viewport: { width, height: 900 }, deviceScaleFactor: dpr, reducedMotion: 'reduce' });
    const p = await view.newPage(), errors: string[] = [];
    p.on('pageerror', e => errors.push(e.message));
    try {
      await p.goto(queryURL);
      await expect(p.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
      await expect(p.getByTestId('chart-usd_m_perpetual')).toHaveAttribute('data-slots', '30');
      await expect(p.getByTestId('coverage-usd_m_perpetual')).toContainText('29/30');
      await expect(p.getByTestId('market-usd_m_perpetual').locator('.bar-status')).toHaveText('Бар: перевірено');
      await expect(p.locator('.exact-details[open]')).toHaveCount(0);
      const left = (await p.getByTestId('chart-spot').boundingBox())!, right = (await p.getByTestId('chart-usd_m_perpetual').boundingBox())!;
      expect(Math.abs(left.y - right.y)).toBeLessThan(1);
      expect(right.x).toBeGreaterThanOrEqual(left.x + left.width);
      expect(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const panes = await p.getByTestId('chart-spot').locator('.chart table tr').count();
      expect(panes).toBeGreaterThanOrEqual(4);
      await p.mouse.move(0, 0);
      await p.screenshot({ path: resolve(evidence, `ui-r02-inspector-${width}-dpr${dpr}.png`), fullPage: true });
      const spot = p.getByTestId('market-spot');
      await p.locator('.lab').focus();
      for (let slot = 0; slot < 10; slot++) await p.keyboard.press('ArrowRight');
      await expect(p.getByTestId('utc-cursor')).toHaveText('2026-11-18T12:00:00Z');
      await expect(spot.locator('.bar-status')).toHaveText('Бар: перевірено');
      await expect(p.getByTestId('quality-usd_m_perpetual')).toContainText('CVD розірвано');
      await expect(p.getByTestId('opposite')).toContainText('недоступні');
      const perpChart = p.getByTestId('chart-usd_m_perpetual');
      await expect(perpChart).toHaveAttribute('data-segments', '2');
      await expect.poll(async () => {
        const gap = await perpChart.getByTestId('gap').boundingBox();
        const marker = await perpChart.locator('.time-cursor').boundingBox();
        return gap && marker ? Math.abs(gap.x + gap.width / 2 - marker.x) : Infinity;
      }).toBeLessThan(2);
      if (dpr === 1 && width !== 1280) {
        await p.locator('.lab').evaluate(el => { (el as HTMLElement).blur(); scrollTo(0, 0); });
        await p.mouse.move(0, 0);
        await p.screenshot({ path: resolve(evidence, `ux-v2-03-inspector-${width}.png`), fullPage: true });
        await p.locator('.lab').focus();
      }
      for (let slot = 0; slot < 10; slot++) await p.keyboard.press('ArrowLeft');
      await expect(p.getByTestId('utc-cursor')).toHaveText('2026-11-18T11:50:00Z');
      const details = p.getByTestId('market-spot').locator('.exact-details > summary');
      await details.focus(); await p.keyboard.press('Enter');
      await expect(p.getByTestId('exact-spot')).toBeVisible();
      expect(await details.evaluate(el => getComputedStyle(el).outlineWidth)).toBe('2px');
      await p.getByTestId('market-spot').getByRole('button', { name: 'Копіювати exact' }).focus();
      await view.grantPermissions(['clipboard-read', 'clipboard-write']);
      await p.keyboard.press('Enter');
      const copied = JSON.parse(await p.evaluate(() => navigator.clipboard.readText()));
      expect(copied.market).toBe('spot'); expect(copied.volume_base).toBe('0.00100000');
      const cursor = p.getByTestId('utc-cursor'), before = await cursor.innerText();
      await p.getByLabel('Від UTC', { exact: true }).focus(); await p.keyboard.press('ArrowRight');
      await expect(cursor).toHaveText(before);
      await p.getByLabel('TF', { exact: true }).focus(); await p.keyboard.press('ArrowRight');
      await expect(cursor).toHaveText(before);
      await p.locator('.lab').focus(); await p.keyboard.press('ArrowRight');
      await expect(cursor).toContainText('2026-11-18T11:51:00Z');
      await p.keyboard.press('ArrowLeft'); await expect(cursor).toHaveText(before);
      await p.getByTestId('market-spot').locator('.numeric-table > summary').focus(); await p.keyboard.press('Enter');
      await expect(p.getByTestId('market-spot').locator('.numeric-table').getByRole('table')).toBeVisible();
      const identity = new URL(p.url()).search;
      await p.getByLabel('Час Києва').check();
      expect(new URL(p.url()).search).toBe(identity);
      await p.screenshot({ path: resolve(evidence, `ui-r02-expanded-${width}-dpr${dpr}.png`), fullPage: true });
      await p.getByRole('button', { name: 'Дані', exact: true }).click();
      await expect(p.locator('.dataset')).toHaveCount(2);
      await expect(p.locator('.dataset[data-selected=true]')).toHaveCount(2);
      expect(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      const sections = await p.locator('#datasets-title, #import-title').evaluateAll(nodes => nodes.map(n => n.id));
      expect(sections).toEqual(['datasets-title', 'import-title']);
      await p.screenshot({ path: resolve(evidence, `ui-r02-data-${width}-dpr${dpr}.png`), fullPage: true });
      await p.locator('.dataset').first().getByRole('button', { name: 'Відкрити графік →' }).click();
      await expect(p.getByTestId('chart-spot')).toBeVisible();
      await expect(p.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
      expect(new URL(p.url()).search).toBe(identity);
      await p.reload();
      await expect(p.getByTestId('chart-spot')).toBeVisible();
      await expect(p.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
      expect(new URL(p.url()).search).toBe(identity);
      expect(errors).toEqual([]);
      measurements.push({ width, dpr, no_horizontal_overflow: true, keyboard_copy: true, query_identity: true, errors });
    } finally { await view.close(); }
  }
  await setRange('2026-11-17T00:03', '2026-11-17T00:05');
  await expect(page.getByTestId('quality-usd_m_perpetual')).toContainText('Volume = 0');
  await expect(page.getByTestId('exact-usd_m_perpetual')).toContainText('0.00000000');
  await page.screenshot({ path: resolve(evidence, 'ui-1-zero.png'), fullPage: true });
  await setRange('2026-11-18T18:19', '2026-11-18T18:22');
  await expect(page.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
  await page.getByRole('button', { name: 'Наступний бар' }).click();
  await expect(page.getByTestId('quality-usd_m_perpetual')).toContainText('Виключено дослідницькою маскою');
  await expect(page.getByTestId('market-usd_m_perpetual').locator('.quality-summary')).toContainText('Недоступні 1');
  await expect(page.getByTestId('opposite')).toContainText('Парні метрики недоступні');
  await expect(page.getByTestId('market-spot').locator('.bar-status')).toHaveText('Бар: перевірено');
  await page.screenshot({ path: resolve(evidence, 'ui-1-excluded.png'), fullPage: true });
  const selectedPerp = await page.getByLabel('Dataset Perpetual').inputValue();
  const selectedPerpV2 = await selectedV2('Perpetual');
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    if (!route.request().url().includes('/' + selectedPerpV2 + '/bars')) return route.continue();
    const response = await context.request.get(route.request().url()), body = await response.json();
    body.data[1].quality_reasons = ['unknown', 'excluded']; body.data[1].unavailable_reason = 'unknown,excluded';
    await route.fulfill({ status: response.status(), contentType: 'application/json', body: JSON.stringify(body) });
  });
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  await page.getByRole('button', { name: 'Наступний бар' }).click();
  await expect(page.getByTestId('quality-usd_m_perpetual')).toContainText('Також невідоме покриття');
  await expect(page.getByTestId('market-usd_m_perpetual').locator('.quality-summary')).toContainText('Недоступні 1 · невідомі 1 · виключені 1');
  await expect(page.getByTestId('market-usd_m_perpetual').locator('.bar-status')).toHaveText('Бар: виключено');
  await page.screenshot({ path: resolve(evidence, 'ui-1-excluded-unknown.png'), fullPage: true });
  await page.unrouteAll({ behavior: 'wait' });
  await page.getByLabel('Dataset Perpetual').selectOption('');
  await expect(page.getByTestId('market-usd_m_perpetual')).toContainText('Виберіть серію для цього ринку');
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await page.getByLabel('Dataset Perpetual').selectOption(selectedPerp);
  await expect(page.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
  writeFileSync(resolve(evidence, 'ui-1-acceptance.json'), JSON.stringify({ input: 'disposable synthetic fixtures; actual import and built loopback app', measurements, scope: 'UI acceptance; full-day performance, restore, utility and release gates remain open' }, null, 2) + '\n');
});

test('UI-1 import lifecycle keeps cancel and retry tied to worker state and cause', async () => {
  await page.getByRole('button', { name: 'Дані', exact: true }).click();
  let job = { job_id: '00000000-0000-4000-8000-000000000002', state: 'queued', phase: 'queued', progress_rows: '42', error_code: null as string | null, revision_id: null as string | null, cancellation_requested: false };
  const fulfillJob = (route: import('@playwright/test').Route) => route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({ data: job }) });
  await page.route('**/api/v1/imports', fulfillJob);
  await page.route('**/api/v1/jobs/*', fulfillJob);
  await page.route('**/api/v1/jobs/*/cancel', route => { job = { ...job, cancellation_requested: true }; return fulfillJob(route); });
  const start = () => page.getByRole('button', { name: 'Імпортувати Spot raw' }).first().click();
  try {
    await start(); await expect(page.locator('.job h3')).toContainText('У черзі');
    job = { ...job, state: 'running', phase: 'running' };
    await expect(page.locator('.job h3')).toContainText('Нормалізація');
    await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
    job = { ...job, state: 'validating', phase: 'validating' };
    // Polling continues while Data is hidden; navigation neither cancels nor restarts this job.
    await expect(page.locator('.job h3')).toContainText('Перевірка й агрегація');
    await page.getByRole('button', { name: 'Дослідження', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Дослідження', exact: true })).toBeVisible();
    await expect(page.locator('.job h3')).toContainText('Перевірка й агрегація');
    await page.getByRole('button', { name: 'Дані', exact: true }).click();
    await page.getByRole('button', { name: 'Скасувати імпорт' }).click();
    await expect(page.locator('.job')).toContainText('Скасування запитано');
    await expect(page.getByRole('button', { name: 'Скасувати імпорт' })).toBeDisabled();
    await expect(page.getByRole('button', { name: 'Імпортувати Spot raw' }).first()).toBeDisabled();
    await page.screenshot({ path: resolve(evidence, 'ui-1-import-cancel-requested.png'), fullPage: true });
    job = { ...job, state: 'cancelled', phase: 'cancelled', error_code: 'cancelled' };
    await expect(page.locator('.job h3')).toContainText('Скасовано');
    await expect(page.getByRole('button', { name: 'Нова спроба' })).toBeEnabled();
    job = { ...job, job_id: '00000000-0000-4000-8000-000000000003', state: 'validating', phase: 'validating', error_code: null, cancellation_requested: false };
    await page.getByRole('button', { name: 'Нова спроба' }).click();
    await expect(page.locator('.job h3')).toContainText('Перевірка й агрегація');
    job = { ...job, state: 'committing', phase: 'committing' };
    await expect(page.locator('.job h3')).toContainText('Фіксація snapshot');
    await expect(page.getByRole('button', { name: 'Скасувати імпорт' })).toBeDisabled();
    await expect(page.getByRole('button', { name: 'Імпортувати Spot raw' }).first()).toBeDisabled();
    await page.screenshot({ path: resolve(evidence, 'ui-1-import-committing.png'), fullPage: true });
    job = { ...job, state: 'interrupted', phase: 'interrupted', error_code: 'process_interrupted' };
    await expect(page.locator('.job h3')).toContainText('Перервано');
    await expect(page.locator('.job').getByRole('alert')).toContainText('Попередній процес імпорту перервано');
    await expect(page.locator('.job').getByRole('alert')).toContainText('process_interrupted');
    await expect(page.getByRole('button', { name: 'Нова спроба' })).toBeEnabled();
    job = { ...job, job_id: '00000000-0000-4000-8000-000000000004', state: 'queued', phase: 'queued', error_code: null };
    await page.getByRole('button', { name: 'Нова спроба' }).click();
    await expect(page.locator('.job')).toContainText('Job 00000000-0000-4000-8000-000000000004');
    await expect(page.locator('.job h3')).toContainText('У черзі');
    job = { ...job, state: 'failed', phase: 'failed', error_code: 'identity_conflict' };
    await expect(page.locator('.job h3')).toContainText('Імпорт не виконано');
    for (const code of ['identity_conflict', 'validation_failed', 'disk_free_floor']) {
      job = { ...job, state: 'failed', phase: 'failed', error_code: code };
      await start();
      await expect(page.locator('.job').getByRole('alert')).toContainText(code);
      await expect(page.getByRole('button', { name: 'Нова спроба' })).toHaveCount(code === 'disk_free_floor' ? 1 : 0);
      await expect(page.locator('.dataset')).toHaveCount(2);
    }
    await page.screenshot({ path: resolve(evidence, 'ui-1-import-disk-error.png'), fullPage: true });
  } finally { await page.unrouteAll({ behavior: 'wait' }); }
  await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
});

test('UI-1 interrupted retry blocks duplicate POST and preserves key after a lost response', async () => {
  await page.getByRole('button', { name: 'Дані', exact: true }).click();
  const interruptedId = '00000000-0000-4000-8000-000000000005';
  const imported: { key: string; jobId: string }[] = [];
  let release!: () => void, initialKey = '', importPosts = 0;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/v1/imports', async route => {
    const postNumber = ++importPosts;
    if (postNumber === 1) { initialKey = route.request().headers()['idempotency-key']; return route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({ data: {
      job_id: interruptedId, state: 'interrupted', phase: 'interrupted', progress_rows: '42', error_code: 'process_interrupted', revision_id: null, cancellation_requested: false,
    } }) }); }
    const response = await route.fetch(), body = await response.json();
    expect(response.status()).toBe(202);
    imported.push({ key: route.request().headers()['idempotency-key'], jobId: body.data.job_id });
    if (postNumber === 2) {
      await gate;
      // The real backend accepted this job; only its response is lost.
      return route.abort('failed');
    }
    await route.fulfill({ response });
  });
  try {
    await page.getByRole('button', { name: 'Імпортувати Spot raw' }).first().click();
    await expect(page.locator('.job').getByRole('alert')).toContainText('process_interrupted');
    const retry = page.getByRole('button', { name: 'Нова спроба', exact: true });
    await expect(retry).toBeEnabled();
    await retry.evaluate(el => { (el as HTMLButtonElement).click(); (el as HTMLButtonElement).click(); });
    await expect.poll(() => imported.length).toBe(1);
    await expect(retry).toBeDisabled();
    await retry.dispatchEvent('click'); await page.keyboard.press('Enter');
    await expect(page.getByRole('button', { name: 'Імпортувати Spot raw' }).first()).toBeDisabled();
    expect(importPosts).toBe(2); expect(imported).toHaveLength(1);
    expect(imported[0].key).toMatch(/^[0-9a-f-]{36}$/);
    expect(imported[0].key).not.toBe(initialKey);
    expect(imported[0].jobId).not.toBe(interruptedId);
    release();
    await expect(page.getByRole('alert').filter({ hasText: 'Помилка з’єднання' })).toBeVisible();
    await expect(retry).toBeEnabled();
    expect(importPosts).toBe(2);
    await retry.click();
    await expect(page.locator('.job h3')).toContainText('Імпорт завершено', { timeout: 15000 });
    expect(importPosts).toBe(3); expect(imported).toHaveLength(2);
    expect(imported[1]).toEqual(imported[0]);
    await expect(page.locator('.job')).toContainText('Job ' + imported[0].jobId);
    await expect(page.locator('.dataset')).toHaveCount(2);
    await expect(page.getByRole('button', { name: 'Нова спроба' })).toHaveCount(0);
    writeFileSync(resolve(evidence, 'import-recovery.json'), JSON.stringify({ actual_backend: true,
      pending_post_count: 1, total_import_posts: importPosts, new_key_for_terminal_job: imported[0].key !== initialKey,
      transport_retry_same_key: imported[0].key === imported[1].key,
      transport_retry_same_job: imported[0].jobId === imported[1].jobId,
      new_job_after_interruption: imported[0].jobId !== interruptedId, final_state: 'succeeded' }, null, 2) + '\n');
  } finally { release(); await page.unrouteAll({ behavior: 'wait' }); }
  await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Повторити запит' })).toBeEnabled();
});

test('v2 catalog availability and incompatible feed selection keep standalone panels', async () => {
  await importFile('source_perp_agg.zip');
  const catalog = page.getByText('Каталог інструментів · доступність для графіків', { exact: true });
  await catalog.click();
  await expect(page.getByText('ETHUSDT · spot · Серію для графіків ще не імпортовано', { exact: false })).toBeVisible();
  await expect(page.getByText('EURUSD · forex · Серію для графіків ще не імпортовано', { exact: false })).toContainText('Обсяг виконань, Delta та CVD недоступні');
  await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
  await setRange('2026-11-17T00:00', '2026-11-17T00:05');
  await expect(page.locator('.pair-card').getByRole('alert')).toContainText('Несумісні');
  await expect(page.getByTestId('exact-spot')).toContainText('0.70000000');
  await expect(page.getByTestId('exact-usd_m_perpetual')).toContainText('Повідомлення (AGG): 1');
  await expect(page.getByTestId('opposite')).toHaveCount(0);
  const response = await context.request.get('/api/v2/datasets'), body = await response.json();
  const raw = body.data.find((s: {identity: {instrument: {market: string}; feed: string}}) => s.identity.instrument.market === 'usd_m_perpetual' && s.identity.feed === 'raw');
  await page.getByLabel('Dataset Perpetual').selectOption(raw.legacy.series_id);
  await expect(page.getByTestId('opposite')).toContainText('так');
  expect([...readPaths].some(p => p === '/api/v2/instruments')).toBe(true);
  expect([...readPaths].some(p => p === '/api/v2/datasets')).toBe(true);
  expect([...readPaths].some(p => p.endsWith('/bars') && p.startsWith('/api/v2/'))).toBe(true);
  expect(readPaths.has('/api/v2/pairs')).toBe(true);
  expect([...readPaths].filter(p => p.startsWith('/api/v1/'))).toEqual([]);
  writeFileSync(resolve(evidence, 'piv-01-pr02-client-workflow.json'), JSON.stringify({ read_paths: [...readPaths], legacy_read_requests: 0, incompatible_feed_blocked: true, independent_panels: true }, null, 2) + '\n');
});

test('UI-R01 history, mounted context, session boundary and offline Paper shell', async ({ browser }) => {
  const view = await browser.newContext({ storageState: await context.storageState(), viewport: { width: 1280, height: 900 }, reducedMotion: 'reduce' });
  const p = await view.newPage();
  const external: string[] = [], secrets: string[] = [], reads: string[] = [];
  let releaseSession = () => {};
  let releaseSelection = () => {};
  p.on('request', request => {
    const url = new URL(request.url());
    if (url.origin !== 'http://127.0.0.1:8765') external.push(url.origin);
    if (url.hash || url.searchParams.has('token')) secrets.push('secret in request URL');
    if (url.pathname.endsWith('/bars') || url.pathname.endsWith('/pairs')) reads.push(url.pathname);
  });
  try {
    await p.goto('/?view=lab&from_us=1794873600000000&to_us=1794873900000000&tf=1m');
    await expect(p.getByTestId('chart-spot')).toBeVisible();
    await expect(p.locator('.lab')).toHaveAttribute('data-loading', 'false');
    await p.locator('.lab').focus(); await p.keyboard.press('ArrowRight');
    const cursor = await p.getByTestId('utc-cursor').innerText();
    const spot = await p.getByLabel('Dataset Spot').inputValue();
    const readCount = reads.length;
    await p.getByTestId('chart-spot').evaluate(el => el.setAttribute('data-retained', 'yes'));
    const from = await p.getByTestId('chart-spot').locator('.chart').getAttribute('data-range-from');
    const to = await p.getByTestId('chart-spot').locator('.chart').getAttribute('data-range-to');
    await p.getByRole('button', { name: 'Дослідження', exact: true }).click();
    await expect(p.getByRole('heading', { name: 'Дослідження', exact: true })).toBeVisible();
    await p.goBack();
    await expect(p.getByTestId('chart-spot')).toBeVisible();
    await expect(p.getByTestId('chart-spot').locator('.chart')).toHaveAttribute('data-range-from', from!);
    await expect(p.getByTestId('chart-spot').locator('.chart')).toHaveAttribute('data-range-to', to!);
    await expect(p.getByTestId('utc-cursor')).toHaveText(cursor);
    await p.getByRole('button', { name: 'Дані', exact: true }).click();
    const dataURL = p.url();
    await p.goBack();
    await expect(p.getByTestId('chart-spot')).toBeVisible();
    await expect(p.getByTestId('utc-cursor')).toHaveText(cursor);
    await expect(p.getByTestId('chart-spot')).toHaveAttribute('data-retained', 'yes');
    await p.goForward();
    expect(p.url()).toBe(dataURL);
    await expect(p.getByRole('heading', { name: 'Локальний імпорт' })).toBeVisible();
    await p.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
    await expect(p.getByTestId('utc-cursor')).toHaveText(cursor);
    await expect(p.getByLabel('Dataset Spot')).toHaveValue(spot);
    expect(reads.length).toBe(readCount);
    // Healthy reload must follow the new selection's actual request, not abort it.
    // Hold a real backend response to make the formerly racy ordering deterministic.
    let selectionRequested!: () => void;
    const requested = new Promise<void>(resolve => { selectionRequested = resolve; });
    const selectionGate = new Promise<void>(resolve => { releaseSelection = resolve; });
    await p.route('**/api/v2/datasets/*/bars?**', async route => {
      selectionRequested();
      await selectionGate;
      await route.continue();
    });
    const selectionResponse = p.waitForResponse(response => {
      const url = new URL(response.url());
      return url.pathname.endsWith('/bars') && url.searchParams.get('from_us') === '1794873600000000'
        && url.searchParams.get('to_us') === '1794873900000000';
    });
    await p.getByLabel('Dataset Perpetual').selectOption('');
    await requested;
    await expect(p.getByLabel('Dataset Perpetual')).toHaveValue('');
    await expect(p.locator('.lab')).toHaveAttribute('data-loading', 'true');
    expect(new URL(p.url()).searchParams.get('perp')).toBe('');
    releaseSelection();
    const response = await selectionResponse;
    expect(response.status()).toBe(200);
    await response.finished();
    await expect(p.locator('.lab')).toHaveAttribute('data-loading', 'false');
    await expect(p.getByTestId('chart-spot')).toBeVisible();
    await expect(p.getByLabel('Dataset Spot')).toHaveValue(spot);
    await expect(p.getByTestId('chart-usd_m_perpetual')).toHaveCount(0);
    // Client completion/abort alone does not prove native worker release.
    await expect.poll(async () => {
      const diagnostics = await view.request.get('/api/v1/diagnostics');
      expect(diagnostics.status()).toBe(200);
      return (await diagnostics.json()).data.heavy_busy;
    }).toBe(false);
    const settledURL = p.url();
    await p.unrouteAll({ behavior: 'wait' });
    await p.reload();
    await expect(p.getByLabel('Dataset Perpetual')).toHaveValue('');
    await expect(p.getByTestId('chart-spot')).toBeVisible();
    await expect(p.getByLabel('TF', { exact: true })).toHaveValue('1m');
    expect(p.url()).toBe(settledURL);
    writeFileSync(resolve(evidence, 'healthy-reload-boundary.json'), JSON.stringify({
      actual_backend: true, controlled_selection_request: true, response_status: response.status(),
      selected_spot: spot, empty_perpetual: true, settled_loading: false, heavy_busy_before_reload: false,
      url_preserved_after_reload: p.url() === settledURL,
    }, null, 2) + '\n');
    await p.keyboard.press('Tab');
    await p.locator('.skip-link').focus();
    await expect(p.locator('.skip-link')).toBeVisible();
    await p.keyboard.press('Enter');
    await expect(p.locator('#workspace')).toBeFocused();
    expect(await p.evaluate(() => getComputedStyle(document.documentElement).colorScheme)).toBe('light');
    expect(await p.evaluate(() => document.fonts.status)).toBe('loaded');
    expect(external).toEqual([]); expect(secrets).toEqual([]);
    await p.goto('/?view=journal&spot=../../private&perp=spot-id&tf=1s');
    await expect(p.getByRole('heading', { name: 'Локальний імпорт' })).toBeVisible();
    await expect(p.getByRole('navigation').getByRole('button')).toHaveCount(3);
    await view.clearCookies();
    const gate = new Promise<void>(resolve => { releaseSession = resolve; });
    await p.route('**/api/v1/session/bootstrap', async route => { await gate; await route.continue(); });
    await p.goto('/?view=inspector#token=invalid-fixture-token');
    await expect(p.getByText('Відкриття локальної сесії…', { exact: true })).toBeVisible();
    expect(new URL(p.url()).hash).toBe('');
    await p.screenshot({ path: resolve(evidence, 'paper-session-loading.png'), fullPage: true });
    releaseSession();
    await expect(p.getByRole('heading', { name: 'Потрібна локальна сесія' })).toBeVisible();
    await expect(p.getByRole('alert')).toContainText('Bootstrap-посилання некоректне');
    await expect(p.getByRole('navigation')).toHaveCount(0);
    await p.screenshot({ path: resolve(evidence, 'paper-session-locked.png'), fullPage: true });
    writeFileSync(resolve(evidence, 'paper-navigation.json'), JSON.stringify({ fixture: 'synthetic-chart-v1', legacy_alias: true, history_back_forward: true, retained_chart_and_cursor: true, explicit_unselected_reload: true, skip_link: true, light_theme: true, offline_system_fonts: true, external_requests: external, secret_request_urls: secrets }, null, 2) + '\n');
  } finally { releaseSelection(); releaseSession(); await view.close(); }
});

test('unknown, busy, failed panel, stale response and reload recovery', async () => {
  test.setTimeout(60000);
  const perpId = await selectedV2('Perpetual');
  let busy = true;
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    if (busy && route.request().url().includes('/' + perpId + '/bars')) {
      busy = false;
      await route.fulfill({ status: 429, contentType: 'application/json', headers: { 'Retry-After': '2' }, body: JSON.stringify({ error: { code: 'capacity_busy' } }) });
    } else await route.continue();
  });
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.getByTestId('market-usd_m_perpetual').getByRole('alert')).toContainText('Сервер зайнятий, повторіть через 2 с.');
  await expect(page.getByRole('button', { name: 'Повторити запит' })).toBeDisabled();
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await readabilityEvidence(page, 'market-charts-busy');
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.getByTestId('chart-usd_m_perpetual')).toBeVisible();
  await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  // A held transport must hide every old metric until the new response arrives.
  let releaseLoading!: () => void, requestedLoading!: () => void, heldLoading = false;
  const loadingGate = new Promise<void>(resolve => { releaseLoading = resolve; });
  const loadingRequested = new Promise<void>(resolve => { requestedLoading = resolve; });
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    if (!heldLoading) { heldLoading = true; requestedLoading(); await loadingGate; }
    await route.continue();
  });
  try {
    await page.getByRole('button', { name: 'Повторити запит' }).click(); await loadingRequested;
    await expect(page.getByTestId('market-spot').getByRole('status')).toContainText('Метрики з’являться після відповіді');
    await expect(page.getByTestId('exact-spot')).toHaveCount(0);
    await expect(page.getByTestId('opposite')).toHaveCount(0);
    await page.screenshot({ path: resolve(evidence, 'ui-1-loading.png'), fullPage: true });
  } finally { releaseLoading(); }
  await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  await page.unrouteAll({ behavior: 'wait' });
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    if (route.request().url().includes('/' + perpId + '/bars')) await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ error: { code: 'internal_error' } }) });
    else await route.continue();
  });
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  const failedMarket = page.getByTestId('market-usd_m_perpetual');
  await expect(failedMarket.getByRole('alert')).toContainText('Операція не виконана.');
  await failedMarket.getByText('Технічні деталі', {exact: true}).click();
  await expect(failedMarket.locator('details[open] code')).toHaveText('internal_error');
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  await page.screenshot({ path: resolve(evidence, 'ui-1-request-error.png'), fullPage: true });
  await page.unrouteAll();
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    if (route.request().url().includes('/' + perpId + '/bars')) await route.fulfill({ status: 422, contentType: 'application/json', body: JSON.stringify({ error: { code: 'numeric_out_of_domain' } }) });
    else await route.continue();
  });
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.getByTestId('market-usd_m_perpetual').getByRole('alert')).toContainText('числова помилка');
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  await page.screenshot({ path: resolve(evidence, 'ui-1-numeric-422.png'), fullPage: true });
  await page.unrouteAll();
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    if (route.request().url().includes('/' + perpId + '/bars')) {
      await route.fulfill({ status: 410, contentType: 'application/json', body: JSON.stringify({ error: { code: 'revision_unavailable' } }) });
    } else await route.continue();
  });
  await page.getByRole('button', { name: 'Повторити запит' }).click();
  await expect(page.getByTestId('market-usd_m_perpetual').getByRole('alert')).toContainText('Повторний імпорт у цей store не відновлює');
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  await page.unrouteAll();
  await page.reload();
  await page.getByRole('button', { name: 'Графіки ринку', exact: true }).click();
  await expect(page.getByTestId('chart-spot')).toBeVisible();
  await expect(page.getByTestId('chart-usd_m_perpetual')).toBeVisible();
  // Deliver a complete old response after a newer query; it must not replace selection/metrics.
  const spotId = await selectedV2('Spot');
  let delayed = false, releaseOld!: () => void, requested!: () => void;
  let oldDelivered!: () => void;
  const delivered = new Promise<void>(resolve => { oldDelivered = resolve; });
  const oldGate = new Promise<void>(resolve => { releaseOld = resolve; });
  const requestGate = new Promise<void>(resolve => { requested = resolve; });
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    const url = route.request().url();
    if (!delayed && url.includes('/' + spotId + '/bars') && url.includes('from_us=1794873600000000')) {
      delayed = true;
      const response = await context.request.get(url), body = await response.body(); requested();
      await oldGate;
      await route.fulfill({ status: 200, contentType: 'application/json', body }).catch(() => {});
      oldDelivered();
    } else await route.continue();
  });
  await setRange('2026-11-17T00:00', '2026-11-17T00:05');
  await requestGate;
  await setRange('2026-11-17T00:03', '2026-11-17T00:06', '1m', true);
  await expect(page.getByTestId('exact-spot')).toContainText('2026-11-17T00:03:00Z');
  releaseOld();
  await delivered;
  await expect(page.getByTestId('exact-spot')).toContainText('-0.10000000');
  await expect(page.getByTestId('utc-cursor')).toContainText('2026-11-17T00:03:00Z');
  await page.unrouteAll({ behavior: 'wait' });
  await expect(page.locator('.lab')).toHaveAttribute('data-loading', 'false');
  await expect.poll(async () => {
    const diagnostics = await context.request.get('/api/v1/diagnostics');
    expect(diagnostics.status()).toBe(200);
    return (await diagnostics.json()).data.heavy_busy;
  }).toBe(false);
  await page.reload();
  await expect(page.getByTestId('utc-cursor')).toContainText('2026-11-17T00:03:00Z');
  await expect(page.getByTestId('exact-spot')).toContainText('-0.10000000');
  await setRange('2026-11-17T00:01', '2026-11-17T00:05', '5m');
  await expect(page.getByRole('alert')).toContainText('на межах TF');
  await page.route('**/api/v2/datasets/*/bars?**', async route => {
    const response = await context.request.get(route.request().url());
    const body = await response.json();
    if (route.request().url().includes('/' + spotId + '/bars')) {
      Object.assign(body.data[0], { open: '1000000000.00000002', high: '1000000001.00000000',
        low: '999999999.00000000', close: '1000000000.00000001', quote_volume: '9999999999999999999999.9999999999999999' });
    }
    await route.fulfill({ status: response.status(), contentType: 'application/json', body: JSON.stringify(body) });
  });
  await setRange('2026-11-17T00:03', '2026-11-17T00:05');
  await expect(page.getByTestId('market-spot').getByRole('status')).toContainText('точність координат');
  await expect(page.getByTestId('exact-spot')).toContainText('1000000000.00000002');
  await page.getByTestId('market-spot').locator('.exact-details > summary').focus(); await page.keyboard.press('Enter');
  await expect(page.getByTestId('exact-spot')).toBeVisible();
  await expect(page.getByTestId('exact-spot')).toContainText('9999999999999999999999.9999999999999999');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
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
