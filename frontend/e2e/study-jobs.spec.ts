import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';

// Actual saved synthetic backend payload captured by scripts/research_ui_fixture.py.
// HTTP mocks are test-only. No production fixture registration or research job execution.
const fixture = JSON.parse(readFileSync(resolve('src/api/research.fixture.json'), 'utf8'));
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
const jobId='00000000-0000-4000-8000-000000000001';
const stages=JSON.parse(readFileSync(resolve('src/api/studyStages.fixture.json'),'utf8'));

test('qualified resolver response freezes proof through UI reload/retry and renders actual synthetic result', {tag: '@smoke'},async({page})=>{
  const qualified=JSON.parse(readFileSync(resolve('src/api/qualifiedStudy.fixture.json'),'utf8'));
  await mockShell(page);
  await page.route('**'+base+'/availability',route=>route.fulfill({json:{...fixture.availability,
    data:{...fixture.availability.data,reason:'native_coverage_unknown'}}}));
  const selected={...native.datasets.data.items[0],manifest:qualified.native_manifest,
    manifest_sha256:qualified.body.manifest_sha256,instrument_id:qualified.result.data.output.protocol.series.bars.dataset.instrument_id};
  await page.route('**/api/v2/native/datasets?**',route=>route.fulfill({json:{...native.datasets,data:{items:[selected],next_after:null}}}));
  await page.route('**'+base+'/preflight',route=>route.fulfill({json:qualified.preflight}));
  const posts:any[]=[];
  await page.route('**'+base+'/jobs',route=>{posts.push({body:route.request().postDataJSON(),key:route.request().headers()['idempotency-key']});return posts.length===1?route.abort('failed'):route.fulfill({status:202,json:qualified.accepted_job});});
  await page.route('**'+base+'/jobs/'+qualified.terminal_job.data.job_id,route=>route.fulfill({json:qualified.terminal_job}));
  await page.route('**'+base+'/history/'+qualified.result.data.record.id,route=>route.fulfill({json:qualified.result}));
  await page.goto('/?view=research');await page.getByRole('button',{name:'Налаштувати дослідження',exact:true}).click();
  await page.getByLabel('Інструмент і версія даних',{exact:true}).selectOption(qualified.body.revision_id);
  await page.getByLabel('Точки порівняння (UTC μs, необов’язково)').fill(qualified.body.controls_us.join(','));
  await page.getByRole('button',{name:'Перевірити дані'}).click();
  await expect(page.getByText('Повноту підтверджено лише для вибраного джерела та діапазону. Остання виправлена історія, без версій «на той момент».')).toBeVisible();
  await expect(page.getByText('Загальне покриття даних не підтверджено.', {exact:false})).toBeVisible();
  await expect(page.getByText('Лише перегляд', {exact:true})).toHaveCount(0);
  await page.getByRole('button',{name:'Запустити дослідження',exact:true}).click();
  await expect(page.getByRole('button',{name:'Повторити той самий запит'})).toBeVisible();
  expect(posts[0].body).toEqual(qualified.frozen_body);
  await page.reload();await page.getByRole('button',{name:'Повторити той самий запит'}).click();
  await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', qualified.result.data.record.id);
  expect(posts[1]).toEqual(posts[0]);
});
test('setup preflight intent uncertainty reload cancel/commit result and explicit new attempt', {tag: '@smoke'},async({page})=>{
  await mockShell(page);
  let eligible=false,state='running',posts:any[]=[],preflights=0;
  const job=()=>({... (state==='cancel_requested'?stages.cancel_response.data:stages.running_response.data),job_id:jobId,state,stage:state,error_code:state==='interrupted'?'process_interrupted':null,run_id:state==='succeeded'?fixture.child.data.record.id:null});
  await page.route('**/api/v2/native/datasets?**',route=>route.fulfill({json:{...native.datasets,data:{items:native.datasets.data.items.slice(0,1),next_after:null}}}));
  await page.route('**'+base+'/preflight',route=>{preflights++;const body=route.request().postDataJSON();return route.fulfill({json:{meta:fixture.availability.meta,data:{available:eligible,reason:eligible?null:'native_coverage_unknown',native_research_ready:false,revision_id:body.revision_id,manifest_sha256:body.manifest_sha256,executor:null}}});});
  await page.route('**'+base+'/jobs',async route=>{posts.push({body:route.request().postDataJSON(),key:route.request().headers()['idempotency-key']});if(posts.length===1)return route.abort('failed');await route.fulfill({status:202,json:{meta:fixture.availability.meta,data:job()}});});
  await page.route('**'+base+'/jobs/'+jobId,route=>route.fulfill({json:{meta:fixture.availability.meta,data:job()}}));
  await page.route('**'+base+'/jobs/'+jobId+'/cancel',route=>{state='cancel_requested';return route.fulfill({json:{meta:fixture.availability.meta,data:job()}});});
  await page.route('**'+base+'/history/'+fixture.child.data.record.id,route=>route.fulfill({json:fixture.child}));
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
  await expect(page.getByRole('article',{name:'Study job'})).toContainText('Дослідження триває');expect(posts[1]).toEqual(posts[0]);
  await page.getByRole('navigation').getByRole('button',{name:'Дані',exact:true}).click();await page.getByRole('navigation').getByRole('button',{name:'Дослідження',exact:true}).click();
  await expect(page.getByRole('button',{name:'Скасувати дослідження'})).toBeEnabled();
  if(evidence)await page.screenshot({path:resolve(evidence,'job-active.png'),fullPage:true});
  await page.getByRole('button',{name:'Скасувати дослідження'}).click();await expect(page.getByRole('article',{name:'Study job'})).toContainText('Скасування запитано');
  state='committing';await expect(page.getByRole('button',{name:'Оновити стан'})).toBeEnabled();await page.getByRole('button',{name:'Оновити стан'}).click();await expect(page.getByRole('article',{name:'Study job'})).toContainText('Збереження результату');
  state='succeeded';await expect(page.getByRole('button',{name:'Оновити стан'})).toBeEnabled();await page.getByRole('button',{name:'Оновити стан'}).click();await expect(page.locator('.research-result')).toHaveAttribute('data-run-id', fixture.child.data.record.id);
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
  await page.route('**'+base+'/preflight',route=>{const b=route.request().postDataJSON();return route.fulfill({json:{meta:fixture.availability.meta,data:{available:true,reason:null,native_research_ready:false,revision_id:b.revision_id,manifest_sha256:b.manifest_sha256,executor:null}}});});
  await page.route('**'+base+'/jobs',reply);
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
  await page.getByRole('button',{name:'Повторити той самий запит'}).click();await expect(back).toBeEnabled();expect(posts[1]).toEqual(posts[0]);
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
  await expect(page.getByRole('button',{name:'Повторити той самий запит'})).toBeEnabled();expect(posts[1]).toEqual(posts[0]);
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
  await page.route('**'+base+'/preflight',async route=>{const b=route.request().postDataJSON();requested();await gate;await route.fulfill({json:{meta:fixture.availability.meta,data:{available:true,reason:null,native_research_ready:false,revision_id:b.revision_id,manifest_sha256:b.manifest_sha256,executor:null}}});});
  await page.route('**'+base+'/jobs',route=>{posts++;return route.abort();});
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
