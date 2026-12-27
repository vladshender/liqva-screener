import { currentSection, openChartData, openSection } from './menu';
import { emptyMt5Card } from './mt5Import';
import { expect, test, type Locator, type Page, type Route } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import recorded from '../src/api/fixtures/hypothesis/recorded.json' with {type:'json'};
import compared from '../src/api/fixtures/hypothesis/comparison.json' with {type:'json'};
import saved from '../src/api/fixtures/hypothesis/setups.json' with {type:'json'};
import finals from '../src/api/fixtures/hypothesis/final.json' with {type:'json'};
import several from '../src/api/fixtures/hypothesis/years.json' with {type:'json'};
import hundred from '../src/api/fixtures/hypothesis/hundred.json' with {type:'json'};
import timeframes from '../src/api/fixtures/hypothesis/timeframes.json' with {type:'json'};
import longLife from '../src/api/fixtures/hypothesis/long-life.json' with {type:'json'};
import reported from '../src/api/fixtures/hypothesis/report.json' with {type:'json'};
import calendar from '../src/api/fixtures/hypothesis/calendar.json' with {type:'json'};
import ruled from '../src/api/fixtures/hypothesis/conditions.json' with {type:'json'};
import topdown from '../src/api/fixtures/hypothesis/topdown.json' with {type:'json'};
import cases from '../src/api/fixtures/hypothesis/cases.json' with {type:'json'};
import reasons from '../src/api/fixtures/hypothesis/reasons.json' with {type:'json'};
import sessions from '../src/api/fixtures/hypothesis/sessions.json' with {type:'json'};
import traded from '../src/api/fixtures/hypothesis/trades.json' with {type:'json'};
import variants from '../src/api/fixtures/hypothesis/variants.json' with {type:'json'};
import tickSeries from '../src/api/fixtures/fx-study/catalog.json' with {type:'json'};
import native from '../src/api/native.fixture.json' with {type:'json'};
import sync from '../src/api/sync.fixture.json' with {type:'json'};
import research from '../src/api/research.fixture.json' with {type:'json'};
import instruments from './native-catalog.fixture.json' with {type:'json'};

// Another clock than UTC, so a time by the computer is never taken for the time of the market.
test.use({locale:'uk-UA', timezoneId:'Europe/Kyiv', viewport:{width:1440,height:900}});

const base = '/api/v2/research/hypotheses', stream = '/api/v2/research/streamed';
type Answer = {status: number; json: unknown};
type Body = typeof recorded.body;
const us = (date: string) => String(BigInt(Date.parse(date + 'T00:00:00Z')) * 1000n);
const newYear = String(BigInt(us('2026-01-01')) - 7_200_000_000n);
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
type JobName = 'started'|'reading'|'evaluating'|'writing'|'cancelRequested'|'cancelled'|'failed'|'timeout'|'interrupted'|'job_succeeded';
const jobAnswer = (name: JobName): Answer => {
  const text = JSON.stringify(recorded[name].json).replaceAll(recorded[name].json.data.job_id, JOB);
  const json = JSON.parse(text);
  if (json.data.progress?.stage === 'reading') json.data.progress.through_us = us('2025-07-02');
  return {status:recorded[name].status, json};
};
const fvg = compared.interval.data, sweep = saved.sweep.data, SWEEP = 'swing-sweep-reclaim-v1';
const poundBody = {...fvg.request, series_id:pound.series_id, direction:'short', start_us:year.start_us, end_us:year.end_us};
/** A saved result of the first setup; another summary has no comparison of its own unless it is given. */
const poundResult = (summary: unknown = fvg.summary, comparison: unknown = summary === fvg.summary ? fvg.comparison : undefined) => ok({...fvg, request:poundBody, summary,
  spec:{...fvg.spec, direction:'short'}, source:{...fvg.source, dataset:dataset(poundBody as unknown as Body)}, ...{comparison}});
const points = ({compared, difference_pp, difference_ci_low_pp, difference_ci_high_pp}: Record<string, unknown>) =>
  ({compared, difference_pp, difference_ci_low_pp, difference_ci_high_pp});
const row = (id: string, time: string, changes = {}) => ({id, created_us:String(BigInt(Date.parse(time+'Z')) * 1000n), symbol:'GBPUSD', series_family:'fx-m1-bid-v1',
  direction:'short', zone_tf_s:300, observation_tf_s:300, start_us:year.start_us, end_us:year.end_us,
  parameters:recorded.detail_succeeded.json.data.request.parameters, candidates:4300, reached:215, comparison:null as unknown, ...changes});
const empty = {symbol:null, series_family:null, direction:null, zone_tf_s:null, observation_tf_s:null, start_us:null, end_us:null, parameters:null, candidates:null, reached:null, comparison:null};
const other = (n: number) => `20000000-0000-4000-8000-00000000000${n}`;
const nothing = {variants:0, checks:0, above_zero:0, below_zero:0, includes_zero:0, no_interval:0, finals:0};
const refusedFinal = (reason: string, run_id: string | null = null) => ok({holdout:'fx-holdout-2026-v1', reason, run_id, request:null});
const history = (runs: unknown[], next_after: string | null = null) => ok({runs, next_after});

/** The filter of the server over the rows of a test: what a row is, it says itself. */
type Run = {symbol: string | null; setup?: string; plan?: unknown};
const kindOf = (run: Run) => run.symbol === null ? 'damaged' : run.plan ? 'r' : 'other', setupIdOf = (run: Run) => run.setup ?? saved.setups.data.setups[0].id;
const fitsFilter = (run: Run, query: URLSearchParams) => ['setup', 'symbol'].every(name => !query.has(name) || run.symbol !== null && query.get(name) === (name === 'setup' ? setupIdOf(run) : run.symbol));
function filteredRuns(answer: Answer, query: URLSearchParams): Answer {
  if (answer.status !== 200 || !query.has('result')) return answer;
  const {data} = answer.json as {data: {runs: Run[]; next_after: string | null}}, runs = data.runs.filter(run => kindOf(run) === query.get('result') && fitsFilter(run, query));
  return history(runs, runs.length === 25 ? data.next_after : null);
}
function groupsOf(answer: Answer, query: URLSearchParams): Answer {
  if (answer.status !== 200) return ok({setups:[], symbols:[], counts:{r:0, other:0, damaged:0}});
  const {runs} = (answer.json as {data: {runs: Run[]}}).data, known = runs.filter(run => run.symbol !== null), number = (kind: string) => runs.filter(run => kindOf(run) === kind && (kind === 'damaged' || fitsFilter(run, query))).length;
  return ok({setups:[...new Set(known.map(setupIdOf))], symbols:[...new Set(known.map(run => run.symbol))].sort(), counts:{r:number('r'), other:number('other'), damaged:number('damaged')}});
}

const byName = (page: Page, name: string) => tab(page).getByRole('button', {name, exact:true});
const tab = (page: Page) => page.getByRole('region', {name:'Перевірка сетапів', exact:true});
const launch = (page: Page) => byName(page, 'Запустити');
const setupField = (page: Page) => tab(page).getByRole('combobox', {name:'Сетап', exact:true});
const setupTf = (page: Page) => tab(page).getByLabel('Таймфрейм сетапу'), entryTf = (page: Page) => tab(page).getByLabel('Таймфрейм входу');
const section = (page: Page, name: string) => tab(page).getByText(name, {exact:true});
/** The last four runs next to the form, and the page of all of them. */
const latest = (page: Page) => tab(page).getByRole('region', {name:'Останні перевірки', exact:true});
const list = (page: Page) => tab(page).getByRole('region', {name:'Усі запуски', exact:true});
const allRuns = (page: Page) => latest(page).getByRole('link', {name:'Усі запуски →'}).click();
/** The runs in R are a table; the others, told by shares, and the damaged ones are folded. */
const inTable = (page: Page) => list(page).locator('.hypothesis-runs-table tbody tr');
const folded = (page: Page, name: string) => list(page).locator('details.hypothesis-more').filter({has:page.locator('summary', {hasText:name})});
const unfold = async (page: Page, name = 'Запуски без результату в R') => { const block = folded(page, name); if (await block.getAttribute('open') === null) await block.locator(':scope > summary').click(); };
const pairField = (page: Page) => tab(page).getByRole('combobox', {name:'Валютна пара', exact:true});
const targetField = (page: Page) => tab(page).getByRole('combobox', {name:'Ціль', exact:true});
const result = (page: Page) => tab(page).getByRole('region', {name:'Результат перевірки', exact:true});
const screens = process.env.LIQVA_E3_SCREENS;
async function screenshot(page: Page, name: string) {
  if (!screens) return;
  mkdirSync(screens, {recursive:true});
  await page.screenshot({path:resolve(screens, name+'.png'), fullPage:true, animations:'disabled'});
}

/** The years of each series by its coverage, as the server lists them. */
const yearsOf = (series: unknown[]) => ok({series:(series as (typeof pound)[]).map(({series_id, revision_id, coverage}) => {
  const [first, last] = [coverage.start_us, String(BigInt(coverage.end_us) - 1n)].map(at => new Date(Number(BigInt(at) / 1000n)).getUTCFullYear());
  return {series_id, revision_id, years:Array.from({length:last - first + 1}, (_, i) => first + i).map(value => ({year:value, reserved:value >= 2026,
    whole:BigInt(coverage.start_us) <= BigInt(us(`${value}-01-02`)) && BigInt(coverage.end_us) >= BigInt(us(`${value}-12-31`))}))};
})});
/** The API is a set of replaceable answers; every hypothesis request is recorded. */
async function shell(page: Page) {
  const calls: {path: string; body: Body; key: string | undefined}[] = [];
  const api = {
    calls, made: (path: string) => calls.filter(call => call.path === path),
    series: [pound, M1] as unknown[], study: null as Answer | null, mt5: emptyMt5Card,
    years: (): Answer => yearsOf(api.series), setups: (): Answer => ({status:200, json:saved.setups}), start: (): Answer | Promise<Answer> | null => jobAnswer('started'),
    job: (): Answer | Promise<Answer> => jobAnswer('evaluating'), cancel: (): Answer => jobAnswer('cancelRequested'),
    history: (_after: string | null): Answer => history([]),
    runs: (query: URLSearchParams): Answer | Promise<Answer> => filteredRuns(api.history(query.get('after')), query), groups: (query: URLSearchParams): Answer | Promise<Answer> => groupsOf(api.history(null), query), detail: (_id: string): Answer => poundResult(),
    trials: () => ok({setups:[], total:{...nothing, unreadable:0}}), final: (_id: string): Answer => refusedFinal('final_data_incomplete'),
    report: (): Answer | Promise<Answer> => ({status:200, json:reported.report}),
    // Without a query of its own every run answers that it has no trades.
    cases: (_query: URLSearchParams): Answer => ok({groups:['trade', 'no_trade', 'no_entry'], after_spread:true, server:'Test', counts:[], group:'trade', total:0, offset:0, rows:[], next_cursor:null}),
    comparable: (): Answer => ok({reason:null, runs:[]}), comparison: (_id: string, _other: string): Answer => ({status:200, json:variants.years}),
  };
  const send = (route: Route, answer: Answer) => route.fulfill({status:answer.status, json:answer.json});
  await page.route('**/api/**', async route => {
    const request = route.request(), url = new URL(request.url()), p = url.pathname;
    if (p.startsWith(base)) {
      const path = p.slice(base.length);
      calls.push({path, body:request.postDataJSON(), key:request.headers()['idempotency-key']});
      if (path === '/setups') return send(route, api.setups());
      if (path === '/years') return send(route, api.years());
      if (path === '/jobs') { const answer = await api.start(); return answer ? send(route, answer) : route.abort('connectionreset'); }
      if (path.endsWith('/cancel')) return send(route, api.cancel());
      if (path.startsWith('/jobs/')) return send(route, await api.job());
      if (path === '/history-groups') return send(route, await api.groups(url.searchParams));
      if (path === '/trials') return send(route, api.trials());
      if (path.endsWith('/report')) return send(route, await api.report());
      if (path.endsWith('/cases')) return send(route, api.cases(url.searchParams));
      if (path.endsWith('/comparable')) return send(route, api.comparable());
      if (path.includes('/comparison/')) return send(route, api.comparison(path.split('/')[2], path.split('/')[4]));
      if (path.endsWith('/final')) return send(route, api.final(path.split('/')[2]));
      return send(route, path === '/history' ? await api.runs(url.searchParams) : api.detail(path.slice('/history/'.length)));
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
    const mt5 = !data && api.mt5(p); if (mt5) return route.fulfill({json:mt5});
    return data ? route.fulfill({json:data}) : route.fulfill({status:404,json:{error:{code:'not_found'}}});
  });
  return api;
}
const gate = () => { let release = () => {}; const opened = new Promise<void>(done => { release = done; }); return {opened, release: () => release()}; };
/** Every press takes one year away, so the buttons are counted before each of them. */
async function noYears(page: Page) {
  const chosen = yearsBox(page).getByRole('button', {pressed:true});
  for (let left = await chosen.count(); left; left--) { await chosen.first().click(); await expect(chosen).toHaveCount(left - 1); }
}
const choose = async (page: Page, setup: string, target: string) => { await setupField(page).selectOption(setup); await targetField(page).selectOption(target); };
/** Years are the usual choice; most tests below are about one period. */
const byPeriod = (page: Page) => byName(page, 'Свій період').click();
async function openForm(page: Page, period = true) {
  await page.goto('/');
  await expect(pairField(page)).toBeVisible();
  await pairField(page).selectOption('GBPUSD');
  await byName(page, 'Short · вниз').click();
  if (period) await byPeriod(page);
}
async function start(page: Page) {
  await launch(page).click();
}
const fits = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
/** By how many pixels a table goes beyond the inner edge of its card. */
const beyond = (table: Locator) => table.evaluate(node => {
  const card = node.closest('.research-panel')!, {paddingRight, borderRightWidth} = getComputedStyle(card);
  return node.getBoundingClientRect().right - (card.getBoundingClientRect().right - parseFloat(paddingRight) - parseFloat(borderRightWidth));
});

/** In how many lines the text of each cell stands. */
const lines = (row: Locator) => row.locator(':scope > *').evaluateAll(cells => cells.map(cell => {
  const range = document.createRange(), tops: number[] = [];
  range.selectNodeContents(cell);
  for (const {top, width} of range.getClientRects()) if (width > 0 && !tops.some(known => Math.abs(known - top) < 8)) tops.push(top);
  return tops.length;
}));
const menuHeight = (page: Page) => page.locator('.app-sidebar').evaluate(node => node.getBoundingClientRect().height);

test('1 starts the default year once from a double click @smoke', async ({page}) => {
  const api = await shell(page), starting = gate();
  api.start = async () => { await starting.opened; return jobAnswer('started'); };
  await openForm(page);
  // The first address has no parameters, and this is the section it opens.
  await expect(currentSection(page)).toContainText('Перевірка сетапів');
  await expect(setupField(page)).toHaveValue('fvg-retest-rejection-swing-v1');
  await expect(tab(page).getByLabel('Від (UTC)')).toHaveValue('2025-01-01T00:00');
  await expect(tab(page).getByLabel('До (UTC, не включно)')).toHaveValue('2025-12-31T22:00');
  await expect(tab(page).getByText('Дані GBPUSD: 01.01.2025 – 31.12.2025 (UTC), період до одного року')).toBeVisible();
  await expect(tab(page).getByText('2026 рік відкладено для фінальної перевірки')).toBeVisible();
  for (const hidden of ['вибрано автоматично', 'Утворився розрив між першою і третьою свічкою']) await expect(tab(page).getByText(hidden)).toBeHidden();
  await expect(byName(page, 'Перевірити дані')).toHaveCount(0);
  await launch(page).dblclick();
  await expect(byName(page, 'Готуємо запуск…')).toBeDisabled();
  await expect(tab(page).getByLabel('Від (UTC)')).toBeDisabled();
  starting.release();
  await expect(tab(page).getByRole('heading', {name:'Рахуємо'})).toBeVisible();
  await expect(page).toHaveURL(new RegExp('hypothesis_job='+JOB));
  const sent = api.made('/jobs');
  expect(sent).toHaveLength(1);
  expect(sent[0].body).toEqual({series_family:'fx-m1-bid-v1', series_id:pound.series_id, revision_id:pound.revision_id, manifest_sha256:pound.manifest_sha256,
    start_us:year.start_us, end_us:newYear, direction:'short', zone_tf_s:300, observation_tf_s:300,
    parameters:{rejection_bars:12, target_bars:96, swing_left:2, swing_right:2, wick_numerator:1, wick_denominator:2}});
  expect(api.made('/preflight')).toHaveLength(0);
  expect(api.made('/setups')).toHaveLength(1);
});

test('another setup resets only its own parameters and is named in the request', async ({page}) => {
  const api = await shell(page), setup = setupField(page), line = tab(page).locator('details.hypothesis-parameters > summary').filter({hasText:'Додаткові параметри'});
  await openForm(page);
  await tab(page).getByLabel('Від (UTC)').fill('2025-02-01T00:00');
  await setupTf(page).selectOption('1 год');
  await section(page, 'Додаткові параметри').click();
  await tab(page).getByLabel('Чекати цілі').fill('48');
  await setup.selectOption('Зняття ліквідності');
  await expect(tab(page).getByText('Ціна проходить за підтверджений Swing і закривається назад.')).toBeVisible();
  await expect(tab(page).getByLabel('Чекати цілі')).toHaveValue('96');
  await expect(tab(page).getByLabel('Чекати повернення')).toHaveValue('12');
  await expect(tab(page).getByLabel('Чекати повернення')).toHaveAccessibleDescription(/^= 1 год · Скільки свічок 5 хв/);
  await expect(tab(page).getByLabel('Тінь')).toHaveCount(0);
  await expect(tab(page).getByLabel('Від (UTC)')).toHaveValue('2025-02-01T00:00');
  await expect(setupTf(page)).toHaveValue('3600');
  await expect(byName(page, 'Short · вниз')).toHaveAttribute('aria-pressed', 'true');
  await expect(pairField(page)).toHaveValue('GBPUSD');
  await section(page, 'Як працює сетап і вихід з угоди').click();
  await expect(tab(page).locator('.hypothesis-sequence li')).toHaveText([/^Рівень Swing/, /^Рівень знято/, /^Повернення/, /^Ціль визначено/, /^Ціль досягнуто/]);
  await screenshot(page, 'form-parameters-open');
  await section(page, 'Додаткові параметри').click();
  await expect(line).toContainText('Типові');
  await start(page);
  await expect(tab(page).getByText('Зняття ліквідності · GBPUSD · Short · 1 год → 5 хв · 01.02–31.12.2025')).toBeVisible();
  expect(api.made('/jobs')[0].body).toMatchObject({setup:SWEEP, zone_tf_s:3600, parameters:{sweep_bars:288, target_bars:96, swing_left:2, swing_right:2}});
  expect(Object.keys(api.made('/jobs')[0].body.parameters)).toHaveLength(4);
  // The same setup, period and side come back after a reload.
  await page.reload();
  await expect(tab(page).getByText('Зняття ліквідності · GBPUSD · Short · 1 год → 5 хв · 01.02–31.12.2025')).toBeVisible();
  api.job = () => jobAnswer('failed');
  await byName(page, 'Повернутися до форми').click();
  await expect(setup).toHaveValue(SWEEP);
  await expect(tab(page).getByLabel('Від (UTC)')).toHaveValue('2025-02-01T00:00');
  expect(api.made('/jobs')).toHaveLength(1);
});

test('without the catalogue there is no form and no numbers', async ({page}) => {
  const api = await shell(page);
  api.setups = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  api.history = () => history([row(other(1), '2026-12-22T14:12:40')]);
  await page.goto('/?view=research&tab=hypothesis');
  await expect(tab(page).getByRole('alert')).toContainText('Не вдалося завантажити сетапи');
  await expect(tab(page).getByRole('combobox')).toHaveCount(0);
  await expect(list(page)).toHaveCount(0);
  api.setups = () => ({status:200, json:saved.setups});
  await byName(page, 'Повторити запит').click();
  await expect(launch(page)).toBeEnabled();
  await expect(latest(page).getByRole('listitem')).toHaveCount(1);
});

test('a setup added on the server only has its form, result and history', async ({page}) => {
  const api = await shell(page), [, base] = saved.setups.data.setups;
  const third = {...base, id:'range-break-v3', name:'Вихід з діапазону', description:'Ціна виходить з діапазону.',
    steps:[{state:'await_break', name:'Діапазон', note:'Ціна стоїть на місці'}, ...base.steps.slice(-3)],
    parameters:[{...base.parameters[0], name:'break_bars', label:'Чекати виходу', default:Object.fromEntries(Object.entries(base.parameters[0].default)
      .map(([zone, by]) => [zone, Object.fromEntries(Object.keys(by).map(entry => [entry, zone === '3600' ? 20 : 10]))]))}, ...base.parameters.slice(-3)]};
  api.setups = () => ({status:200, json:{...saved.setups, data:{setups:[...saved.setups.data.setups, third]}}});
  const terminal = {reached:2, invalidated:3, ambiguous:0, expired:4, no_target:0, market_closed:0, unknown:0, censored:0}, reached_state = {await_break:9, confirmed:5, tracking:5, ...terminal};
  const share = (counts: Record<string, number>) => Object.fromEntries(Object.entries(counts).map(([key, numerator]) => [key, {numerator, denominator:9}]));
  const {sweep_bars:_s, reclaim_bars:_r, ...spec} = sweep.spec, rules = {target_bars:96, swing_left:2, swing_right:2}, {comparison:_c, ...old} = sweep;
  api.detail = () => ok({...old, request:{...sweep.request, setup:third.id, parameters:{break_bars:null, ...rules}}, spec:{...spec, version:third.id, break_bars:10},
    summary:{...sweep.summary, candidates:9, terminal, reached_state, terminal_share:share(terminal), reached_share:share(reached_state), censored_phase:{await_break:0, tracking:0},
      bars_to_target:{observations:2, p25:'1', median:'2', p75:'3'}}});
  api.history = () => history([row(other(1), '2026-12-22T14:12:40', {setup:third.id, parameters:{break_bars:15, ...rules}, candidates:9, reached:2})]);
  await openForm(page);
  await setupField(page).selectOption(third.name);
  await section(page, 'Додаткові параметри').click();
  await expect(tab(page).getByRole('textbox', {name:'Чекати виходу'})).toHaveValue('10');
  await expect(latest(page).getByRole('listitem')).toHaveText(/^Вихід з діапазону.*Доходила до цілі: \d+ з \d+ випад.* · не в R$/);
  await allRuns(page);
  await unfold(page);
  await expect(list(page).getByRole('listitem')).toContainText('Вихід з діапазонуGBPUSD · Short · 5 хв');
  await expect(list(page).getByRole('listitem')).toContainText('Змінено: Чекати виходу 15');
  await list(page).getByRole('link').click();
  await expect(result(page).getByRole('heading', {level:2})).toHaveText(third.name);
  await expect(result(page).getByRole('row', {name:/^Діапазон 9 100% 4$/})).toBeVisible();
  await page.goBack();
  await byName(page, 'Нова перевірка').click();
  await start(page);
  await expect.poll(() => api.made('/jobs').map(call => call.body)).toMatchObject([{setup:third.id, parameters:rules}]);
});

test('form problems stay next to their fields and never reach the server', async ({page}) => {
  const api = await shell(page);
  await openForm(page);
  const from = tab(page).getByLabel('Від (UTC)'), to = tab(page).getByLabel('До (UTC, не включно)');
  await to.fill('2026-02-01T00:00');
  await expect(tab(page).getByRole('alert')).toContainText('2026 рік відкладено для фінальної перевірки. Виберіть кінець не пізніше 31.12.2025.');
  await expect(to).toHaveAttribute('aria-invalid', 'true');
  await expect(launch(page)).toBeDisabled();
  await screenshot(page, 'form-reserved-period');
  await byName(page, 'Поставити 31.12.2025').click();
  await expect(to).toHaveValue('2025-12-31T22:00');
  await expect(launch(page)).toBeEnabled();
  await from.fill('2025-01-01T10:05');
  await setupTf(page).selectOption('1 год');
  await expect(from).toHaveAccessibleDescription('Для таймфрейму 1 год вкажіть цілу годину, наприклад 10:00.');
  await from.fill('2025-01-01T00:00');
  await section(page, 'Додаткові параметри').click();
  const returns = tab(page).getByLabel('Чекати повернення'), wick = tab(page).getByLabel('Тінь');
  await expect(returns).toHaveValue('288');
  await setupTf(page).selectOption('5 хв');
  await expect(returns).toHaveValue('48');
  await returns.fill('60');
  await setupTf(page).selectOption('1 год');
  await expect(returns).toHaveValue('60');
  await expect(returns).toHaveAccessibleDescription(/^= 5 год · Скільки свічок 5 хв/);
  await wick.fill('3/2');
  await expect(wick).toHaveAccessibleDescription('Введіть частку від 0/1 до 1/1, наприклад 1/2.');
  await expect(launch(page)).toBeDisabled();
  await byName(page, 'Типові значення').click();
  await expect(returns).toHaveValue('288');
  await expect(launch(page)).toBeEnabled();
  expect(api.made('/jobs')).toHaveLength(0);
  api.series = [{...pound, coverage:{...year, start_us:us('2023-01-01'), loaded_minutes:'1', observed_minutes:'1'}}];
  await section(page, 'Джерело даних').click();
  await byName(page, 'Оновити список даних').click();
  await from.fill('2024-06-01T00:00');
  await expect(tab(page).getByRole('alert')).toContainText('Свій період може тривати щонайбільше один рік.');
  await byName(page, 'Скоротити до року').click();
  await expect(to).toHaveValue('2025-06-01T00:00');
  api.series = [{...pound, coverage:{...year, end_us:us('2025-12-01'), loaded_minutes:'1', observed_minutes:'1'}}];
  await section(page, 'Джерело даних').click();
  await byName(page, 'Оновити список даних').click();
  await from.fill('2025-02-01T00:00');
  await to.fill('2025-12-15T00:00');
  await expect(tab(page).getByRole('alert')).toContainText('Дані GBPUSD закінчуються 30.11.2025. Виберіть кінець не пізніше 01.12.2025, 00:00 (UTC).');
  await expect(to).toHaveAttribute('aria-invalid', 'true');
  await byName(page, 'Поставити кінець даних').click();
  await expect(to).toHaveValue('2025-12-01T00:00');
});

test('names a problem hidden in the collapsed parameters and leads to its field', async ({page}) => {
  const api = await shell(page);
  await openForm(page);
  const title = section(page, 'Додаткові параметри');
  const line = tab(page).locator('details.hypothesis-parameters > summary').filter({hasText:'Додаткові параметри'}), check = tab(page).locator('.hypothesis-start');
  const target = tab(page).getByLabel('Чекати цілі'), wick = tab(page).getByLabel('Тінь'), from = tab(page).getByLabel('Від (UTC)');
  await expect(line).toHaveText('Додаткові параметриТипові · чекати повернення 48 свічок по 5 хв (4 год)');
  await expect(check).not.toContainText('Спершу виправте');
  await title.click();
  await target.fill('');
  await title.click();
  await expect(target).toBeHidden();
  await expect(line.getByText('Виправте поле «Чекати цілі»', {exact:true})).toBeVisible();
  await expect(line).not.toContainText('Типові');
  await expect(check.getByRole('status')).toHaveText('Спершу виправте: «Чекати цілі»');
  await expect(launch(page)).toBeDisabled();
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  }
  await byName(page, 'Перейти до поля').click();
  await expect(target).toBeFocused();
  await wick.fill('3/2');
  await title.click();
  await expect(line.getByText('Виправте поля «Тінь», «Чекати цілі»', {exact:true})).toBeVisible();
  // The period comes first in the form; its own field needs no section opened.
  await from.fill('');
  await expect(check.getByRole('status')).toHaveText('Спершу виправте: «Від», «Тінь», «Чекати цілі»');
  await byName(page, 'Перейти до поля').click();
  await expect(from).toBeFocused();
  await expect(target).toBeHidden();
  await from.fill('2025-01-01T00:00');
  await byName(page, 'Перейти до поля').click();
  await byName(page, 'Типові значення').click();
  await expect(check).not.toContainText('Спершу виправте');
  await expect(byName(page, 'Перейти до поля')).toHaveCount(0);
  await target.fill('48');
  await title.click();
  await expect(line).toHaveText('Додаткові параметриЧекати цілі 48 · решта типові · чекати повернення 48 свічок по 5 хв (4 год)');
  await expect(launch(page)).toBeEnabled();
  expect(api.made('/jobs')).toHaveLength(0);
});

test('history tells runs of every setup apart', async ({page}) => {
  const api = await shell(page), usual = fvg.request.parameters, few = saved.few_days.data;
  api.history = () => history([
    row(other(6), '2026-12-22T15:10:00', {setup:SWEEP, parameters:sweep.request.parameters, candidates:sweep.summary.candidates, reached:sweep.summary.terminal.reached, comparison:points(sweep.comparison)}),
    row(other(5), '2026-12-22T15:02:00', {candidates:fvg.summary.candidates, reached:fvg.summary.terminal.reached, comparison:points(fvg.comparison)}),
    row(other(4), '2026-12-22T14:55:07', {setup:SWEEP, zone_tf_s:3600, parameters:{...few.request.parameters}, candidates:153, reached:38, comparison:points(few.comparison)}),
    row(other(3), '2026-12-22T14:42:19', {parameters:{...usual, target_bars:48, swing_left:3}, comparison:points(compared.empty)}),
    row(other(2), '2026-12-22T14:31:00', {parameters:{...usual, return_bars:48}}),
    row(other(1), '2026-12-22T14:12:40', {setup:'old-idea-v1', parameters:{x:1}})]);
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  const rows = list(page).getByRole('listitem');
  await expect(rows).toHaveCount(0);
  await unfold(page);
  await expect(rows).toHaveCount(6);
  await expect(rows.nth(0)).toContainText(/^Зняття ліквідностіGBPUSD · Short · 5 хв → 5 хв01\.01–31\.12\.2025 · хвилинні бари MT5Входів 1.107 · різниця з випадковими 1,0 в\. п\. \(від −1,5 до 3,8\)/);
  await expect(rows.nth(1)).toContainText(/^FVG → повернення → відбиття → Swing.*Входів 276 · різниця з випадковими −1,1 в\. п\. \(від −8,3 до 5,6\)/);
  await expect(rows.nth(2)).toContainText('Змінено: Чекати повернення 5Входів 87 · замало днів');
  await expect(rows.nth(3)).toContainText('Змінено: Чекати цілі 48 · Swing: свічок до 3Немає входів для порівняння');
  await expect(rows.nth(4)).toContainText(/Ціль: 215 з 4.300 випадків \(5,0%\)/);
  await expect(rows.nth(4)).not.toContainText('Змінено');
  await expect(rows.nth(5)).toContainText('old-idea-v1Цей сетап невідомий застосунку.');
  await expect(rows.nth(5).getByRole('link')).toHaveCount(0);
  // A share of all cases does not compare between setups, so new rows have none.
  for (const i of [0, 1, 2, 3]) await expect(rows.nth(i)).not.toContainText('%');
  await expect(rows.nth(3).getByRole('link')).toHaveAccessibleName(/Swing, GBPUSD · Short · 5 хв → 5 хв, 01\.01–31\.12\.2025, змінено: Чекати цілі 48 · Swing: свічок до 3, 22\.12\.2026/);
  await expect(rows.nth(4).getByRole('link')).toHaveAccessibleName(/^(?!.*змінено)/);
  for (const width of [1440, 1024, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page)).toBeLessThanOrEqual(0);
    await screenshot(page, `history-${width}`);
  }
});

test('3 restores a run after a reload and does not open a finished one by itself', async ({page}) => {
  const api = await shell(page), restoring = gate();
  await openForm(page);
  await start(page);
  await expect(tab(page).getByRole('heading', {name:'Рахуємо'})).toBeVisible();
  api.job = async () => { await restoring.opened; return jobAnswer('evaluating'); };
  await page.reload();
  await expect(tab(page).getByRole('heading', {name:'Відновлюємо стан запуску…'})).toBeVisible();
  restoring.release();
  await expect(tab(page).locator('.hypothesis-stages [aria-current]')).toContainText('Перевіряємо випадки');
  await expect(tab(page).getByText('FVG → повернення → відбиття → Swing · GBPUSD · Short · 5 хв → 5 хв · 01.01–31.12.2025')).toBeVisible();
  api.job = () => jobAnswer('job_succeeded');
  await page.goto('about:blank');
  await page.goto('/?view=research&tab=hypothesis&hypothesis_job='+JOB);
  await expect(tab(page).getByRole('heading', {name:'Результат збережено'})).toBeVisible();
  await expect(result(page)).toHaveCount(0);
  expect(api.made('/jobs')).toHaveLength(1);
  await byName(page, 'Нова перевірка').click();
  await expect(launch(page)).toBeEnabled();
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
  await page.reload();
  await expect(tab(page).getByRole('alert')).toContainText('Невідомо, чи запуск створено');
  expect(api.made('/jobs')).toHaveLength(1);
  api.start = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await byName(page, 'Повторити той самий запит').click();
  await expect.poll(() => api.made('/jobs').length).toBe(2);
  await expect(tab(page).getByRole('alert')).toContainText('Невідомо, чи запуск створено');
  api.start = () => jobAnswer('failed');
  await byName(page, 'Повторити той самий запит').click();
  await expect(tab(page).getByRole('alert')).toContainText('Запуск не пораховано');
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
  await openSection(page, 'Дані');
  await openSection(page, 'Перевірка сетапів');
  await expect(byName(page, 'Готуємо запуск…')).toBeVisible();
  await openSection(page, 'Дані');
  starting.release();
  await expect.poll(() => page.evaluate(() => sessionStorage.getItem('liqva.hypothesis-intent.v1'))).toContain(JOB);
  await openSection(page, 'Перевірка сетапів');
  await expect(tab(page).getByRole('heading', {name:'Рахуємо'})).toBeVisible();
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
  api.job = () => jobAnswer('cancelled');
  await expect(tab(page).getByText('Запуск скасовано')).toBeVisible();
  expect(api.calls.filter(call => call.path.endsWith('/cancel'))).toHaveLength(1);
  await byName(page, 'Повернутися до форми').click();
  await expect(tab(page).getByRole('heading', {name:'Нова перевірка'})).toBeFocused();
  for (const [state, title, name, button] of [['interrupted', 'Запуск перервано', 'H6-interrupted', 'Повернутися до форми'],
    ['failed', 'Запуск не пораховано', 'H6-failed', 'Повернутися до форми'], ['timeout', 'Розрахунок зупинено', 'H6-timeout', 'Змінити період']] as const) {
    api.job = () => jobAnswer(state);
    await start(page);
    await expect(tab(page).getByRole('alert')).toContainText(title);
    await byName(page, button).click();
    await expect(page).not.toHaveURL(/hypothesis_job/);
  }
  await expect(tab(page).getByLabel('Від (UTC)')).toBeFocused();
  await expect(byName(page, 'Short · вниз')).toHaveAttribute('aria-pressed', 'true');
  expect(new Set(api.made('/jobs').map(call => call.key)).size).toBe(4);
});

test('6 a proven refusal leaves the form open and the first change lets the request go', async ({page}) => {
  const api = await shell(page), alert = tab(page).getByRole('alert'), from = tab(page).getByLabel('Від (UTC)');
  const refuse = (code: string) => () => ({status:409, json:{error:{...recorded.startBusy.json.error, code}}});
  const stored = () => page.evaluate(() => sessionStorage.getItem('liqva.hypothesis-intent.v1'));
  api.start = () => recorded.startCoverage;
  await openForm(page);
  await start(page);
  await expect(alert).toContainText('Забагато пропусків у данихНедостатньо повних даних за період (14% з потрібних 90%).');
  await expect(launch(page)).toHaveCount(0);
  await expect(from).toBeEnabled();
  await screenshot(page, 'refused-gaps');
  expect(await stored()).not.toBeNull();
  await from.fill('2025-03-01T00:00');
  await expect(alert).toHaveCount(0);
  await expect(from).toHaveValue('2025-03-01T00:00');
  expect(await stored()).toBeNull();
  await start(page);
  await expect(alert).toContainText('Забагато пропусків у даних');
  await byName(page, 'Змінити період').click();
  await expect(from).toBeFocused();
  await expect(alert).toHaveCount(0);

  api.start = () => recorded.startBusy;
  await start(page);
  await expect(alert).toContainText('Запуск не створено, параметри збережено.');
  api.start = refuse('disk_capacity');
  await byName(page, 'Повторити той самий запит').click();
  await expect(alert).toContainText('Замало вільного місця на диску');
  await byName(page, 'Long · вгору').click();
  await expect(alert).toHaveCount(0);
  api.start = refuse('study_unavailable');
  await start(page);
  await expect(alert).toContainText('Оновіть список даних і перевірте період ще раз.');
  await byName(page, 'Оновити список даних').first().click();
  await expect(alert).toHaveCount(0);
  api.start = () => recorded.invalid;
  await start(page);
  await expect(alert).toContainText('Сервер не прийняв параметри.');
  await setupField(page).selectOption(SWEEP);
  await expect(alert).toHaveCount(0);
  api.start = refuse('study_job_limit');
  await start(page);
  await expect(alert).toContainText('Досягнуто 1 000 запусків. Нові недоступні');
  await byName(page, 'Повернутися до форми').click();
  // Every intention has its own key; only the repeat of the same request kept it.
  const keys = api.made('/jobs').map(call => call.key);
  expect(keys).toHaveLength(7);
  expect(keys[3]).toBe(keys[2]);
  expect(new Set(keys).size).toBe(6);
  expect(api.made('/jobs').map(call => call.body.start_us)[1]).toBe(us('2025-03-01'));

  // A conflict proves nothing about the run, so the form stays closed.
  api.start = refuse('idempotency_conflict');
  await start(page);
  await expect(alert).toContainText('Другий запуск не створено.');
  await expect(from).toBeDisabled();
  const reads = api.made('/history').length;
  await byName(page, 'Оновити останні перевірки').click();
  await expect.poll(() => api.made('/history').length).toBe(reads + 1);
});

test('a refused request that cannot be removed keeps the form as it was sent', async ({page}) => {
  const api = await shell(page), from = tab(page).getByLabel('Від (UTC)');
  api.start = () => recorded.startBusy;
  await openForm(page);
  await start(page);
  await expect(tab(page).getByRole('alert')).toContainText('Запуск не створено');
  await page.evaluate(() => { Storage.prototype.removeItem = () => { throw new DOMException('denied', 'SecurityError'); }; });
  await from.fill('2025-03-01T00:00');
  await expect(tab(page).getByText('Не вдалося прибрати збережений запит.')).toBeVisible();
  await expect(from).toHaveValue('2025-01-01T00:00');
  await expect(byName(page, 'Повторити той самий запит')).toBeVisible();
});

test('6 offers minute bars when the ticks have too many gaps', async ({page}) => {
  const api = await shell(page);
  api.series = [ticks, M1];
  api.start = () => recorded.startCoverage;
  await page.goto('/?view=research&tab=hypothesis');
  await expect(tab(page).locator('.hypothesis-source')).toContainText('Тіки (Bid)');
  await start(page);
  await byName(page, 'Спробувати хвилинні бари MT5').click();
  await expect(tab(page).locator('.hypothesis-source')).toContainText('Хвилинні бари MT5 (Bid)');
  api.start = () => jobAnswer('started');
  await start(page);
  await expect(byName(page, 'Скасувати запуск')).toBeVisible();
  expect(api.made('/jobs').map(call => call.body.series_id)).toEqual([ticks.series_id, M1.series_id]);
  api.job = () => jobAnswer('cancelled');
  await byName(page, 'Повернутися до форми').click();
  api.series = [];
  await page.reload();
  await expect(tab(page).getByText('FX-даних ще немає')).toBeVisible();
});

test('6 offers ticks loaded with gaps instead of calling the period wrong', async ({page}) => {
  const api = await shell(page), gapped = {...ticks, coverage:{...year, loaded_minutes:'500000'}};
  const source = tab(page).locator('.hypothesis-source'), notice = tab(page).getByText('Тіки завантажено з проміжками');
  const from = tab(page).getByLabel('Від (UTC)'), to = tab(page).getByLabel('До (UTC, не включно)');
  api.series = [gapped, M1];
  await page.goto('/?view=research&tab=hypothesis');
  await byPeriod(page);
  await expect(source).toContainText('Хвилинні бари MT5 (Bid)');
  await expect(notice).toHaveCount(0);
  api.series = [gapped];
  await page.reload();
  await byPeriod(page);
  await expect(tab(page).getByRole('alert')).toHaveText('Тіки завантажено з проміжками' +
    'Між файлами тіків є проміжки, тому це джерело не вибрано автоматично. Де даних бракує, випадок отримає стан «Невідомо».');
  await expect(from).toHaveValue('2025-01-01T00:00');
  for (const field of [from, to]) await expect(field).toHaveAttribute('aria-invalid', 'false');
  await expect(launch(page)).toBeDisabled();
  await byName(page, 'Використати тіки').click();
  await expect(source).toHaveText('Тіки (Bid)');
  await expect(notice).toHaveCount(0);
  await expect(launch(page)).toBeEnabled();
  // Outside the ticks the period itself is wrong.
  await from.fill('2024-12-01T00:00');
  await expect(tab(page).getByRole('alert')).toContainText('Період поза даними');
  await expect(from).toHaveAttribute('aria-invalid', 'true');
  await from.fill('2025-01-01T00:00');
  await start(page);
  await expect.poll(() => api.made('/jobs').map(call => call.body.series_id)).toEqual([gapped.series_id]);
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
  // «Інше» opens by itself when the open section is inside it.
  await expect(currentSection(page)).toContainText('Події');
  await openSection(page, 'Перевірка сетапів');
  await expect(card).toBeHidden();
  await expect(page).toHaveURL(new RegExp(`tab=hypothesis.*job=${other(9)}&job_format=streamed`));
  api.study = status('succeeded', other(8));
  await page.waitForResponse(response => response.url().includes(stream+'/jobs/'));
  await expect(tab(page)).toBeVisible();
  await page.goBack();
  await expect(card).toContainText('Результат збережено');
  await expect(currentSection(page)).toContainText('Події');
});

test('a wrong link asks for no run and a hidden tab reads no history', async ({page}) => {
  const api = await shell(page);
  await page.goto('/?view=research&tab=hypothesis&hypothesis_run=broken');
  await expect(tab(page).getByRole('alert')).toHaveText('Посилання на запуск некоректне. Виберіть його в «Усіх запусках».');
  await expect(latest(page)).toContainText('Збережених запусків ще немає.Тут з’являться лише завершені запуски.');
  expect(api.calls.map(call => call.path).sort()).toEqual(['/history', '/setups', '/trials', '/years']);
  api.job = () => recorded.missing;
  await page.goto('/?view=research&tab=hypothesis&hypothesis_job='+JOB);
  await expect(tab(page).getByRole('heading', {name:'Запуск не знайдено'})).toBeVisible();
  await byName(page, 'Нова перевірка').click();
  await expect(launch(page)).toBeEnabled();
  const reads = api.made('/history').length;
  await openSection(page, 'Події');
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
  await expect(launch(page)).toHaveCount(0);
  await byName(page, 'Повернутися до форми').click();
  await expect(launch(page)).toBeEnabled();
  expect(api.made('/jobs')).toHaveLength(0);
});

test('2 opens the finished run by itself and returns to its row', async ({page}) => {
  const api = await shell(page);
  api.job = () => jobAnswer('reading');
  api.detail = () => poundResult();
  await openForm(page);
  await start(page);
  const current = tab(page).locator('.hypothesis-stages [aria-current]');
  await expect(current).toHaveText('●Читаємо даніПрочитано до 01.07.2025Зараз');
  api.job = () => jobAnswer('evaluating');
  await expect(current).toContainText('Перевіряємо випадки');
  await expect(tab(page).locator('.hypothesis-stages li').first()).toHaveText('✓Читаємо даніПрочитано до 31.12.2025Готово');
  const saved = row(JOB, '2026-12-22T14:55:07');
  api.history = () => history([saved, row(other(2), '2026-12-22T14:31:00', {symbol:'EURUSD', direction:'long'})]);
  api.job = () => { const answer = jobAnswer('job_succeeded'), {data} = answer.json as {data: Record<string, string>};
    data.updated_us = saved.created_us; data.created_us = String(BigInt(saved.created_us) - 30_000_000n); return answer; };
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await expect(page).toHaveURL(new RegExp('hypothesis_run='+JOB));
  await expect(page).not.toHaveURL(/hypothesis_job/);
  await expect(result(page)).toContainText(/Із 1.913 випадків до входу дійшли 277/);
  await expect(result(page).getByRole('row', {name:/^Ціль досягнуто 136 7,1% —$/})).toBeVisible();
  await expect(result(page).getByText('Збережено 22.12.2026, 16:55:07').first()).toBeVisible();
  await byName(page, '← До нової перевірки').click();
  const opened = latest(page).getByRole('link', {name:/GBPUSD · Short/});
  await expect(opened).toBeFocused();
  await expect(launch(page)).toBeEnabled();
  await page.goBack();
  await expect(result(page).getByRole('heading', {level:2})).toBeVisible();
  await page.goBack();
  await expect(result(page)).toHaveCount(0);
  await expect(launch(page)).toBeVisible();
  expect(api.made('/jobs')).toHaveLength(1);
});

test('2 leaves a finished run closed while another tab or result is open', async ({page}) => {
  const api = await shell(page);
  api.history = () => history([row(other(2), '2026-12-22T14:31:00')]);
  await openForm(page);
  await start(page);
  await expect(byName(page, 'Скасувати запуск')).toBeVisible();
  await openSection(page, 'Події');
  api.job = () => jobAnswer('job_succeeded');
  await page.waitForResponse(async response => response.url().includes('/hypotheses/jobs/') && (await response.text()).includes('succeeded'));
  await expect(page).not.toHaveURL(/hypothesis_run/);
  await openSection(page, 'Перевірка сетапів');
  await expect(tab(page).getByRole('heading', {name:'Результат збережено'})).toBeVisible();
  await latest(page).getByRole('listitem').getByRole('link').click();
  await expect(result(page)).toHaveAttribute('data-run-id', other(2));
  await page.goBack();
  await byName(page, 'Відкрити результат').click();
  await expect(result(page)).toHaveAttribute('data-run-id', JOB);
  await page.goBack();
  await expect(launch(page)).toBeEnabled();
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
  const api = await shell(page), alert = list(page).getByRole('alert'), rows = list(page).getByRole('listitem');
  const first = Array.from({length:25}, (_, i) => row(`30000000-0000-4000-8000-0000000000${String(99-i)}`, '2026-12-22T14:42:19'));
  api.history = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(alert).toContainText('Не вдалося завантажити запуски');
  api.runs = query => query.get('result') !== 'other' ? history([]) : query.has('after') ? recorded.cursor : history(first, first[24].id);
  api.groups = () => ok({setups:['fvg-retest-rejection-swing-v1'], symbols:['GBPUSD'], counts:{r:0, other:27, damaged:0}});
  await byName(page, 'Повторити запит').click();
  await expect(alert).toHaveCount(0);
  await byName(page, 'Оновити').click();
  await unfold(page);
  await expect(rows).toHaveCount(25);
  await byName(page, 'Наступні →').click();
  await expect(alert).toContainText('Сторінка списку застаріла.');
  await byName(page, 'До початку списку').click();
  await expect(rows).toHaveCount(25);
  api.runs = query => query.get('result') !== 'other' ? history([]) : query.has('after') ? history([row(other(6), '2026-12-22T14:12:40'), row(other(5), '2026-12-22T14:05:11', {direction:'long'})]) : history(first, first[24].id);
  await byName(page, 'Наступні →').click();
  await expect(list(page).getByText('Стор. 2')).toBeVisible();
  await expect(rows).toHaveCount(2);
  await expect(folded(page, 'Запуски без результату в R').locator(':scope > summary')).toBeFocused();
  await expect(byName(page, 'Наступні →')).toBeDisabled();
  await byName(page, '← Попередні').click();
  await expect(rows).toHaveCount(25);
  const mixed = history([row(other(4), '2026-12-22T14:55:07'), row(other(3), '2026-12-22T14:42:19', empty),
    row(other(2), '2026-12-22T14:31:00', {symbol:'EURUSD', direction:'long', series_family:'fx-ticks-bid-v1', end_us:us('2025-02-01'), candidates:770, reached:51}),
    row(other(1), '2026-12-22T14:12:40', {zone_tf_s:3600, candidates:564, reached:39})]);
  api.runs = query => filteredRuns(mixed, query);
  api.groups = query => groupsOf(mixed, query);
  await byName(page, 'Оновити').click();
  await expect(rows).toHaveCount(3);
  // The damaged one breaks nothing and stands apart, whatever the filters are.
  const damaged = folded(page, 'Пошкоджені результати · 1');
  await list(page).getByLabel('Валютна пара').selectOption('EURUSD');
  await expect(rows).toHaveCount(1);
  await expect(damaged).toBeVisible();
  await unfold(page, 'Пошкоджені результати');
  await expect(damaged.getByRole('listitem')).toContainText('Результат пошкодженоПараметри цього запуску прочитати не вдалося.');
  await expect(damaged.getByRole('listitem').getByRole('link')).toHaveCount(0);
  await damaged.getByText('Точні дані').click();
  await expect(damaged.getByText(other(3))).toBeVisible();
  await list(page).getByLabel('Валютна пара').selectOption({label:'Усі'});
  await expect(rows).toHaveCount(4);

  api.detail = () => recorded.corrupt;
  await list(page).getByRole('link').first().click();
  await expect(result(page).getByRole('alert')).toContainText('Файли цього запуску відсутні або пошкоджені, тому чисел не показуємо.');
  await expect(result(page).getByRole('table')).toHaveCount(0);
  api.detail = () => poundResult({...fvg.summary, candidates:1914});
  await byName(page, 'Повторити запит').click();
  await expect(result(page).getByRole('alert')).toContainText('Відповідь сервера має неправильний формат. Чисел не показуємо.');
  await expect(result(page).getByRole('table')).toHaveCount(0);
  const none = recorded.detail_empty.json.data.summary;
  api.detail = () => poundResult(none);
  await byName(page, 'Повторити запит').click();
  await expect(result(page)).toContainText('Випадків не знайденоЗа цей період сетап не трапився жодного разу.');
  await result(page).getByText('Чим завершилися випадки').click();
  await expect(result(page).getByRole('table')).toHaveCount(1);
  await expect(result(page).getByRole('row', {name:/^Скасовано .* 0 —$/})).toBeVisible();
  await expect(result(page).getByRole('heading', {name:'Сетап і випадкові входи'})).toHaveCount(0);
  await expect(result(page).getByText('Час до цілі')).toHaveCount(0);
  await byName(page, 'До всіх запусків').click();
  await expect(list(page).getByRole('link').first()).toBeFocused();

  // 564 cases, none of which reached the target.
  const share = (counts: Record<string, number>) => Object.fromEntries(Object.entries(counts).map(([key, numerator]) => [key, {numerator, denominator:564}]));
  const terminal = {...none.terminal, invalidated:500, expired:64}, reached_state = {...none.reached_state, ...terminal, await_return:564, await_rejection:300, confirmed:40, tracking:40};
  api.detail = () => poundResult({...none, candidates:564, terminal, reached_state, terminal_share:share(terminal), reached_share:share(reached_state)});
  await list(page).getByRole('link').first().click();
  await expect(result(page)).toContainText('Із 564 випадків до входу дійшли 40');
  await result(page).getByText('Час до цілі').click();
  await expect(result(page).getByText('Немає що рахувати: жоден випадок не досяг цілі.')).toBeVisible();
});

test('a result leads with the comparison and says only what the interval allows', async ({page}) => {
  const api = await shell(page), block = result(page).getByRole('region', {name:'Сетап і випадкові входи'});
  api.history = () => history([row(other(2), '2026-12-22T14:31:00')]);
  const show = async (answer: Answer, name: string) => {
    api.detail = () => answer;
    await page.goto('/?view=research&tab=hypothesis&hypothesis_run='+other(2));
    await expect(block).toBeVisible();
    await screenshot(page, name);
  };
  await show(ok(fvg), 'result-fvg');
  await expect(block).toContainText('Частка досягнутої цілі від 276 порівняних входів');
  await expect(block.locator('.hypothesis-shares > div')).toHaveText(['Сетап49,3%', 'Випадкові входи50,4%']);
  await expect(block).toContainText('Різниця −1,1 в. п. · 95% інтервал від −8,3 до 5,6Різниці з випадковими входами не видно.');
  await expect(block).toContainText('Випадковий вхід — інша свічка тієї самої години з такою самою відстанню до цілі й стопа.' + fvg.comparison.limits);
  await expect(block.getByRole('table')).toBeHidden();
  await block.getByText('Деталі порівняння').click();
  await expect(block.getByRole('row', {name:/^Скасовано 131 · 47,5% 2.557 · 46,3%$/})).toBeVisible();
  await expect(block).toContainText('Входів порівняно276 з 277Виключено: немає відстані до стопа1');
  await expect(block).toContainText('Медіана відстані до цілі, у ціні0,00022');
  await expect(result(page)).not.toContainText(/контрольної групи|прибутков|ймовірн|значущ|успішн/i);

  await show(ok(sweep), 'result-sweep');
  await expect(result(page).getByRole('heading', {level:2})).toHaveText('Зняття ліквідності');
  // Zones belong to the FVG catalogue only; the shared words never mention them.
  await expect(result(page)).not.toContainText(/зон[аиіу]/i);
  await result(page).getByText('Чим завершилися випадки').click();
  await expect(result(page).getByRole('row', {name:/^Об’єднано Той самий рух уже дав вхід від іншого рівня 172/})).toBeVisible();
  await result(page).getByText('Параметри запуску').click();
  await expect(result(page)).toContainText('Чекати повернення3 свічки · 15 хв');

  await show({status:200, json:saved.few_days}, 'result-few-days');
  await expect(block).toContainText('Замало днів із входами для висновку: 5, потрібно щонайменше 30.');
  await expect(block).not.toContainText('інтервал');
  const {comparison:_, ...old} = fvg;
  await show(ok(old), 'result-old');
  await expect(block).toHaveText('Сетап і випадкові входиЦей запуск збережено до появи порівняння. Щоб його побачити, запустіть сетап ще раз.');

  const with_ = (changes: object) => ok({...fvg, comparison:{...fvg.comparison, ...changes}});
  await show(with_({difference_ci_low_pp:'0.000000000001'}), 'result-more-often');
  await expect(block).toContainText('Сетап доходив до цілі частіше, ніж випадкові входи. Це ще не доказ переваги');
  await expect(block).toContainText('від +0,000000000001 до 5,6');
  await show(with_({difference_ci_high_pp:'-0.040000000000'}), 'result-less-often');
  await expect(block).toContainText('Сетап доходив до цілі рідше, ніж випадкові входи.');
  const none = recorded.detail_empty.json.data.summary, one = {numerator:1, denominator:1}, zero = {numerator:0, denominator:1};
  const only = (counts: object) => Object.fromEntries(Object.entries(counts).map(([key, n]) => [key, n ? one : zero]));
  const terminal = {...none.terminal, expired:1}, reached_state = {...none.reached_state, expired:1, await_return:1, await_rejection:1, confirmed:1, tracking:1};
  await show(poundResult({...none, candidates:1, terminal, reached_state, terminal_share:only(terminal), reached_share:only(reached_state)}, compared.empty), 'result-nothing-compared');
  await expect(block).toContainText('Немає входів, які можна порівняти.');
  await expect(block).not.toContainText('в. п.');
  await expect(block).not.toContainText('%');
});

test('runs with twenty and with a hundred random candles open side by side', async ({page}) => {
  const api = await shell(page), block = result(page).getByRole('region', {name:'Сетап і випадкові входи'});
  api.history = () => ({status:200, json:hundred.history});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await unfold(page);
  await expect(list(page).getByRole('listitem')).toHaveCount(5);
  for (const [answer, each, difference] of [[ok(fvg), 20, 'Різниця −1,1 в. п. · 95% інтервал від −8,3 до 5,6'], [{status:200, json:hundred.year}, 100, 'Різниця +0,04 в. п. · 95% інтервал від −1,6 до 1,6']] as const) {
    api.detail = () => answer;
    await page.goto('/?view=research&tab=hypothesis&hypothesis_run='+other(2));
    await expect(block).toContainText(difference);
    await block.getByText('Деталі порівняння').click();
    await expect(block).toContainText(`Виключено: менше ${each} інших свічок цієї години`);
    await expect(block).toContainText(`Випадкових входів на один вхід${each}`);
    await screenshot(page, `result-${each}-candles`);
  }
});

const ORIGIN = finals.available.data.request.final_of, FINAL = finals.exists.data.run_id;
const finalButton = (page: Page) => byName(page, 'Фінальна перевірка на 2026 році');
const finalBlock = (page: Page) => result(page).getByRole('region', {name:'Скільки разів уже пробували', exact:true});
const ask = (page: Page) => page.getByRole('dialog', {name:'Запустити фінальну перевірку?'});
/** The first run and its final check as the real API answered them. */
async function finalShell(page: Page) {
  const api = await shell(page);
  api.series = [{...euro, coverage:year}];
  api.detail = id => ({status:200, json:id === ORIGIN ? finals.origin : finals.final});
  api.final = () => ({status:200, json:finals.available});
  api.trials = () => ({status:200, json:finals.trials});
  api.history = () => ({status:200, json:finals.history});
  return api;
}
const openOrigin = (page: Page) => page.goto('/?view=research&tab=hypothesis&hypothesis_run='+ORIGIN);

test('the final check says why it is unavailable', async ({page}) => {
  const api = await finalShell(page);
  for (const [answer, text] of [[refusedFinal('final_data_incomplete'), '2026 рік відкладеноЖодна перевірка його не бачить. Він для однієї фінальної перевірки, коли будуть дані за весь рік.'],
    [refusedFinal('final_no_interval'), 'У цьому запуску немає інтервалу, тому фінальну перевірку не запускаємо.'],
    [refusedFinal('study_unavailable'), 'Дані цього запуску змінилися або недоступні.'],
    [refusedFinal('final_exists', FINAL), 'Її вже виконано для цих правил або для інших, що дають на історії ті самі угоди.']] as const) {
    api.final = () => answer;
    await openOrigin(page);
    await expect(finalBlock(page)).toContainText(text);
    await expect(finalButton(page)).toHaveCount(0);
    await expect(finalBlock(page).getByRole('link')).toHaveCount(text.includes('вже виконано') ? 1 : 0);
  }
  await expect(finalBlock(page)).toContainText('Перевірено 1 варіант цього сетапу.');
  await finalBlock(page).getByRole('link', {name:'Відкрити фінальну перевірку →'}).click();
  await expect(result(page)).toHaveAttribute('data-run-id', FINAL);
  // Without an answer nothing can be started; other rules in the answer are no answer either.
  api.final = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await openOrigin(page);
  await expect(finalBlock(page)).toContainText('Не вдалося дізнатися, чи доступна перевірка.');
  await expect(finalButton(page)).toHaveCount(0);
  const {request} = finals.available.data;
  api.final = () => ok({...finals.available.data, request:{...request, parameters:{...request.parameters, target_bars:95}}});
  await byName(page, 'Повторити запит').click();
  await expect(finalBlock(page)).toContainText('Відповідь сервера має неправильний формат.');
  await expect(finalButton(page)).toHaveCount(0);
  api.final = () => ({status:200, json:finals.available});
  await byName(page, 'Повторити запит').click();
  await expect(finalButton(page)).toBeEnabled();
  expect(api.made('/jobs')).toHaveLength(0);
});

test('the final check starts once after a confirmation and opens its result @smoke', async ({page}) => {
  const api = await finalShell(page), starting = gate();
  api.start = async () => { await starting.opened; return jobAnswer('started'); };
  await openOrigin(page);
  await expect(finalButton(page)).toBeEnabled();
  // A double click opens the question and never answers it.
  await finalButton(page).dblclick();
  await expect(ask(page)).toBeVisible();
  for (const text of ['СетапЗняття ліквідності', 'ІнструментEURUSD', 'НапрямLong · вгору', 'Таймфрейм5 хв', 'Період01.01–31.12.2026', 'Чекати повернення3 свічки',
    'Після перегляду результату цей період уже не буде новим. Правила змінити не можна.']) await expect(ask(page)).toContainText(text);
  await expect(ask(page).getByRole('textbox')).toHaveCount(0);
  await ask(page).getByRole('button', {name:'Скасувати'}).click();
  await expect(ask(page)).toBeHidden();
  expect(api.made('/jobs')).toHaveLength(0);
  await finalButton(page).click();
  await screenshot(page, 'final-confirmation');
  await ask(page).getByRole('button', {name:'Запустити перевірку'}).dblclick();
  await expect(tab(page).getByRole('heading', {name:'Фінальна перевірка · 2026'})).toBeVisible();
  await expect(tab(page).getByRole('region', {name:'Запуск фінальної перевірки'}).getByText('Готуємо запуск…')).toBeVisible();
  await expect(tab(page).getByRole('region', {name:'Нова перевірка'})).toBeHidden();
  starting.release();
  await expect(tab(page).getByText('Фінальна перевірка · 2026 · Зняття ліквідності · EURUSD · Long · 5 хв → 5 хв · 01.01–31.12.2026')).toBeVisible();
  const [sent, ...more] = api.made('/jobs'), {request} = finals.available.data, {reclaim_bars:_, ...parameters} = request.parameters;
  expect(more).toHaveLength(0);
  expect(sent.body).toEqual({...request, parameters});
  await page.reload();
  await expect(tab(page).getByRole('heading', {name:'Рахуємо'})).toBeVisible();
  api.job = () => jobAnswer('job_succeeded');
  await expect(result(page).getByText('Перша фінальна перевірка цього сетапу.')).toBeVisible();
  await expect(page).toHaveURL(new RegExp('hypothesis_run='+JOB));
  expect(api.made('/jobs')).toHaveLength(1);
});

test('the final result stands next to the selection and tells its number', async ({page}) => {
  const api = await finalShell(page), pick = result(page).getByRole('region', {name:/^Підбір/}), last = result(page).getByRole('region', {name:'Фінальна перевірка · 2026'});
  const none = 'Різниці з випадковими входами не видно.';
  for (const [rank, text] of [[1, 'Перша фінальна перевірка цього сетапу.'], [2, 'Перевірка №2 цього сетапу. Період уже бачили, тому довіри до результату менше.']] as const) {
    api.detail = id => id === ORIGIN ? {status:200, json:finals.origin} : ok({...finals.final.data, final_rank:rank});
    for (const width of [1440, 1024, 800]) {
      await page.setViewportSize({width, height:900});
      await page.goto('/?view=research&tab=hypothesis&hypothesis_run='+FINAL);
      await expect(result(page).getByText(text, {exact:true})).toBeVisible();
      await expect(pick.getByRole('heading')).toHaveText('Підбір · 01.01–31.12.2025');
      for (const block of [pick, last]) await expect(block).toContainText(none);
      const [left, right] = await Promise.all([pick, last].map(block => block.boundingBox()));
      if (width === 1440) expect(right!.x).toBeGreaterThan(left!.x + left!.width - 1); else expect(right!.y).toBeGreaterThan(left!.y);
      expect(await fits(page), `final at ${width}`).toBeLessThanOrEqual(0);
      await screenshot(page, `final-${rank}-${width}`);
    }
  }
  // A final check cannot be checked again from its own result.
  await expect(finalButton(page)).toHaveCount(0);
  await expect(result(page)).not.toContainText(/доведено|підтверджено|прибутков|значущ/i);
  await result(page).getByRole('link', {name:'Вихідний запуск →'}).click();
  await expect(result(page)).toHaveAttribute('data-run-id', ORIGIN);
  await expect(finalButton(page)).toBeVisible();
  // The final numbers do not depend on the file of the first run.
  api.detail = id => id === ORIGIN ? recorded.corrupt : {status:200, json:finals.final};
  await page.goBack();
  await expect(pick.getByRole('alert')).toContainText('Результат недоступний');
  await expect(last).toContainText(none);
});

test('a final check survives a lost answer, a refusal and a cancel without the form', async ({page}) => {
  const api = await finalShell(page), alert = tab(page).getByRole('alert');
  const confirm = async () => { await finalButton(page).click(); await ask(page).getByRole('button', {name:'Запустити перевірку'}).click(); };
  api.start = () => null;
  await openOrigin(page);
  await confirm();
  await expect(alert).toContainText('Невідомо, чи запуск створено');
  await expect(tab(page).getByRole('heading', {name:'Фінальна перевірка · 2026'})).toBeFocused();
  await page.reload();
  await expect(alert).toContainText('Невідомо, чи запуск створено');
  await expect(tab(page).getByRole('region', {name:'Нова перевірка'})).toBeHidden();
  // Another result cannot start a check until this one is settled.
  await latest(page).getByRole('listitem').last().getByRole('link').click();
  await expect(finalButton(page)).toBeDisabled();
  await expect(finalBlock(page)).toContainText('Спершу завершіть або закрийте попередній запуск.');
  await finalBlock(page).getByRole('button', {name:'До запуску'}).click();
  api.start = () => finals.refused;
  await byName(page, 'Повторити той самий запит').click();
  await expect(alert).toContainText('Фінальна перевірка вже єЇї вже виконано для цих правил або для інших, що дають на історії ті самі угоди. Новий запуск не створено.');
  expect(new Set(api.made('/jobs').map(call => call.key)).size).toBe(1);
  await expect(byName(page, 'Повернутися до форми')).toHaveCount(0);
  await byName(page, 'Відкрити фінальну перевірку').click();
  await expect(result(page)).toHaveAttribute('data-run-id', FINAL);

  api.start = () => jobAnswer('started');
  await openOrigin(page);
  await confirm();
  await expect(byName(page, 'Скасувати запуск')).toBeVisible();
  api.job = () => jobAnswer('cancelled');
  await byName(page, 'Скасувати запуск').click();
  await expect(tab(page).getByText('Запуск скасовано')).toBeVisible();
  await expect(byName(page, 'Повернутися до форми')).toHaveCount(0);
  await byName(page, 'До вихідного запуску').click();
  await expect(result(page)).toHaveAttribute('data-run-id', ORIGIN);
  await expect(finalButton(page)).toBeEnabled();
  await byName(page, '← До нової перевірки').click();
  // The form kept its own period: the reserved year never got there.
  await byPeriod(page);
  await expect(tab(page).getByLabel('До (UTC, не включно)')).toHaveValue('2025-12-31T22:00');
  await expect(launch(page)).toBeEnabled();

  await openOrigin(page);
  await expect(finalButton(page)).toBeEnabled();
  await page.evaluate(() => { Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); }; });
  const sent = api.made('/jobs').length;
  await confirm();
  await expect(ask(page).getByRole('alert')).toContainText('тому його не надіслано');
  expect(api.made('/jobs')).toHaveLength(sent);
});

test('the history counts attempts and marks final checks', async ({page}) => {
  const api = await finalShell(page), line = 'Перевірено 12 варіантів, 30 перевірок. Інтервал вище нуля — 2, нижче — 1.', all = 'Разом перевірено 12 варіантів усіх сетапів. Що більше спроб, то легше найкращій виграти випадково.';
  const first = {setup:'fvg-retest-rejection-swing-v1', variants:4, checks:10, above_zero:0, below_zero:1, includes_zero:8, no_interval:1, finals:0};
  const second = {setup:SWEEP, variants:8, checks:20, above_zero:2, below_zero:0, includes_zero:15, no_interval:3, finals:1};
  api.trials = () => ok({setups:[first, second], total:{variants:12, checks:30, above_zero:2, below_zero:1, includes_zero:23, no_interval:4, finals:1, unreadable:1}});
  for (const width of [800, 1024, 1440]) {
    await page.setViewportSize({width, height:900});
    await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
    await expect(list(page).getByText(all, {exact:true})).toBeVisible();
    await expect(list(page).getByText(line, {exact:true})).toBeHidden();
    await expect(list(page).getByText('Навіть якщо сетап нічого не дає')).toBeHidden();
    await list(page).getByText('За сетапами').click();
    await expect(list(page).getByText(line, {exact:true})).toBeVisible();
    expect(await fits(page)).toBeLessThanOrEqual(0);
  }
  await expect(list(page)).toContainText('Навіть якщо сетап нічого не дає, приблизно 1 перевірка з 20 випадково покаже різницю.');
  await expect(list(page)).toContainText('Інтервал запусків із планом угоди — різниця з випадковими входами в R.');
  await expect(list(page)).toContainText('Зняття ліквідності8 варіантів, 20 перевірок · вище нуля — 2, нижче — 0, нуль усередині — 15, без інтервалу — 3 · фінальних — 1');
  await expect(list(page)).toContainText('Пошкоджені результати не враховано: 1');
  await expect(list(page)).toContainText('Якщо старший таймфрейм лише ділить входи, запуск рахується за кілька варіантів: сам сетап, кожна умова окремо, а якщо умов дві, то й обидві разом.');
  await unfold(page);
  await screenshot(page, 'history-attempts');
  const rows = list(page).getByRole('listitem');
  await expect(rows.nth(0)).toContainText('Зняття ліквідності Фінальна');
  await expect(rows.nth(0)).toContainText('01.01–31.12.2026');
  await expect(rows.nth(0).getByRole('link')).toHaveAccessibleName(/фінальна перевірка/);
  await expect(rows.nth(1)).not.toContainText('Фінальна');
  api.trials = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await byName(page, 'Оновити').click();
  await expect(list(page)).toContainText('Кількість перевірок прочитати не вдалося.');
  await expect(rows).toHaveCount(2);
});

// Recorded from the real API on a synthetic year: a setup of four hours, an entry of fifteen minutes.
test('a setup of 4 hours with an entry of 15 minutes: form, run, result and history @smoke', async ({page}) => {
  const api = await shell(page), {detail, history:runs} = timeframes, {request} = detail.data, id = detail.data.request.series_id;
  api.series = [{...euro, series_id:id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:year}];
  const named = (value: unknown): Answer => ({status:200, json:JSON.parse(JSON.stringify(value).replaceAll(runs.data.runs[0].id, JOB))});
  api.job = () => named(timeframes.reading);
  api.detail = () => named(detail);
  await page.goto('/?view=research&tab=hypothesis');
  await setupField(page).selectOption(SWEEP);
  await expect(entryTf(page).getByRole('option')).toHaveText(['1 хв', '5 хв']);
  await setupTf(page).selectOption('1 год');
  await entryTf(page).selectOption('1 год');
  await expect(entryTf(page)).toHaveAccessibleDescription(/понад 100 торгових днів/);
  // The entry follows a setup that became shorter, and says so until the next choice.
  await setupTf(page).selectOption('15 хв');
  await expect(entryTf(page)).toHaveValue('900');
  await expect(tab(page).getByText('Таймфрейм входу зменшено до 15 хв: він не може бути більшим за таймфрейм сетапу.')).toBeVisible();
  await setupTf(page).selectOption('4 год');
  await expect(entryTf(page)).toHaveValue('900');
  await expect(entryTf(page)).toHaveAccessibleDescription('Типові значення тепер інші: чекати зняття — 384 свічки по 15 хв (96 год), було 96 свічок по 15 хв (24 год); ' +
    'чекати повернення — 16 свічок по 15 хв (4 год), було 3 свічки по 15 хв (45 хв). Закриття ринку на вихідні чи свято завершує випадок, навіть якщо час очікування ще не вийшов.');
  await section(page, 'Додаткові параметри').click();
  await expect(tab(page).getByLabel('Чекати зняття')).toHaveValue('384');
  await expect(tab(page).getByLabel('Чекати зняття')).toHaveAccessibleDescription('= 96 год · Скільки свічок 15 хв рівень чекає на ціну');
  await expect(tab(page).getByLabel('Чекати повернення')).toHaveValue('16');
  await byPeriod(page);
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `form at ${width}`).toBeLessThanOrEqual(0);
  }
  await start(page);
  await expect(tab(page).getByText('Зняття ліквідності · EURUSD · Long · 4 год → 15 хв · 01.01–31.12.2025')).toBeVisible();
  await expect(tab(page).locator('.hypothesis-stages [aria-current]')).toContainText('свічки 4 год');
  await expect(tab(page).locator('.hypothesis-stages')).toContainText('Кроки сетапу й ціль на свічках 15 хв');
  expect(api.made('/jobs')[0].body).toMatchObject({setup:SWEEP, zone_tf_s:14400, observation_tf_s:900, parameters:{sweep_bars:384, target_bars:96, swing_left:2, swing_right:2}});
  api.history = () => named({...runs, data:{...runs.data, runs:[...runs.data.runs, row(other(1), '2025-12-22T14:12:40')]}});
  api.job = () => named({...recorded.job_succeeded.json, data:{...recorded.job_succeeded.json.data, job_id:JOB, run_id:JOB}});
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await expect(result(page).locator('.research-context')).toContainText('4 год → 15 хв');
  await section(page, 'Час до цілі').click();
  await expect(result(page)).toContainText('7 барів · 105 хв');
  await expect(result(page)).toContainText('Бар — свічка 15 хв.');
  await section(page, 'Параметри запуску').click();
  await expect(result(page)).toContainText('384 свічки · 96 год');
  await byName(page, '← До нової перевірки').click();
  await allRuns(page);
  await unfold(page);
  await expect(list(page).getByRole('listitem').first()).toContainText('Зняття ліквідностіEURUSD · Long · 4 год → 15 хв');
  await expect(list(page).getByRole('listitem').nth(1)).toContainText('GBPUSD · Short · 5 хв → 5 хв01.01');
  await expect(list(page).getByRole('listitem').first()).not.toContainText('Змінено');
});

test('zones that live through closures: form, result with carried cases and an earlier run @smoke', async ({page}) => {
  const api = await shell(page), {detail, years} = longLife, {request} = detail.data, OLD = other(1), YEARS = other(2);
  api.series = [{...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:year}];
  api.setups = () => ({status:200, json:longLife.setups});
  const [saved2] = longLife.history.data.runs, rows = [{...saved2, id:JOB}, {...saved2, id:YEARS, start_us:years.data.request.start_us, end_us:years.data.request.end_us,
    direction:'long', observation_tf_s:3600, years:[2023, 2024], candidates:years.data.summary.candidates, reached:years.data.summary.terminal.reached, created_us:String(BigInt(saved2.created_us) - 1n)},
  row(OLD, '2025-12-22T14:12:40')];
  api.history = () => history(rows);
  api.trials = () => ok(longLife.trials.data);
  api.detail = id => ({status:200, json:id === OLD ? saved.sweep : id === YEARS ? years : detail});
  api.job = () => ({...jobAnswer('job_succeeded')});
  await page.goto('/?view=research&tab=hypothesis');

  // Only the current versions are offered, under the names the user knows.
  await expect(setupField(page).getByRole('option')).toHaveText(['FVG → повернення → відбиття → Swing', 'Зняття ліквідності']);
  await setupTf(page).selectOption('1 год');
  await expect(entryTf(page)).toHaveAccessibleDescription('Типове «Чекати повернення» тепер 24 свічки по 1 год (24 год торгів), було 48 свічок по 5 хв (4 год торгів). ' +
    'До входу сетап чекає і через вихідні та свята. Відкритий вхід завершується, коли ринок закривається.');
  await section(page, 'Додаткові параметри').click();
  await expect(tab(page).getByLabel('Чекати повернення')).toHaveAccessibleDescription('24 свічки · 24 год торгів. Скільки свічок 1 год зона чекає на повернення ціни');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `form at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `form-${width}`);
  }
  await start(page);
  await expect.poll(() => api.made('/jobs').length).toBe(1);
  expect(api.made('/jobs')[0].body).toMatchObject({setup:'fvg-retest-rejection-swing-v2', zone_tf_s:3600});
  expect(api.made('/jobs')[0].body.parameters).not.toHaveProperty('return_bars');

  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await expect(result(page)).toContainText('Перейшло з минулого періоду: 2');
  await expect(result(page)).toContainText('З пропуском котирувань понад 5 хв: 14');
  await expect(result(page)).toContainText('Дані до періоду є лише з 18.12.2024');
  await expect(result(page)).not.toContainText('попередні правила');
  await section(page, 'Чим завершилися випадки').click();
  await expect(result(page)).toContainText('Ринок закрився, коли вхід був відкритий');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `result at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `result-${width}`);
  }
  await byName(page, '← До нової перевірки').click();
  await allRuns(page);
  await unfold(page);
  const items = list(page).getByRole('listitem');
  await expect(items.nth(0)).not.toContainText('попередні правила');
  await expect(items.nth(2)).toContainText('попередні правила');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `history at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `history-${width}`);
  }

  await items.nth(1).getByRole('link').click();
  await section(page, 'Переходи між роками та пропуски').click();
  await expect(result(page)).toContainText('2023З пропуском котирувань понад 5 хв: 30Даних до початку періоду немає');
  await expect(result(page)).toContainText('2024Перейшло з минулого періоду: 1');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `years at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `years-${width}`);
  }
  await byName(page, '← До всіх запусків').click();
  await items.nth(2).getByRole('link').click();
  await expect(result(page).locator('.research-hero')).toContainText('попередні правила');
  await expect(result(page)).not.toContainText('Перейшло з минулого періоду');
  await screenshot(page, 'earlier-800');
});

test('a setup of days and of weeks: form, run, result and history @smoke', async ({page}) => {
  const api = await shell(page), {day, weeks} = calendar, {request} = day.data, WEEKS = other(1);
  api.series = [{...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:{...year, start_us:us('2022-01-02'), end_us:us('2025-01-01')}}];
  api.setups = () => ({status:200, json:calendar.setups});
  api.history = () => history(calendar.history.data.runs.map((run, i) => ({...run, id:[JOB, WEEKS][i]})));
  api.trials = () => ok(calendar.trials.data);
  api.detail = id => ({status:200, json:id === WEEKS ? weeks : day});
  api.job = () => jobAnswer('job_succeeded');
  await page.goto('/?view=research&tab=hypothesis');

  await expect(setupTf(page).getByRole('option')).toHaveText(['1 хв', '5 хв', '15 хв', '1 год', '4 год', '8 год', 'день', 'тиждень', 'місяць']);
  await section(page, 'Додаткові параметри').click();
  const wait = tab(page).getByLabel('Чекати повернення'), few = tab(page).getByText('За рік буде небагато випадків. Дивіться кілька років разом.');
  for (const [name, usual, text, rare] of [['місяць', '6', '6 свічок · 6 місяців', 1], ['тиждень', '12', '12 свічок · 12 тижнів', 1], ['день', '20', '20 свічок · 20 торгових днів', 0]] as const) {
    await setupTf(page).selectOption(name);
    await expect(entryTf(page).getByRole('option')).toHaveText(['1 хв', '5 хв', '15 хв', '1 год']);
    await expect(wait).toHaveValue(usual);
    await expect(wait).toHaveAccessibleDescription(new RegExp(`^${text}\\. `));
    await expect(few).toHaveCount(rare);
    for (const width of [1440, 800]) {
      await page.setViewportSize({width, height:900});
      expect(await fits(page), `form of ${name} at ${width}`).toBeLessThanOrEqual(0);
      await screenshot(page, `form-${usual}-${width}`);
    }
  }
  // A shorter setup lowers the entry, as before.
  await entryTf(page).selectOption('1 год');
  await setupTf(page).selectOption('15 хв');
  await expect(entryTf(page)).toHaveValue('900');
  await setupTf(page).selectOption('день');
  await entryTf(page).selectOption('1 год');
  await start(page);
  await expect.poll(() => api.made('/jobs').length).toBe(1);
  expect(api.made('/jobs')[0].body).toMatchObject({setup:'fvg-retest-rejection-swing-v2', zone_tf_s:86400, observation_tf_s:3600});
  expect(api.made('/jobs')[0].body.parameters).not.toHaveProperty('return_bars');

  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await expect(result(page).locator('.research-context')).toContainText('день → 1 год');
  for (const name of ['Параметри запуску', 'Технічні деталі']) await section(page, name).click();
  await expect(result(page)).toContainText('20 свічок · 20 торгових днів');
  const [, days] = day.data.source.grids, [, first] = weeks.data.years[0].grids;
  await expect(result(page)).toContainText(`Свічки день: придатних ${days.usable_bars} з ${days.session_bars}`);
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `result at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `result-day-${width}`);
  }
  await byName(page, '← До нової перевірки').click();
  await allRuns(page);
  await unfold(page);
  const items = list(page).getByRole('listitem');
  await expect(items.nth(0)).toContainText('день → 1 год');
  await expect(items.nth(1)).toContainText('тиждень → 15 хв');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `history at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `history-${width}`);
  }
  await items.nth(1).getByRole('link').click();
  await section(page, 'Технічні деталі').click();
  await expect(result(page)).toContainText(`2023: свічки тиждень: придатних ${first.usable_bars} з ${first.session_bars}`);
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `years of weeks at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `result-weeks-${width}`);
  }
});

test('9 fits the page at every supported width', async ({page}) => {
  const api = await shell(page);
  api.history = () => history([row(other(2), '2026-12-22T14:31:00', {comparison:points(sweep.comparison), setup:SWEEP, parameters:sweep.request.parameters})]);
  api.detail = () => ok(sweep);
  for (const width of [1440, 1024, 800]) {
    await page.setViewportSize({width, height:900});
    await page.goto('/?view=research&tab=hypothesis');
    await expect(latest(page).getByRole('listitem')).toHaveCount(1);
    for (const [setup, name] of [['fvg-retest-rejection-swing-v1', 'fvg'], [SWEEP, 'sweep']]) {
      await setupField(page).selectOption(setup);
      await screenshot(page, `form-${name}-${width}`);
    }
    for (const name of ['Як працює сетап і вихід з угоди', 'Додаткові параметри', 'Джерело даних']) await section(page, name).click();
    expect(await fits(page), `form at ${width}`).toBeLessThanOrEqual(0);
    const [form, runs] = await Promise.all([tab(page).getByRole('region', {name:'Нова перевірка'}), latest(page)].map(part => part.boundingBox()));
    // The last runs are on the right of the form, and below it where there is no room.
    if (width > 1099) expect(runs!.x).toBeGreaterThan(form!.x + form!.width);
    else expect(runs!.y).toBeGreaterThan(form!.y + form!.height);
    await latest(page).getByRole('listitem').getByRole('link').click();
    await expect(result(page).getByRole('heading', {name:'Шлях до цілі'})).toBeVisible();
    await screenshot(page, `result-sweep-${width}`);
    for (const more of await result(page).locator('details > summary').all()) await more.click();
    expect(await fits(page), `result at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `result-sweep-open-${width}`);
  }
});

// Twenty synthetic years recorded from the real API: 2005 is loaded in part, 2026 is reserved.
const [listed] = several.listed.data.series, all = Array.from({length:20}, (_, i) => 2006 + i), yearsRequest = several.twenty.data.request;
const long = {...euro, series_id:listed.series_id, revision_id:listed.revision_id, manifest_sha256:yearsRequest.manifest_sha256,
  coverage:{...year, start_us:us('2005-09-01'), end_us:us('2026-03-01')}};
const yearsJob = (json: unknown): Answer => ({status:200, json:JSON.parse(JSON.stringify(json).replaceAll(several.succeeded.data.job_id, JOB))});
const yearsBox = (page: Page) => tab(page).getByRole('group', {name:'Роки', exact:true});
const chip = (page: Page, value: number) => yearsBox(page).getByRole('button', {name:new RegExp(`^(✓ )?${value}`)});
/** The chosen years, without the mark that the eye sees and a screen reader does not. */
const chosenIn = (box: Locator) => box.locator('[aria-pressed=true]').evaluateAll(all => all.map(node => node.textContent!.replace('✓ ', '')));
const table = (page: Page) => result(page).getByRole('region', {name:'За роками'});
async function yearsShell(page: Page) {
  const api = await shell(page);
  api.series = [long];
  api.years = () => ok(several.listed.data);
  api.detail = () => ({status:200, json:several.twenty});
  return api;
}
const openYears = async (page: Page) => {
  await page.goto('/?view=research&tab=hypothesis');
  await expect(yearsBox(page)).toBeVisible();
  await setupField(page).selectOption(SWEEP);
};

test('years: all of them start once from a double click, show their place and end in a table @smoke', async ({page}) => {
  const api = await yearsShell(page), starting = gate();
  api.start = async () => { await starting.opened; return jobAnswer('started'); };
  api.job = () => yearsJob(several.progress.checking);
  await openYears(page);
  expect(await chosenIn(yearsBox(page))).toHaveLength(21);
  const source = tab(page).locator('details.hypothesis-parameters').filter({hasText:'Джерело даних'});
  await expect(source.locator('summary')).toContainText('2005 рік неповний, запускати можна');
  await source.locator('summary').click();
  await expect(source).toContainText('Запуск сам перевірить свічки. Якщо повних менше 90%, він зупиниться ще до розрахунку.');
  await source.locator('summary').click();
  await expect(chip(page, 2004)).toHaveCount(0);
  await expect(chip(page, 2026)).toBeDisabled();
  await expect(tab(page).getByText('2026 рік відкладено для фінальної перевірки')).toBeVisible();
  await yearsBox(page).getByRole('button', {name:'2005, неповний', exact:true}).click();
  expect(await chosenIn(yearsBox(page))).toHaveLength(20);
  // Nothing to warn of when the year is not chosen.
  await expect(source.locator('summary')).not.toContainText('неповний');
  await expect(tab(page).getByText('20 років по черзі')).toBeVisible();
  await screenshot(page, 'years-form-20-1440');
  await launch(page).dblclick();
  await expect(byName(page, 'Готуємо запуск…')).toBeDisabled();
  await expect(chip(page, 2010)).toBeDisabled();
  starting.release();
  const current = tab(page).locator('.hypothesis-stages [aria-current]'), heading = (name: string) => tab(page).getByRole('heading', {name, exact:true});
  await expect(current).toHaveText('●Перевіряємо дані всіх роківРік 3 із 20 · 2008Зараз');
  api.job = () => yearsJob(several.progress.computing);
  await expect(heading('Рахуємо: рік 7 із 20')).toBeVisible();
  await expect(current).toHaveText('●Рахуємо роки по черзі2012 · Перевіряємо випадкиЗараз');
  await expect(tab(page).getByText('Зняття ліквідності · EURUSD · Long · 5 хв → 5 хв · 2006–2025')).toBeVisible();
  await expect(byName(page, 'Скасувати запуск')).toBeEnabled();
  await expect(tab(page).getByText('Готово 6 років із 20', {exact:true})).toBeVisible();
  await expect(tab(page).getByRole('region', {name:'Стан запуску'})).toContainText('Коли розрахунок закінчиться, результат відкриється сам. Сторінку можна перезавантажити: хід відновиться. Якщо закрити вкладку, готовий результат буде в «Усіх запусках».');
  await screenshot(page, 'years-progress-1440');
  await page.reload();
  await expect(heading('Рахуємо: рік 7 із 20')).toBeVisible();
  api.job = () => yearsJob(several.progress.combining);
  await expect(current).toContainText('Рахуємо загальний підсумок');
  api.history = () => ({status:200, json:several.history});
  api.job = () => yearsJob(several.succeeded);
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  const sent = api.made('/jobs');
  expect(sent).toHaveLength(1);
  expect(sent[0].body).toMatchObject({years:all, start_us:us('2006-01-01'), end_us:newYear, setup:SWEEP});

  const rows = table(page).locator('tbody tr');
  await expect(rows).toHaveCount(20);
  await expect(table(page).locator('thead th')).toHaveText(['Рік', 'Входів', 'Сетап', 'Випадкові', 'Різниця, в. п.', '95% інтервал']);
  await expect(rows.locator('th')).toHaveText(all.map(String));
  await expect(table(page)).toContainText(/Різниця додатна в \d+ з 20 років, 95% інтервал вище нуля — в \d+, нижче нуля — в \d+\./);
  await expect(table(page)).not.toContainText(/стабільн|перева|прибут/i);
  const [total, below] = await Promise.all([result(page).getByRole('region', {name:'Сетап і випадкові входи'}), table(page)].map(part => part.boundingBox()));
  expect(below!.y).toBeGreaterThanOrEqual(total!.y + total!.height);
  await expect(result(page)).toContainText('Хвилинні бари MT5 · 2006–2025 (UTC)');
  await screenshot(page, 'years-result-1440');
  await byName(page, '← До нової перевірки').click();
  await expect(launch(page)).toBeEnabled();
});

test('years: none, some of them and one period', async ({page}) => {
  const api = await yearsShell(page);
  await openYears(page);
  const problem = tab(page).getByText('Виберіть хоча б один рік.');
  await noYears(page);
  await expect(problem).toBeVisible();
  await expect(launch(page)).toBeDisabled();
  await expect(tab(page).getByText('Спершу виправте: «Роки»')).toBeVisible();
  await byName(page, 'Перейти до поля').click();
  await expect(chip(page, 2005)).toBeFocused();
  for (const value of [2024, 2019, 2021]) await chip(page, value).click();
  await expect(problem).toHaveCount(0);
  expect(await chosenIn(yearsBox(page))).toEqual(['2019', '2021', '2024']);
  await screenshot(page, 'years-form-3-1440');
  await byPeriod(page);
  await expect(yearsBox(page)).toHaveCount(0);
  await expect(tab(page).getByLabel('Від (UTC)')).toHaveValue('2025-01-01T00:00');
  await expect(tab(page).getByLabel('До (UTC, не включно)')).toHaveValue('2025-12-31T22:00');
  await byName(page, 'Повернутися до років').click();
  expect(await chosenIn(yearsBox(page))).toEqual(['2019', '2021', '2024']);
  await yearsBox(page).getByRole('button', {name:'Усі роки', exact:true}).click();
  await expect(yearsBox(page)).toBeVisible();
  expect(await chosenIn(yearsBox(page))).toHaveLength(21);
  await noYears(page);
  for (const value of [2019, 2021, 2024]) await chip(page, value).click();
  await start(page);
  await expect(tab(page).getByText('Зняття ліквідності · EURUSD · Long · 5 хв → 5 хв · 2019, 2021, 2024')).toBeVisible();
  expect(api.made('/jobs')[0].body).toMatchObject({years:[2019, 2021, 2024], start_us:us('2019-01-01'), end_us:String(BigInt(us('2025-01-01')) - 7_200_000_000n)});
  // The same years come back to the form after a reload and a run that ended without a result.
  api.job = () => yearsJob({...several.incomplete, data:{...several.incomplete.data, job_id:JOB}});
  await page.reload();
  await expect(tab(page).getByRole('alert')).toContainText(/Недостатньо повних даних: 2005 \(\d+%\)/);
  await byName(page, 'Змінити роки').click();
  await expect(chip(page, 2005)).toBeFocused();
  expect(await chosenIn(yearsBox(page))).toEqual(['2019', '2021', '2024']);
  // One period is still sent without years.
  await byPeriod(page);
  await start(page);
  await expect(tab(page).getByRole('alert')).toBeVisible();
  expect(api.made('/jobs')[1].body).not.toHaveProperty('years');
});

test('years: a refusal and a list that did not load say what to do', async ({page}) => {
  const api = await yearsShell(page);
  api.years = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await page.goto('/?view=research&tab=hypothesis');
  await expect(tab(page).getByRole('alert')).toContainText('Не вдалося завантажити список років');
  await expect(launch(page)).toBeDisabled();
  await byPeriod(page);
  await expect(launch(page)).toBeEnabled();
  await byName(page, 'Повернутися до років').click();
  api.years = () => ok(several.listed.data);
  await byName(page, 'Повторити запит').click();
  await expect(yearsBox(page)).toBeVisible();
  expect(await chosenIn(yearsBox(page))).toHaveLength(21);
  api.start = () => ({status:several.not_loaded.status, json:several.not_loaded.json});
  await start(page);
  await expect(tab(page).getByRole('alert')).toContainText('Немає даних за 2002, 2003.');
  await byName(page, 'Змінити роки').click();
  await expect(chip(page, 2005)).toBeFocused();
  await expect(launch(page)).toBeEnabled();
});

test('years: the history names them and keeps a long list short', async ({page}) => {
  const api = await yearsShell(page), {runs} = several.history.data, first = runs.find(run => 'years' in run)!;
  const odd = [2006, 2008, 2010, 2012, 2014, 2025];
  api.history = () => ({status:200, json:{...several.history, data:{next_after:null, runs:[{...first, id:other(9), created_us:String(BigInt(first.created_us) + 1n), years:odd, start_us:us('2006-01-01'), end_us:newYear}, ...runs]}}});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await unfold(page);
  const items = list(page).getByRole('listitem');
  for (const [i, text] of ['2006, 2008 … 2025 (6 років)', '2006, 2010, 2025', '2023–2025'].entries()) await expect(items.nth(i)).toContainText(text);
  await expect(items.last()).toContainText('2006–2025');
  await expect(items.first().getByText('Роки: 2006, 2008, 2010, 2012, 2014, 2025')).toBeHidden();
  await items.first().getByText('Точні дані').click();
  await expect(items.first().getByText('Роки: 2006, 2008, 2010, 2012, 2014, 2025')).toBeVisible();
  await items.nth(1).getByText('Точні дані').click();
  await expect(items.nth(1).getByText(/^Роки:/)).toHaveCount(0);
  await screenshot(page, 'years-history-1440');
});

test('years: twenty of them fit the form and the result', async ({page}) => {
  await yearsShell(page);
  for (const width of [1440, 1024, 800]) {
    await page.setViewportSize({width, height:900});
    await openYears(page);
    await chip(page, 2005).click();
    expect(await fits(page), `form at ${width}`).toBeLessThanOrEqual(0);
    expect((await yearsBox(page).boundingBox())!.height, `years at ${width}`).toBeLessThan(420);
    if (width === 800) {
      await screenshot(page, 'years-form-20-800');
      await noYears(page);
      for (const value of [2023, 2024, 2025]) await chip(page, value).click();
      await screenshot(page, 'years-form-3-800');
    }
    await page.goto('/?view=research&tab=hypothesis&hypothesis_run='+other(2));
    await expect(table(page).locator('tbody tr')).toHaveCount(20);
    expect(await fits(page), `result at ${width}`).toBeLessThanOrEqual(0);
    if (width === 800) await screenshot(page, 'years-result-800');
  }
});

test('the report of a run is saved as a file with the numbers of the screen @smoke', async ({page}) => {
  const api = await shell(page), opened = gate(), id = '00000001-0000-4000-8000-000000000000', answer = api.report;
  const button = result(page).getByRole('button', {name:/звіт/i}), reports = () => api.made(`/history/${id}/report`).length;
  api.setups = () => ({status:200, json:longLife.setups});
  api.detail = () => ({status:200, json:reported.detail});
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    await page.goto('/?view=research&tab=hypothesis&hypothesis_run='+id);
    await expect(button).toHaveText('Зберегти звіт');
    await expect(button).toHaveAccessibleDescription('Файл Markdown для аналізу агентом');
    expect(await fits(page), `button at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `report-button-${width}`);
  }
  // A refusal says why and leads to the same request; no file appears.
  api.report = () => ({status:409, json:{error:{code:'hypothesis_report_mismatch'}}});
  await button.click();
  await expect(result(page).getByRole('alert')).toHaveText('Звіт не збереженоЧисла журналу подій і підсумку цього запуску не сходяться, тому звіту немає.');
  expect(await fits(page), 'refusal at 800').toBeLessThanOrEqual(0);
  await screenshot(page, 'report-refused-800');

  api.report = async () => { await opened.opened; return answer(); };
  const saving = page.waitForEvent('download');
  await byName(page, 'Повторити запит').click();
  await expect(button).toHaveText('Готуємо звіт…');
  await expect(button).toBeDisabled();
  await expect(result(page).getByRole('alert')).toBeHidden();
  await screenshot(page, 'report-preparing-800');
  await button.dispatchEvent('click');
  opened.release();
  const file = await saving;
  expect(file.suggestedFilename()).toBe(reported.report.data.file_name);
  const text = readFileSync(await file.path(), 'utf8');
  expect(text).toBe(reported.report.data.markdown);
  await expect(button).toHaveText('Зберегти звіт');
  await expect(button).toBeEnabled();
  expect(reports()).toBe(2);

  // The same run tells the same numbers in both places.
  const block = result(page).getByRole('region', {name:'Сетап і випадкові входи'});
  const [setup, random] = await block.locator('.hypothesis-shares dd:not([aria-hidden])').allTextContents();
  expect(text).toContain(`- Частка цілі в сетапу: ${setup} (`);
  expect(text).toContain(`- Частка цілі у випадкових входів: ${random} (`);
  const compared = /від (\d+) порівнян/.exec(await block.innerText())![1];
  expect(text).toContain(`- Входів порівняно з випадковими: ${compared}\n`);
  await result(page).getByText('Чим завершилися випадки').click();
  const total = (await result(page).locator('.hypothesis-outcomes tfoot td').first().innerText()).trim();
  expect(text).toContain(`- Випадків: ${total}\n`);
});
test('larger timeframes as a context: form, run, result and history @smoke', async ({page}) => {
  const api = await shell(page), {two} = topdown, {request} = two.data, starting = gate(), PLAIN = other(1);
  const [saved2] = longLife.history.data.runs, run = {...saved2, ...request, setup:request.setup, id:JOB, candidates:two.data.summary.candidates,
    reached:two.data.summary.terminal.reached, comparison:points(two.data.comparison), parameters:two.data.request.parameters};
  for (const key of ['series_id', 'revision_id', 'manifest_sha256']) delete (run as Record<string, unknown>)[key];
  api.series = [{...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:year}];
  api.setups = () => ({status:200, json:topdown.catalogue});
  api.history = () => history([run, {...run, id:PLAIN, context:undefined, created_us:String(BigInt(saved2.created_us) - 1n)}]);
  api.detail = () => ({status:200, json:two});
  api.job = async () => { await starting.opened; return jobAnswer('job_succeeded'); };
  await page.goto('/?view=research&tab=hypothesis');
  const block = tab(page).locator('details', {has:page.getByText('Старший таймфрейм', {exact:true})}).first(), head = block.locator('summary');
  const layer = (n: number) => block.getByRole('group').nth(n), tf = (n: number) => layer(n).getByLabel('Таймфрейм'), asked = (n: number) => layer(n).getByLabel('Умова');

  await setupTf(page).selectOption('1 год');
  await expect(head).toContainText('Не використовувати');
  await head.click();
  await byName(page, 'Додати старший таймфрейм').click();
  await expect(tf(0).getByRole('option')).toHaveText(['4 год', '8 год', 'день', 'тиждень', 'місяць']);
  await expect(asked(0).getByRole('option')).toHaveText(topdown.catalogue.data.conditions.map(c => c.name));
  await byName(page, 'Додати другий шар').click();
  await expect(tf(1).getByRole('option')).toHaveText(['8 год', 'день', 'тиждень', 'місяць']);
  await tf(1).selectOption('день');
  await asked(1).selectOption('trend');
  await expect(byName(page, 'Додати другий шар')).toHaveCount(0);

  // A layer has to stay larger than the setup.
  await setupTf(page).selectOption('4 год');
  await expect(tab(page).getByText('Прибрано 4 год: старший таймфрейм має бути більшим за таймфрейм сетапу, 4 год.')).toBeVisible();
  await expect(head).toContainText('+ день: рух у бік входу');
  await setupTf(page).selectOption('1 год');
  await byName(page, 'Додати другий шар').click();
  const candles = layer(0).getByRole('textbox');
  await expect(candles).toHaveValue('20');
  await candles.fill('0');
  await expect(candles).toHaveAccessibleDescription('Введіть ціле число від 1 до 500.');
  await head.click();
  await expect(head).toContainText('Виправте кількість свічок');
  await launch(page).click({force:true});
  expect(api.made('/jobs')).toHaveLength(0);
  await head.click();
  await candles.fill('5');
  await expect(head).toContainText('+ день: рух у бік входу + 4 год: у зоні FVG');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `form at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `form-${width}`);
  }
  await start(page);
  await expect.poll(() => api.made('/jobs').length).toBe(1);
  expect((api.made('/jobs')[0].body as unknown as {context: unknown}).context).toEqual([{timeframe_s:86400, condition:'trend', bars:5}, {timeframe_s:14400, condition:'fvg_zone', bars:24}]);
  await expect(tab(page).locator('.hypothesis-about')).toContainText('+ день: рух у бік входу + 4 год: у зоні FVG');
  starting.release();

  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await expect(result(page).locator('.research-hero')).toContainText('+ день: рух у бік входу + 4 год: у зоні FVG');
  const context = result(page).getByRole('region', {name:'Чи допомагає старший таймфрейм'});
  await expect(context.getByRole('heading', {level:4})).toHaveText(['день: рух у бік входу', '4 год: у зоні FVG', 'Обидва разом']);
  await expect(context.locator('.hypothesis-verdict')).toHaveText(['Різниці не видно.', /^Замало днів для висновку: із виконаною умовою 12, без неї 78/, /^Замало днів для висновку/]);
  const table = context.getByRole('table', {name:'день: рух у бік входу'});
  await expect(table.getByRole('rowheader')).toHaveText(['Усі входи', 'Умову виконано', 'Не виконано', 'Невідомо']);
  await expect(table.locator('tbody tr td:nth-child(2)')).toHaveText(['139', '83', '50', '6']);
  await expect(context).toContainText('Випадкові входи підібрано за годиною, а не за старшим таймфреймом. Різниця може йти від самого ринку, а не від сетапу.');
  await section(page, 'Параметри запуску').click();
  await expect(result(page)).toContainText('Старший таймфрейм: день');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `result at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `result-${width}`);
  }
  await byName(page, '← До нової перевірки').click();
  await allRuns(page);
  await unfold(page);
  const items = list(page).getByRole('listitem');
  await expect(items.nth(0)).toContainText('+ день: рух у бік входу + 4 год: у зоні FVG');
  await expect(items.nth(1)).not.toContainText('рух у бік входу');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `history at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `history-${width}`);
  }
});

test('a setup with a plan of its trade: form, run, result in R and history @smoke', async ({page}) => {
  const api = await shell(page), {one, years, old} = traded, {request} = one.data, starting = gate();
  const [ofYears, ofOne, ofOld] = traded.history.data.runs, runs = [ofYears, {...ofOne, id:JOB}, ofOld];
  api.series = [{...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:year}];
  api.setups = () => ({status:200, json:traded.catalogue});
  api.trials = () => ok(traded.trials.data);
  api.history = () => history(runs);
  api.detail = id => ({status:200, json:id === ofYears.id ? years : id === ofOld.id ? old : one});
  api.job = async () => { await starting.opened; return jobAnswer('job_succeeded'); };
  await page.goto('/?view=research&tab=hypothesis');
  const target = tab(page).getByLabel('Ціль у ризиках, R');

  // Two lists; the numbers of the plan stand next to those of the setup.
  await expect(setupField(page).getByRole('option')).toHaveText(['FVG → повернення → відбиття', 'Зняття ліквідності']);
  await expect(targetField(page).getByRole('option')).toHaveText(['Найближчий Swing', '2R · відстань до стопа × 2', 'Swing таймфрейму сетапу']);
  await setupTf(page).selectOption('1 год');
  await choose(page, 'Зняття ліквідності', '2R · відстань до стопа × 2');
  await expect(tab(page).locator('#hypothesis-setup-note')).toContainText('Стоп — ');
  await expect(tab(page).locator('#hypothesis-setup-note')).toContainText('Ціль — удвічі далі від входу, ніж стоп.');
  await choose(page, 'Зняття ліквідності', 'Найближчий Swing');
  await expect(tab(page).locator('#hypothesis-setup-note')).toContainText('Ціль — найближча недавня вершина, якої ціна ще не пробила.');
  await byName(page, 'Short · вниз').click();
  await expect(tab(page).locator('#hypothesis-setup-note')).toContainText('Ціль — найближче недавнє дно, якого ціна ще не пробила.');
  await byName(page, 'Long · вгору').click();
  await choose(page, 'Зняття ліквідності', '2R · відстань до стопа × 2');
  await expect(tab(page).getByText('Стоп — найдальша ціна зняття.')).toBeHidden();
  await section(page, 'Додаткові параметри').click();
  await expect(target).toHaveValue('2');
  await target.fill('11');
  await expect(target).toHaveAccessibleDescription('Введіть ціле число від 1 до 10.');
  await expect(tab(page).locator('.hypothesis-start').getByRole('status')).toHaveText('Спершу виправте: «Ціль у ризиках, R»');
  await expect(launch(page)).toBeDisabled();
  await target.fill('3');
  await expect(setupField(page).locator('option:checked')).toHaveText('Зняття ліквідності');
  await expect(targetField(page).locator('option:checked')).toHaveText('3R · відстань до стопа × 3');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `form at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `form-${width}`);
  }
  await start(page);
  await expect.poll(() => api.made('/jobs').map(call => call.body)).toMatchObject([{setup:request.setup, plan:{id:'risk-multiple-v1', parameters:{multiple:3}}}]);
  await expect(tab(page).locator('.hypothesis-about')).toContainText('Зняття ліквідності · ціль 3R');
  starting.release();

  await expect(result(page).getByRole('heading', {level:2})).toHaveText('Зняття ліквідності · ціль 3R');
  await expect(result(page).locator('.research-hero')).toContainText('сетап 1 год, вхід 5 хв · 01.04–31.05.2024 · 66 угод');
  const main = result(page).getByRole('region', {name:'Що показала історія'}), limits = result(page).getByRole('region', {name:'Межі цього результату'}), costs = limits.getByRole('table');
  // What R and the range are stands before the first number.
  await expect(main.locator('h3 + .hypothesis-meaning')).toContainText('R — ризик на угоду, відстань від входу до стопа.');
  await expect(main.locator('.hypothesis-meaning')).toContainText('Це 95% інтервал. Він про середнє, а не про окремі угоди.');
  await expect(main.getByRole('term')).toHaveText(['Чи заробляє після спреду?', 'Чи кращий за випадкові входи?']);
  await expect(main.locator('.hypothesis-answers strong')).toHaveText(['Ні, втрачає', 'Не видно']);
  await expect(main.locator('.hypothesis-answers p')).toHaveText([/^У середньому −0,43R на угоду\. Навіть з урахуванням випадковості середнє нижче нуля: від −/,
    'Різниця +0,00002R на угоду, але її може дати й випадковість: вона лежить десь від −0,30R до +0,33R.']);
  await expect(main.locator('.hypothesis-ruler')).toHaveCount(2);
  await expect(limits).toContainText('Комісія й прослизання разом 1 піпс на угоду — і середній результат стає −1,13R. Запасу на комісію немає: після спреду сетап уже не в плюсі.');
  await expect(limits).toContainText('Це не рахунок.');
  await expect(costs).toBeHidden();
  await limits.getByText('Таблиця витрат').click();
  await expect(costs.getByRole('rowheader')).toHaveText(['До витрат', 'Після спреду', 'Ще +0,5 піпса', 'Ще +1 піпс', 'Ще +1,5 піпса']);
  await expect(costs.locator('tbody tr td:nth-child(2)')).toHaveText(['+0,03R', '−0,43R', '−0,78R', '−1,13R', '−1,48R']);
  await expect(limits).toContainText('тому справжні витрати більші');
  await expect(result(page).getByRole('region', {name:'Скільки разів уже пробували'})).toContainText('Тому запуск рахується за чотири варіанти, а не за один.');
  // The target the setup has without a plan is nowhere, and the rest is folded.
  await expect(result(page).getByText(/Ціль досягнуто|Ціль визначено|в\. п\./)).toHaveCount(0);
  const folded = result(page).locator('details.hypothesis-more');
  await expect(folded.locator('> summary > :first-child')).toHaveText(['Старший таймфрейм', 'Чим завершилися угоди', 'Кроки: від появи сетапу до угоди', 'Докладні числа', 'Параметри, звіт для агента й технічні деталі']);
  await expect(folded.locator('.hypothesis-gist')).toHaveText([/^8 год: у зоні FVG — замало днів для висновку · 4 год: рух у бік входу — .* · обидва разом — /, /^стоп 56 · ціль \d+/,
    '131 випадок → 66 угод', /^склад угод, розмір стопа/]);
  await expect(result(page).locator('.hypothesis-cases-open')).toHaveText('Угоди66 угод з 131 випадкуУсі угоди →');
  for (const part of await folded.all()) await expect(part).not.toHaveAttribute('open');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `result at ${width}`).toBeLessThanOrEqual(0);
    expect(await beyond(costs), `costs at ${width}`).toBeLessThan(0.5);
    await screenshot(page, `result-${width}`);
  }
  // Room to spare for wider letters and a scroll bar: the headings of the table wrap.
  await page.setViewportSize({width:761, height:900});
  expect(await beyond(costs), 'costs at 761').toBeLessThan(0.5);
  await page.setViewportSize({width:800, height:900});
  for (const part of await folded.all()) await part.locator('> summary').click();
  await expect(folded.nth(0).getByRole('heading', {level:4})).toHaveText(['8 год: у зоні FVG', '4 год: рух у бік входу', 'Обидва разом']);
  await expect(folded.nth(1).getByRole('row', {name:/^Стоп/})).toContainText('49 · 74,2%56 · 84,8%');
  await expect(folded.nth(2)).toContainText('Із 131 випадку до входу дійшли 77, угод — 66');
  await expect(folded.nth(3).locator('.hypothesis-by-years tbody tr')).toHaveCount(4);
  await expect(folded.nth(4).getByRole('button', {name:'Зберегти звіт'})).toBeVisible();
  await expect(result(page).locator('.hypothesis-funnel tbody th')).toHaveText(['Рівень Swing', 'Рівень знято', 'Повернення', 'Вхід', 'Угода']);
  await expect(result(page)).toContainText('План угоди: ціль 3R.');
  expect(await fits(page), 'open parts at 800').toBeLessThanOrEqual(0);
  await screenshot(page, 'result-open-800');

  await byName(page, '← До нової перевірки').click();
  await allRuns(page);
  await unfold(page);
  const items = list(page).getByRole('listitem');
  await expect(inTable(page)).toHaveCount(2);
  await expect(inTable(page).nth(0)).toContainText('FVG → повернення → відбиття · ціль — Swing таймфрейму сетапу');
  await expect(inTable(page).nth(1).getByRole('cell').nth(2)).toHaveText('66');
  await expect(inTable(page).nth(1).getByRole('cell').nth(3)).toHaveText(/^−0,43Rвід −.+R до .+R$/);
  await expect(inTable(page).nth(1).getByRole('cell').nth(4)).toHaveText('+0,00002Rвід −0,30R до +0,33R');
  await expect(items).toHaveCount(1);
  await expect(items.first()).toContainText('Входів 76 · різниця з випадковими −5,9 в. п.');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `history at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `history-${width}`);
  }
  await inTable(page).nth(0).getByRole('link').click();
  await expect(table(page).getByRole('table', {name:'За роками', exact:true}).getByRole('rowheader')).toHaveText(['2023', '2024']);
  await table(page).getByText('Діапазони за роками').click();
  await expect(table(page).getByRole('table', {name:'Діапазони за роками'}).getByRole('rowheader')).toHaveText(['2023', '2024']);
  for (const width of [800, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `years at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `years-${width}`);
  }
  // A final check stands next to the run it repeats, both in R.
  const FINAL = other(7), checked = {...one.data, final_rank:1, request:{...request, final_of:JOB, start_us:us('2026-01-01'), end_us:String(BigInt(us('2027-01-01')) - 7_200_000_000n)}};
  api.detail = id => ({status:200, json:id === FINAL ? ok(checked).json : id === ofOld.id ? old : one});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_run=' + FINAL);
  await expect(result(page).locator('.hypothesis-pair h3')).toHaveText(['Підбір · 01.04–31.05.2024', 'Фінальна перевірка · 2026']);
  await expect(result(page).locator('.hypothesis-pair .hypothesis-answers')).toHaveCount(2);
  await expect(result(page).getByRole('region', {name:'Чим завершилися угоди'})).toBeVisible();
  for (const width of [800, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `final at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `final-${width}`);
  }
  // A run saved without a plan is as it was. After a direct link «Назад» leads to the form.
  await byName(page, '← До нової перевірки').click();
  await allRuns(page);
  await unfold(page);
  await items.first().getByRole('link').click();
  await expect(result(page).getByRole('region', {name:'Сетап і випадкові входи'})).toContainText('в. п.');
  await expect(result(page).locator('.research-hero')).toContainText('Цей запуск рахує, як часто ціна доходила до цілі, без спреду. З результатами в R не порівнювати.');
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); await screenshot(page, `old-${width}`); }
});

test('two saved runs with a plan: result, choice, comparison and reload @smoke', async ({page}) => {
  const api = await shell(page), [newer, target, another] = variants.listed.data.runs, [first] = variants.years.data.comparison.changes, WAS = variants.years.data.comparison.was.id;
  const screen = tab(page).getByRole('region', {name:'Порівняння запусків', exact:true}), choice = result(page).getByRole('region', {name:'Запуски для порівняння'});
  const compare = byName(page, 'Порівняти з іншим запуском'), panel = (name: string) => screen.getByRole('region', {name, exact:true}), address = () => new URL(page.url()).searchParams;
  api.setups = () => ({status:200, json:traded.catalogue});
  api.detail = () => ({status:200, json:traded.years});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_run=' + WAS);

  // Nothing is asked for before the user wants it, and an empty list says what is needed.
  await expect(compare).toBeVisible();
  expect(api.made(`/history/${WAS}/comparable`)).toHaveLength(0);
  await compare.click();
  await expect(choice).toContainText('Порівняти поки ні з чим');
  await expect(choice).toContainText('той самий інструмент, напрям і період');
  await compare.click();
  await expect(choice).toBeHidden();
  api.comparable = () => ({status:200, json:variants.listed});
  await compare.click();
  await expect(choice.getByRole('listitem').locator('> strong')).toHaveText(['Зняття ліквідності · ціль 3R', 'Зняття ліквідності · ціль 3R', 'FVG → повернення → відбиття · ціль 2R']);
  expect([newer, target, another].map(run => run.id)).toEqual(await choice.getByRole('listitem').evaluateAll(rows => rows.map(row => row.getAttribute('data-run-id'))));
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `choice at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `choice-${width}`);
  }

  const better = panel('Чи стало краще?'), answer = better.locator('dd > strong').first(), folded = (name: string) => screen.locator('details.hypothesis-more', {hasText:name});
  await choice.getByRole('link', {name:/^Порівняти з/}).first().click();
  const shown = async () => {
    await expect(screen.getByRole('heading', {level:2})).toBeFocused();
    await expect(answer).toHaveText('Різниці не видно');
    await expect(better).toContainText('«Стало» мінус «Було»: −0,03R на угоду. З урахуванням випадковості різниця лежить десь від −0,11R до +0,05R. Більше число саме по собі не робить варіант кращим.');
    expect([address().get('hypothesis_run'), address().get('hypothesis_compare')]).toEqual([WAS, newer.id]);
  };
  await shown();
  await expect(screen.getByRole('table', {name:'Що змінилося'}).locator('tbody tr')).toHaveText([/^Чекати зняття24 свічки.*8 свічок/, 'Ціль у ризиках, R23']);
  expect(first.name).toBe('sweep_bars');
  await expect(better.locator('dt')).toHaveText(['Чи стало краще?', 'Чи заробляє сам варіант «Стало»?', 'Перевага над випадковими входами']);
  await expect(better.locator('dd').nth(1)).toContainText('Ні, втрачає');
  await expect(better.locator('dd').nth(2)).toContainText('Зміни не видно');
  await expect(better).toContainText('Перевірено 3 варіанти цього сетапу.');
  await expect(better).toContainText('Що більше варіантів перебрано, то легше найкращому з них виграти випадково.');
  await expect(panel('Було і стало').getByRole('rowheader')).toHaveText(['Угод', 'Середній результат після спреду', 'Проти випадкових входів', 'Прибуткових угод після спреду', 'Якщо додати 1 піпс витрат на угоду']);
  await expect(screen.locator('details.hypothesis-more > summary')).toHaveText(['Які угоди змінилисяспільних 819 · прибрано 283 · додано 0', 'За роками«Стало» краще у 1 з 3', 'Інші числамедіана, стоп, решта витрат, сума R',
    'Як пораховано', 'Технічні деталі']);
  for (const part of await screen.locator('details').all()) await expect(part).not.toHaveAttribute('open');
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); await screenshot(page, `compare-not-seen-${width}`); }
  // The folded parts open by the keyboard, and no number is lost.
  for (const name of ['Які угоди змінилися', 'За роками', 'Інші числа', 'Як пораховано']) { await folded(name).locator('> summary').focus(); await page.keyboard.press('Enter'); }
  await expect(folded('Інші числа').getByRole('row', {name:/^Сума R/})).toContainText('−160,80R−141,85R');
  await expect(folded('Які угоди змінилися').locator('tbody tr')).toHaveText(['Спільні819−0,18R−0,17R', 'Прибрані283−0,04R—', 'Додані0——']);
  await expect(folded('За роками')).toContainText('«Стало» краще у 1 з 3 років.');
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `comparison at ${width}`).toBeLessThanOrEqual(0);
    for (const table of await folded('За роками').getByRole('table').all()) expect(await beyond(table), `years at ${width}`).toBeLessThan(0.5);
    await screenshot(page, `comparison-${width}`);
  }

  // The address holds both runs; back and forward walk between the result and the comparison.
  await page.reload();
  await shown();
  await page.goBack();
  await expect(result(page).getByRole('heading', {level:2})).toBeVisible();
  expect(address().get('hypothesis_compare')).toBeNull();
  await page.goForward();
  await shown();
  await screen.getByRole('link', {name:/^Відкрити запуск «Стало»/}).click();
  await expect(result(page).getByRole('heading', {level:2})).toBeVisible();
  expect([address().get('hypothesis_run'), address().get('hypothesis_compare')]).toEqual([newer.id, null]);

  // Without an interval, without a spread, and a pair that cannot be compared.
  const open = async (answer: unknown, [one, two]: [string, string], name: string, verdict: string) => {
    api.comparison = () => ({status:200, json:answer});
    await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${one}&hypothesis_compare=${two}`);
    await expect(screen.locator('.hypothesis-better > .hypothesis-answers dd > strong, .hypothesis-problem strong')).toHaveText(verdict);
    await page.setViewportSize({width:800, height:900});
    expect(await fits(page), `${name} at 800`).toBeLessThanOrEqual(0);
    await screenshot(page, `${name}-800`);
  };
  const ids = ({data:{comparison}}: {data: {comparison: {was: {id: string}; became: {id: string}}}}): [string, string] => [comparison.was.id, comparison.became.id];
  await open(variants.setups, ids(variants.setups), 'few-days', 'Ще не видно');
  await expect(screen).toContainText('FVG → повернення → відбиття: перевірено варіантів — 1.');
  await open(variants.bare, ids(variants.bare), 'no-spread', 'Висновку немає');
  await expect(better.locator('dt')).toHaveCount(1);
  await expect(panel('Було і стало').getByRole('row', {name:/^Середній результат до витрат/})).toContainText('−0,17R−0,25R');
  // A range above zero, and a change that changed nothing.
  // The recorded pair the other way round has a positive difference.
  const above = structuredClone(variants.years), {comparison:up} = above.data, minus = (v: string) => v.startsWith('-') ? v.slice(1) : '-' + v;
  const [one, two] = [up.was, up.became], swap = <T extends {was: unknown; became: unknown}>(of: T): T => ({...of, was:of.became, became:of.was});
  up.was = {...two, id:one.id, created_us:one.created_us}; up.became = {...one, id:two.id, created_us:two.created_us};
  up.changes = up.changes.map(swap); up.sum_r = swap(up.sum_r); up.verdict = 'better'; up.became_interval = 'below_zero';
  up.groups = {common:{...up.groups.common, was_mean_r:up.groups.common.became_mean_r, became_mean_r:up.groups.common.was_mean_r}, removed:up.groups.added, added:up.groups.removed};
  up.difference = {...up.difference, difference_r:minus(up.difference.difference_r), difference_ci_low_r:'0.008000000000', difference_ci_high_r:'0.047000000000'};
  up.years = {...up.years, better:2, rows:up.years.rows.map(row => ({...swap(row), difference_r:minus(row.difference_r)}))};
  await open(above, ids(above), 'compare-yes', 'Так, на цій історії');
  await expect(answer).toHaveAttribute('data-tone', 'positive');
  await expect(better).toContainText('різниця вище нуля: від +0,008R до +0,05R.');
  await expect(better.locator('dd > strong').nth(1)).toHaveText('Ні, втрачає');
  await page.setViewportSize({width:1440, height:900});
  await screenshot(page, 'compare-yes-1440');
  const same = structuredClone(variants.years), {comparison:still} = same.data, zero = '0.000000000000';
  Object.assign(still, {unchanged:true, sum_r:{was:still.sum_r.was, became:still.sum_r.was}, verdict:'no_difference'});
  still.became = {...still.was, id:still.became.id, created_us:still.became.created_us};
  still.groups = {common:{trades:still.groups.common.trades + still.groups.removed.trades, was_mean_r:still.was.result.net.mean_r, became_mean_r:still.was.result.net.mean_r}, removed:{trades:0, mean_r:null}, added:{trades:0, mean_r:null}} as unknown as typeof still.groups;
  for (const part of [still.difference, still.against_random]) Object.assign(part, {difference_r:zero, difference_ci_low_r:zero, difference_ci_high_r:zero, became_days:part.was_days});
  still.years = {...still.years, better:0, rows:still.years.rows.map(row => ({...row, became:row.was, difference_r:zero}))};
  await open(same, ids(same), 'compare-unchanged', 'Ця зміна нічого не змінила');
  await expect(better).toContainText('угоди ті самі, з тим самим результатом. Кількість перевірених варіантів усе одно зросла.');
  await expect(answer).toHaveAttribute('data-tone', 'neutral');
  await page.setViewportSize({width:1440, height:900});
  await screenshot(page, 'compare-unchanged-1440');
  await open(variants.refused, [WAS, newer.id], 'refused', 'Ці запуски не порівнюємо');
  await expect(screen).toContainText('Запуски за різні періоди.');
  api.comparison = () => ({status:409, json:{error:{...recorded.startBusy.json.error, code:'hypothesis_variants_mismatch'}}});
  await page.reload();
  await expect(screen.getByRole('alert')).toContainText('не збігаються з його збереженим результатом');
  await screen.getByRole('button', {name:'← До запуску'}).click();
  await expect(result(page)).toBeVisible();
});

test('hours of a city and a required larger timeframe: form, run, result and comparison with a run without them @smoke', async ({page}) => {
  const api = await shell(page), {request} = ruled.ruled.data, [none, own, free] = ruled.history.data.runs, starting = gate();
  api.series = [{...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:{...year, start_us:us('2024-01-01'), end_us:us('2025-01-01')}}];
  api.setups = () => ({status:200, json:traded.catalogue});
  api.history = () => history([none, {...own, id:JOB}, free]);
  api.detail = id => ({status:200, json:id === none.id ? ruled.none : ruled.ruled});
  api.job = async () => { await starting.opened; return jobAnswer('job_succeeded'); };
  await page.goto('/?view=research&tab=hypothesis');
  const hours = tab(page).locator('.hypothesis-hours'), layers = tab(page).locator('.hypothesis-layers'), from = hours.getByLabel('Входити з'), to = hours.getByLabel('Входити до');
  const choice = layers.getByRole('group', {name:'Що робити з умовою'}), both = async (name: string) => {
    for (const width of [800, 1440]) {
      await page.setViewportSize({width, height:900});
      expect(await fits(page), `${name} at ${width}`).toBeLessThanOrEqual(0);
      await screenshot(page, `${name}-${width}`);
    }
  };

  // The whole day and no condition are the usual choice, and nothing more is asked about them.
  await setupTf(page).selectOption('1 год');
  await choose(page, 'Зняття ліквідності', '2R · відстань до стопа × 2');
  await expect(hours).not.toHaveAttribute('open');
  await expect(hours.locator('summary')).toContainText('Весь день');
  await hours.locator('summary').click();
  await expect(from).toHaveCount(0);
  await byName(page, 'Час Лондона').click();
  await expect(from).toHaveValue('08:00');
  await expect(to).toHaveValue('17:00');
  await expect(hours).toContainText('Це місцевий час Лондона: літній час ураховується сам.');
  await to.fill('08:04');
  await expect(to).toHaveAccessibleDescription('Вікно не може бути коротшим за свічку входу, 5 хв.');
  await expect(launch(page)).toBeDisabled();
  await hours.locator('summary').click();
  await byName(page, 'Перейти до поля').click();
  await expect(to).toBeFocused();
  await to.fill('06:00');
  await expect(hours.locator('summary')).toContainText('08:00–06:00 наступного дня, час Лондона');
  await to.fill('17:00');

  await layers.locator('summary').click();
  await expect(choice).toHaveCount(0);
  await byName(page, 'Додати старший таймфрейм').click();
  await expect(choice.getByRole('button', {name:'Порівняти входи'})).toHaveAttribute('aria-pressed', 'true');
  await layers.getByRole('combobox', {name:'Умова'}).selectOption('trend');
  await layers.getByRole('combobox', {name:'Таймфрейм'}).selectOption('4 год');
  await choice.getByRole('button', {name:'Входити лише за умови'}).click();
  await expect(layers.locator('summary')).toContainText('Умова входу: 4 год: рух у бік входу');
  await both('form');
  await launch(page).click();
  await expect.poll(() => api.made('/jobs').map(call => call.body)).toMatchObject([{hours:request.hours, context:request.context, context_required:true}]);
  await expect(tab(page).locator('.hypothesis-about')).toContainText('Години входу: 08:00–17:00, час Лондона · Умова входу: 4 год: рух у бік входу');
  starting.release();

  // The way from the entries to the trades is told, and there is nothing to divide.
  const main = result(page).getByRole('region', {name:'Що показала історія'}), steps = result(page).locator('details.hypothesis-more', {hasText:'Кроки: від появи сетапу до угоди'});
  await expect(result(page).locator('.research-hero')).toContainText('Години входу: 08:00–17:00, час Лондона · Умова входу: 4 год: рух у бік входу');
  await expect(steps).toContainText('Входів 414 → поза годинами 262 → умову не виконано 72 → умова невідома 0 → немає угоди за планом 13 → угод 67');
  await expect(main).toContainText('Вона виконує ті самі умови: години входу і старший таймфрейм.');
  await expect(result(page).locator('details.hypothesis-more > summary > :first-child')).toHaveText(['Чим завершилися угоди', 'Кроки: від появи сетапу до угоди', 'Докладні числа', 'Параметри, звіт для агента й технічні деталі']);
  await expect(result(page).getByText(/Чи допомагає старший таймфрейм/)).toHaveCount(0);
  await both('result');
  await section(page, 'Кроки: від появи сетапу до угоди').click();
  await expect(result(page).locator('.hypothesis-funnel tbody th')).toHaveText(['Рівень Swing', 'Рівень знято', 'Повернення', 'Вхід', 'Вхід у вибрані години', 'Умову старшого таймфрейму виконано', 'Угода']);
  await section(page, 'Параметри, звіт для агента й технічні деталі').click();
  await expect(result(page)).toContainText('обов’язкова умова входу');
  await both('result-open');

  // Next to the run without them, the comparison names both.
  const screen = tab(page).getByRole('region', {name:'Порівняння запусків', exact:true});
  api.comparable = () => ok({reason:null, runs:ruled.listed.data.runs.filter(run => run.id === free.id)});
  api.comparison = () => ({status:200, json:JSON.parse(JSON.stringify(ruled.comparison).replaceAll(own.id, JOB))});
  await byName(page, 'Порівняти з іншим запуском').click();
  await result(page).getByRole('link', {name:/^Порівняти з/}).click();
  await expect(screen.getByRole('table', {name:'Що змінилося'}).locator('tbody tr')).toHaveText(['Години входуВесь день08:00–17:00, час Лондона',
    'Старший таймфрейм як умова входуне обов’язковий4 год: рух у бік входу, 20 св.']);
  await screen.getByText('Які угоди змінилися', {exact:true}).click();
  await expect(screen.getByRole('table', {name:'Які угоди змінилися'}).locator('tbody tr')).toHaveText([/^Спільні67/, /^Прибрані297/, 'Додані0——']);
  await both('comparison');

  // The history names the rules; a run they left without trades says why.
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(inTable(page).nth(1)).toContainText('Години входу: 08:00–17:00, час Лондона · Умова входу: 4 год: рух у бік входу');
  await expect(inTable(page).nth(2)).not.toContainText('Години входу');
  await expect(inTable(page).nth(0)).toContainText('0Угод немає');
  await both('history');
  await inTable(page).nth(0).getByRole('link').click();
  await expect(main.locator('.hypothesis-verdict')).toHaveText('Угод немає: частину входів не пропустили умови, решта не стали угодами за планом.');
  await expect(main.locator('table')).toHaveCount(0);
  await expect(result(page).getByRole('region', {name:'За роками'})).toHaveCount(0);
  await both('no-trades');
});

test('a level from hours of a city: form, run, result and comparison with other hours @smoke', async ({page}) => {
  const api = await shell(page), {request} = sessions.london.data, runs = sessions.history.data.runs, starting = gate();
  const id = (city: string, trades = true) => runs.find(run => run.level_hours?.city === city && !!run.years === trades)!.id;
  const [own, other, empty] = [id('london'), id('tokyo'), runs.find(run => run.level_hours?.start === '21:00')!.id], as = (value: unknown) => JSON.parse(JSON.stringify(value).replaceAll(own, JOB));
  api.series = [{...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:{...year, start_us:us('2023-01-01'), end_us:us('2025-01-01')}}];
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.history = () => ({status:200, json:as(sessions.history)});
  api.detail = run => ({status:200, json:run === other ? sessions.tokyo : run === empty ? sessions.nothing : sessions.london});
  api.job = async () => { await starting.opened; return jobAnswer('job_succeeded'); };
  await page.goto('/?view=research&tab=hypothesis');
  const level = tab(page).locator('.hypothesis-level'), from = level.getByLabel('Рівень з'), to = level.getByLabel('Рівень до');
  const hero = result(page).locator('.research-hero'), both = async (name: string) => {
    for (const width of [800, 1440]) {
      await page.setViewportSize({width, height:900});
      expect(await fits(page), `${name} at ${width}`).toBeLessThanOrEqual(0);
      await screenshot(page, `session-${name}-${width}`);
    }
  };

  // The hours belong to this setup alone; nothing in it reads the setup timeframe, so there is no such field and nothing to say about days.
  await choose(page, 'Зняття ліквідності', '2R · відстань до стопа × 2');
  await setupTf(page).selectOption('день');
  await expect(level).toHaveCount(0);
  await choose(page, 'Зняття рівня сесії', '2R · відстань до стопа × 2');
  await expect(setupTf(page)).toHaveCount(0);
  await expect(tab(page)).not.toContainText('День, тиждень і місяць');
  await expect(entryTf(page).locator('option')).toHaveText(['1 хв', '5 хв', '15 хв', '1 год']);
  await expect(level.getByRole('button', {name:'Час Лондона'})).toHaveAttribute('aria-pressed', 'true');
  await expect(from).toHaveValue('00:00');
  await expect(to).toHaveValue('08:00');
  await expect(level).toContainText('Рівень — низ цих годин. Це місцевий час Лондона: літній час ураховується сам.');
  await level.getByRole('button', {name:'Час Токіо'}).click();
  await expect(level).toContainText('Це місцевий час Токіо: там годинник не переводять.');
  await level.getByRole('button', {name:'Час Лондона'}).click();
  await to.fill('08:02');
  await expect(to).toHaveAccessibleDescription('Час має ділитися на свічку входу, 5 хв, наприклад 08:05.');
  await expect(launch(page)).toBeDisabled();
  await byName(page, 'Перейти до поля').click();
  await expect(to).toBeFocused();
  await to.fill('08:00');
  // The hours of an entry are another block and keep two cities.
  const entry = tab(page).locator('.hypothesis-hours');
  await entry.locator('summary').click();
  await expect(entry.getByRole('button')).toHaveText(['Весь день', 'Час Лондона', 'Час Нью-Йорка']);
  await entry.locator('summary').click();
  await section(page, 'Додаткові параметри').click();
  await expect(tab(page).getByLabel('Чекати повернення')).toBeVisible();
  await expect(tab(page).getByLabel('Чекати зняття')).toHaveCount(0);
  await section(page, 'Додаткові параметри').click();
  await both('form');
  await launch(page).click();
  await expect.poll(() => api.made('/jobs').map(call => call.body)).toMatchObject([{setup:request.setup, zone_tf_s:300, observation_tf_s:300, level_hours:request.level_hours, years:[2023, 2024]}]);
  expect(api.made('/jobs')[0].body).not.toHaveProperty('hours');
  await expect(tab(page).locator('.hypothesis-about')).toContainText('Години рівня: 00:00–08:00, час Лондона');
  starting.release();

  // Every window is told: those with a level and those without, and why.
  await expect(hero).toContainText('Години рівня: 00:00–08:00, час Лондона');
  await expect(result(page).locator('details.hypothesis-more', {hasText:'Кроки: від появи'})).toContainText('Вікон 519 — рівнів 516 — без рівня 3: пропуск котирувань понад 5 хв — 3');
  await both('result');
  await section(page, 'Кроки: від появи сетапу до угоди').click();
  await expect(result(page).locator('.hypothesis-funnel tbody th')).toHaveText(['Рівень сесії', 'Рівень знято', 'Повернення', 'Вхід', 'Угода']);
  await section(page, 'Докладні числа').click();
  await section(page, 'Параметри, звіт для агента й технічні деталі').click();
  await expect(result(page)).toContainText('00:00–08:00, час Лондона; рівень — низ цих годин');
  await both('result-open');

  // Next to other hours, and next to a Swing.
  const screen = tab(page).getByRole('region', {name:'Порівняння запусків', exact:true}), changes = screen.getByRole('table', {name:'Що змінилося'}).locator('tbody tr');
  api.comparable = () => ok({reason:null, runs:runs.filter(run => run.id === other)});
  api.comparison = () => ({status:200, json:as(sessions.hours)});
  await byName(page, 'Порівняти з іншим запуском').click();
  await result(page).getByRole('link', {name:/^Порівняти з.*Години рівня: 09:00–17:00, час Токіо/}).click();
  await expect(changes).toHaveText(['Години рівня00:00–08:00, час Лондона09:00–17:00, час Токіо']);
  await both('comparison');
  const swing = sessions.swing.data.comparison;
  api.comparison = () => ({status:200, json:sessions.swing});
  await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${swing.was.id}&hypothesis_compare=${swing.became.id}`);
  await expect(changes).toHaveText(['СетапЗняття ліквідностіЗняття рівня сесії', 'Години рівнянемає09:00–17:00, час Токіо']);
  await both('comparison-swing');

  // The history names the hours; a run whose hours gave no level says so.
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(inTable(page).filter({hasText:'Години рівня: 09:00–17:00, час Токіо'})).toHaveCount(1);
  await both('history');
  await list(page).getByRole('link', {name:/Години рівня: 21:00–23:00, час Лондона/}).click();
  await expect(result(page).locator('details.hypothesis-more', {hasText:'Кроки: від появи'})).toContainText('Вікон 1 — рівнів 0 — без рівня 1: частину годин ринок закритий — 1');
  await expect(hero).toContainText('Жодні з цих годин не дали рівня, тому нових випадків немає.');
  await both('no-levels');
});

test('a field is there only when it counts, and a launch from the end of the form shows its progress @smoke', async ({page}) => {
  const api = await shell(page), {request} = sessions.london.data, line = tab(page).locator('details.hypothesis-parameters > summary').filter({hasText:'Додаткові параметри'});
  api.series = [{...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:{...year, start_us:us('2023-01-01'), end_us:us('2025-01-01')}}];
  api.setups = () => ({status:200, json:sessions.catalogue});
  await page.goto('/?view=research&tab=hypothesis');
  const moved = tab(page).locator('#hypothesis-entry-note').getByRole('status'), swingField = tab(page).getByLabel('Swing: свічок до'), source = tab(page).locator('.hypothesis-source ~ .hypothesis-hint');
  const heading = tab(page).getByRole('heading', {name:'Рахуємо'}), both = async (name: string, full = true) => {
    for (const width of [800, 1440]) {
      await page.setViewportSize({width, height:900});
      expect(await fits(page), `${name} at ${width}`).toBeLessThanOrEqual(0);
      if (full) await screenshot(page, `${name}-${width}`);
      else if (screens) await page.screenshot({path:resolve(screens, `${name}-${width}.png`), animations:'disabled'});
    }
  };

  await choose(page, 'Зняття рівня сесії', '2R · відстань до стопа × 2');
  await expect(setupTf(page)).toHaveCount(0);
  await section(page, 'Додаткові параметри').click();
  await expect(swingField).toHaveCount(0);
  await expect(line).toContainText('Типові · чекати повернення 3 свічки по 5 хв (15 хв)');
  await section(page, 'Джерело даних').click();
  await expect(source).toContainText('спред — із файлу MT5, найменший за хвилину: його віднято від результату угоди');
  await both('session-2r');

  await choose(page, 'Зняття рівня сесії', 'Swing таймфрейму сетапу');
  await expect(swingField).toHaveValue('2');
  await setupTf(page).selectOption('4 год');
  await expect(moved).toHaveText('Типове «Чекати повернення» тепер 48 свічок по 5 хв (4 год), було 3 свічки по 5 хв (15 хв).');
  await expect(line).toContainText('Типові · чекати повернення 48 свічок по 5 хв (4 год)');
  await both('session-setup-swing');
  // There and back: the timeframe is remembered, and every move of a usual value is told.
  await choose(page, 'Зняття рівня сесії', '2R · відстань до стопа × 2');
  await expect(moved).toHaveText('Типове «Чекати повернення» тепер 3 свічки по 5 хв (15 хв), було 48 свічок по 5 хв (4 год).');
  await choose(page, 'Зняття рівня сесії', 'Swing таймфрейму сетапу');
  await expect(setupTf(page)).toHaveValue('14400');

  // The form is longer than the screen: the button is far below the place where the progress begins.
  await launch(page).focus();
  expect(await page.evaluate(() => scrollY)).toBeGreaterThan(300);
  await page.keyboard.press('Enter');
  await expect(heading).toBeFocused();
  await expect(heading).toBeInViewport();
  expect(await tab(page).getByRole('region', {name:'Стан запуску'}).evaluate(node => node.getBoundingClientRect().top)).toBeGreaterThanOrEqual(0);
  expect(api.made('/jobs').map(call => call.body)).toMatchObject([{setup:request.setup, zone_tf_s:14400, observation_tf_s:300, plan:{id:'setup-swing-v1'}}]);
  await both('progress', false);
  await page.reload();
  await expect(heading).toBeVisible();
  await expect(heading).not.toBeFocused();
});

/** Rows recorded from the real API, filtered and ordered here as the server does it; every count is that of these rows. */
type ListedCase = Omit<typeof cases.first.data.rows[number], 'trade' | 'step' | 'merged_into'> & {step: string | null; merged_into: unknown; trade: {net: {r: string | null} | null; gross: {r: string | null}} | null};
function served(rows: ListedCase[], after_spread: boolean, asked: URLSearchParams[] = []) {
  const all = rows.map(row => ({...row, year:new Date(Number(row.at.us) / 1000).getUTCFullYear()}));
  const kind = (row: typeof all[number]) => JSON.stringify({group:row.group, step:row.step, reason:row.reason, year:row.year});
  const counts = [...new Set(all.map(kind))].map(key => ({...JSON.parse(key), cases:all.filter(row => kind(row) === key).length}));
  return (query: URLSearchParams): Answer => {
    asked.push(query);
    const wanted = {group:'trade', ...Object.fromEntries(query)} as Record<string, string>, offset = Number(query.get('cursor') ?? 0), sign = wanted.order === 'best' ? -1 : 1;
    const found = all.filter(row => (['group', 'step', 'reason', 'year'] as const).every(name => !(name in wanted) || String(row[name]) === wanted[name]));
    const r = ({trade}: ListedCase) => { const told = trade!.net?.r ?? (after_spread ? null : trade!.gross.r); return told === null ? Infinity : sign * Number(told); };
    if (wanted.order) found.sort((x, y) => r(x) - r(y) || Number(x.at.us) - Number(y.at.us));
    return ok({groups:cases.first.data.groups, after_spread, server:cases.first.data.server, counts, group:wanted.group, total:found.length, offset, rows:found.slice(offset, offset + 50).map(({year: _, ...row}) => row),
      next_cursor:offset + 50 < found.length ? String(offset + 50) : null});
  };
}
const trades = (page: Page, name = /^Угоди/) => tab(page).getByRole('region', {name}).filter({has:page.getByRole('heading', {level:2})});
const rowsOf = (block: Locator) => block.locator('.hypothesis-cases-rows > tbody > tr:not([id])');

test('the trades of a run: from the result to the worst one, its reason and back @smoke', async ({page}) => {
  const api = await shell(page), asked: URLSearchParams[] = [], block = trades(page), rows = rowsOf(block), told = block.locator('.hypothesis-case'), range = block.locator('.hypothesis-cases-range').first();
  const address = () => new URL(page.url()).searchParams, order = block.getByLabel('Порядок');
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.detail = () => ({status:200, json:cases.detail});
  api.cases = served([cases.first, cases.second].flatMap(({data}) => data.rows), true, asked);
  await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${JOB}`);

  // The result has a row in place of the list, and nothing is read for it.
  const row = result(page).locator('.hypothesis-cases-open'), opener = row.getByRole('button', {name:'Усі угоди →'});
  await expect(row).toContainText('61 угода з 415 випадків');
  expect(asked).toEqual([]);
  await opener.focus();
  await page.keyboard.press('Enter');
  await expect(block.getByRole('heading', {level:2})).toBeFocused();
  await expect(block.getByRole('heading', {level:2})).toHaveText('Угоди · 61');
  await expect(result(page)).toBeHidden();
  expect([address().get('hypothesis_run'), address().get('hypothesis_view')]).toEqual([JOB, 'trades']);
  await expect(block).toContainText('це підгонка під минуле');
  await expect(range).toHaveText('1–50 з 61 · від найдавнішої · час MT5 (сервер MetaQuotes-Demo)');
  await expect(block.locator('.hypothesis-cases-rows > thead th')).toHaveText(['Вхід, час MT5', 'Ціна входу', 'Стоп', 'Ціль', 'Ціна виходу', 'Чим завершилася', 'R після спреду']);
  await expect(block.getByText(/Лише щоб знайти угоду/)).toHaveCount(0);

  // The worst one is first, and says why before anything else.
  await order.focus();
  await order.selectOption('Від найгіршої');
  await expect(block.getByText('Лише щоб знайти угоду. Правило за найгіршими — теж підгонка.')).toBeVisible();
  await expect(range).toContainText('від найгіршої');
  await expect(order).toBeFocused();
  await expect(rows.first()).toContainText('Стоп · ціна відкрилася за ним');
  await rows.first().getByRole('button').focus();
  await page.keyboard.press('Enter');
  await expect(rows.first().getByRole('button')).toHaveAttribute('aria-expanded', 'true');
  await expect(told.locator('> *').first().getByRole('heading')).toHaveText(/^Чому −\d,\d\dR, а не −1R$/);
  await expect(told.locator('> *').first()).toContainText('Хвилина відкрилася вже за стопом за ціною купівлі (Ask): стоп');
  await expect(told.locator('> table tbody th')).toHaveText([/^Рівень Swing/, /^Рівень знято/, /^Повернення/, /^Вхід/, /^Вихід: стопХвилина відкрилася вже за стопом/]);
  await expect(told.locator('> table tbody tr').first()).toContainText(/\d,\d+рівень$/);
  await expect(told.locator('> table tbody tr').nth(1)).toContainText(/Ціна заходила за рівень.*закриття свічки$/);
  await expect(told.locator('> table tbody tr').last()).not.toContainText('закриття свічки');
  await expect(told).toContainText(/Відкрийте EURUSD, 5 хв, у MT5 цього самого сервера й перейдіть на \d\d\.\d\d\.20\d\d, \d\d:\d\d\./);
  await expect(told.getByText(/UTC/).first()).toBeHidden();
  await expect(block).toContainText('Збиток більший за 1R буває, коли ціна відкрилася за стопом. Причину видно в кожній угоді.');
  for (const width of [800, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `trades at ${width}`).toBeLessThanOrEqual(0);
    for (const table of await block.locator('.hypothesis-cases-rows, .hypothesis-case').all()) expect(await beyond(table), `trades at ${width}`).toBeLessThan(0.5);
    await screenshot(page, `trades-worst-${width}`);
  }
  await told.getByText('Технічні деталі').click();
  await expect(told.getByText('Вхід, UTC')).toBeVisible();

  // The next page goes on from the worst; a reload opens the same page of the run.
  await block.getByRole('button', {name:'Наступні 50 →'}).click();
  await expect(rows).toHaveCount(11);
  await expect(range).toBeFocused();
  await expect(told).toHaveCount(0);
  await expect(block.getByRole('button', {name:'Наступні 50 →'})).toBeDisabled();
  expect(Object.fromEntries(asked.at(-1)!)).toEqual({group:'trade', order:'worst', cursor:'50'});
  await block.getByRole('button', {name:'← До результату'}).focus();
  await page.keyboard.press('Enter');
  await expect(result(page)).toBeVisible();
  await expect(opener).toBeFocused();
  expect(address().get('hypothesis_view')).toBeNull();
  // The buttons of the browser do the same, and so does the other way in.
  await page.goBack();
  await expect(block.getByRole('heading', {level:2})).toBeFocused();
  await page.goForward();
  await expect(opener).toBeFocused();
  const next = result(page).getByRole('button', {name:'Відкрити угоди'});
  await next.click();
  await expect(block.getByRole('heading', {level:2})).toBeFocused();
  await page.goBack();
  await expect(next).toBeFocused();
  await page.goForward();
  await expect(block).toBeVisible();
  await page.reload();
  await expect(block.getByRole('heading', {level:2})).toBeFocused();
  await block.getByRole('button', {name:'← До результату'}).click();
  await expect(opener).toBeFocused();
  // A link to the run opens the result, as it always did.
  await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${JOB}`);
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
});

test('why a Long lost more than its risk, and how the spread alone closed a Short', async ({page}) => {
  const api = await shell(page), block = trades(page), rows = rowsOf(block), why = block.locator('.hypothesis-why'), [like] = cases.first.data.rows;
  const examples = reasons.filter(({direction, row}) => direction === 'long' && row.entry.spread_pips === '0.3000');
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.detail = () => ({status:200, json:sessions.london});
  // As many trades as the run has, made of the examples of the rules; their steps stand just before the entry.
  const before = (minutes: number) => ({us:String(BigInt(Date.parse('2024-03-21T12:00:00Z') - minutes * 60_000) * 1000n), server:new Date(Date.parse('2024-03-21T14:00:00Z') - minutes * 60_000).toISOString().slice(0, 19)});
  const setup = {at:before(0), level:'1.27093', pivot:null, layers:null, steps:like.steps.map((step, i) => ({...step, candle:before(i ? 5 : 30), known:before(i ? 0 : 25), close:i ? '1.27099' : null}))};
  api.cases = served(Array.from({length:271}, (_, i) => ({...like, ...setup, ...examples[i % examples.length].row, reason:examples[i % examples.length].row.trade.net!.end})), true);
  await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${JOB}&hypothesis_view=trades`);
  await expect(block).toContainText('Збиток більший за 1R буває, коли ціна відкрилася за стопом або коли спред великий порівняно зі стопом. Причину видно в кожній угоді.');
  for (const [reason, title, text] of [['Стоп', 'Чому −1,80R, а не −1R', 'Хвилина відкрилася вже за стопом: стоп 1,27090, а ціна 1,27085. Тому збиток більший за 1R. Ще 0,30R забрав спред: стоп 1 піпс, спред 0,3.'],
    ['Ціль', 'Чому такий результат', 'Ціна торкнулася цілі. Це +2R, 0,30R забрав спред.']]) {
    await block.getByLabel('Чим завершилася').selectOption({label:(await block.getByLabel('Чим завершилася').locator('option', {hasText:reason}).textContent())!});
    await rows.first().getByRole('button').click();
    await expect(why.getByRole('heading')).toHaveText(title);
    await expect(why).toContainText(text);
    await expect(block.locator('.hypothesis-case')).toContainText('Відкрийте EURUSD, 5 хв, у MT5 цього самого сервера й перейдіть на 21.03.2024, 13:55.');
    if (reason === 'Стоп') for (const width of [800, 1440]) {
      await page.setViewportSize({width, height:900});
      expect(await fits(page), `reasons at ${width}`).toBeLessThanOrEqual(0);
      await screenshot(page, `reasons-long-${width}`);
    }
  }
  const shorts = reasons.filter(({direction, name}) => direction === 'short' && name.includes('the spread'));
  api.detail = () => ({status:200, json:cases.detail});
  api.cases = served(Array.from({length:61}, (_, i) => ({...like, ...setup, ...shorts[i % shorts.length].row, reason:shorts[i % shorts.length].row.trade.net!.end})), true);
  await page.reload();
  await rows.first().getByRole('button').click();
  await expect(why).toContainText('Ціна торкнулася стопа: це −1R. Спред уже в цьому результаті: стоп Short спрацьовує за ціною купівлі (Ask). Без спреду угода завершилася б інакше: ціль, 21.03.2024, 14:06, +2R. На графіку ціна стопа тоді ще не торкнулася: його зачепив спред.');
  await expect(block.locator('.hypothesis-case')).toContainText('тому виходу на стопі на графіку може не бути видно');
  for (const width of [800, 1440]) { await page.setViewportSize({width, height:900}); await screenshot(page, `reasons-short-${width}`); }
});

test('the list of cases: a year for every group, reasons and steps of their own @smoke', async ({page}) => {
  const api = await shell(page), asked: URLSearchParams[] = [];
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.detail = () => ({status:200, json:cases.detail});
  const all: ListedCase[] = structuredClone([cases.first, cases.second, cases.no_trade, cases.no_entry].flatMap(({data}) => data.rows as ListedCase[]));
  // The longest reason there is, and a shared entry whose winner is in no journal of the run.
  for (const row of all) if (row.group === 'no_trade') row.reason = 'condition_unknown';
  Object.assign(all.filter(row => row.reason === 'merged')[1], {merged_into:{listed:false, level:null, zone:null}});
  api.cases = served(all, true, asked);
  await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${JOB}&hypothesis_view=trades`);
  const block = trades(page), main = block.getByRole('region', {name:'Угоди', exact:true}), rows = rowsOf(main), year = block.getByLabel('Рік (UTC)'), ending = block.getByLabel('Чим завершилася');
  const refused = block.locator('details.hypothesis-more', {hasText:'Дійшли до входу, але не стали угодою'}), stopped = block.locator('details.hypothesis-more', {hasText:'Не дійшли до входу'});
  await expect(rows).toHaveCount(50);
  await expect(refused.locator('> summary')).toContainText('1');
  await expect(stopped.locator('> summary')).toContainText('13');
  // Only the trades are read before the rest is opened.
  expect(asked.map(query => query.get('group'))).toEqual(['trade']);

  await expect(ending.locator('option')).toHaveText(['Усі · 61', 'Ціль · 9', 'Стоп · 52']);
  await year.selectOption('2025');
  await expect(ending.locator('option')).toHaveText(['Усі · 31', 'Ціль · 3', 'Стоп · 28']);
  await ending.selectOption('Ціль · 3');
  await expect(rows).toHaveCount(3);
  await expect(stopped.locator('> summary .hypothesis-gist')).toHaveText('0');
  await stopped.locator('> summary').click();
  await expect(stopped).toContainText('За цим фільтром нічого немає.');
  await year.selectOption('');
  await expect(ending).toHaveValue('|target');
  await expect(rows).toHaveCount(9);
  const others = rowsOf(stopped), told = block.locator('.hypothesis-case');
  await expect(others).toHaveCount(13);
  await expect(others.first()).toContainText('Повернення');
  await expect(others.first()).toContainText('Об’єднано');
  await others.first().getByRole('button').click();
  await expect(told).toContainText('Цей вхід узяв інший рівень');
  await others.nth(1).getByRole('button').click();
  await expect(told.nth(1)).toContainText('Його немає в цьому запуску: він з’явився до початку періоду або року');
  await refused.locator('> summary').click();
  await expect(rowsOf(refused)).toHaveCount(1);
  await expect(rowsOf(refused)).toContainText('умова старшого таймфрейму невідома: замало даних');
  await rowsOf(refused).getByRole('button').click();
  await expect(refused.locator('.hypothesis-case')).toContainText('Вхід без угоди');
  // Nothing is cut: the tables, the opened rows and the tables in them stay inside the card.
  for (const width of [800, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `cases at ${width}`).toBeLessThanOrEqual(0);
    for (const table of await block.locator('table, .hypothesis-case').all()) expect(await beyond(table), `cases at ${width}`).toBeLessThan(0.5);
    await screenshot(page, `cases-${width}`);
  }
  // A list that fails says so in its own place.
  api.cases = () => ({status:409, json:{error:{code:'study_unavailable'}}});
  await stopped.getByLabel('Де зупинився').selectOption({index:1});
  await expect(stopped.getByRole('alert')).toContainText('Файли цього запуску відсутні або пошкоджені');
  await expect(rows).toHaveCount(9);
});

test('a run without a plan has cases in the place of trades', async ({page}) => {
  const api = await shell(page), {data} = cases.entered, block = trades(page, /^Випадки/);
  api.setups = () => ({status:200, json:saved.setups});
  api.detail = () => ({status:200, json:saved.sweep});
  const {counts: _, ...answer} = data;
  api.cases = () => ok({...answer, counts:[{group:'entered', step:null, reason:data.rows[0].reason, year:2025, cases:1}]});
  await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${JOB}`);
  await result(page).getByRole('button', {name:'Усі випадки →'}).click();
  await expect(block.getByRole('heading', {level:2})).toHaveText('Випадки · 1');
  await expect(block.getByLabel('Порядок')).toHaveCount(0);
  await rowsOf(block).getByRole('button').click();
  await expect(block.locator('.hypothesis-why')).toHaveCount(0);
  await expect(block.locator('.hypothesis-case')).toContainText('Де знайти.');
});

test('what to do next: the trades, the same settings in the form and another setup @smoke', async ({page}) => {
  const api = await shell(page), {request} = ruled.ruled.data, [, own] = ruled.history.data.runs, next = result(page).getByRole('region', {name:'Що далі'});
  const form = tab(page).getByRole('region', {name:'Нова перевірка'}), press = async (name: string) => { await next.getByRole('button', {name}).focus(); await page.keyboard.press('Enter'); };
  const series = {...euro, series_id:request.series_id, revision_id:request.revision_id, manifest_sha256:request.manifest_sha256, coverage:{...year, start_us:us('2023-01-01'), end_us:us('2025-01-01')}};
  // Another series comes first in the list, so the form has to keep the data of the run.
  api.series = [pound, series];
  api.setups = () => ({status:200, json:traded.catalogue});
  api.history = () => history([own]);
  api.detail = () => ({status:200, json:ruled.ruled});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_run=' + own.id);
  await expect(next.locator('li strong')).toHaveText(['Подивитися угоди', 'Змінити одне й порівняти', 'Взяти інший сетап']);
  await expect(next.getByRole('listitem').nth(1)).toContainText('Форма відкриється з цими налаштуваннями.');
  await expect(next).not.toContainText('Порівнювати можна лише');
  await expect(next.getByRole('listitem').nth(2)).toContainText('Цей запуск лишиться в «Усіх запусках».');
  await expect(next).toContainText('Кожна нова спроба збільшує шанс випадкової удачі.');

  // The trades have a page of their own, and the way back is to the same button.
  await press('Відкрити угоди');
  await expect(trades(page).getByRole('heading', {level:2})).toBeFocused();
  await expect.poll(() => api.made(`/history/${own.id}/cases`).length).toBe(1);
  await trades(page).getByRole('button', {name:'← До результату'}).press('Enter');
  await expect(next.getByRole('button', {name:'Відкрити угоди'})).toBeFocused();

  // The form has every setting of the run, and sent untouched it is the same request.
  await press('Змінити одне');
  await expect(form.getByRole('heading', {name:'Нова перевірка'})).toBeFocused();
  await expect(form.getByRole('heading', {name:'Нова перевірка'})).toHaveAccessibleDescription('Тут налаштування відкритого запуску. Змініть одне й запустіть.');
  await expect(pairField(page)).toHaveValue('EURUSD');
  await expect(setupField(page).locator('option:checked')).toHaveText('Зняття ліквідності');
  await expect(targetField(page).locator('option:checked')).toHaveText('3R · відстань до стопа × 3');
  await expect(setupTf(page)).toHaveValue('3600');
  await expect(tab(page).locator('.hypothesis-hours > summary')).toContainText('08:00–17:00, час Лондона');
  await expect(tab(page).locator('.hypothesis-layers > summary')).toContainText('Умова входу: 4 год: рух у бік входу');
  await expect(form.getByRole('group', {name:'Роки'}).getByRole('button', {pressed:true})).toHaveText(['✓ 2024']);
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); await screenshot(page, `repeat-form-${width}`); }
  await page.setViewportSize({width:1440, height:900});
  api.job = () => jobAnswer('evaluating');
  await launch(page).press('Enter');
  await expect.poll(() => api.made('/jobs').length).toBe(1);
  const {parameters, ...rules} = request, [{body}] = api.made('/jobs');
  expect(body).toEqual({...rules, parameters:Object.fromEntries(Object.entries(parameters).filter(([, value]) => value !== null))});

  // While a launch has the form, the result leaves it alone and leads there.
  await page.goBack();
  await expect(next.getByRole('button', {name:'Змінити одне'})).toBeDisabled();
  await expect(next.getByRole('button', {name:'Змінити одне'})).toHaveAccessibleDescription('Спершу завершіть або закрийте попередній запуск: форма зайнята ним.');
  await expect(next.getByRole('button', {name:'Інший сетап'})).toBeDisabled();
  await expect(next.getByRole('button', {name:'Відкрити угоди'})).toBeEnabled();
  await next.getByRole('button', {name:'До запуску'}).click();
  await expect(tab(page).locator('.hypothesis-about')).toBeVisible();
});

test('another setup: the focus is on the choice and the form stays as it was', async ({page}) => {
  const api = await shell(page);
  api.setups = () => ({status:200, json:traded.catalogue});
  api.detail = () => ({status:200, json:traded.one});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_run=' + other(1));
  await result(page).getByRole('button', {name:'Інший сетап'}).click();
  await expect(setupField(page)).toBeFocused();
  await expect(tab(page).locator('#hypothesis-repeated')).toHaveCount(0);
  await expect(pairField(page)).toHaveValue('EURUSD');
  await expect(tab(page).locator('.hypothesis-hours > summary')).toContainText('Весь день');
});

test('settings over data that are gone say so', async ({page}) => {
  const api = await shell(page), {request} = traded.years.data;
  api.series = [{...euro, series_id:request.series_id, coverage:{...year, start_us:us('2024-01-01'), end_us:us('2025-01-01')}}];
  api.setups = () => ({status:200, json:traded.catalogue});
  api.detail = () => ({status:200, json:traded.years});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_run=' + other(1));
  await result(page).getByRole('button', {name:'Змінити одне'}).click();
  await expect(tab(page).locator('#hypothesis-repeated')).toContainText('Цих років у даних уже немає: 2023.');
  await page.goBack();
  api.series = [pound];
  await page.reload();
  await result(page).getByRole('button', {name:'Змінити одне'}).click();
  await expect(tab(page).getByText('Вибрані дані більше недоступні')).toBeVisible();
});

test('the time of saving is told once at every width, and a run without R offers no comparison', async ({page}) => {
  const api = await shell(page), told = result(page).locator('.hypothesis-saved:visible'), next = result(page).getByRole('region', {name:'Що далі'});
  api.job = () => jobAnswer('job_succeeded');
  for (const [name, catalogue, answer] of [['r', sessions.catalogue, sessions.london], ['old', saved.setups, null]] as const) {
    api.setups = () => ({status:200, json:catalogue});
    api.detail = () => answer ? {status:200, json:answer} : poundResult();
    await page.goto('/?view=research&tab=hypothesis&hypothesis_run=' + JOB);
    for (const width of [1440, 1100, 1099, 800]) {
      await page.setViewportSize({width, height:900});
      await expect(told, `${name} at ${width}`).toHaveCount(1);
      await expect(told).toHaveText(/^Збережено \d\d\.\d\d\.\d{4}, \d\d:\d\d:\d\d$/);
      expect(await fits(page), `${name} at ${width}`).toBeLessThanOrEqual(0);
      await screenshot(page, `saved-${name}-${width}`);
    }
    if (answer) await expect(result(page).locator('.hypothesis-warnings')).toContainText('Випадків із пропуском котирувань понад 5 хв: 3 із 516 (роки 2023–2024).');
  }
  const [, change] = await next.getByRole('listitem').all();
  await expect(change.locator('strong')).toHaveText('Змінити налаштування');
  await expect(change.locator('p')).toHaveText('Форма відкриється з цими налаштуваннями. Порівнювати можна лише запуски з ціллю.');
  await expect(change.getByRole('button')).toBeEnabled();
});

test('the last runs say how each ended, and «Назад» leads where the run was opened from', async ({page}) => {
  const api = await shell(page), {runs} = sessions.history.data, planned = runs.find(run => run.trades?.after_spread && run.trades.mean_r !== null)!;
  const run = (n: number, trades: object, changes = {}) => ({...planned, id:other(n), created_us:String(BigInt(planned.created_us) + BigInt(n)), ...changes, trades:{...planned.trades, ...trades}});
  const all = [run(9, {mean_r:'-0.160000000000', mean_ci_low_r:'-0.300000000000', mean_ci_high_r:'-0.010000000000'}), run(8, {mean_r:'0.160000000000', mean_ci_low_r:'0.010000000000', mean_ci_high_r:'0.300000000000'}),
    run(7, {mean_r:'0.150000000000', mean_ci_low_r:'0.000000000000', mean_ci_high_r:'0.300000000000'}), run(6, {after_spread:false, mean_r:'0.150000000000', mean_ci_low_r:null, mean_ci_high_r:null, difference_r:null, difference_ci_low_r:null, difference_ci_high_r:null}),
    run(5, {}), run(4, {})];
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.history = () => history(all);
  api.detail = () => ({status:200, json:sessions.london});
  await page.goto('/');
  const shown = latest(page).getByRole('listitem'), back = (name: string) => byName(page, '← ' + name);
  await expect(shown).toHaveCount(4);
  await expect(shown.locator('.hypothesis-latest-result')).toHaveText(['−0,16R на угодуВтрачає', '+0,16R на угодуЗаробляє', '+0,15R на угодуНе видно', '+0,15R на угоду до витрат']);
  await expect(latest(page)).toContainText('R — ризик на угоду: від входу до стопа. Результат після спреду.');

  await shown.nth(2).getByRole('link').press('Enter');
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await back('До нової перевірки').click();
  await expect(shown.nth(2).getByRole('link')).toBeFocused();
  await allRuns(page);
  await expect(page).toHaveURL(/hypothesis_view=runs/);
  await expect(list(page).getByRole('heading', {name:'Усі запуски'})).toBeFocused();
  // A run that is not among the last four: back on its own row of the page of all of them.
  await inTable(page).nth(5).getByRole('link').press('Enter');
  await expect(result(page)).toBeVisible();
  await back('До всіх запусків').click();
  await expect(inTable(page).nth(5).getByRole('link')).toBeFocused();
  // The buttons of the browser go through the same pages.
  await page.goBack();
  await expect(result(page)).toBeVisible();
  await page.goBack();
  await expect(list(page)).toBeVisible();
  await page.goBack();
  await expect(launch(page)).toBeVisible();
  await page.goForward();
  await inTable(page).first().getByRole('link').click();
  await expect(back('До всіх запусків')).toBeVisible();
  // After a reload nobody knows where the run was opened from.
  await page.reload();
  await back('До нової перевірки').click();
  await expect(launch(page)).toBeVisible();
  for (const width of [1440, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `form at ${width}`).toBeLessThanOrEqual(0);
    await allRuns(page);
    expect(await fits(page), `all runs at ${width}`).toBeLessThanOrEqual(0);
    await byName(page, 'Нова перевірка').click();
    await expect(latest(page).getByRole('link', {name:'Усі запуски →'})).toBeFocused();
  }
});

test('a result opens by itself only where its progress is in sight', async ({page}) => {
  const api = await shell(page);
  api.history = () => history([row(other(2), '2026-12-22T14:31:00')]);
  await openForm(page);
  await start(page);
  await expect(tab(page).getByText('Коли розрахунок закінчиться, результат відкриється сам.')).toBeVisible();
  await allRuns(page);
  api.job = () => jobAnswer('job_succeeded');
  await page.waitForResponse(async response => response.url().includes('/hypotheses/jobs/') && (await response.text()).includes('succeeded'));
  await expect(list(page)).toBeVisible();
  await expect(page).not.toHaveURL(/hypothesis_run/);
  await byName(page, 'Нова перевірка').click();
  await expect(tab(page).getByRole('heading', {name:'Результат збережено'})).toBeVisible();
});

test('«Дані»: two blocks in sight, the rest is closed unless charts or events led there, and an import goes on', async ({page}) => {
  const api = await shell(page), id = 'a'.repeat(64), name = 'GBPUSD_M1_202501020000_202512312359.csv';
  const receipt = {added_rows:10, overlap_rows:0, closed_rows:0, volume_rows:0, source_rows:10, series_id:pound.series_id, revision_id:pound.revision_id, manifest_sha256:pound.manifest_sha256};
  const job = (state: string, file: string) => ({job:{job_id:JOB, state, server:'Test', files:[{file_id:id, name, symbol:'GBPUSD', sha256:id, state:file, result:file === 'imported' ? receipt : null, error:null}]}});
  let importing: object = {job:null};
  const answer = (path: string, data: unknown) => { const empty = emptyMt5Card(path); return empty && {...empty, data}; };
  api.mt5 = path => path.endsWith('/m1-import/files') ? answer(path, {folder:'ready', servers:['Test'], files:[{file_id:id, name, size:'1000000', reason:null, symbol:'GBPUSD',
    start:'2025-01-02T00:00', end:'2025-12-31T23:59', sha256:id, reserved:false, loaded:[]}]}) : path.endsWith('/m1-import/job') ? answer(path, importing) : null;
  await page.route('**/api/v2/fx/m1-import/jobs', route => { importing = job('running', 'importing'); return route.fulfill({status:202, json:{...emptyMt5Card('/api/v2/fx/m1-import/job')!, data:importing}}); });
  await page.goto('/');
  await openSection(page, 'Дані');
  const loaded = page.getByRole('region', {name:'Уже завантажено'}), add = page.getByRole('region', {name:'Додати хвилинні бари MT5'}), more = page.locator('details.data-more'), crypto = page.getByRole('region', {name:'Локальний імпорт'});
  await expect(page.getByText('Історія валютних пар, на якій перевіряємо сетапи.')).toBeVisible();
  await expect(loaded.getByRole('columnheader')).toHaveText(['Пара', 'Повні роки', 'Неповні роки', 'Сервер MT5']);
  await expect(more.locator(':scope > summary')).toHaveText('Дані для графіків і криптовалютдля перевірки сетапів не потрібні');
  await expect(crypto).toBeHidden();
  await expect(page.getByRole('button', {name:'Оновити історію'})).toBeHidden();
  await expect(page.getByText('Для перевірки сетапів потрібні лише два блоки вище.')).toBeVisible();
  await screenshot(page, 'data-1440');

  await add.getByRole('button', {name:'Імпортувати', exact:true}).click();
  await expect(add.getByText('Файл 1 із 1')).toBeVisible();
  // The import belongs to the server: another section does not stop it, and its end is found on return.
  await openSection(page, 'Графіки ринку');
  await expect(page.getByText('Зараз лише криптовалюта, валютних пар немає.')).toBeVisible();
  await screenshot(page, 'menu-more-1440');
  importing = job('finished', 'imported');
  await openSection(page, 'Дані');
  await expect(add.getByText('Готово: імпортовано 1 файл')).toBeVisible();
  await expect(crypto).toBeVisible();
  await expect(page.getByRole('button', {name:'Оновити історію'})).toBeVisible();
  await more.locator(':scope > summary').press('Enter');
  await expect(crypto).toBeHidden();

  await openSection(page, 'Перевірка сетапів');
  await openSection(page, 'Дані');
  await expect(crypto).toBeHidden();
  await openSection(page, 'Події');
  await expect(page.getByText('Що буває з ціною після події, без угод.')).toBeVisible();
  await openSection(page, 'Дані');
  await expect(crypto).toBeVisible();
  for (const width of [800, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `open data at ${width}`).toBeLessThanOrEqual(0);
  }
  await page.setViewportSize({width:800, height:900});
  await page.reload();
  await expect(crypto).toBeHidden();
  expect(await fits(page), 'data at 800').toBeLessThanOrEqual(0);
  await screenshot(page, 'data-800');
  await openChartData(page);
  await expect(crypto).toBeVisible();
});

test('a profit is told only with a reserve for slippage, and next to it stands a word about luck @smoke', async ({page}) => {
  const api = await shell(page), saved = sessions.london.data, planned = sessions.history.data.runs.find(run => run.trades?.after_spread && run.trades.mean_r !== null)!;
  const above = {mean_r:'0.160000000000', mean_ci_low_r:'0.050000000000', mean_ci_high_r:'0.270000000000'}, luck = '«Заробляє» може бути й випадковим. Навіть якщо сетап нічого не дає, приблизно 1 перевірка з 20 випадково покаже різницю.';
  const run = (n: number, changes: object) => ({...planned, id:other(n), created_us:String(BigInt(planned.created_us) + BigInt(n)), trades:{...planned.trades, ...above, ...changes}});
  const thin = run(9, {reserve_ci_low_r:'-0.010000000000'}), kept = run(8, {reserve_ci_low_r:'0.010000000000'}), old = run(7, {}), table = list(page).getByRole('region', {name:/^Запуски з результатом у R/});
  let all = [thin, kept, old];
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.runs = () => history(all);
  api.groups = query => groupsOf(history(all), query);
  api.detail = () => ({status:200, json:{...sessions.london, data:{...saved, trades:{...saved.trades, random_per_trade:1000, random_at_least:100, net:{...saved.trades.net, ...above, extra_costs:saved.trades.net.extra_costs.map((cost, i) => i ? cost : {...cost, mean_r:above.mean_r}), mean_ci_reason:null, reserve:{pips:'0.5', mean_ci_low_r:'-0.010000000000'}}}}}});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(inTable(page).locator('.hypothesis-mark')).toHaveText(['Не видно', 'Заробляє', 'Заробляє']);
  await expect(table.getByText(luck)).toHaveCount(1);
  for (const width of [800, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `the list at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `reserve-list-${width}`);
  }
  await inTable(page).nth(0).getByRole('link').click();
  const answer = result(page).locator('.hypothesis-answers > div').first();
  await expect(answer.locator('strong')).toHaveText('Не видно');
  await expect(answer.locator('strong')).toHaveAttribute('data-tone', 'neutral');
  await expect(answer).toContainText('Але звичайне прослизання може його забрати: якщо додати ще 0,5 піпса витрат на кожну угоду, плюсу вже не видно.');
  for (const width of [800, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `the result at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `reserve-result-${width}`);
  }
  // Without the mark there is nothing to explain.
  all = [thin];
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(inTable(page)).toHaveCount(1);
  await expect(table.getByText('приблизно 1 перевірка')).toHaveCount(0);
});

/** Thirty runs in R and thirty others, of two setups and two pairs, one of them damaged: enough for two pages of each list. */
function manyRuns() {
  const {runs} = sessions.history.data, planned = runs.find(run => run.trades?.after_spread && run.trades.mean_r !== null)!, start = BigInt(Date.parse('2026-12-22T21:30:00Z')) * 1000n;
  const id = (n: number) => `40000000-0000-4000-8000-${String(n).padStart(12, '0')}`, at = (n: number) => ({id:id(n), created_us:String(start + BigInt(n) * 60_000_000n)});
  const no = {mean_ci_low_r:null, mean_ci_high_r:null, difference_r:null, difference_ci_low_r:null, difference_ci_high_r:null}, r = {trades:436, after_spread:true, mean_r:'-0.002000000000', mean_ci_low_r:'-0.120000000000', mean_ci_high_r:'0.116000000000',
    difference_r:'0.110000000000', difference_ci_low_r:'-0.020000000000', difference_ci_high_r:'0.240000000000'};
  const other = runs.find(run => run.trades && run.setup !== planned.setup) ?? planned;
  const special: Record<number, object> = {60:{trades:{...r, trades:4659, mean_r:'-0.160000000000', mean_ci_low_r:'-0.200000000000', mean_ci_high_r:'-0.120000000000'}}, 58:{trades:{...r, mean_r:'0.100000000000', mean_ci_low_r:'0.000000000000', mean_ci_high_r:'0.200000000000'}},
    56:{trades:{...r, ...no, after_spread:false, mean_r:'0.150000000000'}}, 54:{trades:{...r, ...no, trades:0, mean_r:null}}, 52:{trades:{...r, trades:12, mean_ci_low_r:null, mean_ci_high_r:null, difference_ci_low_r:null, difference_ci_high_r:null}},
    50:{years:undefined, start_us:us('2026-01-01'), end_us:String(BigInt(us('2027-01-01')) - 7_200_000_000n), final_of:id(48)},
    // The longest a row can be: its own period, two layers and hours of entry.
    46:{candidates:20000, years:undefined, start_us:us('2023-03-15'), end_us:us('2024-03-10'), hours:{city:'new_york', start:'08:00', end:'17:00'}, context_required:true, context:[{bars:20, condition:'trend', timeframe_s:86400}, {bars:20, condition:'fvg_zone', timeframe_s:14400}],
      trades:{...r, trades:12345, mean_r:'-0.250000000000', mean_ci_low_r:'-0.340000000000', mean_ci_high_r:'-0.160000000000'}}};
  const all = Array.from({length:60}, (_, i) => 60 - i).map(n => n % 2 === 0 ? {...(n % 8 === 0 ? other : planned), candidates:5000, trades:r, symbol:n % 6 === 0 ? 'GBPUSD' : 'EURUSD', ...special[n], ...at(n)} :
    {...row(id(n), '2026-12-22T21:30:00', n === 31 ? empty : {symbol:n < 20 ? 'EURUSD' : 'GBPUSD'}), ...at(n)}).map(run => JSON.parse(JSON.stringify(run)) as Run & {id: string});
  return {id, all, planned:planned.setup!, page(query: URLSearchParams) {
    const kept = this.all.filter(run => !query.has('result') || kindOf(run) === query.get('result') && fitsFilter(run, query)), from = query.has('after') ? kept.findIndex(run => run.id === query.get('after')) + 1 : 0;
    return history(kept.slice(from, from + 25), kept.length > from + 25 ? kept[from + 24].id : null);
  }};
}
test('all runs: a table with ranges, filters over every page, and a return to the same place @smoke', async ({page}) => {
  const api = await shell(page), runs = manyRuns(), pair = list(page).getByLabel('Валютна пара'), setup = list(page).getByLabel('Сетап'), asked: string[] = [];
  const main = list(page).getByRole('region', {name:/^Запуски з результатом у R/}), old = folded(page, 'Запуски без результату в R'), next = main.getByRole('button', {name:'Наступні →'});
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.runs = query => { asked.push(String(query)); return runs.page(query); };
  api.groups = query => groupsOf(history(runs.all), query);
  api.history = () => runs.page(new URLSearchParams());
  api.trials = () => ok({setups:[{...nothing, setup:runs.planned, variants:52, checks:60, includes_zero:60}], total:{...nothing, variants:52, checks:60, includes_zero:60, unreadable:1}});
  api.detail = () => ({status:200, json:sessions.london});
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(list(page).getByRole('heading', {name:'Усі запуски'})).toBeFocused();
  await expect(list(page).getByText('Разом перевірено 52 варіанти усіх сетапів. Що більше спроб, то легше найкращій виграти випадково.')).toBeVisible();
  await expect(main.getByRole('heading')).toHaveText('Запуски з результатом у R · 30');
  await expect(inTable(page)).toHaveCount(25);
  await expect(main.getByRole('columnheader')).toHaveText(['Сетап і умови', 'Пара, напрям, таймфрейм', 'Роки · запущено', 'Угод', 'На угоду', 'Проти випадкових', 'Заробляє?']);
  const line = (i: number) => inTable(page).nth(i);
  await expect(line(0)).toContainText(/4.659−0,16Rвід −0,20R до −0,12R\+0,11Rвід −0,02R до \+0,24RВтрачає/);
  // Saved at 22:30 UTC, which is the next day in Kyiv.
  await expect(line(0)).toContainText('23.12.2026, 00:30:00');
  await expect(line(1)).toContainText('+0,10Rвід 0R до +0,20R+0,11Rвід −0,02R до +0,24RНе видно');
  await expect(line(2)).toContainText('+0,15Rдо витрат——');
  await expect(line(3)).toContainText('0Угод немає');
  await expect(line(4)).toContainText('замало даних+0,11Rзамало данихЩе не видно');
  await expect(line(5)).toContainText('Фінальна');
  await expect(line(5).getByRole('link')).toHaveAccessibleName(/^Відкрити результат: фінальна перевірка, .*23\.12\.2026, 00:20:00$/);
  await expect(list(page).getByText('Час запуску — за годинником цього комп’ютера.')).toHaveCount(1);
  // Nothing folded is read before it is opened.
  await expect(old.locator(':scope > summary')).toHaveText('Запуски без результату в R · 29');
  await expect(folded(page, 'Пошкоджені результати · 1')).toBeVisible();
  expect(asked.every(query => query.includes('result=r'))).toBe(true);
  await expect(main).toContainText('R — ризик на угоду: від входу до стопа. Числа після спреду, якщо не написано «до витрат».');
  // Two lines for a run told shortly; long conditions wrap in their own column only.
  expect(Math.max(...await lines(line(1)))).toBe(2);
  const [conditions, ...facts] = await lines(line(7));
  expect(conditions).toBeGreaterThan(2);
  expect(Math.max(...facts)).toBe(2);
  let menu = 0;
  for (const width of [1440, 1280, 1279, 1100, 800]) {
    await page.setViewportSize({width, height:900});
    menu = await menuHeight(page);
    expect(await fits(page), `table at ${width}`).toBeLessThanOrEqual(0);
    expect(await beyond(main.getByRole('table'))).toBeLessThan(0.5);
    await screenshot(page, `runs-table-${width}`);
  }
  await page.setViewportSize({width:1440, height:900});

  // A run saved between two pages moves nothing; another filter starts from the first page.
  const before = runs.all;
  runs.all = [{...before[0], id:runs.id(99), created_us:String(BigInt((before[0] as unknown as {created_us: string}).created_us) + 1n)} as typeof before[number], ...before];
  await next.press('Enter');
  await expect(main.getByRole('heading')).toBeFocused();
  await expect(inTable(page)).toHaveCount(5);
  await expect(inTable(page).first()).toHaveAttribute('data-run-id', runs.id(10));
  runs.all = before;
  await pair.selectOption('GBPUSD');
  await expect(main.getByRole('heading')).toHaveText('Запуски з результатом у R · 10');
  await expect(inTable(page)).toHaveCount(10);
  await expect(main.getByText('Стор.')).toHaveCount(0);
  await expect(folded(page, 'Пошкоджені результати · 1')).toBeVisible();
  await expect(list(page).getByText('Разом перевірено 52 варіанти')).toBeVisible();
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); expect(await fits(page), `filter at ${width}`).toBeLessThanOrEqual(0); await screenshot(page, `runs-filter-${width}`); }
  await page.setViewportSize({width:1440, height:900});

  // Back from a result of a folded list: the filter, the page, the open block and the row.
  await pair.selectOption('EURUSD');
  await unfold(page);
  await expect(old.getByRole('listitem')).toHaveCount(10);
  await pair.selectOption({label:'Усі'});
  await old.getByRole('button', {name:'Наступні →'}).click();
  await expect(old.getByRole('listitem')).toHaveCount(4);
  await expect(old).toContainText('Тут інша міра: як часто ціна доходила до цілі, без спреду. З таблицею вище не порівнювати. Щоб отримати результат у R, запустіть чинний сетап із ціллю.');
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); expect(await fits(page), `others at ${width}`).toBeLessThanOrEqual(0); await screenshot(page, `runs-others-${width}`); }
  await page.setViewportSize({width:1440, height:900});
  const opened = old.locator(`[data-run-id="${runs.id(3)}"]`).getByRole('link');
  await opened.press('Enter');
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await byName(page, '← До всіх запусків').click();
  await expect(opened).toBeFocused();
  await expect(old.getByText('Стор. 2')).toBeVisible();
  await pair.selectOption('GBPUSD');
  await inTable(page).nth(2).getByRole('link').press('Enter');
  await expect(result(page).getByRole('heading', {level:2})).toBeFocused();
  await result(page).getByText('Параметри, звіт для агента й технічні деталі').click();
  await page.goBack();
  await expect(inTable(page).nth(2).getByRole('link')).toBeFocused();
  await expect(pair).toHaveValue('GBPUSD');
  await expect(old).toHaveAttribute('open', '');

  // Each choice exists, but not the two together.
  runs.all = before.filter(run => !(run.symbol === 'GBPUSD' && setupIdOf(run) === runs.planned));
  await setup.selectOption(runs.planned);
  await expect(main).toContainText('Таких запусків немає.');
  await expect(main.getByRole('heading')).toHaveText('Запуски з результатом у R · 0');
  await expect(old).toHaveCount(0);
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); expect(await fits(page), `empty at ${width}`).toBeLessThanOrEqual(0); if (width === 800) expect(await menuHeight(page)).toBe(menu); await screenshot(page, `runs-empty-${width}`); }
  await byName(page, 'Показати всі').click();
  await expect(setup).toBeFocused();
  await expect(pair).toHaveValue('');
  await expect(inTable(page).first()).toBeVisible();
  await pair.selectOption('EURUSD');
  await page.reload();
  await expect(inTable(page).first()).toBeVisible();
  await expect(pair).toHaveValue('');
});

test('all runs: every block waits and fails apart, and a damaged run in the table keeps its number', async ({page}) => {
  const api = await shell(page), runs = manyRuns(), numbers = gate(), alert = list(page).getByRole('alert');
  api.setups = () => ({status:200, json:sessions.catalogue});
  runs.all = [{...empty, id:runs.id(61), created_us:String(BigInt((runs.all[0] as unknown as {created_us: string}).created_us) + 1n)} as unknown as typeof runs.all[number], ...runs.all];
  // The server had read this file before it was damaged, so its row comes among the runs in R.
  api.runs = query => query.get('result') === 'r' ? history([runs.all[0], ...runs.all.filter(run => run.plan).slice(0, 3)]) : {status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}};
  api.groups = async () => { await numbers.opened; return groupsOf(history(runs.all), new URLSearchParams()); };
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(inTable(page)).toHaveCount(4);
  await expect(list(page).getByRole('heading', {level:3})).toHaveText('Запуски з результатом у R');
  numbers.release();
  await expect(list(page).getByRole('heading', {level:3})).toHaveText('Запуски з результатом у R · 30');
  await expect(inTable(page).first()).toContainText('Результат пошкоджено');
  await inTable(page).first().getByText('Точні дані').click();
  await expect(inTable(page).first().getByText(runs.id(61))).toBeVisible();
  await unfold(page);
  await expect(alert).toHaveCount(1);
  await expect(inTable(page)).toHaveCount(4);
  api.groups = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  await byName(page, 'Оновити').click();
  await expect(alert.filter({hasText:'Не вдалося прочитати кількість запусків'})).toBeVisible();
  await expect(inTable(page)).toHaveCount(4);
});

test('all runs: nothing saved yet', async ({page}) => {
  await shell(page);
  await page.goto('/?view=research&tab=hypothesis&hypothesis_view=runs');
  await expect(list(page)).toContainText('Збережених запусків ще немає.');
  await expect(list(page).locator('details')).toHaveCount(0);
});

test('the last runs name every rule that makes them different, and the longest of them fits', async ({page}) => {
  const api = await shell(page), {runs} = sessions.history.data, planned = runs.find(run => run.trades?.after_spread && run.trades.mean_r !== null && 'level_hours' in run)!;
  const layers = sessions.catalogue.data.conditions[0], layer = (timeframe_s: 86400 | 14400) => ({timeframe_s, condition:layers.id, bars:(layers.bars.default as Record<string, number>)[timeframe_s]});
  const hours = {city:'new_york', start:'19:00', end:'03:00'}, run = (n: number, changes: object) => ({...planned, id:other(n), created_us:String(BigInt(planned.created_us) + BigInt(n)), ...changes});
  const long = {hours, context:[layer(86400), layer(14400)], parameters:{...planned.parameters, target_bars:48}};
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.history = () => history([run(9, long), run(8, {...long, context_required:true}), run(7, {hours}), run(6, {})]);
  await page.goto('/');
  const shown = latest(page).getByRole('listitem'), level = 'рівень 09:00–17:00, час Токіо';
  await expect(shown).toHaveCount(4);
  await expect(shown.nth(3)).toContainText(level);
  await expect(shown.nth(3)).not.toContainText('змінено параметри');
  await expect(shown.nth(3)).toContainText('вхід 5 хв');
  await expect(shown.nth(2)).toContainText(level + ' · вхід 19:00–03:00 наступного дня, час Нью-Йорка');
  await expect(shown.nth(1)).toContainText(/ · умова входу: день: .* \+ 4 год: .* · змінено параметри/);
  await expect(shown.nth(0)).toContainText(/ · \+ день: .* \+ 4 год: .* · змінено параметри/);
  for (const width of [800, 1024, 1440]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `last runs at ${width}`).toBeLessThanOrEqual(0);
    for (const row of await shown.getByRole('link').all()) expect(await row.evaluate(node => node.scrollWidth - node.clientWidth), `a row at ${width}`).toBeLessThanOrEqual(0);
    await screenshot(page, `latest-${width}`);
  }
});

test('the table of costs keeps its words whole and has no empty dashes', async ({page}) => {
  const api = await shell(page), costs = result(page).locator('.hypothesis-costs');
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.detail = () => ({status:200, json:sessions.london});
  await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${JOB}`);
  await expect(costs.first()).toBeAttached();
  await result(page).locator('details').evaluateAll(all => { for (const block of all as HTMLDetailsElement[]) block.open = true; });
  await expect(costs.last()).toBeVisible();
  for (const width of [1440, 1024, 800]) {
    await page.setViewportSize({width, height:900});
    expect(await fits(page), `costs at ${width}`).toBeLessThanOrEqual(0);
    for (const table of await costs.all()) {
      await expect(table.locator('tbody')).not.toContainText('—');
      // A word that is on two lines has two boxes.
      expect(await table.evaluate(node => [...node.querySelectorAll('th')].flatMap(({firstChild}) => [...(firstChild?.textContent ?? '').matchAll(/\S+/g)].filter(({0: word, index}) => {
        const range = document.createRange();
        range.setStart(firstChild!, index); range.setEnd(firstChild!, index + word.length);
        return range.getClientRects().length > 1;
      }).map(([word]) => word))), `words at ${width}`).toEqual([]);
      expect(await beyond(table), `table at ${width}`).toBeLessThan(0.5);
    }
    await costs.last().scrollIntoViewIfNeeded();
    await screenshot(page, `costs-${width}`);
  }
});

test('a «Так» is explained by luck, with the counter read once, and is green about chance only after the spread @smoke', async ({page}) => {
  const api = await shell(page), counted = {...nothing, variants:19, checks:21, above_zero:1, includes_zero:20}, reading = gate();
  const yes = ['0.050000000000', '0.300000000000'], unseen = ['-0.050000000000', '0.300000000000'];
  let sides = [yes, yes], wait = false, asked = 0;
  api.setups = () => ({status:200, json:sessions.catalogue});
  api.detail = () => {
    const json = structuredClone(sessions.london), {net} = json.data.trades, against = net.against_random;
    [net.mean_ci_low_r, net.mean_ci_high_r] = sides[0]; net.mean_r = net.extra_costs[0].mean_r = '0.150000000000'; net.break_even_pips = '0.200000000000';
    [against.difference_ci_low_r, against.difference_ci_high_r] = sides[1]; against.difference_r = '0.150000000000';
    return {status:200, json};
  };
  await page.route('**' + base + '/trials', async route => {
    asked++;
    if (wait) await reading.opened;
    const answer = api.trials();
    return route.fulfill({status:answer.status, json:answer.json});
  });
  api.trials = () => ok({setups:[{setup:sessions.london.data.request.setup, ...counted}], total:{...counted, unreadable:0}});
  const main = result(page).getByRole('region', {name:'Що показала історія'}), answers = main.locator('.hypothesis-answers strong'), chance = 'приблизно 1 перевірка з 20 випадково покаже різницю.';
  const open = async () => { await page.goto(`/?view=research&tab=hypothesis&hypothesis_run=${JOB}`); await expect(answers).toHaveCount(2); };
  await open();
  await expect(main.getByText('Перевірок цього сетапу вже 21. Навіть якщо сетап нічого не дає, приблизно 1 з 20 випадково покаже різницю.', {exact:true})).toHaveCount(1);
  await expect(answers.nth(1)).toHaveAttribute('data-tone', 'positive');
  await expect(result(page).getByRole('region', {name:'Скільки разів уже пробували'})).toContainText('Перевірено 19 варіантів цього сетапу.');
  // The form behind the result reads the counter for itself; the result adds one read, not two.
  const reads = asked;
  sides = [unseen, unseen];
  await open();
  await expect(main).not.toContainText('Навіть якщо сетап нічого не дає');
  expect(asked).toBe(2 * reads);
  sides = [unseen, yes];
  await open();
  await expect(answers).toHaveText(['Не видно', 'Так, на цій історії']);
  await expect(answers.nth(1)).toHaveAttribute('data-tone', 'neutral');
  await expect(main).toContainText('Перевірок цього сетапу вже 21.');
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); expect(await fits(page), `luck at ${width}`).toBeLessThanOrEqual(0); }
  // While the counter is read, and when it could not be, there is no number.
  sides = [yes, yes]; wait = true;
  await open();
  await expect(main).toContainText(chance);
  await expect(main).not.toContainText('Перевірок цього сетапу');
  api.trials = () => ({status:500, json:{error:{...recorded.busy.json.error, code:'internal_error'}}});
  reading.release();
  await expect(main).toContainText(chance);
  await expect(main).not.toContainText('Перевірок цього сетапу');
  for (const width of [1440, 800]) { await page.setViewportSize({width, height:900}); await screenshot(page, `luck-${width}`); }
});
