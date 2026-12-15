import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

// Actual saved synthetic backend payload captured by scripts/research_ui_fixture.py.
// HTTP mocks are test-only. No production fixture registration or research job execution.
const fixture = JSON.parse(readFileSync(resolve('src/api/research.fixture.json'), 'utf8'));
const perp = JSON.parse(readFileSync(resolve('src/api/researchPerp.fixture.json'), 'utf8'));
const parent = fixture.parent.data.record.id, child = fixture.child.data.record.id;
const base = '/api/v2/research';
const catalog = JSON.parse(readFileSync(resolve('e2e/native-catalog.fixture.json'), 'utf8'));
const native = JSON.parse(readFileSync(resolve('src/api/native.fixture.json'), 'utf8'));
const sync = JSON.parse(readFileSync(resolve('src/api/sync.fixture.json'), 'utf8'));
async function mockShell(page: Page) {
  await page.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    const payload = path === base + '/history' ? fixture.emptyHistory : path === base + '/availability' ? fixture.availability :
      path === '/api/v1/health' ? {status: 'ok'} : path === '/api/v1/session' ? {data: {csrf_token: 'x'.repeat(32), mode: 'historical_research'}} :
      path === '/api/v2/datasets' ? {data: [], meta: {request_id: native.status.meta.request_id, contract_version: 'v2', truncated: false, availability: 'unavailable', reason: 'no_imported_datasets'}} :
      path === '/api/v2/instruments' ? catalog : path === '/api/v1/source-files' ? {data: []} :
      path === '/api/v2/native/status' ? {...native.status, data: {state: 'unconfigured', reason: 'native_store_unconfigured'}} :
      path === '/api/v2/sync/config' ? sync.unconfigured : null;
    return payload ? route.fulfill({json: payload}) : route.fulfill({status: 404, json: {error: {code: 'not_found'}}});
  });
}
test.beforeEach(async ({page}) => mockShell(page));
test('actual saved synthetic Perp result remains readable with limits and market', async ({page}) => {
  const mutations: string[] = [];
  page.on('request', request => { if (request.method() !== 'GET') mutations.push(request.url()); });
  await page.route('**' + base + '/history/' + perp.data.record.id, route => route.fulfill({json: perp}));
  await page.goto('/?view=research&run=' + perp.data.record.id);
  await expect(page.getByText('Синтетичні дані · Описові результати', {exact: true})).toBeVisible();
  await expect(page.getByText('USD-M Perpetual', {exact: false})).toBeVisible();
  await expect(page.getByTestId('study-outcome').first()).toBeVisible();
  await expect(page.getByText('не торговий PnL', {exact: false})).toBeVisible();
  await screenshot(page, 'fsr01-perp-result');
  expect(mutations).toEqual([]);
});
const researchButton = (page: Page) => page.getByRole('navigation').getByRole('button', {name: 'Дослідження', exact: true});
async function login(page: Page) {
  await page.goto('/');
  await expect(page.getByRole('heading', {name: 'Зареєстровані джерела'})).toBeVisible();
}
async function screenshot(page: Page, name: string) {
  const target = process.env.LIQVA_PR10A_EVIDENCE;
  if (!target) return;
  mkdirSync(target, {recursive: true});
  await page.screenshot({path: resolve(target, name + '.png'), fullPage: true});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

test('captured backend empty history and unconfigured availability; unknown stays distinct', async ({page}) => {
  await login(page); await researchButton(page).click();
  await expect(page.getByText('Збережених досліджень ще немає.', {exact: true})).toBeVisible();
  await expect(page.getByText('Native store не налаштовано.', {exact: false})).toBeVisible();
  await expect(researchButton(page)).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('button', {name: /Run|Create|Почати|Запустити/})).toHaveCount(0);
  await screenshot(page, 'research-empty-1440');
  await page.route('**' + base + '/availability', route => route.fulfill({json: {...fixture.availability,
    data: {...fixture.availability.data, reason: 'native_coverage_unknown'}}}));
  await page.getByRole('button', {name: 'Оновити історію'}).click();
  await expect(page.getByText('Загальне покриття даних не підтверджено.', {exact: false})).toBeVisible();
  await page.getByRole('button', {name: 'До Даних'}).click();
  await expect(page.getByRole('heading', {name: 'Дані', exact: true})).toBeVisible();
});

test('saved result, exact copy, parent lineage, reload/direct link and browser history; responsive Paper', async ({page, context, browser}) => {
  const requests: string[] = [], errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route('**' + base + '/**', async route => {
    const url = new URL(route.request().url()); requests.push(url.pathname);
    const payload = url.pathname === base + '/availability' ? fixture.availability : url.pathname === base + '/history' ? fixture.history :
      url.pathname.endsWith('/' + child) ? fixture.child : fixture.parent;
    await route.fulfill({json: payload});
  });
  await login(page); await researchButton(page).click();
  await expect(page.getByRole('link', {name: `Переглянути запуск ${child}`, exact: true})).toBeVisible();
  const historyRow = page.getByRole('row').filter({has: page.getByRole('link', {name: `Переглянути запуск ${child}`, exact: true})});
  await expect(historyRow.getByRole('link')).toHaveText(`Запуск ${child.slice(0, 8)}…${child.slice(-4)}`);
  await historyRow.getByText('Точні дані', {exact: true}).click();
  await expect(historyRow.getByText(child, {exact: true})).toBeVisible();
  await expect(historyRow.getByText(fixture.child.data.record.result_id, {exact: true})).toBeVisible();
  expect(requests.filter(p => p.startsWith(base + '/history/'))).toEqual([]);
  await historyRow.getByRole('link').focus();
  await page.keyboard.press('Enter');
  const result = page.getByRole('region', {name: 'Результат Event Study'});
  await expect(result.getByRole('heading', {level: 2})).toBeFocused();
  await expect(result.getByText('Синтетичні дані · Описові результати', {exact: true})).toBeVisible();
  await expect(result.getByRole('table').first()).toContainText('0%');
  await result.getByText('Точний протокол і підсумки', {exact: true}).click();
  await expect(result.getByRole('table').nth(1)).toContainText('0.000000000000');
  await result.getByText('Точний протокол і підсумки', {exact: true}).click();
  await expect(result.getByTestId('study-outcome')).toHaveCount(4);
  await result.getByLabel('Вибірка', {exact: true}).selectOption('control');
  await expect(result.getByTestId('study-outcome').getByText('Недоступно', {exact: true})).toBeVisible();
  const missingEnd = result.getByTestId('study-outcome').filter({hasText: 'Бракує кінцевої ціни'});
  await expect(missingEnd).toHaveCount(1);
  await missingEnd.locator('summary').click();
  await expect(missingEnd.getByText('missing_end', {exact: true})).toBeVisible();
  for (const width of [1440, 1280, 1024]) {
    await page.setViewportSize({width, height: width === 1024 ? 1260 : 1000});
    await screenshot(page, `research-result-${width}`);
  }
  await result.getByText('Ідентифікатори, джерела та відтворення', {exact: true}).focus();
  await page.keyboard.press('Enter');
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await result.getByRole('button', {name: 'Копіювати Run UUID', exact: true}).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(child);
  await result.getByRole('button', {name: 'Копіювати Посилання на результат', exact: true}).click();
  const direct = await page.evaluate(() => navigator.clipboard.readText());
  expect(new URL(direct).searchParams.get('run')).toBe(child); expect(direct).not.toMatch(/token|#|sha256|[A-Z]:\\/);
  await result.getByRole('link', {name: parent, exact: true}).click();
  await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', parent);
  await expect(page.locator('.research-provenance')).toContainText('Батьківський запуск не задано.');
  await page.goBack(); await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', child);
  await page.goForward(); await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', parent);
  await page.goto(direct); await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', child);
  await page.reload(); await expect(result.getByText('Синтетичні дані · Описові результати', {exact: true})).toBeVisible();
  const dpr2 = await browser.newContext({deviceScaleFactor: 2, viewport: {width: 1280, height: 1000}, storageState: await context.storageState(), reducedMotion: 'reduce'});
  try {
    const second = await dpr2.newPage();
    await mockShell(second);
    await second.route('**' + base + '/**', route => route.fulfill({json: route.request().url().includes('/availability') ? fixture.availability : route.request().url().includes('/history?') ? fixture.history : fixture.child}));
    await second.goto(direct); await expect(second.getByText('Синтетичні дані · Описові результати', {exact: true})).toBeVisible();
    await screenshot(second, 'research-result-1280-dpr2');
  } finally { await dpr2.close(); }
  expect(errors).toEqual([]);
});

test('empty and fully censored samples have no zero-filled chart', async ({page}) => {
  const empty = structuredClone(fixture.parent);
  empty.data.output.outcomes = [];
  for (const row of empty.data.output.summaries) {
    Object.assign(row, {anchors: 0, eligible: 0, censored: 0, excluded: 0, overlap_rejected: 0,
      mean_return: null, mean_denominator: 0, censored_reasons: {}});
  }
  const censored = structuredClone(empty);
  const event = fixture.parent.data.output.outcomes.find((row: {cohort: string}) => row.cohort === 'event');
  for (const row of censored.data.output.summaries.filter((item: {cohort: string}) => item.cohort === 'event')) {
    Object.assign(row, {anchors: 1, censored: 1, censored_reasons: {missing_end: 1}});
    censored.data.output.outcomes.push({...event, horizon_us: row.horizon_us, end: null, return_ratio: null, reason: 'missing_end'});
  }
  let payload = empty;
  await page.route('**' + base + '/history/' + parent, route => route.fulfill({json: payload}));
  await page.goto('/?view=research&run=' + parent);
  const comparison = page.getByRole('region', {name: 'Порівняння подій і контролю'});
  await expect(comparison.getByText('Немає придатних результатів для побудови графіка.')).toBeVisible();
  await expect(comparison.getByText('Недоступно', {exact: true})).toHaveCount(4);
  await expect(page.getByText('У цій вибірці немає спостережень.')).toBeVisible();
  payload = censored;
  await page.reload();
  await expect(comparison.getByText('0 з 1 враховано · 1 без результату', {exact: true})).toHaveCount(2);
  await expect(comparison.locator('.research-chart-bar')).toHaveCount(0);
  await expect(page.getByTestId('study-outcome').getByText('Бракує кінцевої ціни', {exact: true})).toHaveCount(2);
});

const pilotRoot = process.env.LIQVA_PILOT_UX_CAPTURE;
if (pilotRoot) {
  // Local, previously saved pilot HTTP envelopes. Routes are read-only, with no live Store or study job.
  test('saved PO pilot renders actual means and captures the Paper overview', async ({page}) => {
    const saved = JSON.parse(readFileSync(resolve(pilotRoot, 'result-restart.json'), 'utf8')).body;
    const history = JSON.parse(readFileSync(resolve(pilotRoot, 'history-restart-repeat.json'), 'utf8')).body;
    await page.route('**' + base + '/history?**', route => route.fulfill({json: history}));
    await page.route('**' + base + '/history/' + saved.data.record.id, route => route.fulfill({json: saved}));
    await page.goto('/?view=research&run=' + saved.data.record.id);
    const result = page.getByRole('region', {name: 'Результат Event Study'});
    await expect(result.getByRole('heading', {name: 'Локальні максимуми · BTCUSDT'})).toBeFocused();
    await expect(result.getByText('Повноту підтверджено лише для вибраного джерела та діапазону.')).toBeVisible();
    const comparison = result.getByRole('table', {name: 'Результати за горизонтом'});
    for (const [time, eventMean, controlMean] of [['1 хв', '−0,0155%', '+0,0297%'], ['3 хв', '+0,037%', '−0,0091%']]) {
      const row = comparison.getByRole('row').filter({has: page.getByRole('rowheader', {name: time, exact: true})});
      await expect(row.getByRole('cell').nth(0)).toContainText(eventMean);
      await expect(row.getByRole('cell').nth(0)).toContainText('3 з 4 враховано');
      await expect(row.getByRole('cell').nth(1)).toContainText(controlMean);
      await expect(row.getByRole('cell').nth(1)).toContainText('2 з 2 враховано');
    }
    const evidence = process.env.LIQVA_PILOT_UX_EVIDENCE;
    if (evidence) {
      mkdirSync(evidence, {recursive: true});
      for (const [width, height] of [[1440, 1000], [1024, 1260]]) {
        await page.setViewportSize({width, height});
        await page.evaluate(() => window.scrollTo(0, 0));
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        await page.screenshot({path: resolve(evidence, `pilot-ux-01-${width}.png`), animations: 'disabled'});
      }
    }
  });
}

test('bounded keyset pages, refresh and local outcome pagination', async ({page}) => {
  const all = Array.from({length: 26}, (_, i) => ({...fixture.parent.data.record, id: `00000000-0000-4000-8000-${String(i + 1).padStart(12, '0')}`}));
  const cursors: (string | null)[] = [];
  const scaled = structuredClone(fixture.parent);
  // Test-only stress expansion of valid backend rows, never registered in a product Store.
  const row = scaled.data.output.outcomes.find((o: any) => o.cohort === 'event');
  row.input_refs = Array.from({length: 257}, () => row.input_refs[0]);
  scaled.data.output.outcomes = Array.from({length: 41}, () => row);
  await page.route('**' + base + '/**', route => {
    const url = new URL(route.request().url());
    if (url.pathname === base + '/history') {
      const after = url.searchParams.get('after'); cursors.push(after); expect(url.searchParams.get('limit')).toBe('25');
      return route.fulfill({json: {...fixture.history, data: all.filter(r => r.id > (after ?? '')).slice(0, 25)}});
    }
    return route.fulfill({json: url.pathname.endsWith('/availability') ? fixture.availability : scaled});
  });
  await login(page); await researchButton(page).click();
  await expect(page.locator('.research-table').first().locator('tbody tr')).toHaveCount(25);
  await page.getByRole('button', {name: 'Наступна історія'}).click();
  await expect(page.locator('.research-table').first().locator('tbody tr')).toHaveCount(1);
  await expect(page.getByRole('button', {name: 'Наступна історія'})).toBeDisabled();
  await page.getByRole('button', {name: 'Попередня історія'}).click();
  await expect(page.locator('.research-table').first().locator('tbody tr')).toHaveCount(25);
  await page.getByRole('button', {name: 'Оновити історію'}).click();
  await expect.poll(() => cursors.length).toBe(4); expect(cursors).toEqual([null, all[24].id, null, null]);
  await page.goto('/?view=research&run=' + parent);
  await expect(page.getByTestId('study-outcome')).toHaveCount(20);
  await expect(page.getByTestId('study-input-ref')).toHaveCount(0);
  const first = page.getByTestId('study-outcome').first();
  await first.locator('summary').click(); await expect(first.getByTestId('study-input-ref')).toHaveCount(10);
  await first.getByRole('button', {name: 'Наступні input refs'}).click(); await expect(first.getByTestId('study-input-ref')).toHaveCount(10);
  await first.locator('summary').click(); await expect(page.getByTestId('study-input-ref')).toHaveCount(0);
  await page.getByRole('button', {name: 'Наступні спостереження'}).click(); await expect(page.getByTestId('study-outcome')).toHaveCount(20);
  await page.getByRole('button', {name: 'Наступні спостереження'}).click(); await expect(page.getByTestId('study-outcome')).toHaveCount(1);
  await expect(page.getByRole('button', {name: 'Наступні спостереження'})).toBeDisabled();
});

test('invalid run, selected loading, late response, missing/corrupt/invalid result and lost session', async ({page}) => {
  let release!: () => void, requested!: () => void, completed!: () => void;
  const gate = new Promise<void>(resolve => {release = resolve;});
  const oldRequested = new Promise<void>(resolve => {requested = resolve;});
  const oldCompleted = new Promise<void>(resolve => {completed = resolve;});
  let holdChild = true, fault = '';
  let detailRequests = 0;
  await page.route('**' + base + '/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === base + '/availability') return route.fulfill({json: fixture.availability});
    if (path === base + '/history') return route.fulfill({json: fixture.history});
    detailRequests++;
    if (path.endsWith('/' + child) && holdChild) {requested(); await gate; await route.fulfill({json: fixture.child}); completed(); return;}
    if (fault === 'invalid') return route.fulfill({json: {...fixture.parent, data: {...fixture.parent.data, output: {}}}});
    if (fault) return route.fulfill({status: fault === 'session_required' ? 401 : fault === 'not_found' ? 404 : 410, json: {error: {code: fault}}});
    return route.fulfill({json: fixture.parent});
  });
  await login(page); await page.goto('/?view=research&run=../../private');
  await expect(page.getByRole('alert')).toContainText('Некоректний UUID'); expect(detailRequests).toBe(0);
  await page.getByRole('link', {name: `Переглянути запуск ${child}`, exact: true}).click(); await oldRequested;
  await expect(page.getByText('Завантаження вибраного результату…', {exact: true})).toBeVisible();
  await page.getByRole('link', {name: `Переглянути запуск ${parent}`, exact: true}).click();
  await expect(page.getByText('Синтетичні дані · Описові результати', {exact: true})).toBeVisible();
  release(); await oldCompleted; await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', parent);
  holdChild = false;
  for (const [code, label] of [['not_found', 'не знайдено'], ['study_unavailable', 'недоступний чи пошкоджений'], ['invalid', 'invalid_response']]) {
    fault = code; await page.reload();
    await expect(page.getByRole('alert')).toContainText(label);
    await expect(page.getByTestId('study-outcome')).toHaveCount(0);
    await screenshot(page, 'research-error-' + code);
  }
  fault = 'session_required'; await page.getByRole('button', {name: 'Повторити запит'}).click();
  await expect(page.getByRole('heading', {name: 'Потрібна локальна сесія'})).toBeVisible();
  await expect(page.getByRole('navigation')).toHaveCount(0);
});
