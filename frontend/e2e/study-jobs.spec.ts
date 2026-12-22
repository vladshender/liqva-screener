import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { readabilityEvidence } from './readabilityEvidence';

// Actual saved synthetic backend payload captured by scripts/research_ui_fixture.py.
// HTTP mocks are test-only. No production fixture registration or research job execution.
const fixture = JSON.parse(readFileSync(resolve('src/api/research.fixture.json'), 'utf8'));
const fvg = JSON.parse(readFileSync(resolve('src/api/fvgStudy.fixture.json'), 'utf8')) as
  typeof import('../src/api/fvgStudy.fixture.json').default;
const parent = fixture.parent.data.record.id, child = fixture.child.data.record.id;
const base = '/api/v2/research';
const stream = base + '/streamed';
const catalog = JSON.parse(readFileSync(resolve('e2e/native-catalog.fixture.json'), 'utf8'));
const native = JSON.parse(readFileSync(resolve('src/api/native.fixture.json'), 'utf8'));
const sync = JSON.parse(readFileSync(resolve('src/api/sync.fixture.json'), 'utf8'));
async function mockShell(page: Page) {
  await page.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    const payload = path === stream + '/history' ? wire({runs: [], next_after: null}) : path === base + '/history' ? fixture.emptyHistory : path === base + '/availability' ? fixture.availability :
      path === '/api/v1/health' ? {status: 'ok'} : path === '/api/v1/session' ? {data: {csrf_token: 'x'.repeat(32), mode: 'historical_research'}} :
      path === '/api/v2/datasets' ? {data: [], meta: {request_id: native.status.meta.request_id, contract_version: 'v2', truncated: false, availability: 'unavailable', reason: 'no_imported_datasets'}} :
      path === '/api/v2/instruments' ? catalog : path === '/api/v1/source-files' ? {data: []} :
      path === '/api/v2/native/status' ? {...native.status, data: {state: 'unconfigured', reason: 'native_store_unconfigured'}} :
      path === '/api/v2/sync/config' ? sync.unconfigured : null;
    return payload ? route.fulfill({json: payload}) : route.fulfill({status: 404, json: {error: {code: 'not_found'}}});
  });
}
const jobId='00000000-0000-4000-8000-000000000001';
const stages=JSON.parse(readFileSync(resolve('src/api/studyStages.fixture.json'),'utf8'));

const wire = (data: unknown) => ({data, meta: fixture.availability.meta});
const hash = 'a'.repeat(64);
const artifact = 'streamed-study-artifact-v1_' + hash;
const proof = {protocol_id: 'study-protocol_' + hash, input_ref_id: 'study-input_' + hash, source_record_sha256: hash};
const admitted = (available = true) => wire({
  mode: 'native', max_bars: 20480, availability: 'latest-final-not-point-in-time',
  message: null, fx_evidence: null,
  available, reason: available ? null : 'native_coverage_unknown', quality_scope: available ? 'published-source-complete' : null,
  quality_sha256: available ? hash : null,
  ...Object.fromEntries(Object.entries(proof).map(([k, v]) => [k, available ? v : null])),
});
function resultFor(body: any, id = child) {
  const {protocol, algorithm, numeric_profile} = structuredClone(fixture.child.data.output);
  const {bars, spec} = protocol.series;
  const {instrument} = JSON.parse(bars.dataset.identity_json);
  const {identity_json, provenance_json, ...dataset} = bars.dataset;
  bars.dataset = {...dataset, instrument: {symbol: instrument.symbol, venue: instrument.venue, market: instrument.market},
    series_id: body.series_id, revision_id: body.revision_id, manifest_sha256: body.manifest_sha256};
  bars.quality.profile_id = 'published-source-complete-v1';
  bars.lag_us = '0';
  bars.quality.spans = [{coverage: 'complete', range: {start_us: body.start_us, end_us: body.end_us}, evidence_id: hash}];
  spec.left = body.left; spec.right = body.right;
  const summaries = protocol.horizons_us.flatMap((horizon_us: string) => ['event', 'control'].map(cohort =>
    ({horizon_us, cohort, anchors: 0, eligible: 0, censored: 0, excluded: 0, overlap_rejected: 0,
      mean_denominator: 0, mean_return: null, censored_reasons: {}})));
  return {record: {id, parent_id: null, mode: 'native', artifact_id: artifact, created_us: fixture.child.data.record.created_us,
      artifact_manifest_sha256: hash, artifact_content_sha256: hash, summary: null},
    ...proof, algorithm, numeric_profile, interpretation: 'descriptive-price-return', availability: 'latest-final-not-point-in-time',
    executor: 'built-in-native-streamed-study-executor-v1', quality_scope: 'published-source-complete',
    prepared_bars_sha256: hash, fx_evidence: null,
    protocol: {...protocol, controls_us: body.controls_us, range: {start_us: body.start_us, end_us: body.end_us}}, outcome_count: 0, summaries};
}

const statisticsFor = (detail: ReturnType<typeof resultFor>) => wire({
  record: detail.record, profile: 'streamed-study-descriptive-v1', outcome_count: 0, comparisons: [],
  statistics_profile: 'cluster-bootstrap-2000-p2.5-p97.5-min30-v1', trial_status: 'exploratory',
  trials_in_snapshot: detail.record.mode === 'native' ? 1 : null,
  trial_rank: detail.record.mode === 'native' ? 1 : null,
  trials_on_revision: detail.record.mode === 'native' ? 1 : null,
  cells: detail.summaries.map(({mean_denominator, censored_reasons, ...s}) => ({...s,
    independent_clusters: 0, mean_ci_low: null, mean_ci_high: null, insufficient_evidence: true,
    positive: {count: 0, share: null}, negative: {count: 0, share: null}, zero: {count: 0, share: null},
    minimum_return: null, p25_return: null, median_return: null, p75_return: null, maximum_return: null})),
});

async function mockFvg(page: Page) {
  await mockShell(page);
  await page.route('**/api/v2/native/datasets?**', route => route.fulfill({json: fvg.datasets}));
  await page.route('**' + stream + '/history?**', route => route.fulfill({json: fvg.history}));
  for (const run of [fvg.bullish, fvg.bearish, fvg.empty]) {
    const url = '**' + stream + '/history/' + run.detail.data.record.id;
    await page.route(url, route => route.fulfill({json: run.detail}));
    await page.route(url + '/statistics', route => route.fulfill({json: run.statistics}));
    await page.route(url + '/outcomes?**', route => route.fulfill({json: run.outcomes}));
  }
}

test('saved baseline labels the systematic cohort in statistics and observations', {tag: '@smoke'}, async ({page}) => {
  await mockFvg(page);
  const {detail, statistics, outcomes} = fvg.bullish;
  const raw = detail.data;
  const url = '**' + stream + '/history/' + raw.record.id;
  const outcome_count = raw.outcome_count + 5;
  const baselineSummary = {...raw.summaries[1], cohort: 'baseline', anchors: 5, eligible: 5, mean_denominator: 5};
  await page.route(url, route => route.fulfill({json: {...detail, data: {...raw, outcome_count,
    protocol: {...raw.protocol, baseline: true}, summaries: [...raw.summaries, baselineSummary]}}}));
  const {control_eligible, ...difference} = statistics.data.comparisons[0];
  const control = statistics.data.cells[1];
  await page.route(url + '/statistics', route => route.fulfill({json: {...statistics, data: {...statistics.data,
    outcome_count, cells: [...statistics.data.cells, {...control, cohort: 'baseline', anchors: 5, eligible: 5,
      positive: {...control.positive, count: 5}}],
    comparisons: [statistics.data.comparisons[0], {...difference, comparison_cohort: 'baseline', baseline_eligible: 5}],
  }}}));
  expect(control_eligible).toBe(1);
  const row = {...outcomes.data.rows.find(row => row.cohort === 'control')!, cohort: 'baseline'};
  await page.route(url + '/outcomes?**', route => route.fulfill({json: {...outcomes, data: {...outcomes.data,
    rows: [row], outcome_count, next_cursor: raw.record.artifact_id + ':1', content_bytes: JSON.stringify(row).length + 1,
  }}}));

  await page.goto('/?view=research&run_format=streamed&run=' + raw.record.id);
  await expect(page.getByRole('rowheader', {name: 'Систематичні точки'})).toBeVisible();
  const controlComparison = page.getByRole('listitem').filter({hasText: 'Події − задані точки ·'});
  await expect(controlComparison).toBeVisible();
  await expect(controlComparison).toContainText('задані точки n=1');
  await expect(page.getByRole('rowheader', {name: /Задані точки/})).toBeVisible();
  await expect(page.getByText(/систематичні точки n=5/)).toBeVisible();
  // Stage C: uncertainty is never shown without its evidence flag and trial context.
  await expect(page.getByText('Дослідницький режим')).toBeVisible();
  await expect(page.getByText(/спроба 1 з 3 для цього правила й версії даних · 3 на версії даних/)).toBeVisible();
  await expect(page.getByText(/^95%: −4,6537% … \+3,9607%$/)).toBeVisible();
  await expect(page.getByText('Інтервал недоступний: менше 2 незалежних груп').first()).toBeVisible();
  await expect(page.getByText('Інтервал недоступний: у частині повторів бракує однієї з груп').first()).toBeVisible();
  const flags = await page.getByText('Мало даних', {exact: true}).count();
  expect(flags).toBeGreaterThanOrEqual(3);  // every insufficient cell, plus comparisons
  const plot = page.locator('.research-mean-plot');
  const eventWhisker = plot.locator('.research-mean-row').filter({hasText: 'Події'}).locator('.research-whisker');
  await expect(eventWhisker).toHaveCount(1);
  await expect(eventWhisker).toHaveClass(/insufficient/);
  expect(await eventWhisker.evaluate(el => getComputedStyle(el, '::before').borderTopStyle)).toBe('dashed');
  await expect(page.getByRole('columnheader')).toHaveText(['Група', 'Горизонт', 'Усього', 'Оцінено', 'Незалежні групи', 'Не оцінено',
    'Через якість даних', 'Через перетин', 'Напрям зміни', 'Середнє · 95% інтервал', 'Медіана', 'Мін. / Макс.', 'P25 / P75']);
  await expect(page.getByText('Чому не оцінено', {exact: true})).toBeVisible();
  await expect(page.locator('.research-result')).not.toContainText(/кластер|ензур/i);
  const controlRow = plot.locator('.research-mean-row').filter({hasText: 'Задані точки'});
  await expect(controlRow).toHaveCount(1);
  await expect(controlRow.locator('.research-whisker')).toHaveCount(0);
  await readabilityEvidence(page, 'delta-research-statistics', [1024]);
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByText(/Систематична точка ·/)).toBeVisible();
});

test('history and launch show the ledger warning at 90% and at capacity', async ({page}) => {
  await mockShell(page);
  let used = '460';
  await page.route('**' + stream + '/capacity', route => route.fulfill({json: wire({
    jobs: {used, limit: '512', prunable: '0'}, runs: {used: '12', limit: '512'}, retention_days: '30',
  })}));
  const history = page.getByRole('region', {name: 'Історія запусків', exact: true});
  const label = {name: 'Місткість журналу досліджень'};
  for (const [count, warning, launchWarning] of [
    ['460', '', ''],
    ['461', 'Журнал майже заповнений',
      'Журнал майже заповнений · деталі в історії запусків'],
    ['512', 'Журнал запусків заповнений',
      'Журнал запусків заповнений · новий запуск може бути відхилено, деталі в історії запусків'],
  ]) {
    used = count;
    await page.goto('/?view=research');
    const historyNote = history.getByRole('note', label);
    await expect(historyNote).toContainText(`Запусків ${used} з 512 · результатів 12 з 512`);
    await page.getByRole('button', {name: 'Налаштувати дослідження', exact: true}).click();
    const launchNote = page.locator('.study-preflight').getByRole('note', label);
    if (warning) {
      await expect(historyNote).toContainText(warning);
      await expect(historyNote).toContainText('30 днів');
      await expect(historyNote).toContainText(/збережені результати не видаляються/i);
      await expect(launchNote).toHaveText(launchWarning);
    } else {
      await expect(historyNote).not.toContainText('заповнений');
      await expect(launchNote).toHaveCount(0);
    }
  }
});

test('timeframe shows the rounded bar-limit period and UTC day boundary', async ({page}) => {
  await mockFvg(page);
  await page.goto('/?view=research');
  await page.getByRole('button', {name: 'Налаштувати дослідження', exact: true}).click();
  await page.getByRole('button', {name: 'Crypto', exact: true}).click();
  const select = page.getByRole('combobox', {name: 'Таймфрейм свічок', exact: true});
  await expect(select).toHaveAccessibleDescription(/До 20\s480 свічок: при 1 хв ≈ 14 днів\.$/);
  await select.selectOption('3600');
  await expect(select).toHaveAccessibleDescription(/До 20\s480 свічок: при 1 год ≈ 853 дні\.$/);
  await readabilityEvidence(page, 'delta2-study-timeframe-hour', [1440]);
  await select.selectOption('86400');
  await expect(select).toHaveAccessibleDescription(/До 20\s480 свічок: при 1 день ≈ 56 років\. Межі періоду — 00:00 UTC\.$/);
  await readabilityEvidence(page, 'delta2-study-timeframe-day', [1440]);
});

test('FVG setup rechecks the selected rule and retries the exact frozen request', {tag: '@smoke'}, async ({page}) => {
  await mockFvg(page);
  const run = fvg.bullish;
  // LQA-03: near-full ledger shows the retention note; saved results are never dropped.
  await page.route('**' + stream + '/capacity', route => route.fulfill({json: {
    data: {jobs: {used: '470', limit: '512', prunable: '9'}, runs: {used: '12', limit: '512'}, retention_days: '30'},
    meta: {request_id: '45a6f41b-044e-4c4c-9141-1f9d5582ecc8', series_id: null, revision_id: null,
      config_hash: null, next_cursor: null, truncated: false, quality_summary: null}}}));
  const preflights: unknown[] = [];
  const posts: {body: unknown; key: string}[] = [];
  let releaseFirst!: () => void;
  const holdFirst = new Promise<void>(resolve => { releaseFirst = resolve; });
  let finishFirst!: () => void;
  const firstFinished = new Promise<void>(resolve => { finishFirst = resolve; });
  await page.route('**' + stream + '/preflight', async route => {
    const body = route.request().postDataJSON();
    preflights.push(body);
    if (preflights.length === 1) {
      await holdFirst;
      await route.fulfill({json: run.preflight}).finally(finishFirst);
      return;
    }
    const json = body.start_us === '1735689540000000' ? fvg.unavailable
      : body.direction === 'bearish' ? fvg.bearish.preflight : run.preflight;
    await route.fulfill({json});
  });
  await page.route('**' + stream + '/jobs', route => {
    posts.push({body: route.request().postDataJSON(), key: route.request().headers()['idempotency-key']});
    return posts.length === 1 ? route.abort('failed') : route.fulfill({status: 202, json: run.job});
  });
  await page.route('**' + stream + '/jobs/' + run.job.data.job_id, route => route.fulfill({json: run.terminal}));
  await page.goto('/?view=research');
  const history = page.getByRole('region', {name: 'Історія запусків', exact: true});
  await expect(history.getByRole('note', {name: 'Місткість журналу досліджень'})).toContainText('Запусків 470 з 512 · результатів 12 з 512');
  await expect(history.getByRole('note', {name: 'Місткість журналу досліджень'})).toContainText('старші за 30 днів (зараз 9)');
  await expect(page.getByRole('button', {name: 'Запустити дослідження', exact: true})).toHaveCount(0);
  await page.getByRole('button', {name: 'Налаштувати дослідження', exact: true}).click();
  await page.getByRole('button', {name: 'Crypto', exact: true}).click();
  const rule = page.getByLabel('Вбудоване правило');
  await rule.selectOption('bullish');
  await expect(page.getByLabel('Версія правила')).toHaveValue('strict-three-candle-fvg-v1');
  await expect(page.getByLabel('Свічок до події')).toHaveCount(0);
  await expect(page.getByLabel('Свічок після події')).toHaveCount(0);
  await page.getByLabel('Інструмент і версія даних', {exact: true}).selectOption(run.body.revision_id);
  await page.getByLabel('До (UTC, не включно)', {exact: true}).fill('2025-01-01T00:11');
  await page.getByLabel('Час оцінки (хв, через кому)').fill('1');
  await page.getByLabel('Точки порівняння (UTC μs, необов’язково)').fill(run.body.controls_us[0]);
  // LQA-07: independent observations by default; this fixture was frozen with overlap allowed.
  const overlap = page.getByLabel('Перетин спостережень');
  const dependence = page.getByRole('note').filter({hasText: 'Перетин дозволено'});
  await page.getByText('Додаткові параметри').click();
  await expect(overlap).toHaveValue('reject');
  const ledger = page.getByRole('note', {name: 'Місткість журналу досліджень'});
  await expect(ledger).toHaveCount(2);
  await expect(ledger.first()).toHaveText('Журнал майже заповнений · деталі в історії запусків');
  await expect(ledger.last()).toContainText('Запусків 470 з 512 · результатів 12 з 512');
  await expect(ledger.last()).toContainText('старші за 30 днів (зараз 9)');
  await readabilityEvidence(page, 'research-history');
  await expect(dependence).toHaveCount(0);
  await overlap.selectOption(run.body.overlap);
  await expect(dependence).toBeVisible();
  const check = page.getByRole('button', {name: 'Перевірити дані'});
  const start = page.getByRole('button', {name: 'Запустити дослідження', exact: true});
  const from = page.getByLabel('Від (UTC)', {exact: true});
  await check.click();
  await expect.poll(() => preflights.length).toBe(1);
  await rule.selectOption('bearish');
  await expect(start).toBeDisabled();
  await from.fill('2024-12-31T23:59');
  await check.click();
  await expect(page.getByText('Повноту вибраних даних не підтверджено.', {exact: true})).toBeVisible();
  await expect(start).toBeDisabled();
  await from.fill('2025-01-01T00:00');
  await check.click();
  await expect(start).toBeEnabled();
  await rule.selectOption('low');
  await expect(page.getByLabel('Версія правила')).toHaveValue('strict-window-swing-v1');
  await expect(page.getByLabel('Свічок після події')).toBeVisible();
  await expect(start).toBeDisabled();
  await rule.selectOption('bullish');
  releaseFirst();
  await firstFinished;
  await expect(start).toBeDisabled();
  await check.click();
  await expect(start).toBeEnabled();
  expect(preflights).toEqual([run.body, {...fvg.bearish.body, start_us: '1735689540000000'}, fvg.bearish.body, run.body]);
  await start.click();
  const retry = page.getByRole('button', {name: 'Повторити той самий запит'});
  await expect(retry).toBeEnabled();
  const storage = () => page.evaluate(() => sessionStorage.getItem('liqva.study-intent.v1'));
  const frozen = await storage();
  expect(JSON.parse(frozen!)).toMatchObject({body: {...run.body, quality_sha256: run.preflight.data.quality_sha256}, key: posts[0].key});
  await page.reload();
  await expect(retry).toBeEnabled();
  expect(await storage()).toBe(frozen);
  expect(posts).toHaveLength(1);
  await retry.click();
  await expect(page.getByRole('heading', {name: /FVG Bullish/})).toBeVisible();
  expect(posts).toEqual([posts[0], posts[0]]);
  expect(preflights).toHaveLength(4);
  await expect(page.getByTitle('-0.006278107006')).toBeVisible();
  await expect(page.getByRole('heading', {name: 'Порівняння із заданими точками'})).toBeVisible();
  await expect(page.getByText('Описова різниця середніх змін ціни між подіями й заданими точками.')).toBeVisible();
  await readabilityEvidence(page, 'delta2-study-statistics', [1024]);
});

test('saved FVG shows marker, confirmation, refs, empty statistics and the exact Inspector context', {tag: '@smoke'}, async ({page}) => {
  await mockFvg(page);
  const {body, detail} = fvg.bullish;
  const revisionPath = '/api/v2/native/datasets/' + body.series_id + '/revisions/' + body.revision_id;
  let sourceAvailable = true;
  const sourceRequests: string[] = [];
  await page.route('**' + revisionPath, route => {
    sourceRequests.push(new URL(route.request().url()).pathname);
    return sourceAvailable ? route.fulfill({json: fvg.revision})
      : route.fulfill({status: 503, json: fvg.missingStore});
  });
  await page.route('**' + revisionPath + '/bars?**', route => {
    const url = new URL(route.request().url());
    sourceRequests.push(url.pathname);
    expect(Object.fromEntries(url.searchParams)).toEqual({
      from_us: '1735689600000000', to_us: '1735689780000000', as_of_us: '1735689780000000', tf: '1m',
    });
    return route.fulfill({json: fvg.bars});
  });
  const openRun = (id: string) => page.locator(`a.research-action-link[href*="run=${id}"]`).click();
  await page.setViewportSize({width: 850, height: 900});
  await page.goto('/?view=research');
  await openRun(detail.data.record.id);
  await page.reload();
  await expect(page.getByRole('heading', {name: /FVG Bullish/})).toBeVisible();
  await expect(page.getByTitle('-0.006278107006')).toBeVisible();
  await page.getByRole('button', {name: 'Дані запуску', exact: true}).click();
  const details = page.getByRole('dialog', {name: 'Дані запуску'});
  await details.getByText('Точний протокол і якість', {exact: true}).click();
  await expect(details.getByText('strict-three-candle-fvg-v1 · 60 с · bullish · 3 свічки')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.getByRole('tab', {name: /Спостереження/}).click();
  const rows = page.getByTestId('study-outcome');
  await expect(rows).toHaveCount(6);
  const event = rows.nth(1).getByRole('button');
  await event.focus();
  await page.keyboard.press('Enter');
  const observation = page.getByRole('complementary', {name: 'Обране спостереження'});
  await expect(observation.getByText('Маркер FVG · початок C2')).toContainText('00:01 UTC');
  await expect(observation.getByText('Підтвердження FVG', {exact: false})).toContainText('00:03 UTC');
  await expect(observation.getByText('+6,7961%', {exact: true})).toBeVisible();
  await expect(rows.nth(4)).toContainText('0%');
  await expect(rows.last()).toContainText('Горизонт виходить за межі дослідження');
  await expect(rows.last()).toContainText('Недоступно');
  await observation.getByText('Вхідні свічки (3)', {exact: true}).click();
  await expect(observation.getByTestId('study-input-ref')).toHaveCount(3);
  await expect(observation.getByTestId('study-input-ref').nth(1)).toContainText('1735689660000000');
  const chart = observation.getByRole('link', {name: 'Відкрити три свічки на графіку'});
  const params = new URLSearchParams((await chart.getAttribute('href'))!);
  expect(params.get('native_revision')).toBe(body.revision_id);
  expect(params.get('native_series')).toBe(body.series_id);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await chart.click();
  await expect(page.getByTestId('native-market')).toContainText('3/3 перевірено');
  sourceAvailable = false;
  await page.reload();
  await expect(page.getByRole('alert')).toContainText('Локальне сховище історичних даних зараз недоступне.');
  expect(sourceRequests).toEqual([revisionPath, revisionPath + '/bars', revisionPath]);
  await page.goto('/?view=research');
  await openRun(fvg.empty.detail.data.record.id);
  await expect(page.getByRole('heading', {name: /FVG Bearish/})).toBeVisible();
  await expect(page.getByText('Немає оцінених змін ціни.')).toBeVisible();
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByText('У цій вибірці немає спостережень.')).toBeVisible();
});

test('unresolved legacy intent retries only its original API and opens the original result', {tag: '@smoke'}, async ({page}) => {
  const qualified=JSON.parse(readFileSync(resolve('src/api/qualifiedStudy.fixture.json'),'utf8'));
  await mockShell(page);
  const saved = {version: 'study-intent-v1', body: qualified.frozen_body, key: jobId, job_id: null};
  const posts: any[] = [];
  await page.route('**'+stream+'/jobs', route => {posts.push('unexpected streamed POST'); return route.abort();});
  await page.route('**'+base+'/jobs', route => {
    posts.push({body: route.request().postDataJSON(), key: route.request().headers()['idempotency-key']});
    return route.fulfill({status: 202, json: qualified.accepted_job});
  });
  await page.route('**'+base+'/jobs/'+qualified.terminal_job.data.job_id, route => route.fulfill({json: qualified.terminal_job}));
  await page.route('**'+base+'/history/'+qualified.result.data.record.id, route => route.fulfill({json: qualified.result}));
  await page.goto('/?view=research');
  await page.evaluate(value => sessionStorage.setItem('liqva.study-intent.v1', JSON.stringify(value)), saved);
  await page.reload();
  await expect(page.getByRole('button',{name:'Повторити той самий запит'})).toBeVisible();
  expect(posts).toEqual([]);
  await page.getByRole('button',{name:'Повторити той самий запит'}).click();
  await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', qualified.result.data.record.id);
  expect(posts).toEqual([{body: saved.body, key: saved.key}]);
  expect(new URL(page.url()).searchParams.has('run_format')).toBe(false);
});

test('setup preflight intent uncertainty reload cancel/commit result and explicit new attempt', {tag: '@smoke'},async({page})=>{
  await mockShell(page);
  let eligible=false,preflightOffline=true,state='running',posts:any[]=[],preflights=0;
  const job=()=>({... (state==='cancel_requested'?stages.cancel_response.data:stages.running_response.data),job_id:jobId,mode:'native',state,stage:state,error_code:state==='interrupted'?'process_interrupted':null,run_id:state==='succeeded'?fixture.child.data.record.id:null});
  await page.route('**/api/v2/native/datasets?**',route=>route.fulfill({json:{...native.datasets,data:{items:native.datasets.data.items.slice(0,1),next_after:null}}}));
  await page.route('**'+stream+'/preflight',route=>{
    preflights++;
    return preflightOffline ? route.abort('failed') : route.fulfill({json:admitted(eligible)});
  });
  await page.route('**'+stream+'/jobs',async route=>{posts.push({body:route.request().postDataJSON(),key:route.request().headers()['idempotency-key']});if(posts.length===1)return route.abort('failed');await route.fulfill({status:202,json:{meta:fixture.availability.meta,data:job()}});});
  await page.route('**'+stream+'/jobs/'+jobId,route=>route.fulfill({json:{meta:fixture.availability.meta,data:job()}}));
  await page.route('**'+stream+'/jobs/'+jobId+'/cancel',route=>{state='cancel_requested';return route.fulfill({json:{meta:fixture.availability.meta,data:job()}});});
  await page.route('**'+stream+'/history/'+fixture.child.data.record.id,route=>route.fulfill({json:wire(resultFor(posts[0].body))}));
  await page.route('**'+stream+'/history/'+child+'/statistics', route => route.fulfill({json: statisticsFor(resultFor(posts[0].body))}));
  let pageRequests=0;
  await page.route('**'+stream+'/history/'+child+'/outcomes?**',route=>++pageRequests===1
    ?route.fulfill({status:410,json:{error:{code:'study_unavailable'}}})
    :route.fulfill({json:wire({artifact_id:artifact,outcome_count:0,offset:0,rows:[],next_cursor:null,content_bytes:0})}));
  await page.goto('/?view=research');
  await page.getByRole('button',{name:'Налаштувати дослідження',exact:true}).click();
  await page.getByRole('button', {name: 'Crypto', exact: true}).click();
  await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[0].manifest.revision_id);
  const connectionError = 'Помилка з’єднання або некоректна відповідь сервера.';
  const savedContext = 'Збережені параметри не зупиняють дослідження на сервері.';
  await page.getByRole('button',{name:'Перевірити дані'}).click();
  await expect(page.getByRole('alert')).toHaveText(connectionError);
  expect(posts).toHaveLength(0);
  preflightOffline=false;
  await page.getByRole('button',{name:'Перевірити дані'}).click();
  await expect(page.getByText('Повноту вибраних даних не підтверджено.',{exact:true})).toBeVisible();
  await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeDisabled();expect(posts).toHaveLength(0);
  const evidence=process.env.LIQVA_PR10B_EVIDENCE;
  if(evidence){const {mkdirSync}=await import('node:fs');mkdirSync(evidence,{recursive:true});for(const width of [1440,1280,1024]){await page.setViewportSize({width,height:1000});await page.screenshot({path:resolve(evidence,`setup-unknown-${width}.png`),fullPage:true});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);}}
  eligible=true;await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  await page.getByLabel('Свічок до події',{exact:true}).fill('2');await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeDisabled();
  await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'Запустити дослідження',exact:true}).dblclick();
  await expect(page.getByRole('button',{name:'Повторити той самий запит'})).toBeVisible();expect(posts).toHaveLength(1);
  await expect(page.getByRole('alert')).toHaveText(connectionError + ' ' + savedContext);
  await expect(page.getByText(/Невідомо, чи сервер прийняв запуск\. Не створюйте нову спробу/)).toContainText('Автоматично запит не повторюється.');
  const savedRequest = page.getByText('Технічні деталі збереженого запиту', {exact: true});
  await savedRequest.click();
  await expect(page.getByText('Повтор використовує ті самі параметри й той самий ключ запиту.')).toBeVisible();
  await savedRequest.click();
  await readabilityEvidence(page, 'research-unknown-start');
  await page.reload();expect(posts).toHaveLength(1);await page.getByRole('button',{name:'Повторити той самий запит'}).click();
  await expect(page.getByRole('article',{name:'Стан запуску'})).toContainText('Дослідження триває');expect(posts[1]).toEqual(posts[0]);expect(posts[0].body.quality_sha256).toBe(hash);
  await page.getByRole('navigation').getByRole('button',{name:'Дані',exact:true}).click();await page.getByRole('navigation').getByRole('button',{name:'Дослідження',exact:true}).click();
  await expect(page.getByRole('button',{name:'Скасувати дослідження'})).toBeEnabled();
  if(evidence)await page.screenshot({path:resolve(evidence,'job-active.png'),fullPage:true});
  await page.getByRole('button',{name:'Скасувати дослідження'}).click();await expect(page.getByRole('article',{name:'Стан запуску'})).toContainText('Скасування запитано');
  state='committing';await expect(page.getByRole('button',{name:'Оновити стан'})).toBeEnabled();await page.getByRole('button',{name:'Оновити стан'}).click();await expect(page.getByRole('article',{name:'Стан запуску'})).toContainText('Збереження результату');
  await expect(page.getByRole('button',{name:'Скасувати дослідження'})).toBeDisabled();
  state='succeeded';await expect(page.getByRole('button',{name:'Оновити стан'})).toBeEnabled();await page.getByRole('button',{name:'Оновити стан'}).click();await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', fixture.child.data.record.id);
  await expect(page.getByRole('table')).toContainText('Недоступно');
  expect(pageRequests).toBe(0);
  await page.getByRole('tab',{name:/Спостереження/}).click();
  await expect(page.getByRole('alert')).toContainText('недоступні чи пошкоджені');
  await page.getByRole('button',{name:'Повторити запит'}).click();
  await expect(page.getByText('0 записів')).toBeVisible();
  expect(pageRequests).toBe(2);
  if(evidence)await page.screenshot({path:resolve(evidence,'job-result.png'),fullPage:true});
  expect(posts).toHaveLength(2);expect(preflights).toBe(4);
  await page.getByRole('button',{name:'← До історії'}).click();
  await page.getByRole('button',{name:'Нова спроба'}).click();
  // Reload restores GET-only context; it does not restore an implicit input choice.
  await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeDisabled();
  await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[0].manifest.revision_id);
  await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  state='running';await page.getByRole('button',{name:'Запустити дослідження',exact:true}).click();await expect.poll(()=>posts.length).toBe(3);expect(posts[2].key).not.toBe(posts[0].key);
});

async function rejectedSetup(page:Page,reply:(route:import('@playwright/test').Route)=>Promise<void>){
  await mockShell(page);
  await page.route('**/api/v2/native/datasets?**',route=>route.fulfill({json:{...native.datasets,data:{items:native.datasets.data.items.slice(0,2),next_after:null}}}));
  await page.route('**'+stream+'/preflight',route=>route.fulfill({json:admitted()}));
  await page.route('**'+stream+'/jobs',reply);
  await page.goto('/?view=research');await page.getByRole('button',{name:'Налаштувати дослідження',exact:true}).click();
  await page.getByRole('button', {name: 'Crypto', exact: true}).click();
  await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[0].manifest.revision_id);
  await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'Запустити дослідження',exact:true}).click();
}
for(const code of ['study_unavailable','revision_conflict'])test(`definitive ${code}: explicit editable recovery after reload and fresh preflight`,async({page})=>{
  const posts:any[]=[];
  await rejectedSetup(page,async route=>{posts.push({body:route.request().postDataJSON(),key:route.request().headers()['idempotency-key']});await route.fulfill({status:409,json:{error:{code}}});});
  const back=page.getByRole('button',{name:'Повернутися до форми',exact:true});
  await expect(back).toBeEnabled();
  await expect(page.getByText(/Сервер відхилив запит до створення запуску/)).toContainText('перевірте дані перед новою спробою');
  await page.reload();await expect(back).toHaveCount(0);expect(posts).toHaveLength(1);
  await page.getByRole('button',{name:'Повторити той самий запит'}).click();await expect(back).toBeEnabled();expect(posts[1]).toEqual(posts[0]);expect(posts[0].body.quality_sha256).toBe(hash);
  await back.click();await expect(page.getByLabel('Інструмент і версія даних',{exact:true})).toBeEnabled();
  expect(await page.evaluate(()=>sessionStorage.getItem('liqva.study-intent.v1'))).toBeNull();
  await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeDisabled();
  await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[1].manifest.revision_id);
  await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'Запустити дослідження',exact:true}).click();await expect(back).toBeEnabled();
  expect(posts).toHaveLength(3);expect(posts[2].key).not.toBe(posts[0].key);expect(posts[2].body.revision_id).not.toBe(posts[0].body.revision_id);
});

for(const mode of ['network','idempotency_conflict','study_ledger_unavailable','invalid_response'])test(`ambiguous ${mode} revokes discard proof and retains frozen key/body`,async({page})=>{
  const posts:any[]=[];
  await rejectedSetup(page,async route=>{posts.push({body:route.request().postDataJSON(),key:route.request().headers()['idempotency-key']});
    if(posts.length===1)return route.fulfill({status:409,json:{error:{code:'study_unavailable'}}});
    if(mode==='network')return route.abort();
    if(mode==='invalid_response')return route.fulfill({json:{data:{},meta:fixture.availability.meta}});
    return route.fulfill({status:mode==='idempotency_conflict'?409:503,json:{error:{code:mode}}});
  });
  const back=page.getByRole('button',{name:'Повернутися до форми',exact:true});await expect(back).toBeEnabled();
  await page.getByRole('button',{name:'Повторити той самий запит'}).click();await expect(back).toHaveCount(0);
  await expect(page.getByRole('button',{name:'Повторити той самий запит'})).toBeEnabled();expect(posts[1]).toEqual(posts[0]);expect(posts[0].body.quality_sha256).toBe(hash);
  await page.reload();await expect(page.getByRole('button',{name:'Повторити той самий запит'})).toBeVisible();expect(posts).toHaveLength(2);await expect(back).toHaveCount(0);
  const saved=await page.evaluate(()=>JSON.parse(sessionStorage.getItem('liqva.study-intent.v1')!));expect(saved.key).toBe(posts[0].key);expect(saved.body).toEqual(posts[0].body);
});

test('definitive rejection discard storage failure remains visible and blocks new POST',async({page})=>{
  let posts=0;await rejectedSetup(page,route=>{posts++;return route.fulfill({status:409,json:{error:{code:'revision_conflict'}}});});
  const back=page.getByRole('button',{name:'Повернутися до форми',exact:true});await expect(back).toBeEnabled();
  const saved=await page.evaluate(()=>sessionStorage.getItem('liqva.study-intent.v1'));
  await page.evaluate(()=>{Storage.prototype.removeItem=()=>{throw Error('storage denied');};});await back.click();
  await expect(page.getByRole('alert').filter({hasText:'Не вдалося очистити параметри відхиленого запуску.'})).toBeVisible();
  expect(await page.evaluate(()=>sessionStorage.getItem('liqva.study-intent.v1'))).toBe(saved);expect(posts).toBe(1);
});

test('late preflight cannot authorize changed form; storage failure and corrupt intent block POST',async({page})=>{
  await mockShell(page);let release!:()=>void,requested!:()=>void;const gate=new Promise<void>(r=>release=r),request=new Promise<void>(r=>requested=r);let posts=0;
  await page.route('**/api/v2/native/datasets?**',route=>route.fulfill({json:{...native.datasets,data:{items:native.datasets.data.items.slice(0,1),next_after:null}}}));
  await page.route('**'+stream+'/preflight',async route=>{requested();await gate;await route.fulfill({json:admitted()});});
  await page.route('**'+stream+'/jobs',route=>{posts++;return route.abort();});
  await page.goto('/?view=research');await page.getByRole('button',{name:'Налаштувати дослідження',exact:true}).click();await page.getByRole('button', {name: 'Crypto', exact: true}).click();await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[0].manifest.revision_id);
  await page.getByRole('button',{name:'Перевірити дані'}).click();await request;await page.getByLabel('Свічок до події',{exact:true}).fill('3');release();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeDisabled();
  await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  await page.evaluate(()=>{Storage.prototype.setItem=()=>{throw Error('quota');};});await page.getByRole('button',{name:'Запустити дослідження',exact:true}).click();await expect(page.getByRole('alert').filter({hasText:'Не вдалося зберегти відомості про запуск у вкладці.'})).toBeVisible();expect(posts).toBe(0);
  await page.evaluate(()=>{sessionStorage.clear();});
});

test('known job deep link interrupted/missing/session and corrupt storage never POST',async({page})=>{
  await mockShell(page);let mode='interrupted',posts=0;
  await page.route('**'+base+'/jobs',route=>{posts++;return route.abort();});
  const status=(state:string)=>({json:{meta:fixture.availability.meta,data:{job_id:jobId,state,stage:state,created_us:'1735689600000000',updated_us:'1735689600000000',error_code:state==='interrupted'?'process_interrupted':null,run_id:null}}});
  await page.route('**'+base+'/jobs/'+jobId,route=>route.fulfill(mode==='interrupted'||mode==='running'?status(mode):{status:mode==='session_required'?401:mode==='gone'?410:404,json:{error:{code:mode}}}));
  await page.goto('/?view=research&job='+jobId);await expect(page.getByRole('article',{name:'Стан запуску'})).toContainText('Дослідження перервано');
  mode='not_found';await page.reload();await expect(page.getByRole('alert').first()).toContainText('Запуск не знайдено.');
  await page.getByText('Технічні деталі', {exact: true}).click();
  await expect(page.locator('details[open] code')).toHaveText('not_found');
  // LQA-R2-04: a confirmed-missing job (e.g. pruned) offers an explicit way back, never a POST.
  const job=page.getByRole('article',{name:'Стан запуску'});
  await expect(job).toContainText('Сервер не знає цього запуску');
  await job.getByRole('button',{name:'Повернутися до форми'}).click();
  await expect(page.getByRole('article',{name:'Стан запуску'})).toHaveCount(0);
  expect(new URL(page.url()).searchParams.has('job')).toBe(false);
  const qualified=JSON.parse(readFileSync(resolve('src/api/qualifiedStudy.fixture.json'),'utf8'));
  await page.evaluate(([body,key,id])=>sessionStorage.setItem('liqva.study-intent.v1',JSON.stringify({version:'study-intent-v1',body,key,job_id:id})),[qualified.frozen_body,jobId,jobId]);
  await page.reload();await expect(job).toContainText('Сервер не знає цього запуску');
  await job.getByRole('button',{name:'Повернутися до форми'}).click();
  expect(await page.evaluate(()=>sessionStorage.getItem('liqva.study-intent.v1'))).toBeNull();
  await expect(page.getByRole('group',{name:'Дані та параметри'})).toBeEnabled();
  // Delta review: a tab that already saw `running` and then gets 404/410 also offers the exit.
  for(const gone of ['not_found','gone']){
    await page.evaluate(([body,key,id])=>sessionStorage.setItem('liqva.study-intent.v1',JSON.stringify({version:'study-intent-v1',body,key,job_id:id})),[qualified.frozen_body,jobId,jobId]);
    mode='running';await page.goto('/?view=research&job='+jobId);
    await expect(job.getByRole('button',{name:'Скасувати дослідження'})).toBeVisible();
    mode=gone;await job.getByRole('button',{name:'Оновити стан'}).click();
    await expect(job).toContainText('Сервер не знає цього запуску');
    await expect(job.getByRole('button',{name:'Скасувати дослідження'})).toHaveCount(0);
    expect(await page.evaluate(()=>sessionStorage.getItem('liqva.study-intent.v1'))).not.toBeNull();
    expect(new URL(page.url()).searchParams.get('job')).toBe(jobId);
    await job.getByRole('button',{name:'Повернутися до форми'}).click();
    expect(await page.evaluate(()=>sessionStorage.getItem('liqva.study-intent.v1'))).toBeNull();
    expect(new URL(page.url()).searchParams.has('job')).toBe(false);
  }
  mode='session_required';await page.goto('/?view=research&job='+jobId);await expect(page.getByRole('heading',{name:'Потрібна локальна сесія'})).toBeVisible();
  await page.evaluate(()=>sessionStorage.setItem('liqva.study-intent.v1','{broken'));
  await page.goto('/?view=research');await expect(page.getByRole('alert')).toContainText('Збережені параметри пошкоджено');expect(posts).toBe(0);
});

test('saved streamed statistics retry and keep late reads out of the next run', {tag: '@smoke'}, async ({page}) => {
  await mockShell(page);
  const qualified = JSON.parse(readFileSync(resolve('src/api/qualifiedStudy.fixture.json'), 'utf8'));
  const body = {...qualified.frozen_body, controls_us: []};
  const first = resultFor(body);
  const second = resultFor(body, parent);
  const fixtureArtifact = artifact.replace(/a$/, 'b');
  Object.assign(second.record, {mode: 'synthetic', artifact_id: fixtureArtifact});
  Object.assign(second, {availability: 'synthetic', quality_scope: 'synthetic-fixture', source_record_sha256: null,
    executor: null, prepared_bars_sha256: null});
  second.protocol.series.bars.dataset.revision_id = 'streamed-study-fixture-v1';
  second.protocol.series.bars.quality.profile_id = 'streamed-study-fixture-v1';
  await page.route('**'+stream+'/history?**', route => route.fulfill({json: wire({
    runs: [first.record, second.record].sort((a, b) => b.id.localeCompare(a.id)), next_after: null,
  })}));
  await page.route('**'+stream+'/history/'+child, route => route.fulfill({json: wire(first)}));
  await page.route('**'+stream+'/history/'+parent, route => route.fulfill({json: wire(second)}));
  let requested!: () => void, release!: () => void, completed!: () => void;
  const requestedPage = new Promise<void>(resolve => {requested = resolve;});
  const responseGate = new Promise<void>(resolve => {release = resolve;});
  const completedPage = new Promise<void>(resolve => {completed = resolve;});
  let statsRequested!: () => void, statsCompleted!: () => void;
  const requestedStats = new Promise<void>(resolve => {statsRequested = resolve;});
  const completedStats = new Promise<void>(resolve => {statsCompleted = resolve;});
  await page.route('**'+stream+'/history/'+child+'/statistics', async route => {
    statsRequested();
    await responseGate;
    try { await route.fulfill({status: 410, json: {error: {code: 'study_unavailable'}}}); }
    finally { statsCompleted(); }
  });
  let attempts = 0;
  await page.route('**'+stream+'/history/'+parent+'/statistics', route => ++attempts === 1 ?
    route.fulfill({status: 410, json: {error: {code: 'study_unavailable'}}}) : route.fulfill({json: statisticsFor(second)}));
  let requestedObservations = false;
  await page.route('**'+stream+'/history/'+child+'/outcomes?**', async route => {
    requestedObservations = true;
    requested();
    await responseGate;
    try { await route.fulfill({status: 410, json: {error: {code: 'study_unavailable'}}}); }
    finally { completed(); }
  });
  await page.route('**'+stream+'/history/'+parent+'/outcomes?**', route => {
    expect(new URL(route.request().url()).searchParams.has('cursor')).toBe(false);
    return route.fulfill({json: wire({artifact_id: fixtureArtifact, outcome_count: 0, offset: 0, rows: [], next_cursor: null, content_bytes: 0})});
  });
  await page.goto('/?view=research');
  await expect(page.getByText('Внутрішні синтетичні дані', {exact: true})).toBeVisible();
  await page.getByRole('link', {name: 'Відкрити результат запуску '+child}).click();
  try {
    await requestedStats;
    await expect(page.getByText('Завантаження статистики…')).toBeVisible();
    expect(requestedObservations).toBe(false);
    await page.getByRole('tab', {name: /Спостереження/}).click();
    await requestedPage;
    await expect(page.getByText('Завантаження спостережень…')).toBeVisible();
    await page.getByRole('button', {name: '← До історії'}).click();
    await page.getByRole('link', {name: 'Відкрити результат запуску '+parent}).click();
    await expect(page.getByRole('alert')).toContainText('файли недоступні');
    await page.getByRole('button', {name: 'Повторити запит'}).click();
    await expect(page.getByText('Немає оцінених змін ціни.')).toBeVisible();
    await expect(page.getByRole('cell', {name: 'Недоступно', exact: true}).first()).toBeVisible();
    await expect(page.getByText('Порівняння із заданими точками')).toHaveCount(0);
    await page.getByRole('tab', {name: /Спостереження/}).click();
    await expect(page.getByText('0 записів')).toBeVisible();
  } finally { release(); }
  await Promise.all([completedPage, completedStats]);
  await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', parent);
  await expect(page.getByText('0 записів')).toBeVisible();
  await page.getByRole('tab', {name: 'Статистика'}).click();
  await expect(page.getByText('Немає оцінених змін ціни.')).toBeVisible();
  expect(attempts).toBe(2);
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('path outcomes: barrier fields reach the frozen request and rows show MFE/MAE and first touch', async ({page}) => {
  await mockFvg(page);
  const run = fvg.bullish;
  const barriers = {upper_bps: '150', lower_bps: '100'};
  const preflights: any[] = [];
  const posts: any[] = [];
  await page.route('**' + stream + '/preflight', route => {preflights.push(route.request().postDataJSON()); return route.fulfill({json: run.preflight});});
  await page.route('**' + stream + '/jobs', route => {posts.push(route.request().postDataJSON()); return route.fulfill({status: 202, json: run.job});});
  await page.route('**' + stream + '/jobs/' + run.job.data.job_id, route => route.fulfill({json: run.terminal}));
  const url = '**' + stream + '/history/' + run.detail.data.record.id;
  const detail = structuredClone(run.detail);
  detail.data.protocol.path_barriers = barriers;
  await page.route(url, route => route.fulfill({json: detail}));
  const outcomes = structuredClone(run.outcomes);
  for (const row of outcomes.data.rows) row.path = row.reason === null
    ? {mfe_ratio: '0.020000000000', mae_ratio: '-0.004000000000', touch: 'upper', touch_available_at_us: row.end.available_at_us, reason: null}
    : {mfe_ratio: null, mae_ratio: null, touch: null, touch_available_at_us: null, reason: 'outcome_unavailable'};
  outcomes.data.content_bytes = outcomes.data.rows.reduce((n: number, r: unknown) => n + JSON.stringify(r).length + 1, 0);
  await page.route(url + '/outcomes?**', route => route.fulfill({json: outcomes}));
  await page.goto('/?view=research');
  await page.getByRole('button', {name: 'Налаштувати дослідження', exact: true}).click();
  await page.getByRole('button', {name: 'Crypto', exact: true}).click();
  await page.getByLabel('Вбудоване правило').selectOption('bullish');
  await page.getByLabel('Інструмент і версія даних', {exact: true}).selectOption(run.body.revision_id);
  await page.getByLabel('До (UTC, не включно)', {exact: true}).fill('2025-01-01T00:11');
  await page.getByLabel('Час оцінки (хв, через кому)').fill('1');
  await page.getByLabel('Точки порівняння (UTC μs, необов’язково)').fill(run.body.controls_us[0]);
  await page.getByText('Додаткові параметри').click();
  await page.getByLabel('Перетин спостережень').selectOption(run.body.overlap);
  await page.getByLabel('Шлях ціни: MFE/MAE і перше торкання').check();
  const check = page.getByRole('button', {name: 'Перевірити дані'});
  for (const bad of ['0', '1.234', 'abc', '1000.01']) {
    await page.getByLabel(/^Ціль, %/).fill(bad);
    await expect(check).toBeDisabled();  // An invalid barrier is never a request.
  }
  expect(preflights).toHaveLength(0);
  await page.getByLabel(/^Ціль, %/).fill('1.5');
  await page.getByLabel(/^Інвалідація, %/).fill('1');
  for (const width of [1440, 1024]) {
    await page.setViewportSize({width, height: 900});
    for (const label of ['Шлях ціни: MFE/MAE і перше торкання', 'Систематичні точки (baseline)']) {
      const checkbox = page.getByRole('checkbox', {name: label, exact: true});
      await expect(checkbox).toHaveCSS('width', '18px');
      await expect(checkbox).toHaveCSS('height', '18px');
      expect(await checkbox.evaluate(input => {
        const text = input.nextSibling!;
        const range = document.createRange();
        range.selectNodeContents(text);
        const labelBounds = range.getBoundingClientRect();
        const box = input.getBoundingClientRect();
        return range.getClientRects().length === 1 &&
          labelBounds.left >= box.right && labelBounds.top < box.bottom && labelBounds.bottom > box.top;
      })).toBe(true);
    }
  }
  const pricePath = page.getByRole('checkbox', {name: 'Шлях ціни: MFE/MAE і перше торкання', exact: true});
  await pricePath.press('Tab');
  await page.keyboard.press('Shift+Tab');
  await expect(pricePath).toBeFocused();
  await expect(pricePath).toHaveCSS('outline-width', '2px');
  await page.evaluate(() => window.scrollTo(0, 0));
  await readabilityEvidence(page, 'delta-research-setup', [1440, 1024]);
  await check.click();
  await expect.poll(() => preflights.length).toBe(1);
  expect(preflights[0]).toEqual({...run.body, path: barriers});
  // B2: the baseline checkbox adds only the literal `true`; unchecking removes it again.
  const baselineBox = page.getByLabel('Систематичні точки (baseline)');
  await baselineBox.check();
  await check.click();
  await expect.poll(() => preflights.length).toBe(2);
  expect(preflights[1]).toEqual({...run.body, path: barriers, baseline: true});
  await baselineBox.uncheck();
  await check.click();
  await expect.poll(() => preflights.length).toBe(3);
  expect(preflights[2]).toEqual({...run.body, path: barriers});
  await page.getByRole('button', {name: 'Запустити дослідження', exact: true}).click();
  await expect.poll(() => posts.length).toBe(1);
  expect(posts[0]).toEqual({...run.body, path: barriers, quality_sha256: run.preflight.data.quality_sha256});
  await expect(page.getByRole('heading', {name: /FVG Bullish/})).toBeVisible();
  await expect(page.getByText('Шлях ціни: ціль +1,5% · інвалідація −1%')).toBeVisible();
  await expect(page.getByText(/Ціна старту не є ціною виконання; ціль та інвалідація — описові мітки/)).toBeVisible();
  await page.getByRole('tab', {name: /Спостереження/}).click();
  await expect(page.getByRole('columnheader', {name: 'MFE / MAE'})).toBeVisible();
  // Path tables: no word is broken inside a cell, and headers do not overlap, at any width.
  for (const width of [1440, 1280, 1024]) {
    await page.setViewportSize({width, height: 1000});
    const cells = page.locator('.observation-table th, .observation-table td');
    const broken = await cells.evaluateAll(nodes => nodes.filter(node => {
      const style = getComputedStyle(node);
      const probe = document.createElement('span');
      probe.style.font = style.font;
      probe.style.whiteSpace = 'nowrap';
      document.body.append(probe);
      const room = node.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
      const words = (node.textContent ?? '').split(/\s+/).filter(Boolean);
      const tooWide = words.some(word => { probe.textContent = word; return probe.getBoundingClientRect().width > room + 1; });
      probe.remove();
      return tooWide;
    }).map(node => node.textContent));
    expect(broken).toEqual([]);
  }
  await expect(page.getByRole('cell', {name: 'Ціль', exact: true}).first()).toBeVisible();
});
