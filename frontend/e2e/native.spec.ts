import { expect, test } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { readabilityEvidence } from './readabilityEvidence';
import { emptyMt5Card } from './mt5Import';
import { openChartData } from './menu';
const fixture = JSON.parse(readFileSync(resolve('src/api/native.fixture.json'), 'utf8'));
const catalog = JSON.parse(readFileSync(resolve('e2e/native-catalog.fixture.json'), 'utf8'));
const syncFixture = JSON.parse(readFileSync(resolve('src/api/sync.fixture.json'), 'utf8'));

test('native metadata selection, pages, old pin and unavailable states', async ({ page }) => {
  // Extend an actual captured manifest with valid synthetic refs; keys and hashes are deterministic.
  const scaled = structuredClone(fixture.datasets.data.items[0]);
  const firstPartition = Object.values(scaled.manifest.partitions)[0] as any;
  const firstSource = Object.values(scaled.manifest.sources)[0] as any;
  scaled.manifest.partitions = {}; scaled.manifest.sources = {};
  for (let n=1;n<=24;n++) {
    const day=`2025-01-${String(n).padStart(2,'0')}`, h=n.toString(16).padStart(64,'0');
    scaled.manifest.partitions[day]={...firstPartition,path:`revision-${scaled.manifest.revision_id}/${day}.parquet`,sha256:h,semantic_sha256:h};
    scaled.manifest.sources[h]={...firstSource,period:day,sha256:h};
  }
  const itemsFixture=structuredClone(fixture.datasets.data.items); itemsFixture[0]=scaled;
  let pinUnavailable = false;
  let missingRevision = '';
  let storeState = 'metadata_readable';
  let empty = false;
  let datasetReads = 0;
  let releaseOld: (() => void) | undefined;
  let oldStarted: (() => void) | undefined;
  const oldRequested = new Promise<void>(resolve => { oldStarted = resolve; });
  const oldGate = new Promise<void>(resolve => { releaseOld = resolve; });
  let delayOld = false;
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url()), path = url.pathname;
    const json = (value: unknown, status = 200) => route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(value) });
    if (path === '/api/v1/health') return json({status:'ok'});
    if (path === '/api/v2/sync/config') return json(syncFixture.unconfigured);
    if (path === '/api/v1/session') return json({data:{csrf_token:'x'.repeat(32),mode:'historical_research'}});
    if (path === '/api/v2/instruments') return json(catalog);
    if (path === '/api/v2/datasets') return json({data:[],meta:{request_id:fixture.status.meta.request_id,contract_version:'v2',truncated:false,availability:'unavailable',reason:'no_imported_datasets'}});
    if (path === '/api/v1/source-files') return json({data:[],meta:{}});
    if (path === '/api/v2/native/status') return json({...fixture.status,data:{state:storeState,reason:'fixture'}});
    if (path === '/api/v2/native/datasets') {
      datasetReads++;
      const all=empty?[]:itemsFixture, after=url.searchParams.get('after')||'', items=all.filter((d:any)=>d.manifest.series_id>after).slice(0,5);
      return json({...fixture.datasets,data:{items,next_after:items.length===5?items[4].manifest.series_id:null}});
    }
    if (path === '/api/v2/native/pins') return json(empty?{...fixture.pins,data:{items:[],next_after:null}}:fixture.pins);
    if (path.startsWith('/api/v2/native/pins/')) return pinUnavailable ? json({error:{code:'revision_unavailable'}},410) : json(fixture.pin);
    if (path.includes('/api/v2/native/datasets/')) {
      const revision=path.split('/').at(-1), item=itemsFixture.find((d:any)=>d.manifest.revision_id===revision&&revision!==missingRevision);
      if(delayOld && revision===fixture.datasets.data.items[0].manifest.revision_id){oldStarted?.(); await oldGate;}
      return item?json({...fixture.datasets,data:item}):json({error:{code:'revision_unavailable'}},410);
    }
    const mt5 = emptyMt5Card(path); if (mt5) return json(mt5);
    return route.continue();
  });
  await openChartData(page, '/?view=data');
  const table = page.getByRole('table');
  const series = table.locator('tbody').getByRole('button');
  const filter = page.getByRole('combobox',{name:'Ринок на цій сторінці'});
  await expect(page.getByRole('heading',{name:'Історичні серії'})).toBeVisible();
  await expect(series).toHaveCount(5);
  const initialReads = datasetReads;
  await filter.selectOption('usd_m_perpetual');
  await expect(series).toHaveCount(itemsFixture.slice(0,5).filter((d:any)=>d.manifest.identity.instrument.market==='usd_m_perpetual').length);
  expect(datasetReads).toBe(initialReads);
  await filter.selectOption('all');
  await expect(page.getByRole('heading',{name:'Дані для графіків',exact:true})).toBeVisible();
  await expect(page.getByText('Дані для FX-досліджень вибирають у розділі «Події». Тут — дані для графіків і Crypto.',{exact:true})).toBeVisible();
  await expect(page.locator('.data-hub')).not.toContainText(/Inspector|Forex|попереднє сховище/);
  await expect(page.getByText('Серій для графіків немає. Імпортуйте зареєстроване джерело.')).toBeVisible();
  await page.getByText('Каталог інструментів · доступність для графіків').click();
  await expect(page.getByText(/ETHUSDT · spot · Серію для графіків ще не імпортовано/)).toBeVisible();
  await expect(page.getByText('Готових datasets немає.',{exact:false})).toHaveCount(0);
  await page.getByText('Каталог інструментів · доступність для графіків').click();
  await page.getByRole('button',{name:'Наступні серії'}).click();
  await expect(series).toHaveCount(1);
  await page.getByRole('button',{name:'Перша сторінка'}).click();
  await expect(series).toHaveCount(5);
  await series.first().press('Enter');
  await expect(series.first()).toHaveAttribute('aria-pressed','true');
  const detail=page.getByRole('region',{name:'Деталі версії історичної серії'});
  await expect(detail).toContainText('Покриття невідоме');
  await expect(detail).toContainText('цілісність не перевірено');
  await expect(table.getByRole('columnheader',{name:'Для досліджень'})).toBeVisible();
  await expect(table.getByRole('columnheader',{name:'Для графіків'})).toBeVisible();
  await expect(detail).toContainText(scaled.manifest.revision_id);
  await expect(detail.getByTestId('native-partition')).toHaveCount(0); await expect(detail.getByTestId('native-source')).toHaveCount(0);
  const evidence=process.env.LIQVA_UI_R03_EVIDENCE;
  const remediationEvidence=process.env.LIQVA_UI_R03_FIX_EVIDENCE;
  const hubEvidence=process.env.LIQVA_UX_V2_02_EVIDENCE;
  if(hubEvidence) mkdirSync(hubEvidence,{recursive:true});
  for(const width of [1440,1024]){
    await page.setViewportSize({width,height:1000});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    expect(await table.locator('th, td').evaluateAll(cells=>cells.every(cell=>cell.scrollWidth<=cell.clientWidth+1))).toBe(true);
    if(hubEvidence) await page.screenshot({path:resolve(hubEvidence,`data-hub-${width}.png`),fullPage:true});
  }
  if(evidence){ mkdirSync(evidence,{recursive:true}); for(const width of [1440,1280,1024]){await page.setViewportSize({width,height:900}); await page.screenshot({path:resolve(evidence,`native-details-${width}.png`),fullPage:true}); expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);} }
  if(remediationEvidence){mkdirSync(remediationEvidence,{recursive:true});for(const width of [1440,1280,1024]){await page.setViewportSize({width,height:900});await page.screenshot({path:resolve(remediationEvidence,`native-list-${width}.png`),fullPage:true});expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);}}
  await detail.locator('summary').focus(); await page.keyboard.press('Enter');
  await expect(detail.getByTestId('native-partition')).toHaveCount(10); await expect(detail.getByTestId('native-source')).toHaveCount(10);
  await detail.getByRole('button',{name:'Наступні partitions'}).click(); await detail.getByRole('button',{name:'Наступні джерела'}).click();
  await expect(detail.getByTestId('native-partition').first()).toContainText('2025-01-11');
  const exact='b'.padStart(64,'0'); await expect(detail.getByTestId('native-partition').first().locator('code').first()).toHaveText(exact);
  await expect(detail.getByTestId('native-source').first().locator('code')).toHaveText(exact);
  await page.context().grantPermissions(['clipboard-read','clipboard-write']);
  await detail.getByRole('button',{name:'Копіювати Revision ID',exact:true}).click();
  await expect.poll(()=>page.evaluate(()=>navigator.clipboard.readText())).toBe(scaled.manifest.revision_id);
  await detail.getByRole('button',{name:'Копіювати SHA256 2025-01-11',exact:true}).click();
  await expect.poll(()=>page.evaluate(()=>navigator.clipboard.readText())).toBe(exact);
  if(remediationEvidence){for(const width of [1440,1280,1024]){await page.setViewportSize({width,height:900}); expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);await page.screenshot({path:resolve(remediationEvidence,`native-disclosure-${width}.png`),fullPage:true});}}
  await page.getByText('Збережені версії (pins)',{exact:true}).click();
  await page.getByRole('button',{name:'Деталі pin'}).click();
  await expect(detail).toContainText('Зафіксована ревізія pin');
  await detail.locator('summary').click(); await expect(detail).toContainText(fixture.pin.data.pin.revision_id);
  if(evidence){for(const width of [1440,1280,1024]){await page.setViewportSize({width,height:900});await page.screenshot({path:resolve(evidence,`native-pin-${width}.png`),fullPage:true});}}
  pinUnavailable=true; await page.getByRole('button',{name:'Деталі pin'}).click();
  await expect(page.getByRole('alert')).toContainText('Іншу ревізію не підставлено');
  await expect(detail).toHaveCount(0);
  if(evidence){for(const width of [1440,1280,1024]){await page.setViewportSize({width,height:900});await page.screenshot({path:resolve(evidence,`native-unavailable-${width}.png`),fullPage:true});}}
  delayOld=true;
  try {
    await series.first().click(); await oldRequested;
    await series.nth(1).click();
    await expect(detail).toContainText(itemsFixture[1].manifest.revision_id);
  } finally { releaseOld?.(); }
  await expect(detail).toContainText(itemsFixture[1].manifest.revision_id);
  const refresh=page.getByRole('button',{name:'Оновити список',exact:true});
  missingRevision=itemsFixture[1].manifest.revision_id;
  await refresh.click();
  await expect(page.getByRole('alert')).toContainText('Іншу ревізію не підставлено');
  await expect(detail).toHaveCount(0);
  missingRevision='';
  for(const [state, message] of [['unconfigured','Локальне сховище історичних даних не налаштовано'],['unavailable','Локальне сховище історичних даних зараз недоступне'],['corrupt','Опис історичних серій у сховищі пошкоджено']]) {
    storeState=state; await refresh.click(); await expect(page.getByText(message)).toBeVisible();
    if (state === 'unavailable') await readabilityEvidence(page, 'data-store-unavailable');
  }
  storeState='metadata_readable';empty=true; await refresh.click();
  await expect(page.getByText('На цій сторінці немає історичних серій.')).toBeVisible();
  await expect(page.getByText('Збережених pins немає.')).toBeVisible();
  await refresh.focus(); await expect(refresh).toBeFocused();
});
