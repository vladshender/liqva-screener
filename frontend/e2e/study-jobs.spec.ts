import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

// Actual saved synthetic backend payload captured by scripts/research_ui_fixture.py.
// HTTP mocks are test-only. No production fixture registration or research job execution.
const fixture = JSON.parse(readFileSync(resolve('src/api/research.fixture.json'), 'utf8'));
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
      artifact_manifest_sha256: hash, artifact_content_sha256: hash},
    ...proof, algorithm, numeric_profile, interpretation: 'descriptive-price-return', availability: 'latest-final-not-point-in-time',
    executor: 'built-in-native-streamed-study-executor-v1', quality_scope: 'published-source-complete', prepared_bars_sha256: hash,
    protocol: {...protocol, controls_us: body.controls_us, range: {start_us: body.start_us, end_us: body.end_us}}, outcome_count: 0, summaries};
}

const statisticsFor = (detail: ReturnType<typeof resultFor>) => wire({
  record: detail.record, profile: 'streamed-study-descriptive-v1', outcome_count: 0, comparisons: [],
  cells: detail.summaries.map(({mean_denominator, censored_reasons, ...s}) => ({...s,
    positive: {count: 0, share: null}, negative: {count: 0, share: null}, zero: {count: 0, share: null},
    minimum_return: null, p25_return: null, median_return: null, p75_return: null, maximum_return: null})),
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
  let eligible=false,state='running',posts:any[]=[],preflights=0;
  const job=()=>({... (state==='cancel_requested'?stages.cancel_response.data:stages.running_response.data),job_id:jobId,mode:'native',state,stage:state,error_code:state==='interrupted'?'process_interrupted':null,run_id:state==='succeeded'?fixture.child.data.record.id:null});
  await page.route('**/api/v2/native/datasets?**',route=>route.fulfill({json:{...native.datasets,data:{items:native.datasets.data.items.slice(0,1),next_after:null}}}));
  await page.route('**'+stream+'/preflight',route=>{preflights++;return route.fulfill({json:admitted(eligible)});});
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
  await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[0].manifest.revision_id);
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
  await page.reload();expect(posts).toHaveLength(1);await page.getByRole('button',{name:'Повторити той самий запит'}).click();
  await expect(page.getByRole('article',{name:'Study job'})).toContainText('Дослідження триває');expect(posts[1]).toEqual(posts[0]);expect(posts[0].body.quality_sha256).toBe(hash);
  await page.getByRole('navigation').getByRole('button',{name:'Дані',exact:true}).click();await page.getByRole('navigation').getByRole('button',{name:'Дослідження',exact:true}).click();
  await expect(page.getByRole('button',{name:'Скасувати дослідження'})).toBeEnabled();
  if(evidence)await page.screenshot({path:resolve(evidence,'job-active.png'),fullPage:true});
  await page.getByRole('button',{name:'Скасувати дослідження'}).click();await expect(page.getByRole('article',{name:'Study job'})).toContainText('Скасування запитано');
  state='committing';await expect(page.getByRole('button',{name:'Оновити стан'})).toBeEnabled();await page.getByRole('button',{name:'Оновити стан'}).click();await expect(page.getByRole('article',{name:'Study job'})).toContainText('Збереження результату');
  await expect(page.getByRole('button',{name:'Скасувати дослідження'})).toBeDisabled();
  state='succeeded';await expect(page.getByRole('button',{name:'Оновити стан'})).toBeEnabled();await page.getByRole('button',{name:'Оновити стан'}).click();await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', fixture.child.data.record.id);
  await expect(page.getByRole('table')).toContainText('Недоступно');
  expect(pageRequests).toBe(0);
  await page.getByRole('tab',{name:/Спостереження/}).click();
  await expect(page.getByRole('alert')).toContainText('недоступний чи пошкоджений');
  await page.getByRole('button',{name:'Повторити запит'}).click();
  await expect(page.getByText('0 записів')).toBeVisible();
  expect(pageRequests).toBe(2);
  if(evidence)await page.screenshot({path:resolve(evidence,'job-result.png'),fullPage:true});
  expect(posts).toHaveLength(2);expect(preflights).toBe(3);
  await page.getByRole('button',{name:'← До історії'}).click();
  await page.getByRole('button',{name:'Нова спроба з новим ключем'}).click();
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
  await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[0].manifest.revision_id);
  await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  await page.getByRole('button',{name:'Запустити дослідження',exact:true}).click();
}
for(const code of ['study_unavailable','revision_conflict'])test(`definitive ${code}: explicit editable recovery after reload and fresh preflight`,async({page})=>{
  const posts:any[]=[];
  await rejectedSetup(page,async route=>{posts.push({body:route.request().postDataJSON(),key:route.request().headers()['idempotency-key']});await route.fulfill({status:409,json:{error:{code}}});});
  const back=page.getByRole('button',{name:'Повернутися до форми',exact:true});
  await expect(back).toBeEnabled();await page.reload();await expect(back).toHaveCount(0);expect(posts).toHaveLength(1);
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
  await expect(page.getByRole('alert').filter({hasText:'Не вдалося очистити rejected intent'})).toBeVisible();
  expect(await page.evaluate(()=>sessionStorage.getItem('liqva.study-intent.v1'))).toBe(saved);expect(posts).toBe(1);
});

test('late preflight cannot authorize changed form; storage failure and corrupt intent block POST',async({page})=>{
  await mockShell(page);let release!:()=>void,requested!:()=>void;const gate=new Promise<void>(r=>release=r),request=new Promise<void>(r=>requested=r);let posts=0;
  await page.route('**/api/v2/native/datasets?**',route=>route.fulfill({json:{...native.datasets,data:{items:native.datasets.data.items.slice(0,1),next_after:null}}}));
  await page.route('**'+stream+'/preflight',async route=>{requested();await gate;await route.fulfill({json:admitted()});});
  await page.route('**'+stream+'/jobs',route=>{posts++;return route.abort();});
  await page.goto('/?view=research');await page.getByRole('button',{name:'Налаштувати дослідження',exact:true}).click();await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(native.datasets.data.items[0].manifest.revision_id);
  await page.getByRole('button',{name:'Перевірити дані'}).click();await request;await page.getByLabel('Свічок до події',{exact:true}).fill('3');release();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeDisabled();
  await page.getByRole('button',{name:'Перевірити дані'}).click();await expect(page.getByRole('button',{name:'Запустити дослідження',exact:true})).toBeEnabled();
  await page.evaluate(()=>{Storage.prototype.setItem=()=>{throw Error('quota');};});await page.getByRole('button',{name:'Запустити дослідження',exact:true}).click();await expect(page.getByRole('alert').filter({hasText:'Browser intent'})).toBeVisible();expect(posts).toBe(0);
  await page.evaluate(()=>{sessionStorage.clear();});
});

test('known job deep link interrupted/missing/session and corrupt storage never POST',async({page})=>{
  await mockShell(page);let mode='interrupted',posts=0;
  await page.route('**'+base+'/jobs',route=>{posts++;return route.abort();});
  await page.route('**'+base+'/jobs/'+jobId,route=>route.fulfill(mode==='interrupted'?{json:{meta:fixture.availability.meta,data:{job_id:jobId,state:'interrupted',stage:'interrupted',created_us:'1735689600000000',updated_us:'1735689600000000',error_code:'process_interrupted',run_id:null}}}:{status:mode==='session_required'?401:404,json:{error:{code:mode}}}));
  await page.goto('/?view=research&job='+jobId);await expect(page.getByRole('article',{name:'Study job'})).toContainText('Дослідження перервано');
  mode='not_found';await page.reload();await expect(page.getByRole('alert').first()).toContainText('not_found');
  mode='session_required';await page.reload();await expect(page.getByRole('heading',{name:'Потрібна локальна сесія'})).toBeVisible();
  await page.evaluate(()=>sessionStorage.setItem('liqva.study-intent.v1','{broken'));
  await page.goto('/?view=research');await expect(page.getByRole('alert')).toContainText('Пошкоджений browser intent');expect(posts).toBe(0);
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
    runs: [first.record, second.record].sort((a, b) => a.id.localeCompare(b.id)), next_after: null,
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
    await expect(page.getByRole('alert')).toContainText('артефакт недоступний');
    await page.getByRole('button', {name: 'Повторити запит'}).click();
    await expect(page.getByText('Немає оцінених змін ціни.')).toBeVisible();
    await expect(page.getByRole('cell', {name: 'Недоступно', exact: true}).first()).toBeVisible();
    await expect(page.getByText('Порівняння з контрольними точками')).toHaveCount(0);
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
