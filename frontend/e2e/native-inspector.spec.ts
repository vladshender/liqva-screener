import { expect, test, type Page, type Route } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { NativeBars } from '../src/api/nativeBars';
import { readabilityEvidence } from './readabilityEvidence';
import { openChartData } from './menu';

// Captured from authenticated 01A routes against tiny synthetic Stores.
const fixture = JSON.parse(readFileSync(resolve('src/api/nativeBars.fixture.json'), 'utf8'));
const catalog = JSON.parse(readFileSync(resolve('e2e/native-catalog.fixture.json'), 'utf8'));
const sync = JSON.parse(readFileSync(resolve('src/api/sync.fixture.json'), 'utf8'));
const pinned = fixture.pin.data.dataset, active = fixture.datasets.data.items[0];
const pathname = (d: typeof pinned) => `/api/v2/native/datasets/${d.manifest.series_id}/revisions/${d.manifest.revision_id}`;
const json = (route: Route, value: unknown, status = 200, headers?: Record<string, string>) =>
  route.fulfill({ status, json: value, headers });

async function setup(page: Page, onBars?: (route: Route, url: URL) => Promise<void>) {
  const reads = { legacy: 0, native: [] as URL[] };
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url()), path = url.pathname;
    switch (path) {
      case '/api/v1/health': return json(route, { status: 'ok' });
      case '/api/v1/session': return json(route, { data: { csrf_token: 'x'.repeat(32), mode: 'historical_research' } });
      case '/api/v1/source-files': return json(route, { data: [] });
      case '/api/v2/sync/config': return json(route, sync.unconfigured);
      case '/api/v2/instruments': return json(route, catalog);
      case '/api/v2/datasets': return json(route, fixture.legacy);
      case '/api/v2/native/status': return json(route, fixture.status);
      case '/api/v2/native/datasets': return json(route, fixture.datasets);
      case '/api/v2/native/pins': return json(route, fixture.pins);
      case '/api/v2/native/pins/' + fixture.pin.data.pin.pin_id: return json(route, fixture.pin);
      case pathname(pinned): return json(route, { data: pinned, meta: fixture.status.meta });
      case pathname(active): return json(route, { data: active, meta: fixture.status.meta });
      case pathname(active) + '/bars':
      case pathname(pinned) + '/bars':
        reads.native.push(url);
        return onBars ? onBars(route, url) : json(route, responseFor(url));
      default:
        if (path.endsWith('/bars') || path === '/api/v2/pairs') {
          reads.legacy++;
          return json(route, { error: { code: 'query_cancelled' } }, 409);
        }
        return json(route, { error: { code: 'revision_unavailable' } }, 410);
    }
  });
  return reads;
}

function responseFor(url: URL): NativeBars {
  if (url.searchParams.get('tf') === '5m') return fixture.empty;
  return url.pathname === pathname(active) + '/bars' ? fixture.unknown : fixture.bars;
}

async function openPin(page: Page) {
  await page.getByText('Збережені версії (pins)', { exact: true }).click();
  await page.getByRole('button', { name: 'Деталі pin' }).click();
  await page.getByRole('button', { name: 'Відкрити графік', exact: true }).click();
}

async function emptyWindow(page: Page) {
  await page.getByLabel('Від UTC', { exact: true }).fill('2025-01-01T00:01');
  await page.getByLabel('До UTC (не включно)').fill('2025-01-01T00:02');
  await page.getByLabel('TF').selectOption('5m');
  await page.getByRole('button', { name: 'Застосувати', exact: true }).click();
}

async function fits(page: Page) {
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(page.viewportSize()!.width);
  const chart = await page.getByTestId('chart-spot').boundingBox();
  expect(chart).not.toBeNull();
  expect(chart!.x).toBeGreaterThanOrEqual(0);
  expect(chart!.x + chart!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test('1440 · old pin, exact native data, mouse/keyboard and URL history', {tag: '@smoke'}, async ({ page, context }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  const reads = await setup(page);
  await page.goto('/?view=inspector');
  await expect(page.getByTestId('market-spot')).toBeVisible();
  await expect.poll(() => reads.legacy).toBe(1);
  const legacyPair = page.getByRole('checkbox', { name: 'Парне порівняння' });
  await legacyPair.uncheck();
  await expect.poll(() => reads.legacy).toBe(2);
  await openChartData(page);
  await openPin(page);
  const native = page.getByTestId('native-market');
  const chart = page.getByTestId('chart-spot');
  await expect(chart).toHaveAttribute('data-segments', '3');
  expect(reads.legacy).toBe(2);
  expect(reads.native[0].pathname).toBe(pathname(pinned) + '/bars');
  expect(reads.native[0].searchParams.get('as_of_us')).toBe(reads.native[0].searchParams.get('to_us'));
  await expect(page.getByTestId('market-spot')).toHaveCount(0);
  await fits(page);

  await page.locator('.numeric-table summary').click();
  await page.getByRole('button', { name: '2025-01-01T00:00:00Z', exact: true }).click();
  await page.locator('.numeric-table summary').click();
  await page.mouse.move(1, 1);
  await expect(page.getByTestId('utc-cursor')).toHaveText('2025-01-01T00:00:00Z');
  await native.focus();
  await page.keyboard.press('ArrowRight');
  await expect(native).toContainText('Метрики недоступні · розрив CVD.');
  await page.keyboard.press('ArrowRight');
  await expect(native).toContainText('CVD після розриву');
  await page.getByText('Точні значення', { exact: true }).click();
  await page.getByRole('button', { name: 'Копіювати exact' }).click();
  const exact = JSON.parse(await page.evaluate(() => navigator.clipboard.readText()));
  expect(exact.bar).toEqual(fixture.bars.data.bars[2]);
  expect(exact.dataset.manifest_sha256).toBe(pinned.manifest_sha256);
  await page.getByText('Точні значення', { exact: true }).click();
  await page.getByText('Джерело та якість', { exact: true }).click();
  await page.getByRole('button', { name: 'Копіювати відповідь API' }).click();
  expect(JSON.parse(await page.evaluate(() => navigator.clipboard.readText()))).toEqual(fixture.bars);
  await page.getByText('Джерело та якість', { exact: true }).click();

  const surface = chart.locator('.chart');
  const width = async () => +(await surface.getAttribute('data-range-to'))! - +(await surface.getAttribute('data-range-from'))!;
  await expect(surface).toHaveAttribute('data-range-from', /./);
  const initial = await width();
  await surface.hover();
  await page.mouse.wheel(0, -500);
  await expect.poll(width).toBeLessThan(initial);
  const beforePan = await surface.getAttribute('data-range-from');
  const box = (await surface.boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + 100);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 100, box.y + 100, { steps: 8 });
  await page.mouse.up();
  await expect(surface).not.toHaveAttribute('data-range-from', beforePan!);
  const zoomed = await width();
  await page.setViewportSize({ width: 1024, height: 900 });
  await expect.poll(width).toBeCloseTo(zoomed, 1);
  await fits(page);

  const firstURL = page.url();
  await emptyWindow(page);
  await expect(page.getByText('У цьому UTC-вікні немає завершених слотів вибраного TF.')).toBeVisible();
  const emptyURL = page.url();
  await page.goBack();
  await expect(page).toHaveURL(firstURL);
  await expect(chart).toHaveAttribute('data-slots', '30');
  await page.goForward();
  await expect(page).toHaveURL(emptyURL);
  await page.getByRole('button', { name: 'Графіки імпортованих серій', exact: true }).click();
  await expect(legacyPair).not.toBeChecked();
  await expect.poll(() => reads.legacy).toBe(3);
  await page.goBack();
  await expect(page).toHaveURL(emptyURL);
  await expect(page.getByText('У цьому UTC-вікні немає завершених слотів вибраного TF.')).toBeVisible();
  await page.reload();
  await expect(page.getByText('У цьому UTC-вікні немає завершених слотів вибраного TF.')).toBeVisible();
  await expect(page.getByLabel('TF')).toHaveValue('5m');
  expect(reads.legacy).toBe(3);
});

test('1024 · active revision, busy retry, unavailable states and unknown metrics', async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  let fault = 429;
  const codes: Record<number, string> = { 429: 'capacity_busy', 409: 'native_bars_read_failed', 413: 'native_bar_limit', 503: 'native_store_unavailable', 410: 'revision_unavailable' };
  const reads = await setup(page, (route, url) => fault ? json(route, { error: { code: codes[fault] } }, fault,
    fault === 429 ? { 'Retry-After': '2' } : undefined) : json(route, responseFor(url)));
  await openChartData(page, '/?view=data');
  await page.getByRole('table').getByRole('button', { name: /BTCUSDT/ }).click();
  await page.getByRole('button', { name: 'Відкрити графік', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Сервер зайнятий, повторіть через 2 с.');
  await page.getByText('Технічні деталі', {exact: true}).click();
  await expect(page.locator('details[open] code').filter({visible: true})).toHaveText(codes[429]);
  await page.getByText('Технічні деталі', {exact: true}).click();
  const retry = page.getByRole('button', { name: 'Повторити запит', exact: true });
  await expect(retry).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Застосувати', exact: true })).toBeDisabled();
  expect(reads.native).toHaveLength(1);
  for (const status of [409, 413, 503]) {
    fault = status;
    await retry.click();
    const message = {409: 'Не вдалося прочитати дані', 413: 'Діапазон перевищує ліміт',
      503: 'Локальне сховище історичних даних зараз недоступне.'}[status];
    await expect(page.getByRole('alert')).toContainText(message!);
    await page.getByText('Технічні деталі', {exact: true}).click();
    await expect(page.locator('details[open] code').filter({visible: true})).toHaveText(codes[status]);
    await page.getByText('Технічні деталі', {exact: true}).click();
    if (status === 503) await readabilityEvidence(page, 'inspector-store-unavailable');
  }
  fault = 0;
  await retry.click();
  await expect(page.getByTestId('native-market')).toContainText('0/30 перевірено');
  await expect(page.getByTestId('chart-spot')).toHaveAttribute('data-segments', '0');
  await expect(page.getByTestId('gap')).toHaveAttribute('data-coverage', 'unknown');
  await fits(page);
  fault = 410;
  await page.reload();
  await expect(page.getByRole('alert')).toContainText('Вибрана ревізія недоступна в цій серії');
  await expect(retry).toHaveCount(0);
  expect(reads.native.every(url => url.pathname === pathname(active) + '/bars')).toBe(true);
});

test('ignores a superseded read and rejects invalid and foreign URL identities', async ({ page }) => {
  let finishOld!: () => void, startedOld!: () => void;
  const oldGate = new Promise<void>(resolveGate => { finishOld = resolveGate; });
  const oldStarted = new Promise<void>(resolveStarted => { startedOld = resolveStarted; });
  const reads = await setup(page, async (route, url) => {
    if (url.searchParams.get('tf') === '1m') {
      startedOld();
      await oldGate;
    }
    await json(route, responseFor(url)).catch(error => {
      if (!/intercept|closed|Invalid InterceptionId/i.test(String(error))) throw error;
    });
  });
  await openChartData(page, '/?view=data');
  await openPin(page);
  await oldStarted;
  try {
    await emptyWindow(page);
    await expect(page.getByText('У цьому UTC-вікні немає завершених слотів вибраного TF.')).toBeVisible();
  } finally { finishOld(); }
  await expect(page.getByTestId('chart-spot')).toHaveCount(0);
  const good = new URL(page.url()), malformed = new URL(good);
  malformed.searchParams.append('native_revision', 'duplicate');
  await page.goto(malformed.toString());
  await expect(page.getByRole('alert')).toContainText('Посилання має вказувати історичну серію');
  good.searchParams.set('native_series', 's2_' + '0'.repeat(64));
  await page.goto(good.toString());
  await expect(page.getByRole('alert')).toContainText('Вибрана ревізія недоступна в цій серії');
  expect(reads.native).toHaveLength(2);
  expect(reads.legacy).toBe(0);
});
