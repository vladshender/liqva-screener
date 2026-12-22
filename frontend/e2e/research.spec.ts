import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

// Actual saved synthetic backend payload captured by scripts/research_ui_fixture.py.
// HTTP mocks are test-only. No production fixture registration or research job execution.
const fixture = JSON.parse(readFileSync(resolve('src/api/research.fixture.json'), 'utf8'));
const perp = JSON.parse(readFileSync(resolve('src/api/researchPerp.fixture.json'), 'utf8'));
const parent = fixture.parent.data.record.id, child = fixture.child.data.record.id;
const base = '/api/v2/research';
const legacyHistory = (url: URL) => url.pathname === base + '/history' || url.pathname.startsWith(base + '/history/');
const catalog = JSON.parse(readFileSync(resolve('e2e/native-catalog.fixture.json'), 'utf8'));
const native = JSON.parse(readFileSync(resolve('src/api/native.fixture.json'), 'utf8'));
const sync = JSON.parse(readFileSync(resolve('src/api/sync.fixture.json'), 'utf8'));
async function mockShell(page: Page) {
  await page.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    const payload = path === base + '/streamed/history' ? {data: {runs: [], next_after: null}, meta: fixture.emptyHistory.meta} : path === base + '/history' ? fixture.emptyHistory : path === base + '/availability' ? fixture.availability :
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
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByTestId('study-outcome').first()).toBeVisible();
  await expect(page.getByText('не торговий PnL', {exact: false})).toBeVisible();
  await screenshot(page, 'fsr01-perp-result');
  expect(mutations).toEqual([]);
});
const researchButton = (page: Page) => page.getByRole('navigation').getByRole('button', {name: 'Дослідження', exact: true});
async function login(page: Page) {
  await page.goto('/');
  await expect(page.getByRole('heading', {name: 'Локальний імпорт'})).toBeVisible();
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
  const history = page.getByRole('region', {name: 'Історія запусків', exact: true});
  await expect(page.getByText('Збережених досліджень ще немає.', {exact: true})).toBeVisible();
  await expect(history.getByText('Сховище історичних даних не налаштовано.', {exact: false})).toHaveCount(0);
  await expect(researchButton(page)).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('button', {name: /Run|Create|Почати|Запустити/})).toHaveCount(0);
  await page.getByRole('button', {name: 'Налаштувати дослідження'}).click();
  await page.getByRole('button', {name: 'Crypto', exact: true}).click();
  await expect(history.getByText('Сховище історичних даних не налаштовано.', {exact: false})).toBeVisible();
  await screenshot(page, 'research-empty-1440');
  await page.route('**' + base + '/availability', route => route.fulfill({json: {...fixture.availability,
    data: {...fixture.availability.data, reason: 'native_coverage_unknown'}}}));
  await page.getByRole('button', {name: 'Оновити історію'}).click();
  await expect(page.getByText('Загальне покриття даних не підтверджено.', {exact: false})).toBeVisible();
  await page.getByRole('button', {name: 'До Даних'}).click();
  await expect(page.getByRole('heading', {name: 'Дані', exact: true})).toBeVisible();
});

test('saved result, exact copy, parent lineage, reload/direct link and browser history; responsive Paper', {tag: '@smoke'}, async ({page, context, browser}) => {
  const requests: string[] = [], errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await page.route(legacyHistory, async route => {
    const url = new URL(route.request().url()); requests.push(url.pathname);
    const payload = url.pathname === base + '/history' ? fixture.history :
      url.pathname.endsWith('/' + child) ? fixture.child : fixture.parent;
    await route.fulfill({json: payload});
  });
  await login(page); await researchButton(page).click();
  await page.getByRole('button', {name: 'Раніші запуски'}).click();
  await expect(page.getByRole('link', {name: `Відкрити результат запуску ${child}`, exact: true})).toBeVisible();
  const historyRow = page.getByRole('row').filter({has: page.getByRole('link', {name: `Відкрити результат запуску ${child}`, exact: true})});
  await expect(historyRow.locator('small')).toHaveText(`${child.slice(0, 8)}…${child.slice(-4)}`);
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
  const detailsButton = result.getByRole('button', {name: 'Дані запуску', exact: true});
  await detailsButton.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', {name: 'Дані запуску'});
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('button', {name: 'Закрити дані запуску'})).toBeFocused();
  await dialog.getByText('Точний протокол і підсумки', {exact: true}).click();
  await expect(dialog.getByText('Задані точки · точні UTC та межі', {exact: true})).toBeVisible();
  await expect(dialog.getByRole('table')).toContainText('0.000000000000');
  // Exercise keyboard navigation before the browser's queued close notification.
  const closeEvent = await dialog.evaluateHandle(element => ({
    pending: new Promise<Event>(resolve => {
      document.addEventListener('close', event => {
        if (event.target !== element) return;
        event.stopImmediatePropagation();
        resolve(event);
      }, {capture: true, once: true});
    }),
  }));
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(detailsButton).toBeFocused();

  await result.getByRole('tab', {name: 'Статистика'}).press('ArrowRight');
  await closeEvent.evaluate(async ({pending}) => {
    const event = await pending;
    event.target?.dispatchEvent(event);
  });
  await closeEvent.dispose();
  const observationsTab = result.getByRole('tab', {name: /Спостереження/});
  await expect(observationsTab).toBeFocused();
  await expect(observationsTab).toHaveAttribute('aria-selected', 'true');
  await expect(result.getByTestId('study-outcome')).toHaveCount(8);
  await result.getByRole('button', {name: 'Події 4', exact: true}).click();
  await expect(result.getByTestId('study-outcome')).toHaveCount(4);
  await result.getByRole('button', {name: 'Задані точки 4', exact: true}).click();
  const missingEnd = result.getByTestId('study-outcome').filter({hasText: 'Бракує кінцевої ціни'});
  await expect(missingEnd).toContainText('Недоступно');
  await missingEnd.getByRole('button').focus();
  await page.keyboard.press('Enter');
  const observation = result.getByRole('complementary', {name: 'Обране спостереження'});
  await expect(observation.getByText('missing_end', {exact: true})).toBeVisible();
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await observation.getByRole('button', {name: 'Копіювати Reason code', exact: true}).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe('missing_end');

  await detailsButton.click();
  await dialog.getByRole('button', {name: 'Копіювати Run UUID', exact: true}).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(child);
  await dialog.getByRole('button', {name: 'Копіювати Посилання на результат', exact: true}).click();
  const direct = await page.evaluate(() => navigator.clipboard.readText());
  expect(new URL(direct).searchParams.get('run')).toBe(child); expect(direct).not.toMatch(/token|#|sha256|[A-Z]:\\/);
  await dialog.getByText('Ідентифікатори та SHA-256', {exact: true}).click();
  await dialog.getByRole('link', {name: parent, exact: true}).click();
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
    await second.route('**' + base + '/history/' + child, route => route.fulfill({json: fixture.child}));
    await second.goto(direct); await expect(second.getByText('Синтетичні дані · Описові результати', {exact: true})).toBeVisible();
    await screenshot(second, 'research-result-1280-dpr2');
  } finally { await dpr2.close(); }
  expect(errors).toEqual([]);
});

test('empty and fully censored samples have no zero-filled chart', {tag: '@smoke'}, async ({page}) => {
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
  await expect(comparison.getByText('Недоступно', {exact: true})).toHaveCount(2);
  await expect(comparison.getByText('Задані точки')).toHaveCount(0);
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByText('У цій вибірці немає спостережень.')).toBeVisible();
  payload = censored;
  await page.reload();
  await expect(comparison.getByText('0 з 1 враховано · 1 без результату', {exact: true})).toHaveCount(2);
  await expect(comparison.locator('.research-dot')).toHaveCount(0);
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByTestId('study-outcome').getByText('Бракує кінцевої ціни', {exact: true})).toHaveCount(2);
});

test('multi-day study keeps dates, variable denominators and signed magnitudes without a control series', async ({page}) => {
  const example = structuredClone(fixture.parent);
  const {output, manifest} = example.data;
  output.protocol.range.end_us = String(BigInt(output.protocol.range.end_us) + 86_400_000_000n);
  output.protocol.series.spec.side = 'low';
  output.protocol.controls_us = [];
  manifest.protocol = structuredClone(output.protocol);
  output.outcomes = output.outcomes.filter((row: {cohort: string}) => row.cohort === 'event');
  const last = output.outcomes.at(-1);
  for (const key of ['event_time_us', 'available_at_us']) last[key] = String(BigInt(last[key]) + 86_400_000_000n);
  let i = 0;
  for (const row of output.summaries) {
    if (row.cohort === 'event') {
      row.mean_return = ['10000000000000000000.000000000000','-0.000000000001'][i++];
      if (i === 2) {
        Object.assign(row, {eligible: 1, mean_denominator: 1, censored: 1, censored_reasons: {missing_end: 1}});
        Object.assign(last, {end: null, return_ratio: null, reason: 'missing_end'});
      }
    }
    else Object.assign(row, {anchors: 0, eligible: 0, censored: 0, excluded: 0, overlap_rejected: 0,
      mean_return: null, mean_denominator: 0, censored_reasons: {}});
  }
  await page.route('**' + base + '/history/' + parent, route => route.fulfill({json: example}));
  await page.goto('/?view=research&run=' + parent);
  await expect(page.getByRole('heading', {name: 'Swing Low · BTCUSDT'})).toBeVisible();
  const stats = page.getByRole('tabpanel', {name: 'Статистика'});
  await expect(stats.getByText('За інтервалом', {exact: true})).toBeVisible();
  const comparison = stats.getByRole('region', {name: 'Порівняння подій і контролю'});
  await expect(comparison.getByText('Задані точки')).toHaveCount(0);
  await expect(comparison.getByText('+1000000000000000000000%', {exact: true}).last()).toBeVisible();
  await expect(comparison.getByText('−0,0000000001%', {exact: true})).toBeVisible();
  await page.getByRole('tab', {name: /Спостереження/}).click();
  const dates = (await page.getByTestId('study-outcome').locator('th').allTextContents()).join(' ');
  expect(dates).toContain('01.01.2025');
  expect(dates).toContain('02.01.2025');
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
    await expect(result.getByRole('heading', {name: 'Swing High · BTCUSDT'})).toBeFocused();
    await expect(result.getByText('Повноту підтверджено лише для вибраного джерела та діапазону.')).toBeVisible();
    const comparison = result.getByRole('table', {name: 'Результати за горизонтом'});
    const expected = [['1 хв', '−0,0155%', '+0,0297%'], ['3 хв', '+0,037%', '−0,0091%']];
    for (const [i, [time, eventMean, controlMean]] of expected.entries()) {
      const group = comparison.locator('tbody').nth(i);
      await expect(group).toContainText(time);
      await expect(group.locator('tr').nth(0)).toContainText(eventMean);
      await expect(group.locator('tr').nth(0)).toContainText('3 з 4 враховано');
      await expect(group.locator('tr').nth(1)).toContainText(controlMean);
      await expect(group.locator('tr').nth(1)).toContainText('2 з 2 враховано');
    }
    const evidence = process.env.LIQVA_PILOT_UX_EVIDENCE;
    if (evidence) {
      mkdirSync(evidence, {recursive: true});
      for (const [width, height] of [[1440, 1000], [1024, 1000]]) {
        await page.setViewportSize({width, height});
        await page.evaluate(() => window.scrollTo(0, 0));
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
        const maxRowHeight = await comparison.locator('tr').evaluateAll(rows => Math.max(...rows.map(row => row.getBoundingClientRect().height)));
        expect(maxRowHeight).toBeLessThan(60);
        await page.screenshot({path: resolve(evidence, `ux-v2-01-statistics-${width}.png`), animations: 'disabled'});
      }
      await page.setViewportSize({width: 1440, height: 1000});
      await result.getByRole('tab', {name: /Спостереження/}).click();
      await expect(result.getByTestId('study-outcome')).toHaveCount(12);
      await result.getByTestId('study-outcome').filter({hasText: '+0,1864%'}).getByRole('button').click();
      await expect(result.getByRole('complementary', {name: 'Обране спостереження'})).toContainText('+0,1864%');
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({path: resolve(evidence, 'ux-v2-01-observations-1440.png'), animations: 'disabled'});

      const qualified = JSON.parse(readFileSync(resolve('src/api/qualifiedStudy.fixture.json'), 'utf8'));
      const selected = {...native.datasets.data.items[0], manifest: qualified.native_manifest,
        manifest_sha256: qualified.body.manifest_sha256, instrument_id: qualified.result.data.output.protocol.series.bars.dataset.instrument_id};
      await page.route('**/api/v2/native/datasets?**', route => route.fulfill({json: {...native.datasets, data: {items: [selected], next_after: null}}}));
      await page.route('**'+base+'/preflight', route => route.fulfill({json: qualified.preflight}));
      await page.route('**'+base+'/availability', route => route.fulfill({json: {...fixture.availability,
        data: {...fixture.availability.data, reason: 'native_coverage_unknown'}}}));
      await result.getByRole('button', {name: '← До історії'}).click();
      await expect(page.getByRole('link', {name: /Відкрити результат запуску/})).toHaveCount(2);
      await page.getByRole('button', {name: 'Налаштувати дослідження'}).click();
      await page.getByRole('button', {name: 'Crypto', exact: true}).click();
      await page.getByRole('button', {name: 'Оновити історію'}).click();
      await expect(page.getByText('Загальне покриття даних не підтверджено.', {exact:false})).toBeVisible();
      await page.getByLabel('Інструмент і версія даних').selectOption(qualified.body.revision_id);
      await page.getByLabel('Точки порівняння (UTC μs, необов’язково)').fill(qualified.body.controls_us.join(','));
      await page.getByRole('button', {name: 'Перевірити дані'}).click();
      await expect(page.getByRole('button', {name: 'Запустити дослідження'})).toBeEnabled();
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.screenshot({path: resolve(evidence, 'ux-v2-01-setup-history-1440.png'), animations: 'disabled', fullPage: true});
    }
  });
}

test('bounded keyset pages, refresh and local outcome pagination', async ({page}) => {
  const all = Array.from({length: 26}, (_, i) => ({...fixture.parent.data.record, id: `00000000-0000-4000-8000-${String(26 - i).padStart(12, '0')}`}));
  const cursors: (string | null)[] = [];
  const scaled = structuredClone(fixture.parent);
  // Test-only stress expansion of valid backend rows, never registered in a product Store.
  const row = scaled.data.output.outcomes.find((o: any) => o.cohort === 'event');
  row.input_refs = Array.from({length: 257}, () => row.input_refs[0]);
  scaled.data.output.outcomes = Array.from({length: 41}, () => row);
  await page.route(legacyHistory, route => {
    const url = new URL(route.request().url());
    if (url.pathname === base + '/history') {
      const after = url.searchParams.get('after'); cursors.push(after); expect(url.searchParams.get('limit')).toBe('25');
      return route.fulfill({json: {...fixture.history, data: all.filter(r => after === null || r.id < after).slice(0, 25)}});
    }
    return route.fulfill({json: scaled});
  });
  await login(page); await researchButton(page).click();
  await page.getByRole('button', {name: 'Раніші запуски'}).click();
  await expect(page.locator('.research-table').first().locator('tbody tr')).toHaveCount(25);
  await page.getByRole('button', {name: 'Наступна історія'}).click();
  await expect(page.locator('.research-table').first().locator('tbody tr')).toHaveCount(1);
  await expect(page.getByRole('button', {name: 'Наступна історія'})).toBeDisabled();
  await page.getByRole('button', {name: 'Попередня історія'}).click();
  await expect(page.locator('.research-table').first().locator('tbody tr')).toHaveCount(25);
  await page.getByRole('button', {name: 'Оновити історію'}).click();
  await expect.poll(() => cursors.length).toBe(4); expect(cursors).toEqual([null, all[24].id, null, null]);
  await page.goto('/?view=research&run=' + parent);
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByTestId('study-outcome')).toHaveCount(20);
  await expect(page.getByTestId('study-input-ref')).toHaveCount(0);
  const detail = page.getByRole('complementary', {name: 'Обране спостереження'});
  const inputs = detail.getByText('Вхідні свічки (257)', {exact: true});
  await inputs.click(); await expect(detail.getByTestId('study-input-ref')).toHaveCount(10);
  await detail.getByRole('button', {name: 'Наступні вхідні'}).click(); await expect(detail.getByTestId('study-input-ref')).toHaveCount(10);
  await inputs.click(); await expect(page.getByTestId('study-input-ref')).toHaveCount(0);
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
  await page.route(legacyHistory, async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === base + '/history') return route.fulfill({json: fixture.history});
    detailRequests++;
    if (path.endsWith('/' + child) && holdChild) {requested(); await gate; await route.fulfill({json: fixture.child}); completed(); return;}
    if (fault === 'invalid') return route.fulfill({json: {...fixture.parent, data: {...fixture.parent.data, output: {}}}});
    if (fault) return route.fulfill({status: fault === 'session_required' ? 401 : fault === 'not_found' ? 404 : 410, json: {error: {code: fault}}});
    return route.fulfill({json: fixture.parent});
  });
  await login(page); await page.goto('/?view=research&run=../../private');
  await expect(page.getByRole('alert')).toContainText('Некоректний UUID'); expect(detailRequests).toBe(0);
  await page.getByRole('button', {name: 'Раніші запуски'}).click();
  await page.getByRole('link', {name: `Відкрити результат запуску ${child}`, exact: true}).click(); await oldRequested;
  await expect(page.getByText('Завантаження вибраного результату…', {exact: true})).toBeVisible();
  await page.getByRole('button', {name: '← До історії'}).click();
  await page.getByRole('link', {name: `Відкрити результат запуску ${parent}`, exact: true}).click();
  await expect(page.getByText('Синтетичні дані · Описові результати', {exact: true})).toBeVisible();
  release(); await oldCompleted; await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', parent);
  holdChild = false;
  for (const [code, label] of [['not_found', 'не знайдено'], ['study_unavailable', 'недоступні чи пошкоджені'], ['invalid', 'Відповідь сервера має неправильний формат']]) {
    fault = code; await page.reload();
    await expect(page.getByRole('alert')).toContainText(label);
    if (code === 'invalid') {
      await page.getByText('Технічні деталі', {exact: true}).click();
      await expect(page.locator('details[open] code')).toHaveText('invalid_response');
    }
    await expect(page.getByTestId('study-outcome')).toHaveCount(0);
    await screenshot(page, 'research-error-' + code);
  }
  fault = 'session_required'; await page.getByRole('button', {name: 'Повторити запит'}).click();
  await expect(page.getByRole('heading', {name: 'Потрібна локальна сесія'})).toBeVisible();
  await expect(page.getByRole('navigation')).toHaveCount(0);
});
