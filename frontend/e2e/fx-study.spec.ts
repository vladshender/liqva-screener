import { expect, test, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { resolve } from 'node:path';
import catalog from '../src/api/fixtures/fx-study/catalog.json' with {type:'json'};
import tickRun from '../src/api/fixtures/fx-study/detail-ticks.json' with {type:'json'};
import m1Run from '../src/api/fixtures/fx-study/detail-m1.json' with {type:'json'};
import tickCheck from '../src/api/fixtures/fx-study/preflight-ticks.json' with {type:'json'};
import refusal from '../src/api/fixtures/fx-study/preflight-refused.json' with {type:'json'};
import tickStats from '../src/api/fixtures/fx-study/statistics-ticks.json' with {type:'json'};
import m1Stats from '../src/api/fixtures/fx-study/statistics-m1.json' with {type:'json'};
import native from '../src/api/native.fixture.json' with {type:'json'};
import sync from '../src/api/sync.fixture.json' with {type:'json'};
import research from '../src/api/research.fixture.json' with {type:'json'};
import instruments from './native-catalog.fixture.json' with {type:'json'};
import { openChartData } from './menu';

test.use({locale:'uk-UA'});

const stream = '/api/v2/research/streamed';
const base = '/api/v2/research';
const tz = (date: string) => String(BigInt(Date.parse(date + 'Z')) * 1000n);
const [ticks, m1] = catalog.data.series;
const cover = (start: string, end: string) => ({
  start_us:tz(start),end_us:tz(end),
  loaded_minutes:String((BigInt(tz(end)) - BigInt(tz(start))) / 60_000_000n),
  observed_minutes:String((BigInt(tz(end)) - BigInt(tz(start))) / 60_000_000n),
});
const wide = cover('2025-01-01T00:00','2025-03-03T00:00');
const yen = {...m1, series_id:'s2_'+'a'.repeat(64), profile:{...m1.profile, symbol:'USDJPY', digits:3,
  instrument:{...m1.profile.instrument,symbol:'USDJPY',base_currency:'USD',quote_currency:'JPY'}}, coverage:wide};
const options = [{...ticks, coverage:cover('2025-01-28T00:00','2025-03-03T00:00')}, {...m1, coverage:wide}, yen];
const wire = (data: unknown) => ({data, meta:catalog.meta});
const byName = (page: Page, name: string) => page.getByRole('button', {name, exact:true});
const verify = (page: Page) => byName(page,'Перевірити дані');
const run = (page: Page) => byName(page,'Запустити дослідження');
const source = (page: Page) => page.locator('.study-source-label');
const end = (page: Page) => page.getByLabel('До (UTC, не включно)',{exact:true});
const start = (page: Page) => page.getByLabel('Від (UTC)',{exact:true});
const topHistory = (page: Page) => page.getByRole('region',{name:'Історія запусків',exact:true});

const screens = process.env.LIQVA_FX_L1_SCREENS;
async function screenshot(page: Page, name: string) {
  if (!screens) return;
  mkdirSync(screens,{recursive:true});
  await page.screenshot({path:resolve(screens,name+'.png'),fullPage:true,animations:'disabled'});
}

async function shell(page: Page, getSeries = () => options, history = [] as unknown[]) {
  await page.route('**/api/**', route => {
    const p = new URL(route.request().url()).pathname;
    const data = p === stream+'/fx-series' ? wire({series:getSeries()}) :
      p === stream+'/history' ? wire({runs:history,next_after:null}) :
      p === stream+'/capacity' ? wire({jobs:{used:'0',limit:'512',prunable:'0'},runs:{used:String(history.length),limit:'512'},retention_days:'30'}) :
      p === base+'/availability' ? research.availability :
      p === '/api/v1/session' ? {data:{csrf_token:'x'.repeat(32),mode:'historical_research'}} :
      p === '/api/v2/native/datasets' ? native.datasets :
      p === '/api/v2/native/status' ? native.status : p === '/api/v2/instruments' ? instruments :
      p === '/api/v2/datasets' ? {data:[],meta:{request_id:catalog.meta.request_id,contract_version:'v2',truncated:false,availability:'unavailable',reason:'no_imported_datasets'}} :
      p === '/api/v1/source-files' ? {data:[]} : p === '/api/v2/sync/config' ? sync.unconfigured :
      p === stream+'/history/'+tickRun.data.record.id ? tickRun :
      p === stream+'/history/'+m1Run.data.record.id ? m1Run :
      p === stream+'/history/'+tickRun.data.record.id+'/statistics' ? tickStats :
      p === stream+'/history/'+m1Run.data.record.id+'/statistics' ? m1Stats : null;
    return data ? route.fulfill({json:data}) : route.fulfill({status:404,json:{error:{code:'not_found'}}});
  });
}
async function openForm(page: Page) {
  await page.goto('/?view=research');
  await byName(page,'Налаштувати дослідження').click();
}
// The form values the recorded tick preflight was produced for.
async function fillTickForm(page: Page) {
  await page.getByLabel('Таймфрейм свічок').selectOption('60');
  await page.getByLabel('Час оцінки (год, через кому)').fill('1 хв, 2 хв');
  await page.getByText('Додаткові параметри',{exact:true}).click();
  await page.getByLabel('Перетин спостережень').selectOption('allow');
  await page.getByLabel(/Шлях ціни: MFE/).check();
  await page.getByLabel(/Ціль, % від ціни старту/).fill('0.05');
  await page.getByLabel(/Інвалідація, % від ціни старту/).fill('0.05');
  await page.getByLabel('Систематичні точки (baseline)').check();
}
async function visibleResearchText(page: Page) {
  return page.getByRole('region',{name:'Збережені дослідження'}).evaluate(el => {
    const copy = el.cloneNode(true) as HTMLElement;
    // Remove content outside the visible region and every technical details block.
    copy.querySelectorAll('details,[hidden],dialog:not([open]),.sr-only').forEach(node => node.remove());
    return copy.textContent ?? '';
  });
}
function withoutIdentifiers(text: string) {
  expect(text).not.toMatch(/[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9a-f]{64}|s2_|series_id|revision_id|manifest|fx-[a-z]|fx_[a-z]|quality_scope|profile_id|MetaQuotes-Demo|Europe\/Athens|2460000000|41\s*хв/i);
}

test('C1/C2 select FX by default, choose M1 and narrow a partially covered period', async ({page}) => {
  await shell(page);
  await page.route('**'+stream+'/preflight', route => {
    const body = route.request().postDataJSON();
    const {series_family:family, series_id, revision_id, manifest_sha256, start_us, end_us, timeframe_s} = body;
    return route.fulfill({json:wire({...tickCheck.data,fx_evidence:{...tickCheck.data.fx_evidence,
      family,series_id,revision_id,manifest_sha256,start_us,end_us,timeframe_s,session_bars:480,usable_bars:476}})});
  });
  await openForm(page);
  await expect(byName(page,'FX · валютні пари')).toHaveAttribute('aria-pressed','true');
  await expect(page.getByLabel('Інструмент',{exact:true})).toHaveValue('EURUSD');
  await expect(source(page)).toContainText('Тіки (Bid)');
  await expect(start(page)).toHaveValue('2025-02-03T00:00');
  await expect(end(page)).toHaveValue('2025-03-03T00:00');
  await screenshot(page,'C2-A-ticks');
  await verify(page).click();
  await expect(page.getByText('Повних даних 99,1% · потрібно щонайменше 90%')).toBeVisible();
  await expect(page.getByText(/Неповні дані: 4 з 480 барів/)).toHaveCSS('color','rgb(121, 69, 25)');
  await expect(page.getByText(/Для FX це оцінка зверху/)).toHaveCount(0);
  withoutIdentifiers(await visibleResearchText(page));
  await screenshot(page,'C1-fx-default');

  await page.getByLabel('Інструмент',{exact:true}).selectOption('USDJPY');
  await expect(source(page)).toContainText('Хвилинні бари MT5 (Bid)');
  await expect(run(page)).toBeDisabled();
  await screenshot(page,'C2-B-m1-only');

  await page.getByLabel('Інструмент',{exact:true}).selectOption('EURUSD');
  await start(page).fill('2025-01-27T00:00');
  await expect(source(page)).toContainText('Хвилинні бари MT5 (Bid)');
  await expect(page.getByText(/Тому дослідження піде на хвилинних барах MT5/)).toBeVisible();
  await expect(page.locator('.study-source-note')).toHaveCSS('background-color','rgb(236, 242, 241)');
  await screenshot(page,'C2-V-partial-ticks');
  await byName(page,'Звузити період до тиків').click();
  await expect(start(page)).toHaveValue('2025-01-28T00:00');
  await expect(source(page)).toContainText('Тіки (Bid)');
  await expect(page.getByText(/Тому дослідження піде на хвилинних барах MT5/)).toHaveCount(0);

  await page.getByText('Технічні деталі джерела',{exact:true}).click();
  await expect(page.getByRole('radio',{name:'Автоматично',exact:true})).toBeChecked();
  await screenshot(page,'C2-G-source-details');
  await page.getByRole('radio',{name:/Тіки \(Bid\)/}).check();
  await start(page).fill('2025-01-27T00:00');
  await expect(verify(page)).toBeDisabled();
  await page.getByLabel('Інструмент',{exact:true}).selectOption('USDJPY');
  await expect(page.getByRole('radio',{name:'Автоматично',exact:true})).toBeChecked();
});

test('C3 blocks an out-of-bounds or reversed period and fixes either boundary', async ({page}) => {
  await shell(page);
  await openForm(page);
  await expect(verify(page)).toBeEnabled();
  await start(page).fill('2025-01-27T00:00');
  await expect(page.getByText(/Тіки лише частково покривають/)).toBeVisible();
  await end(page).fill('2025-03-04T00:00');
  await expect(end(page)).toHaveAttribute('aria-invalid','true');
  await expect(end(page)).toHaveCSS('border-top-color','rgb(170, 38, 56)');
  await expect(end(page)).toHaveCSS('border-top-width','1px');
  await expect(end(page)).toHaveCSS('box-shadow','rgb(170, 38, 56) 0px 0px 0px 1px');
  await end(page).focus();
  await expect(end(page)).toHaveCSS('outline-style','solid');
  await expect(end(page)).toHaveCSS('outline-width','2px');
  await end(page).blur();
  await expect(page.getByText(/Тіки лише частково покривають/)).toHaveCount(0);
  await expect(verify(page)).toBeDisabled();
  await screenshot(page,'C3-period-outside-data');
  await byName(page,'Поставити кінець даних').click();
  await expect(verify(page)).toBeEnabled();
  await start(page).fill('2024-12-31T00:00');
  await byName(page,'Поставити початок даних').click();
  await expect(start(page)).toHaveValue('2025-01-01T00:00');
  await end(page).fill('2025-01-01T00:00');
  await expect(page.getByText('Кінець періоду має бути пізніше за початок.')).toBeVisible();
});

test('C3 shows loading and empty FX, refreshes the catalog and offers Crypto', async ({page}) => {
  await shell(page);
  let release!: () => void;
  const gate = new Promise<void>(r => {release=r;});
  let catalogRequests = 0;
  await page.route('**'+stream+'/fx-series', async route => {
    const initialRequest = ++catalogRequests === 1;
    if (initialRequest) await gate;
    await route.fulfill({json:wire({series:initialRequest ? [] : options})});
  });
  await openForm(page);
  await expect(page.getByText('Завантажуємо список даних…')).toBeVisible();
  await expect(page.getByLabel('Інструмент',{exact:true})).toBeDisabled();
  await expect(start(page)).toBeDisabled();
  await expect(start(page)).toHaveCSS('cursor','not-allowed');
  for (const list of [page.getByLabel('Інструмент',{exact:true}), page.getByLabel('Таймфрейм свічок')]) {
    await expect(list).toHaveCSS('background-color','rgb(236, 242, 241)');
    await expect(list).toHaveCSS('color','rgb(82, 106, 112)');
    await expect(list).toHaveCSS('opacity','0.7');
    await expect(list).toHaveCSS('cursor','not-allowed');
  }
  await expect(page.getByLabel('Свічок до події')).toHaveCSS('cursor','not-allowed');
  await expect(verify(page)).toBeDisabled();
  await screenshot(page,'C3-loading');
  release();
  await expect(page.getByText('FX-даних ще немає. Імпортуйте хвилинні бари MT5 у розділі «Дані».',{exact:true})).toBeVisible();
  await expect(byName(page,'FX · валютні пари')).toHaveAttribute('aria-pressed','true');
  await screenshot(page,'C3-empty-catalog');
  await expect(byName(page,'Перейти на Crypto')).toBeVisible();
  await byName(page,'Оновити список даних').click();
  await expect(page.getByLabel('Інструмент',{exact:true})).toHaveValue('EURUSD');
  expect(catalogRequests).toBe(2);

  await page.route('**'+stream+'/fx-series', route => route.fulfill({json:wire({series:[]})}));
  await openForm(page);
  await byName(page,'Перейти на Crypto').click();
  await expect(page.getByLabel('Інструмент і версія даних',{exact:true})).toBeVisible();
});

test('C3 coverage refusal does not switch source; 429 keeps the capacity error', async ({page}) => {
  let busy = false;
  await shell(page);
  await page.route('**'+stream+'/preflight', route => busy
    ? route.fulfill({status:429,json:{error:{code:'capacity_busy'}}})
    : route.fulfill({json:refusal}));
  await openForm(page);
  await verify(page).click();
  await expect(page.getByText('Перевірка не пройдена: забагато пропусків')).toBeVisible();
  await expect(page.getByText(refusal.data.message,{exact:true})).toBeVisible();
  await expect(source(page)).toContainText('Тіки (Bid)');
  await expect(run(page)).toBeDisabled();
  await screenshot(page,'C3-coverage-refusal');
  await byName(page,'Змінити період').click();
  await expect(start(page)).toBeFocused();
  await byName(page,'Спробувати хвилинні бари MT5').click();
  await expect(source(page)).toContainText('Хвилинні бари MT5 (Bid)');
  busy = true;
  await verify(page).click();
  await expect(page.getByRole('alert')).toContainText(/зайнят|ліміт|забагато/i);
  await screenshot(page,'C3-capacity-busy');
});

test('C3 preserves connection and service errors while catalog fields stay disabled', async ({page}) => {
  await shell(page);
  let offline = false;
  await page.route('**'+stream+'/fx-series', route => offline
    ? route.abort('failed')
    : route.fulfill({status:409,json:{error:{code:'study_unavailable'}}}));
  await openForm(page);
  await expect(page.getByRole('alert')).toHaveText('Не вдалося завантажити список даних. Повторіть спробу.');
  await expect(verify(page)).toBeDisabled();
  await screenshot(page,'C3-service-unavailable');
  offline = true;
  await byName(page,'Повторити завантаження каталогу').click();
  await expect(page.getByRole('alert')).toContainText('Помилка з’єднання');
  await expect(page.getByLabel('Інструмент',{exact:true})).toBeDisabled();
  await screenshot(page,'C3-offline');
});

test('catalog revision, period and manual selection invalidate the preflight permit', async ({page}) => {
  let snapshot = options;
  await shell(page, () => snapshot);
  await page.route('**'+stream+'/preflight', route => {
    const {series_id,revision_id,manifest_sha256,start_us,end_us,timeframe_s} = route.request().postDataJSON();
    return route.fulfill({json:wire({...tickCheck.data,fx_evidence:{...tickCheck.data.fx_evidence,
      series_id,revision_id,manifest_sha256,start_us,end_us,timeframe_s}})});
  });
  await openForm(page);
  await verify(page).click();
  await expect(run(page)).toBeEnabled();
  await end(page).fill('2025-03-02T00:00');
  await expect(run(page)).toBeDisabled();
  await verify(page).click();
  await expect(run(page)).toBeEnabled();
  await page.getByText('Технічні деталі джерела',{exact:true}).click();
  await page.getByRole('radio',{name:/Тіки \(Bid\)/}).check();
  await expect(run(page)).toBeDisabled();
  await verify(page).click();
  await expect(run(page)).toBeEnabled();
  snapshot = [{...options[0],revision_id:'70000000-0000-4000-8000-000000000001'},...options.slice(1)];
  await byName(page,'Оновити список даних').click();
  await page.getByText('Технічні деталі джерела',{exact:true}).click();
  await expect(page.getByText(/ревізія 70000000/)).toBeVisible();
  await expect(run(page)).toBeDisabled();

  snapshot = options.slice(1);
  await openForm(page);
  await expect(page.getByText('Вибрані дані більше недоступні')).toBeVisible();
  await expect(source(page)).toContainText('Хвилинні бари MT5 (Bid)');
});

test('C3 separates busy Study preflight from the local import queue', async ({page}) => {
  await shell(page);
  await page.route('**'+stream+'/preflight', route =>
    route.fulfill({status:409,json:{error:{code:'job_busy'}}}));
  await page.route('**/api/v1/source-files', route => route.fulfill({json:{data:[{
    file_id:'10000000-0000-4000-8000-000000000001', name:'synthetic.csv', size:'42',
    sha256:'a'.repeat(64), schema_id:'synthetic-v1', market:'spot', feed:'raw',
    source_profile:'synthetic_fixture', date:'2025-01-01', validation_method:'synthetic',
  }]}}));
  await page.route('**/api/v1/imports', route =>
    route.fulfill({status:409,json:{error:{code:'job_busy'}}}));
  await openForm(page);
  await verify(page).click();
  await expect(page.getByRole('alert')).toHaveText('Сервер досліджень зайнятий. Повторіть перевірку пізніше.');
  await expect(run(page)).toBeDisabled();
  await screenshot(page,'C3-study-job-busy');
  await openChartData(page);
  await screenshot(page,'C6-data');
  await byName(page,'Імпортувати Spot raw').click();
  await expect(page.getByRole('region',{name:'Локальний імпорт'}).getByRole('alert')).toHaveText('Черга імпорту заповнена.');
});

test('C3 keeps the frozen launch when the server is busy and retries it unchanged', async ({page}) => {
  await shell(page, () => catalog.data.series);
  await page.route('**'+stream+'/preflight', route => route.fulfill({json:tickCheck}));
  const terminal = wire({mode:'native',job_id:'10000000-0000-4000-8000-000000000099',state:'succeeded',stage:'succeeded',
    created_us:tickRun.data.record.created_us,updated_us:tickRun.data.record.created_us,error_code:null,run_id:tickRun.data.record.id});
  const posted: {body: string; key: string | undefined}[] = [];
  await page.route('**'+stream+'/jobs', route => {
    posted.push({body:route.request().postData()!,key:route.request().headers()['idempotency-key']});
    return posted.length === 1 ? route.fulfill({status:409,json:{error:{code:'job_busy'}}})
      : route.fulfill({status:202,json:terminal});
  });
  await page.route('**'+stream+'/jobs/'+terminal.data.job_id, route => route.fulfill({json:terminal}));
  await openForm(page);
  await fillTickForm(page);
  await verify(page).click();
  await run(page).click();
  await expect(page.getByRole('alert')).toHaveText('Сервер досліджень зайнятий. Повторіть той самий запит пізніше.');
  await expect(page.getByText('Параметри збережено. Коли сервер звільниться, натисніть «Повторити той самий запит».')).toBeVisible();
  for (const gone of [/Черга імпорту/,/Невідомо, чи сервер прийняв/,/не зупиняють дослідження на сервері/]) {
    await expect(page.getByText(gone)).toHaveCount(0);
  }
  await expect(run(page)).toBeDisabled();
  await screenshot(page,'C3-study-start-busy');
  await byName(page,'Повторити той самий запит').click();
  await expect(page.locator('.research-hero')).toContainText('Дані: тіки (Bid)');
  expect(posted).toHaveLength(2);
  expect(posted[0].key).toBeTruthy();
  expect(posted[1]).toEqual(posted[0]);
});

test('two similar FVG runs differ in the history line at every supported width', async ({page}) => {
  const {record} = m1Run.data;
  const fvgRun = {...record.summary, timeframe_s:'900', rule:'bearish', start_us:tz('2025-01-13T00:00'), end_us:tz('2025-01-26T00:00'),
    horizons_us:['1800000000','7200000000']};
  const crypto = {...fvgRun, market:'crypto', symbol:'BTCUSDT', instrument_market:'usd_m_perpetual', series_family:null, rule:'bullish'};
  const eight = {...fvgRun, start_us:tz('2024-12-30T00:00'), horizons_us:Array.from({length:8},(_,i)=>String((i+1)*5_400_000_000))};
  const rows = [fvgRun, {...fvgRun, end_us:tz('2025-01-20T00:00')}, crypto, eight, null].map((summary,i)=>
    ({...record, id:`10000000-0000-4000-8000-00000000000${9-i}`, summary}));
  await shell(page, () => options, rows);
  await page.goto('/?view=research');
  const history = topHistory(page);
  const label = 'FX · EURUSD · 15 хв · хвилинні бари MT5';
  const lines = ['FVG Bearish · 13.01–25.01.2025 · через 30 хв, 2 год','FVG Bearish · 13.01–19.01.2025 · через 30 хв, 2 год',
    'FVG Bullish · 13.01–25.01.2025 · через 30 хв, 2 год'];
  for (const line of lines) await expect(history.getByText(line,{exact:true})).toBeVisible();
  for (const line of lines.slice(0,2)) {
    await expect(history.getByRole('link',{name:`Відкрити результат запуску ${label} · ${line}`,exact:true})).toHaveCount(1);
  }
  await expect(history.getByRole('link',{name:`Відкрити результат запуску Crypto · BTCUSDT Perpetual · 15 хв · ${lines[2]}`,exact:true})).toHaveCount(1);
  await expect(history.getByRole('link',{name:`Відкрити результат запуску ${rows[4].id}`,exact:true})).toHaveCount(1);
  await expect(history.locator('.research-history-parameters')).toHaveCount(4);
  for (const width of [1440, 1024, 800]) {
    await page.setViewportSize({width,height:900});
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect(await history.locator('.research-scroll').evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
    const summary = history.locator('tbody tr').first().locator('summary');
    expect(await summary.evaluate(el => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(0);
    await screenshot(page,`B2-history-${width}`);
  }
});

test('C4 pins the FX body and shows result, history and technical details', async ({page}) => {
  const record = m1Run.data.record;
  const summaries = [
    null,
    {...record.summary, series_family:'fx-ticks-bid-v1', timeframe_s:'3600'},
    {...record.summary, timeframe_s:'3600'},
    {...record.summary, market:'crypto', symbol:'BTCUSDT', instrument_market:'spot', timeframe_s:'300', series_family:null},
    {...record.summary, market:'crypto', symbol:'BTCUSDT', instrument_market:'usd_m_perpetual', timeframe_s:'300', series_family:null},
  ];
  // Newest first; one shared microsecond is ordered by id.
  const rows = summaries.map((summary,i)=>({...record,id:`10000000-0000-4000-8000-00000000000${9-i}`,summary}));
  await shell(page, () => catalog.data.series, [record, ...rows]);
  const checked: string[] = [], posted: string[] = [];
  await page.route('**'+stream+'/preflight', route => {
    checked.push(route.request().postData()!);
    return route.fulfill({json:tickCheck});
  });
  const terminal = wire({mode:'native',job_id:'10000000-0000-4000-8000-000000000099',state:'succeeded',stage:'succeeded',
    created_us:record.created_us,updated_us:record.created_us,error_code:null,run_id:tickRun.data.record.id});
  await page.route('**'+stream+'/jobs', route => {
    posted.push(route.request().postData()!);
    return route.fulfill({status:202,json:terminal});
  });
  await page.route('**'+stream+'/jobs/'+terminal.data.job_id, route => route.fulfill({json:terminal}));
  await openForm(page);
  const history = topHistory(page);
  for (const label of ['Історичні дані','FX · EURUSD · 1 год · тіки','FX · EURUSD · 1 год · хвилинні бари MT5',
    'Crypto · BTCUSDT Spot · 5 хв','Crypto · BTCUSDT Perpetual · 5 хв']) {
    await expect(history.getByText(label,{exact:true})).toBeVisible();
  }
  await expect(history.locator('strong').getByText('FX · EURUSD · 1 год · тіки',{exact:true})).toBeVisible();
  await expect(history.getByText('Точні дані',{exact:true}).first()).toHaveCSS('font-size','12px');
  await expect(history.locator('.research-availability')).toHaveCount(0);
  await expect(history.locator('.research-scroll')).toHaveCSS('margin-top','8px');
  const historyRow = history.locator('tbody tr').first();
  const open = historyRow.getByRole('link'), exact = historyRow.locator('summary');
  // Two lines of parameters, and a second label line in the narrower column.
  for (const [width, height] of [[1440, 110], [1024, 130]]) {
    await page.setViewportSize({width,height:900});
    const [link, summary, line] = await Promise.all([open.boundingBox(), exact.boundingBox(), historyRow.boundingBox()]);
    expect(Math.abs(link!.y - summary!.y)).toBeLessThan(1);
    expect(line!.height).toBeLessThan(height);
    await exact.click();
    const details = historyRow.locator('details');
    const [open_, cell] = await Promise.all([details.boundingBox(), historyRow.locator('.research-history-actions').boundingBox()]);
    expect(Math.abs(open_!.width - cell!.width)).toBeLessThan(1);
    // Opening may rewrap the lines above, so both boxes are read in the opened state.
    const [copy, action] = await Promise.all([details.locator('.research-copy').first().boundingBox(), open.boundingBox()]);
    expect(copy!.y).toBeGreaterThanOrEqual(action!.y + action!.height);
    expect(Math.abs(copy!.width - cell!.width)).toBeLessThan(1);
    expect(await details.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
    expect(await history.locator('.research-scroll').evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
    await exact.click();
  }
  await page.setViewportSize({width:1440,height:900});
  withoutIdentifiers(await visibleResearchText(page));
  await screenshot(page,'C4-B-history');
  await fillTickForm(page);
  await verify(page).click();
  await expect(run(page)).toBeEnabled();
  await run(page).click();
  await expect(page.locator('.research-hero')).toContainText('Дані: тіки (Bid)');
  await expect(page.locator('.research-hero')).not.toContainText(/Binance|Spot|Perpetual|Історичні криптодані/);
  expect(checked).toHaveLength(1);
  expect(posted).toHaveLength(1);
  const submitted = JSON.parse(posted[0]);
  expect(submitted.quality_sha256).toBe(tickCheck.data.quality_sha256);
  delete submitted.quality_sha256;
  expect(JSON.stringify(submitted)).toBe(checked[0]);
  expect(submitted).toMatchObject({series_id:ticks.series_id,revision_id:ticks.revision_id,
    manifest_sha256:ticks.manifest_sha256,series_family:ticks.series_family});
  expect(submitted).not.toHaveProperty('required_features');
  withoutIdentifiers(await visibleResearchText(page));

  await page.goto('/?view=research&run_format=streamed&run='+record.id);
  await expect(page.locator('.research-hero')).toContainText('Дані: хвилинні бари MT5 (Bid)');
  await expect(page.getByText(/Неповні дані: 1 з 120 барів виключено/)).toHaveCSS('color','rgb(121, 69, 25)');
  await expect(page.getByText('Дослідницький режим')).toBeVisible();
  // This run asked for no comparison points, so the empty group is not listed anywhere.
  expect(m1Run.data.protocol.controls_us).toEqual([]);
  const panel = page.getByRole('tabpanel',{name:'Статистика'});
  await expect(panel).not.toContainText('Задані точки');
  await expect(panel.locator('tbody tr')).toHaveCount(m1Stats.data.cells.filter(cell => cell.cohort !== 'control').length);
  await panel.getByText('Чому не оцінено',{exact:true}).click();
  await expect(panel).not.toContainText(/μs|кластер|ензур/i);
  await screenshot(page,'C4-A-result');
  await byName(page,'Дані запуску').click();
  const details = page.getByRole('dialog',{name:'Дані запуску'});
  await expect(details.getByRole('link')).toHaveCount(0);
  const shown = await details.locator('.research-copy code').first().textContent();
  const shownUrl = new URL(shown!);
  expect(shownUrl.origin).toBe(new URL(page.url()).origin);
  expect(shownUrl.searchParams.get('run')).toBe(record.id);
  expect(shownUrl.searchParams.get('run_format')).toBe('streamed');
  await page.context().grantPermissions(['clipboard-read','clipboard-write']);
  await details.getByRole('button',{name:'Копіювати Посилання на результат'}).click();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(shown);
  await expect(details.getByText('Максимальна затримка входу',{exact:true})).toBeVisible();
  await expect(details.getByText('0 с',{exact:true})).toBeVisible();
  await expect(details.getByText('Перетин спостережень',{exact:true})).toBeVisible();
  await expect(details.getByText('Дозволено',{exact:true})).toBeVisible();
  await expect(details.getByText('Виключені бари',{exact:true})).toBeHidden();
  expect(await details.textContent()).not.toMatch(/2460000000|41\s*хв/);
  await screenshot(page,'C4-run-summary');
  await page.getByText('Технічні деталі',{exact:true}).click();
  await expect(page.getByText('Виключені бари',{exact:true})).toBeVisible();
  await expect(page.getByText(/MetaQuotes-Demo/)).toBeVisible();
  expect(await page.getByRole('dialog').textContent()).not.toMatch(/2460000000|41\s*хв/);
  // The copyable result address is the only identifier shown outside technical details.
  withoutIdentifiers((await visibleResearchText(page)).replace(shown!,''));
  await screenshot(page,'C4-V-run-details');
});

const finishedJob = (job_id: string, state = 'succeeded') => wire({mode:'native',job_id,state,stage:state,
  created_us:tickRun.data.record.created_us,updated_us:tickRun.data.record.created_us,error_code:null,
  run_id:state==='succeeded'?tickRun.data.record.id:null});
// Real sessionStorage and React state; only the HTTP answers are recorded.
async function launchable(page: Page, state: () => string = () => 'succeeded') {
  await shell(page, () => catalog.data.series);
  await page.route('**'+stream+'/preflight', route => route.fulfill({json:tickCheck}));
  const posted: string[] = [];
  const jobId = (n: number) => `10000000-0000-4000-8000-0000000000${90+n}`;
  await page.route('**'+stream+'/jobs', route => {
    posted.push(route.request().headers()['idempotency-key']);
    return route.fulfill({status:202,json:finishedJob(jobId(posted.length),state())});
  });
  await page.route('**'+stream+'/jobs/*', route =>
    route.fulfill({json:finishedJob(new URL(route.request().url()).pathname.split('/').at(-1)!,state())}));
  return {posted, jobId};
}
const hero = (page: Page) => page.locator('.research-hero');
const jobCard = (page: Page) => page.getByRole('article',{name:'Стан запуску'});
const historyRead = (page: Page) => expect(topHistory(page).getByText('Збережених досліджень ще немає.')).toBeVisible();

test('a new attempt follows a finished FX launch without reloading the page', async ({page}) => {
  const {posted} = await launchable(page);
  let loads = 0;
  page.on('load', () => loads++);
  await openForm(page);
  await fillTickForm(page);
  for (const attempt of [1, 2]) {
    await verify(page).click();
    await run(page).click();
    await expect(hero(page)).toContainText('Дані: тіки (Bid)');
    expect(posted).toHaveLength(attempt);
    await byName(page,'← До історії').click();
    await expect(jobCard(page)).toContainText('Результат збережено');
    await byName(page,'Нова спроба').click();
    await expect(jobCard(page)).toHaveCount(0);
    await expect(page.getByRole('alert')).toHaveCount(0);
    await expect(verify(page)).toBeEnabled();
  }
  await screenshot(page,'A1-form-after-new-attempt');
  expect(new Set(posted).size).toBe(2);
  expect(loads).toBe(1);
});

test('a reload restores whole hours as hours and other horizons as minutes', async ({page}) => {
  const {posted} = await launchable(page, () => 'running');
  await openForm(page);
  await fillTickForm(page);
  const horizons = page.getByLabel('Час оцінки (год, через кому)');
  await horizons.fill('30 хв, 1, 1.5');
  await verify(page).click();
  await run(page).click();
  await expect(jobCard(page)).toContainText('Дослідження триває');
  expect(posted).toHaveLength(1);
  await openForm(page);
  await expect(horizons).toHaveValue('30 хв, 1, 90 хв');
});

test('a rejected FX launch returns to the form without reloading the page', async ({page}) => {
  await launchable(page);
  await page.route('**'+stream+'/jobs', route =>
    route.fulfill({status:409,json:{error:{code:'study_unavailable'}}}));
  await openForm(page);
  await fillTickForm(page);
  await verify(page).click();
  await run(page).click();
  await byName(page,'Повернутися до форми').click();
  await expect(byName(page,'Повторити той самий запит')).toHaveCount(0);
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(verify(page)).toBeEnabled();
});

test('a reload keeps the finished launch as a card and opens only an awaited or linked result', async ({page}) => {
  let state = 'succeeded';
  const {jobId} = await launchable(page, () => state);
  await openForm(page);
  await fillTickForm(page);
  await verify(page).click();
  await run(page).click();
  await expect(hero(page)).toBeVisible();

  await page.goto('/?view=research');
  await expect(jobCard(page)).toContainText('Результат збережено');
  await historyRead(page);
  await expect(hero(page)).toHaveCount(0);
  await byName(page,'Оновити стан').click();
  await expect(byName(page,'Оновити стан')).toBeEnabled();
  await expect(hero(page)).toHaveCount(0);
  await byName(page,'Відкрити результат').click();
  await expect(hero(page)).toBeVisible();

  // Unfinished at load: this page waits for the end, so the result opens.
  state = 'running';
  await page.goto('/?view=research');
  await expect(jobCard(page)).toContainText('Дослідження триває');
  state = 'succeeded';
  await expect(hero(page)).toBeVisible();

  await page.goto('/?view=research&job_format=streamed&job='+jobId(1));
  await expect(hero(page)).toBeVisible();
});

const horizonField = (page: Page) => page.getByLabel(/^Час оцінки/);
test('SF-1 stops a period with too many candles and offers both ways out', async ({page}) => {
  const long = cover('2024-01-01T00:00','2026-01-01T00:00');
  await shell(page, () => [{...m1, coverage:long}]);
  let checks = 0;
  await page.route('**'+stream+'/preflight', route => { checks++; return route.fulfill({json:refusal}); });
  await openForm(page);
  const timeframe = page.getByLabel('Таймфрейм свічок');
  await start(page).fill('2025-01-01T00:00');
  await end(page).fill('2026-01-01T00:00');
  await timeframe.selectOption('60');
  await expect(page.getByRole('alert')).toContainText('Забагато свічок для таймфрейму 1 хв');
  await expect(page.getByRole('alert')).toContainText(/525\s600 свічок, дослідження приймає до 20\s480\. Скоротіть період до 14 днів або виберіть таймфрейм 1 год\./);
  await expect(timeframe).toHaveAttribute('aria-invalid','true');
  await expect(timeframe).toHaveCSS('box-shadow','rgb(170, 38, 56) 0px 0px 0px 1px');
  await expect(verify(page)).toBeDisabled();
  await screenshot(page,'S1-SF1');
  await byName(page,'Вибрати 1 год').click();
  await expect(timeframe).toHaveValue('3600');
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(verify(page)).toBeEnabled();
  await timeframe.selectOption('60');
  await byName(page,'Скоротити до 14 днів').click();
  await expect(end(page)).toHaveValue('2025-01-15T00:00');
  await expect(verify(page)).toBeEnabled();

  await timeframe.selectOption('3600');
  await start(page).fill('2024-01-01T00:00');
  await end(page).fill('2025-02-05T00:00');
  await expect(page.getByRole('alert')).toContainText('Дослідження FX приймає до 400 днів.');
  await expect(end(page)).toHaveAttribute('aria-invalid','true');
  await byName(page,'Скоротити до 400 днів').click();
  await expect(end(page)).toHaveValue('2025-02-04T00:00');
  await expect(verify(page)).toBeEnabled();
  expect(checks).toBe(0);
});

test('the reserved year is explained in the form and never sent', async ({page}) => {
  await shell(page, () => [{...m1, coverage:cover('2025-06-01T00:00','2026-07-01T00:00')}]);
  let checks = 0;
  await page.route('**'+stream+'/preflight', route => { checks++; return route.fulfill({json:refusal}); });
  await openForm(page);
  await expect(end(page)).toHaveValue('2025-12-29T00:00');
  await expect(page.getByText(/Дані EURUSD є з 01\.06\.2025 до 31\.12\.2025 \(UTC\)\. 2026 рік відкладено/)).toBeVisible();
  await end(page).fill('2026-01-01T01:00');
  await expect(page.getByRole('alert')).toContainText('Період зачіпає 2026 рік');
  await expect(page.getByRole('alert')).toContainText('2026 рік відкладено для фінальної перевірки. Виберіть кінець не пізніше 31.12.2025.');
  await expect(end(page)).toHaveAttribute('aria-invalid','true');
  await expect(verify(page)).toBeDisabled();
  await screenshot(page,'H1-reserved');
  await byName(page,'Поставити 31.12.2025').click();
  await expect(end(page)).toHaveValue('2026-01-01T00:00');
  await expect(page.getByRole('alert')).toHaveCount(0);
  await expect(verify(page)).toBeEnabled();
  await start(page).fill('2026-02-01T00:00');
  await end(page).fill('2026-03-01T00:00');
  await byName(page,'Поставити 31.12.2025').click();
  await expect(end(page)).toHaveValue('2025-12-29T00:00');
  expect(checks).toBe(0);
});

test('SF-2 and SF-3 name the wrong period and evaluation time in FX and Crypto', async ({page}) => {
  await shell(page);
  await openForm(page);
  await start(page).fill('2025-02-01T00:00');
  await end(page).fill('2025-01-06T00:00');
  await expect(page.getByRole('alert')).toContainText('Кінець раніше за початок');
  await expect(page.getByText('Період поза даними')).toHaveCount(0);
  await expect(end(page)).toHaveAttribute('aria-invalid','true');
  await expect(start(page)).toHaveAttribute('aria-invalid','false');
  await screenshot(page,'S1-SF2');
  await end(page).fill('2025-02-01T00:00');
  await expect(page.getByRole('alert')).toContainText('Початок і кінець збігаються');
  await end(page).fill('2025-02-08T00:00');
  await expect(page.getByRole('alert')).toHaveCount(0);
  for (const [value, text] of [['','Вкажіть хоча б один час оцінки, наприклад 1, 4.'],
    ['4, 1','Розташуйте часи за зростанням, без повторів.'],
    ['1, abc','«abc» — не час. Введіть число годин або додайте «хв»: 1, 4 або 30 хв.']]) {
    await horizonField(page).fill(value);
    await expect(page.getByText(text,{exact:true})).toBeVisible();
    await expect(horizonField(page)).toHaveAttribute('aria-invalid','true');
    await expect(horizonField(page)).toHaveAccessibleDescription(text);
    await expect(verify(page)).toBeDisabled();
  }
  await screenshot(page,'S1-SF3');
  await horizonField(page).fill('1, 4');
  await expect(verify(page)).toBeEnabled();

  await byName(page,'Crypto').click();
  await end(page).fill('2025-01-01T00:00');
  await expect(page.locator('.study-alert')).toContainText('Початок і кінець збігаються');
  await end(page).fill('2025-01-20T00:00');
  await expect(page.locator('.study-alert')).toContainText('Забагато свічок для таймфрейму 1 хв');
  await horizonField(page).fill('30 хв');
  await expect(page.getByText('«30 хв» — не час. Введіть число хвилин: 5, 15.',{exact:true})).toBeVisible();
});

test('SF-4 history keeps the seconds of a whole minute', async ({page}) => {
  const rows = ['2026-12-22T12:26:42','2026-12-22T12:26:00'].map((time,i)=>
    ({...m1Run.data.record, id:`10000000-0000-4000-8000-00000000000${9-i}`, created_us:tz(time)}));
  await shell(page, () => options, rows);
  await page.goto('/?view=research');
  for (const time of ['22.12.2026, 12:26:42','22.12.2026, 12:26:00']) await expect(topHistory(page).getByText(time,{exact:true})).toBeVisible();
  await screenshot(page,'S1-SF4');
});
