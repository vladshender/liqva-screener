import { expect, test, type Page, type Route } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import recorded from '../src/api/fixtures/hypothesis/recorded.json' with {type:'json'};
import compared from '../src/api/fixtures/hypothesis/comparison.json' with {type:'json'};
import gbpusd from '../src/api/fixtures/hypothesis/summary-gbpusd.json' with {type:'json'};
import tickSeries from '../src/api/fixtures/fx-study/catalog.json' with {type:'json'};
import native from '../src/api/native.fixture.json' with {type:'json'};
import sync from '../src/api/sync.fixture.json' with {type:'json'};
import research from '../src/api/research.fixture.json' with {type:'json'};
import instruments from './native-catalog.fixture.json' with {type:'json'};

test.use({locale:'uk-UA', viewport:{width:1440,height:900}});

const base = '/api/v2/research/hypotheses', stream = '/api/v2/research/streamed';
type Answer = {status: number; json: unknown};
type Body = typeof recorded.body;
const us = (date: string) => String(BigInt(Date.parse(date + 'T00:00:00Z')) * 1000n);
const ok = (data: unknown): Answer => ({status:200, json:{...recorded.emptyHistory.json, data}});
const JOB = '10000000-0000-4000-8000-0000000000aa';
const year = {start_us:us('2025-01-01'), end_us:us('2026-01-01'), loaded_minutes:'525600', observed_minutes:'370000'};
const [euro] = recorded.catalog.json.data.series;
const pound = {...euro, series_id:'s2_'+'b'.repeat(64), coverage:year, profile:{...euro.profile, symbol:'GBPUSD',
  instrument:{...euro.profile.instrument, symbol:'GBPUSD', base_currency:'GBP'}}};
const ticks = {...tickSeries.data.series.find(s => s.series_family === 'fx-ticks-bid-v1')!, coverage:year};
const M1 = {...pound, series_id:'s2_'+'c'.repeat(64), profile:euro.profile};
const dataset = (body: Body, series: {profile: unknown} = pound) => ({...recorded.preflight.json.data.source.dataset, series_id:body.series_id,
  revision_id:body.revision_id, manifest_sha256:body.manifest_sha256, identity_json:JSON.stringify(series.profile)});
const passed = (body: Body, series: {profile: unknown} = pound) => ok({available:true, reason:null, source:{dataset:dataset(body, series),
  grids:recorded[body.zone_tf_s === 3600 ? 'preflight' : 'preflight5m'].json.data.source.grids.map(g => ({...g, session_bars:1000, usable_bars:986}))}});
type JobName = 'started'|'reading'|'evaluating'|'writing'|'cancelRequested'|'cancelled'|'failed'|'timeout'|'interrupted'|'job_succeeded';
const jobAnswer = (name: JobName): Answer => {
  const text = JSON.stringify(recorded[name].json).replaceAll(recorded[name].json.data.job_id, JOB);
  const json = JSON.parse(text);
  if (json.data.progress?.stage === 'reading') json.data.progress.through_us = us('2025-07-02');
  return {status:recorded[name].status, json};
};
const poundBody = {...recorded.body, series_id:pound.series_id, direction:'short', zone_tf_s:300, start_us:year.start_us, end_us:year.end_us,
  parameters:{...recorded.detail_succeeded.json.data.request.parameters}};
const poundResult = (summary: unknown = gbpusd) => ok({...recorded.detail_succeeded.json.data, censored:[], event_count:40000, request:poundBody, summary,
  spec:{...recorded.detail_succeeded.json.data.spec, direction:'short', zone_tf_s:300, return_bars:48},
  source:{dataset:dataset(poundBody as unknown as Body), grids:recorded.preflight5m.json.data.source.grids}});
const row = (id: string, time: string, changes = {}) => ({id, created_us:String(BigInt(Date.parse(time+'Z')) * 1000n), symbol:'GBPUSD', series_family:'fx-m1-bid-v1',
  direction:'short', zone_tf_s:300, observation_tf_s:300, start_us:year.start_us, end_us:year.end_us,
  parameters:recorded.detail_succeeded.json.data.request.parameters, candidates:8200, reached:567, ...changes});
const empty = {symbol:null, series_family:null, direction:null, zone_tf_s:null, observation_tf_s:null, start_us:null, end_us:null, parameters:null, candidates:null, reached:null};
const other = (n: number) => `20000000-0000-4000-8000-00000000000${n}`;
const history = (runs: unknown[], next_after: string | null = null) => ok({runs, next_after});

const byName = (page: Page, name: string) => tab(page).getByRole('button', {name, exact:true});
const tab = (page: Page) => page.getByRole('region', {name:'Гіпотеза FVG', exact:true});
const verify = (page: Page) => byName(page, 'Перевірити дані');
const launch = (page: Page) => byName(page, 'Запустити гіпотезу');
const list = (page: Page) => tab(page).getByRole('region', {name:'Історія гіпотез', exact:true});
const result = (page: Page) => tab(page).getByRole('region', {name:'Результат гіпотези', exact:true});
const screens = process.env.LIQVA_E3_SCREENS;
async function screenshot(page: Page, name: string) {
  if (!screens) return;
  mkdirSync(screens, {recursive:true});
  await page.screenshot({path:resolve(screens, name+'.png'), fullPage:true, animations:'disabled'});
}

/** The API is a set of replaceable answers; every hypothesis request is recorded. */
async function shell(page: Page) {
  const calls: {path: string; body: Body; key: string | undefined}[] = [];
  const api = {
    calls, made: (path: string) => calls.filter(call => call.path === path),
    series: [pound, M1] as unknown[], study: null as Answer | null,
    check: (body: Body): Answer | Promise<Answer> => passed(body), start: (): Answer | Promise<Answer> | null => jobAnswer('started'),
    job: (): Answer | Promise<Answer> => jobAnswer('evaluating'), cancel: (): Answer => jobAnswer('cancelRequested'),
    history: (_after: string | null): Answer => history([]), detail: (_id: string): Answer => poundResult(),
  };
  const send = (route: Route, answer: Answer) => route.fulfill({status:answer.status, json:answer.json});
  await page.route('**/api/**', async route => {
    const request = route.request(), url = new URL(request.url()), p = url.pathname;
    if (p.startsWith(base)) {
      const path = p.slice(base.length);
      calls.push({path, body:request.postDataJSON(), key:request.headers()['idempotency-key']});
      if (path === '/preflight') return send(route, await api.check(request.postDataJSON()));
      if (path === '/jobs') { const answer = await api.start(); return answer ? send(route, answer) : route.abort('connectionreset'); }
      if (path.endsWith('/cancel')) return send(route, api.cancel());
      if (path.startsWith('/jobs/')) return send(route, await api.job());
      return send(route, path === '/history' ? api.history(url.searchParams.get('after')) : api.detail(path.slice('/history/'.length)));
    }
    if (p.startsWith(stream+'/jobs/') && api.study) return send(route, api.study);
    const wire = (data: unknown) => ({data, meta:tickSeries.meta});
    const data = p === stream+'/fx-series' ? wire({series:api.series}) : p === stream+'/history' ? wire({runs:[],next_after:null}) :
      p === stream+'/capacity' ? wire({jobs:{used:'0',limit:'512',prunable:'0'},runs:{used:'0',limit:'512'},retention_days:'30'}) :
      p === '/api/v2/research/availability' ? research.availability :
      p === '/api/v1/session' ? {data:{csrf_token:'x'.repeat(32),mode:'historical_research'}} :
      p === '/api/v2/native/datasets' ? native.datasets : p === '/api/v2/native/status' ? native.status : p === '/api/v2/instruments' ? instruments :
      p === '/api/v2/datasets' ? {data:[],meta:{request_id:tickSeries.meta.request_id,contract_version:'v2',truncated:false,availability:'unavailable',reason:'no_imported_datasets'}} :
      p === '/api/v1/source-files' ? {data:[]} : p === '/api/v2/sync/config' ? sync.unconfigured : null;
    return data ? route.fulfill({json:data}) : route.fulfill({status:404,json:{error:{code:'not_found'}}});
  });
  return api;
}
const gate = () => { let release = () => {}; const opened = new Promise<void>(done => { release = done; }); return {opened, release: () => release()}; };
async function openForm(page: Page) {
  await page.goto('/?view=research');
  await page.getByRole('tab', {name:'Гіпотеза'}).click();
  await expect(tab(page).getByLabel('Інструмент', {exact:true})).toBeVisible();
  await tab(page).getByLabel('Інструмент', {exact:true}).selectOption('GBPUSD');
  await byName(page, 'Short · вниз').click();
}
async function start(page: Page) {
  await verify(page).click();
  await launch(page).click();
}

test('1 checks the default year and creates one run from a double click @smoke', async ({page}) => {
  const api = await shell(page), checking = gate(), starting = gate();
  api.history = () => history([row(other(3), '2026-12-22T14:55:07'), row(other(2), '2026-12-22T14:31:00', {symbol:'EURUSD', direction:'long', candidates:8288}),
    row(other(1), '2026-12-22T14:12:40', {zone_tf_s:3600, candidates:564, reached:39})]);
  api.check = async body => { await checking.opened; return passed(body); };
  api.start = async () => { await starting.opened; return jobAnswer('started'); };
  await openForm(page);
  await expect(page).toHaveURL(/view=research&tab=hypothesis&/);
  await expect(tab(page).getByLabel('Від (UTC)')).toHaveValue('2025-01-01T00:00');
  await expect(tab(page).getByLabel('До (UTC, не включно)')).toHaveValue('2026-01-01T00:00');
  await expect(tab(page).getByText('вибрано автоматично')).toBeVisible();
  await expect(launch(page)).toBeDisabled();
  await verify(page).click();
  await expect(byName(page, 'Перевіряємо…')).toBeDisabled();
  await screenshot(page, 'H2-checking');
  checking.release();
  await expect(tab(page).getByText('Повних даних 98,6% · потрібно щонайменше 90%')).toBeVisible();
  await screenshot(page, 'H1-form');
  await launch(page).dblclick();
  await expect(byName(page, 'Готуємо запуск…')).toBeDisabled();
  await expect(tab(page).getByLabel('Від (UTC)')).toBeDisabled();
  await screenshot(page, 'H2-preparing');
  starting.release();
  await expect(tab(page).getByRole('heading', {name:'Гіпотеза рахується'})).toBeVisible();
  await expect(page).toHaveURL(new RegExp('hypothesis_job='+JOB));
  const sent = api.made('/jobs');
  expect(sent).toHaveLength(1);
  expect(sent[0].body).toEqual(api.made('/preflight')[0].body);
  expect(sent[0].body).toMatchObject({series_id:pound.series_id, start_us:year.start_us, end_us:year.end_us, direction:'short', zone_tf_s:300,
    parameters:{rejection_bars:12, target_bars:96, swing_left:2, swing_right:2, wick_numerator:1, wick_denominator:2}});
  expect(sent[0].body.parameters).not.toHaveProperty('return_bars');
});

test('form problems stay next to their fields and never reach the server', async ({page}) => {
  const api = await shell(page);
  await openForm(page);
  const from = tab(page).getByLabel('Від (UTC)'), to = tab(page).getByLabel('До (UTC, не включно)');
  await to.fill('2026-02-01T00:00');
  await expect(tab(page).getByRole('alert')).toContainText('Дані GBPUSD закінчуються 31.12.2025. Виберіть кінець не пізніше 01.01.2026, 00:00 (UTC).');
  await expect(to).toHaveAttribute('aria-invalid', 'true');
  await screenshot(page, 'H6-period-outside');
  await byName(page, 'Поставити кінець даних').click();
  await from.fill('2025-01-01T10:05');
  await byName(page, '1 год').click();
  await expect(from).toHaveAccessibleDescription('Для зони 1 год вкажіть цілу годину, наприклад 10:00.');
  await from.fill('2025-01-01T00:00');
  await tab(page).getByText('Додаткові параметри', {exact:true}).click();
  const returns = tab(page).getByLabel('Чекати повернення, свічок 5 хв'), wick = tab(page).getByLabel('Тінь: частка свічки, від');
  await expect(returns).toHaveValue('288');
  await byName(page, '5 хв').click();
  await expect(returns).toHaveValue('48');
  await screenshot(page, 'H1-parameters');
  await returns.fill('60');
  await byName(page, '1 год').click();
  await expect(returns).toHaveValue('60');
  await expect(returns).toHaveAccessibleDescription('= 5 год');
  await wick.fill('3/2');
  await expect(wick).toHaveAccessibleDescription('Введіть частку від 0/1 до 1/1, наприклад 1/2.');
  await expect(verify(page)).toBeDisabled();
  await byName(page, 'Типові значення').click();
  await expect(returns).toHaveValue('288');
  await verify(page).click();
  await expect(launch(page)).toBeEnabled();
  await byName(page, 'Long · вгору').click();
  await expect(launch(page)).toBeDisabled();
  expect(api.made('/preflight')).toHaveLength(1);
  api.series = [{...pound, coverage:{...year, start_us:us('2023-01-01'), loaded_minutes:'1', observed_minutes:'1'}}];
  await tab(page).getByText('Технічні деталі джерела').click();
  await byName(page, 'Оновити список даних').click();
  await from.fill('2024-06-01T00:00');
  await expect(tab(page).getByRole('alert')).toContainText('Гіпотеза рахується щонайбільше за один рік.');
  await screenshot(page, 'H6-period-year');
  await byName(page, 'Скоротити до року').click();
  await expect(to).toHaveValue('2025-06-01T00:00');
});

test('names a problem hidden in the collapsed parameters and leads to its field', async ({page}) => {
  const api = await shell(page);
  await openForm(page);
  const title = tab(page).getByText('Додаткові параметри', {exact:true}), section = tab(page).locator('details.hypothesis-parameters');
  const line = section.locator('summary'), check = tab(page).getByRole('region', {name:'Перевірка перед запуском'});
  const target = tab(page).getByLabel('Чекати цілі, свічок 5 хв'), wick = tab(page).getByLabel('Тінь: частка свічки, від'), from = tab(page).getByLabel('Від (UTC)');
  await expect(line).toContainText('ціль до 96');
  await expect(check).not.toContainText('Спершу виправте');
  await title.click();
  await target.fill('');
  await title.click();
  await expect(target).toBeHidden();
  await expect(line.getByText('Виправте поле «Чекати цілі»', {exact:true})).toBeVisible();
  await expect(line).not.toContainText('Повернення до');
  await expect(check.getByRole('status')).toHaveText('Спершу виправте: «Чекати цілі»');
  await expect(verify(page)).toBeDisabled();
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
    await screenshot(page, `B-collapsed-problem-${width}`);
  }
  await byName(page, 'Перейти до поля').click();
  await expect(target).toBeFocused();
  await wick.fill('3/2');
  await title.click();
  await expect(line.getByText('Виправте поля «Чекати цілі», «Тінь»', {exact:true})).toBeVisible();
  // The period comes first in the form; its own field needs no section opened.
  await from.fill('');
  await expect(check.getByRole('status')).toHaveText('Спершу виправте: «Від», «Чекати цілі», «Тінь»');
  await byName(page, 'Перейти до поля').click();
  await expect(from).toBeFocused();
  await expect(target).toBeHidden();
  await from.fill('2025-01-01T00:00');
  await byName(page, 'Перейти до поля').click();
  await byName(page, 'Типові значення').click();
  await expect(check).not.toContainText('Спершу виправте');
  await expect(byName(page, 'Перейти до поля')).toHaveCount(0);
  await title.click();
  await expect(line).toContainText('ціль до 96');
  await expect(verify(page)).toBeEnabled();
  expect(api.made('/preflight')).toHaveLength(0);
});

test('tells similar runs in the history apart', async ({page}) => {
  const api = await shell(page), usual = recorded.detail_succeeded.json.data.request.parameters;
  api.history = () => history([
    row(other(4), '2026-12-22T14:55:07', {parameters:{...usual, target_bars:48, swing_left:3, swing_right:3}, candidates:8178, reached:566}),
    row(other(3), '2026-12-22T14:42:19', {parameters:{...usual, return_bars:96}, candidates:8178, reached:702}),
    row(other(2), '2026-12-22T14:31:00', {parameters:{...usual, return_bars:48}, candidates:8178, reached:611}),
    row(other(1), '2026-12-22T14:12:40', {candidates:0, reached:0})]);
  await page.goto('/?view=research&tab=hypothesis');
  const rows = list(page).getByRole('listitem');
  await expect(rows.nth(0)).toContainText(/Ціль: 566 з 8.178 \(6,9%\)Змінено: чекати цілі 48 · Swing 3 \/ 3/);
  await expect(rows.nth(1)).toContainText(/Ціль: 702 з 8.178 \(8,6%\)Змінено: чекати повернення 96/);
  await expect(rows.nth(2)).toContainText(/Ціль: 611 з 8.178 \(7,5%\)/);
  await expect(rows.nth(2)).not.toContainText('Змінено');
  await expect(rows.nth(3)).toContainText('Зон не знайдено');
  await expect(rows.nth(0).getByRole('link', {name:/GBPUSD · Short · зона 5 хв, 01\.01–31\.12\.2025, змінено: чекати цілі 48 · Swing 3 \/ 3, 22\.12\.2026/})).toBeVisible();
  await expect(rows.nth(2).getByRole('link')).toHaveAccessibleName(/^(?!.*змінено)/);
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
    await screenshot(page, `C-history-${width}`);
  }
});

test('a stale check is dropped and never overlaps the next one', async ({page}) => {
  const api = await shell(page), first = gate();
  api.check = async body => { await first.opened; return passed(body); };
  await openForm(page);
  await verify(page).click();
  await byName(page, 'Long · вгору').click();
  await expect(byName(page, 'Перевіряємо…')).toBeDisabled();
  await page.getByRole('button', {name:'Дані', exact:true}).click();
  await page.getByRole('button', {name:'Дослідження', exact:true}).click();
  await expect(byName(page, 'Перевіряємо…')).toBeDisabled();
  first.release();
  await expect(verify(page)).toBeEnabled();
  await expect(tab(page).getByText('Перевірку пройдено')).toHaveCount(0);
  await expect(launch(page)).toBeDisabled();
  expect(api.made('/preflight')).toHaveLength(1);
});

test('3 restores a run after a reload and does not open a finished one by itself', async ({page}) => {
  const api = await shell(page), restoring = gate();
  await openForm(page);
  await start(page);
  await expect(tab(page).getByRole('heading', {name:'Гіпотеза рахується'})).toBeVisible();
  api.job = async () => { await restoring.opened; return jobAnswer('evaluating'); };
  await page.reload();
  await expect(tab(page).getByRole('heading', {name:'Відновлюємо стан запуску…'})).toBeVisible();
  await screenshot(page, 'H2-restored');
  restoring.release();
  await expect(tab(page).locator('.hypothesis-stages [aria-current]')).toContainText('Перевіряємо зони');
  await expect(tab(page).getByText('GBPUSD · Short · зона 5 хв · 01.01–31.12.2025')).toBeVisible();
  api.job = () => jobAnswer('job_succeeded');
  await page.goto('about:blank');
  await page.goto('/?view=research&tab=hypothesis&hypothesis_job='+JOB);
  await expect(tab(page).getByRole('heading', {name:'Результат збережено'})).toBeVisible();
  await screenshot(page, 'H2-saved');
  await expect(result(page)).toHaveCount(0);
  expect(api.made('/jobs')).toHaveLength(1);
  await byName(page, 'Нова гіпотеза').click();
  await expect(verify(page)).toBeEnabled();
  await expect(tab(page).getByRole('button', {name:'Short · вниз'})).toHaveAttribute('aria-pressed', 'true');
  await expect(page).not.toHaveURL(/hypothesis_job/);
  expect(await page.evaluate(() => sessionStorage.getItem('liqva.hypothesis-intent.v1'))).toBeNull();
});

test('4 repeats a lost launch with the same key and body @smoke', async ({page}) => {
  const api = await shell(page);
  api.start = () => null;
  await openForm(page);
  await start(page);
  await expect(tab(page).getByRole('alert')).toContainText('Невідомо, чи запуск створено');
  await expect(byName(page, 'Повернутися до форми')).toHaveCount(0);
  await screenshot(page, 'H2-unknown');
  await page.reload();
  await expect(tab(page).getByRole('alert')).toContainText('Невідомо, чи запуск створено');
  expect(api.made('/jobs')).toHaveLength(1);
  api.start = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await byName(page, 'Повторити той самий запит').click();
  await expect.poll(() => api.made('/jobs').length).toBe(2);
  await expect(tab(page).getByRole('alert')).toContainText('Невідомо, чи запуск створено');
  api.start = () => jobAnswer('failed');
  await byName(page, 'Повторити той самий запит').click();
  await expect(tab(page).getByRole('alert')).toContainText('Гіпотезу не пораховано');
  const sent = api.made('/jobs');
  expect(sent).toHaveLength(3);
  expect(new Set(sent.map(call => call.key)).size).toBe(1);
  expect(sent[0].key).toMatch(/^[0-9a-f-]{36}$/);
  expect(new Set(sent.map(call => JSON.stringify(call.body))).size).toBe(1);
});

test('a launch answer that arrives away from the page is not lost', async ({page}) => {
  const api = await shell(page), starting = gate();
  api.start = async () => { await starting.opened; return jobAnswer('started'); };
  await openForm(page);
  await start(page);
  await expect(byName(page, 'Готуємо запуск…')).toBeVisible();
  await page.getByRole('button', {name:'Дані', exact:true}).click();
  await page.getByRole('button', {name:'Дослідження', exact:true}).click();
  await expect(byName(page, 'Готуємо запуск…')).toBeVisible();
  await page.getByRole('button', {name:'Дані', exact:true}).click();
  starting.release();
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem('liqva.hypothesis-intent.v1'))).toContain(JOB);
  await page.getByRole('button', {name:'Дослідження', exact:true}).click();
  await expect(tab(page).getByRole('heading', {name:'Гіпотеза рахується'})).toBeVisible();
  expect(api.made('/jobs')).toHaveLength(1);
});

test('5 cancels a run and explains the ones that ended without a result', async ({page}) => {
  const api = await shell(page);
  await openForm(page);
  await start(page);
  await expect(byName(page, 'Скасувати запуск')).toBeVisible();
  api.job = () => jobAnswer('cancelRequested');
  await byName(page, 'Скасувати запуск').click();
  await expect(byName(page, 'Скасовуємо…')).toBeDisabled();
  await expect(tab(page).getByText('Якщо він уже завершився, результат збережеться.')).toBeVisible();
  await screenshot(page, 'H2-cancelling');
  api.job = () => jobAnswer('cancelled');
  await expect(tab(page).getByText('Запуск скасовано')).toBeVisible();
  await screenshot(page, 'H6-cancelled');
  expect(api.calls.filter(call => call.path.endsWith('/cancel'))).toHaveLength(1);
  await byName(page, 'Повернутися до форми').click();
  await expect(tab(page).getByRole('heading', {name:'1. Послідовність'})).toBeFocused();
  for (const [state, title, name, button] of [['interrupted', 'Запуск перервано', 'H6-interrupted', 'Повернутися до форми'],
    ['failed', 'Гіпотезу не пораховано', 'H6-failed', 'Повернутися до форми'], ['timeout', 'Розрахунок зупинено', 'H6-timeout', 'Змінити період']] as const) {
    api.job = () => jobAnswer(state);
    await start(page);
    await expect(tab(page).getByRole('alert')).toContainText(title);
    await screenshot(page, name);
    await byName(page, button).click();
    await expect(page).not.toHaveURL(/hypothesis_job/);
  }
  await expect(tab(page).getByLabel('Від (UTC)')).toBeFocused();
  await expect(byName(page, 'Short · вниз')).toHaveAttribute('aria-pressed', 'true');
  expect(new Set(api.made('/jobs').map(call => call.key)).size).toBe(4);
});

test('6 explains refusals of the check and of the launch', async ({page}) => {
  const api = await shell(page), alert = tab(page).getByRole('alert');
  api.check = () => recorded.busy;
  await openForm(page);
  await verify(page).click();
  await expect(alert).toContainText('Сервер досліджень зайнятийПовторіть перевірку пізніше.');
  // One button repeats the check; a changed form brings the usual one back.
  await expect(verify(page)).toHaveCount(0);
  await expect(launch(page)).toBeDisabled();
  await screenshot(page, 'H6-check-busy');
  await byName(page, 'Long · вгору').click();
  await expect(alert).toHaveCount(0);
  await expect(launch(page)).toBeDisabled();
  await verify(page).click();
  await expect(alert).toContainText('Сервер досліджень зайнятий');
  await byName(page, 'Short · вниз').click();
  await verify(page).click();
  api.check = () => recorded.missingRevision;
  await byName(page, 'Повторити перевірку').click();
  await expect(alert).toContainText('Оновіть список даних і перевірте період ще раз.');
  await expect(verify(page)).toBeEnabled();
  await screenshot(page, 'H6-data-changed');
  await byName(page, 'Оновити список даних').click();
  api.check = () => recorded.coverage;
  await verify(page).click();
  await expect(alert).toContainText('Недостатньо повних даних за період (14% з потрібних 90%).');
  await screenshot(page, 'H6-coverage');
  await byName(page, 'Змінити період').click();
  await expect(tab(page).getByLabel('Від (UTC)')).toBeFocused();

  api.check = body => passed(body);
  const refuse = (code: string) => () => ({status:409, json:{error:{...recorded.startBusy.json.error, code}}});
  api.start = () => recorded.startBusy;
  await start(page);
  await expect(alert).toContainText('Запуск не створено, параметри збережено.');
  await screenshot(page, 'H6-launch-busy');
  api.start = refuse('disk_capacity');
  await byName(page, 'Повторити той самий запит').click();
  await expect(alert).toContainText('Замало вільного місця на диску');
  await screenshot(page, 'H6-disk');
  const sent = api.made('/jobs');
  expect(sent[1].key).toBe(sent[0].key);
  await byName(page, 'Повернутися до форми').click();
  api.start = refuse('study_job_limit');
  await start(page);
  await expect(alert).toContainText('Досягнуто 1 000 запусків гіпотез. Нові недоступні');
  await screenshot(page, 'H6-limit');
  await byName(page, 'Повернутися до форми').click();
  api.start = refuse('idempotency_conflict');
  await start(page);
  await expect(alert).toContainText('Другий запуск не створено.');
  const reads = api.made('/history').length;
  await byName(page, 'Оновити історію').click();
  await expect.poll(() => api.made('/history').length).toBe(reads + 1);
});

test('6 offers minute bars when the ticks have too many gaps', async ({page}) => {
  const api = await shell(page);
  api.series = [ticks, M1];
  api.check = () => recorded.coverage;
  await page.goto('/?view=research&tab=hypothesis');
  await expect(tab(page).locator('.hypothesis-source')).toContainText('Тіки (Bid)');
  await verify(page).click();
  await byName(page, 'Спробувати хвилинні бари MT5').click();
  await expect(tab(page).locator('.hypothesis-source')).toContainText('Хвилинні бари MT5 (Bid)');
  api.series = [];
  await page.reload();
  await expect(tab(page).getByText('FX-даних ще немає')).toBeVisible();
  await screenshot(page, 'H6-no-data');
});

test('6 offers ticks loaded with gaps instead of calling the period wrong', async ({page}) => {
  const api = await shell(page), gapped = {...ticks, coverage:{...year, loaded_minutes:'500000'}};
  const source = tab(page).locator('.hypothesis-source'), notice = tab(page).getByText('Тіки завантажено з проміжками');
  const from = tab(page).getByLabel('Від (UTC)'), to = tab(page).getByLabel('До (UTC, не включно)');
  api.series = [gapped, M1];
  await page.goto('/?view=research&tab=hypothesis');
  await expect(source).toContainText('Хвилинні бари MT5 (Bid)');
  await expect(notice).toHaveCount(0);
  api.series = [gapped];
  api.check = body => passed(body, gapped);
  await page.reload();
  await expect(tab(page).getByRole('alert')).toHaveText('Тіки завантажено з проміжками' +
    'Між файлами тіків є проміжки, тому це джерело не вибрано автоматично. Де даних бракує, зона отримає стан «Невідомо».');
  await expect(from).toHaveValue('2025-01-01T00:00');
  for (const field of [from, to]) await expect(field).toHaveAttribute('aria-invalid', 'false');
  await expect(verify(page)).toBeDisabled();
  await screenshot(page, 'H6-ticks-gaps');
  await byName(page, 'Використати тіки').click();
  await expect(source).toHaveText('Тіки (Bid)');
  await expect(notice).toHaveCount(0);
  await verify(page).click();
  await expect(tab(page).getByText('Перевірку пройдено')).toBeVisible();
  await expect(launch(page)).toBeEnabled();
  expect(api.made('/preflight').map(call => call.body.series_id)).toEqual([gapped.series_id]);
  // Outside the ticks the period itself is wrong.
  await to.fill('2026-02-01T00:00');
  await expect(tab(page).getByRole('alert')).toContainText('Період поза даними');
  await expect(to).toHaveAttribute('aria-invalid', 'true');
});

test('8 a Study run survives work in the hypothesis tab', async ({page}) => {
  const api = await shell(page);
  const status = (state: string, run_id: string | null = null): Answer => ({status:200, json:{meta:tickSeries.meta, data:{job_id:other(9), state, stage:state, run_id,
    created_us:'1797958899174701', updated_us:'1797958899174701', error_code:null, mode:'native'}}});
  api.study = status('running');
  await page.goto(`/?view=research&job=${other(9)}&job_format=streamed`);
  const card = page.getByRole('article', {name:'Стан запуску'});
  await expect(card).toContainText('Дослідження триває');
  expect(api.calls).toHaveLength(0);
  await page.getByRole('tab', {name:'Події'}).press('ArrowRight');
  await expect(page.getByRole('tab', {name:'Гіпотеза'})).toBeFocused();
  await expect(card).toBeHidden();
  await expect(page).toHaveURL(new RegExp(`tab=hypothesis.*job=${other(9)}&job_format=streamed`));
  api.study = status('succeeded', other(8));
  await page.waitForResponse(response => response.url().includes(stream+'/jobs/'));
  await expect(tab(page)).toBeVisible();
  await page.goBack();
  await expect(card).toContainText('Результат збережено');
  await expect(page.getByRole('tab', {name:'Події'})).toHaveAttribute('aria-selected', 'true');
});

test('a wrong link asks for no run and a hidden tab reads no history', async ({page}) => {
  const api = await shell(page);
  await page.goto('/?view=research&tab=hypothesis&hypothesis_run=broken');
  await expect(tab(page).getByRole('alert')).toHaveText('Посилання на гіпотезу некоректне. Виберіть запис з історії.');
  await expect(list(page)).toContainText('Збережених гіпотез ще немає.Тут з’являться лише завершені запуски.');
  expect(api.calls.map(call => call.path)).toEqual(['/history']);
  api.job = () => recorded.missing;
  await page.goto('/?view=research&tab=hypothesis&hypothesis_job='+JOB);
  await expect(tab(page).getByRole('heading', {name:'Запуск не знайдено'})).toBeVisible();
  await byName(page, 'Нова гіпотеза').click();
  await expect(verify(page)).toBeEnabled();
  const reads = api.made('/history').length;
  await page.getByRole('tab', {name:'Події'}).click();
  await expect(tab(page)).toBeHidden();
  expect(api.made('/history')).toHaveLength(reads);
});

test('nothing is sent when the request cannot be stored or its record is damaged', async ({page}) => {
  const api = await shell(page);
  await openForm(page);
  await page.evaluate(() => { Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); }; });
  await start(page);
  await expect(tab(page).getByRole('alert')).toContainText('Не вдалося зберегти запит у цій вкладці, тому його не надіслано.');
  await page.reload();
  await page.evaluate(() => sessionStorage.setItem('liqva.hypothesis-intent.v1', '{'));
  await page.reload();
  await expect(tab(page).getByRole('alert')).toContainText('Збережений запит пошкоджено');
  await expect(verify(page)).toHaveCount(0);
  await byName(page, 'Повернутися до форми').click();
  await expect(verify(page)).toBeEnabled();
  expect(api.made('/jobs')).toHaveLength(0);
});

test('2 opens the finished run by itself and returns to its row', async ({page}) => {
  const api = await shell(page);
  api.job = () => jobAnswer('reading');
  await openForm(page);
  await start(page);
  const current = tab(page).locator('.hypothesis-stages [aria-current]');
  await expect(current).toHaveText('●Читаємо даніПрочитано до 01.07.2025Зараз');
  api.job = () => jobAnswer('evaluating');
  await expect(current).toContainText('Перевіряємо зони');
  await expect(tab(page).locator('.hypothesis-stages li').first()).toHaveText('✓Читаємо даніПрочитано до 31.12.2025Готово');
  await screenshot(page, 'H2-running');
  const saved = row(JOB, '2026-12-22T14:55:07');
  api.history = () => history([saved, row(other(2), '2026-12-22T14:31:00', {symbol:'EURUSD', direction:'long', candidates:8288})]);
  api.job = () => { const answer = jobAnswer('job_succeeded'), {data} = answer.json as {data: Record<string, string>};
    data.updated_us = saved.created_us; data.created_us = String(BigInt(saved.created_us) - 30_000_000n); return answer; };
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await expect(page).toHaveURL(new RegExp('hypothesis_run='+JOB));
  await expect(page).not.toHaveURL(/hypothesis_job/);
  await expect(result(page)).toContainText(/Ціна дійшла до цілі у 567 з 8.200 зон \(6,9%\)\. Найчастіший інший підсумок — злам зони: 5.450 \(66,5%\)\./);
  await expect(result(page).getByRole('row', {name:/^Ціль досягнуто 567 6,9% —$/})).toBeVisible();
  await expect(result(page).getByText('Збережено 22.12.2026, 14:55:07 UTC').first()).toBeVisible();
  await expect(page.getByRole('tab')).toHaveCount(0);
  // Determined targets are a step of the sequence, never a denominator.
  expect(await result(page).innerText()).not.toMatch(/47,1|успішн|ймовірн|win rate/i);
  await screenshot(page, 'H3-result');
  await byName(page, '← До історії').click();
  const opened = list(page).getByRole('link', {name:/GBPUSD · Short · зона 5 хв/});
  await expect(opened).toBeFocused();
  await expect(verify(page)).toBeEnabled();
  await page.goBack();
  await expect(result(page).getByRole('heading', {level:2})).toBeVisible();
  await page.goBack();
  await expect(result(page)).toHaveCount(0);
  await expect(page.getByRole('tab', {name:'Гіпотеза'})).toHaveAttribute('aria-selected', 'true');
  await page.goBack();
  await expect(page.getByRole('tab', {name:'Події'})).toHaveAttribute('aria-selected', 'true');
  expect(api.made('/jobs')).toHaveLength(1);
});

test('2 leaves a finished run closed while another tab or result is open', async ({page}) => {
  const api = await shell(page);
  api.history = () => history([row(other(2), '2026-12-22T14:31:00')]);
  await openForm(page);
  await start(page);
  await expect(byName(page, 'Скасувати запуск')).toBeVisible();
  await page.getByRole('tab', {name:'Події'}).click();
  api.job = () => jobAnswer('job_succeeded');
  await page.waitForResponse(async response => response.url().includes('/hypotheses/jobs/') && (await response.text()).includes('succeeded'));
  await expect(page).not.toHaveURL(/hypothesis_run/);
  await page.getByRole('tab', {name:'Гіпотеза'}).click();
  await expect(tab(page).getByRole('heading', {name:'Результат збережено'})).toBeVisible();
  await list(page).getByRole('link').click();
  await expect(result(page)).toHaveAttribute('data-run-id', other(2));
  await page.goBack();
  await byName(page, 'Відкрити результат').click();
  await expect(result(page)).toHaveAttribute('data-run-id', JOB);
  await page.goBack();
  await expect(verify(page)).toBeEnabled();
});

test('5 shows the result when the cancel came too late', async ({page}) => {
  const api = await shell(page);
  await openForm(page);
  await start(page);
  api.cancel = () => jobAnswer('job_succeeded');
  api.job = () => jobAnswer('job_succeeded');
  await byName(page, 'Скасувати запуск').click();
  await expect(result(page).getByRole('heading', {level:2})).toBeVisible();
});

test('7 shows damaged and empty results without numbers it cannot vouch for', async ({page}) => {
  const api = await shell(page);
  const first = Array.from({length:25}, (_, i) => row(`30000000-0000-4000-8000-0000000000${String(99-i)}`, '2026-12-22T14:42:19', i === 1 ? empty : {}));
  api.history = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await page.goto('/?view=research&tab=hypothesis');
  await expect(list(page).getByRole('alert')).toContainText('Не вдалося завантажити історію');
  await screenshot(page, 'H5-history-loading-error');
  api.history = after => after ? recorded.cursor : history(first, first[24].id);
  await byName(page, 'Повторити запит').click();
  await expect(list(page).getByRole('listitem')).toHaveCount(25);
  const damaged = list(page).getByRole('listitem').nth(1);
  await expect(damaged).toContainText('Результат пошкодженоПараметри цього запуску прочитати не вдалося.');
  await expect(damaged.getByRole('link')).toHaveCount(0);
  await byName(page, 'Наступні →').click();
  await expect(list(page).getByRole('alert')).toContainText('Сторінка історії застаріла.');
  await byName(page, 'До початку історії').click();
  await expect(list(page).getByRole('listitem')).toHaveCount(25);
  api.history = after => after ? history([row(other(6), '2026-12-22T14:12:40'), row(other(5), '2026-12-22T14:05:11', {direction:'long'})]) : history(first, first[24].id);
  await byName(page, 'Наступні →').click();
  await expect(list(page).getByText('Стор. 2')).toBeVisible();
  await expect(list(page).getByRole('listitem')).toHaveCount(2);
  await expect(byName(page, 'Наступні →')).toBeDisabled();
  await screenshot(page, 'H5-history-pages');
  await byName(page, '← Попередні').click();
  await expect(list(page).getByRole('listitem')).toHaveCount(25);
  api.history = () => history([row(other(4), '2026-12-22T14:55:07'), row(other(3), '2026-12-22T14:42:19', empty),
    row(other(2), '2026-12-22T14:31:00', {symbol:'EURUSD', direction:'long', series_family:'fx-ticks-bid-v1', end_us:us('2025-02-01'), candidates:770}),
    row(other(1), '2026-12-22T14:12:40', {zone_tf_s:3600, candidates:564, reached:39})]);
  await byName(page, 'Оновити').click();
  await expect(list(page).getByRole('listitem')).toHaveCount(4);
  await screenshot(page, 'H5-history');
  await damaged.getByText('Точні дані').click();
  await expect(damaged.getByText(other(3))).toBeVisible();
  await screenshot(page, 'H5-corrupt-row');

  api.detail = () => recorded.corrupt;
  await list(page).getByRole('link').first().click();
  await expect(result(page).getByRole('alert')).toContainText('Файли цього запуску відсутні або пошкоджені, тому чисел не показуємо.');
  await expect(result(page).getByRole('table')).toHaveCount(0);
  await screenshot(page, 'H5-corrupt-result');
  api.detail = () => poundResult({...gbpusd, candidates:8201});
  await byName(page, 'Повторити запит').click();
  await expect(result(page).getByRole('alert')).toContainText('Відповідь сервера має неправильний формат. Чисел не показуємо.');
  await expect(result(page).getByRole('table')).toHaveCount(0);
  const none = recorded.detail_empty.json.data.summary;
  api.detail = () => poundResult(none);
  await byName(page, 'Повторити запит').click();
  await expect(result(page)).toContainText('За цей період не утворилося жодної зони FVG.');
  await expect(result(page).getByRole('table')).toHaveCount(1);
  await expect(result(page).getByRole('row', {name:/^Злам зони .* 0 —$/})).toBeVisible();
  await expect(result(page).getByRole('heading', {name:'Час до цілі'})).toHaveCount(0);
  await screenshot(page, 'H6-no-zones');
  await byName(page, 'До історії').click();
  await expect(list(page).getByRole('link').first()).toBeFocused();

  // 564 zones, none of which reached the target.
  const share = (counts: Record<string, number>) => Object.fromEntries(Object.entries(counts).map(([key, numerator]) => [key, {numerator, denominator:564}]));
  const terminal = {...none.terminal, invalidated:500, expired:64}, reached_state = {...none.reached_state, ...terminal, await_return:564, await_rejection:300, confirmed:40, tracking:40};
  api.detail = () => poundResult({...none, candidates:564, terminal, reached_state, terminal_share:share(terminal), reached_share:share(reached_state)});
  await list(page).getByRole('link').first().click();
  await expect(result(page)).toContainText('Ціна дійшла до цілі у 0 з 564 зон (0%).');
  await expect(result(page)).toContainText('Немає що рахувати: жодна зона не досягла цілі.');
  await screenshot(page, 'H6-none-reached');
});

test('a result saved with a comparison opens as before and runs of other setups stay out of the list', async ({page}) => {
  const api = await shell(page), saved = compared.interval.data;
  api.history = () => history([row(other(3), '2026-12-22T15:00:00', {setup:'swing-sweep-reclaim-v1', parameters:{sweep_bars:288}}),
    row(other(2), '2026-12-22T14:31:00', {symbol:'EURUSD', direction:'long'})]);
  api.detail = () => ok(saved);
  await page.goto('/?view=research&tab=hypothesis');
  await expect(list(page).getByRole('listitem')).toHaveCount(1);
  await list(page).getByRole('link').click();
  await expect(result(page).getByRole('table')).toHaveCount(2);
  await expect(result(page)).toContainText(`Ціна дійшла до цілі у ${saved.summary.terminal.reached} з`);
});

test('9 fits the page at every supported width', async ({page}) => {
  const api = await shell(page);
  api.history = () => history([row(other(2), '2026-12-22T14:31:00')]);
  api.job = () => { const answer = jobAnswer('job_succeeded'); (answer.json as {data: Record<string, string>}).data.job_id = other(2);
    (answer.json as {data: Record<string, string>}).data.run_id = other(2); return answer; };
  const overflow = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  for (const width of [1440, 1024, 800]) {
    await page.setViewportSize({width, height:900});
    await page.goto('/?view=research&tab=hypothesis');
    await expect(list(page).getByRole('link')).toBeVisible();
    await tab(page).getByText('Додаткові параметри', {exact:true}).click();
    expect(await overflow(), `form at ${width}`).toBeLessThanOrEqual(0);
    await list(page).getByRole('link').click();
    await expect(result(page).getByRole('table')).toHaveCount(2);
    expect(await overflow(), `result at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, width === 1024 ? 'H7-result-1024' : `result-${width}`);
    const [funnel, time, outcomes, spec] = await Promise.all(['hypothesis-funnel', 'hypothesis-time', 'hypothesis-outcomes', 'hypothesis-spec']
      .map(name => result(page).locator('section.'+name).boundingBox()));
    if (width === 1440) expect(time!.x).toBeGreaterThan(funnel!.x + funnel!.width);
    else { expect(outcomes!.width).toBe(funnel!.width); expect(spec!.y).toBe(time!.y); expect(time!.y).toBeGreaterThan(outcomes!.y); }
  }
});
