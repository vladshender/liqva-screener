import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { emptyMt5Card } from './mt5Import';
import { openChartData, openSection } from './menu';
const f=JSON.parse(readFileSync(resolve('src/api/sync.fixture.json'),'utf8'));
const base=f.config.data.config, body={config_id:base.config_id,config_version:base.version,config_fingerprint:base.fingerprint};
const id=f.succeeded.data.operation_id;
const catalog=JSON.parse(readFileSync(resolve('e2e/native-catalog.fixture.json'),'utf8'));
// Presentation scenarios derive from captured real HTTP shapes; expanded dates/results are synthetic.
async function setup(page:Page,options:{state?:string;job?:any;pending?:boolean;busy?:boolean;intentBody?:any}={}) {
  const state={config:{...structuredClone(f.config.data),state:options.state??'enabled'},job:options.job??null,
    posts:[] as {key:string;body:any}[],cancels:[] as string[],gets:0,planReads:0,malformed:false,wrongPlan:false,history:[] as any[]};
  state.config.config.end='2025-02-01';if(state.config.state==='unconfigured')state.config.config=null;
  if(options.job||options.pending)await page.addInitScript(({body,id,pending})=>{if(!sessionStorage.getItem('liqva.manual-sync.v1'))sessionStorage.setItem('liqva.manual-sync.v1',JSON.stringify({body,key:'00000000-0000-4000-8000-000000000001',operation_id:pending?null:id}));},{body:options.intentBody??body,id,pending:!!options.pending});
  await page.route('**/api/**',async route=>{
    const path=new URL(route.request().url()).pathname;
    const json=(value:unknown)=>route.fulfill({contentType:'application/json',body:JSON.stringify(value)});
    if(path==='/api/v1/health')return json({status:'ok'});
    if(path==='/api/v1/session')return json({data:{csrf_token:'x'.repeat(32),mode:'historical_research'}});
    if(path==='/api/v2/instruments')return json(catalog);
    if(path==='/api/v2/datasets')return json({data:[],meta:{request_id:f.config.meta.request_id,contract_version:'v2',truncated:false,availability:'unavailable',reason:'no_imported_datasets'}});
    if(path==='/api/v1/source-files')return json({data:[]});
    if(path==='/api/v2/native/status')return json({data:{state:'unconfigured',reason:'fixture'},meta:{request_id:f.config.meta.request_id,contract_version:'native-metadata-v1',truncated:false}});
    const mt5 = emptyMt5Card(path); if (mt5) return json(mt5);
    throw Error('unexpected presentation route '+path);
  });
  await page.route('**/api/v2/sync/**',async route=>{
    const request=route.request(),url=new URL(request.url()),path=url.pathname;
    const json=(data:unknown,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(status===200?{...f.config,data}:{error:{code:data}})});
    if(path.endsWith('/config'))return json(state.config);
    if(path.endsWith('/plan')){
      state.planReads++;
      const after=Number(url.searchParams.get('after')??0),limit=Number(url.searchParams.get('limit'));
      const all=Array.from({length:12},(_,i)=>({...f.plan0.data.items[0],key:`ETHUSDT/spot/no-header/2025-01-${String(i+1).padStart(2,'0')}`,period:`2025-01-${String(i+1).padStart(2,'0')}`}));
      return json({...f.plan0.data,config_fingerprint:state.wrongPlan?'0'.repeat(64):state.config.config.fingerprint,total:'12',items:all.slice(after,after+limit),next_after:after+limit<12?String(after+limit):null});
    }
    if(path.endsWith('/cancel')){state.cancels.push(path.split('/').at(-2)!);state.job={...state.job,cancellation_requested:true,updated_at_us:(BigInt(state.job.updated_at_us)+1n).toString()};return json(state.job);}
    if(path.endsWith('/operations')){
      if(request.method()==='POST'){
        state.posts.push({key:request.headers()['idempotency-key'],body:request.postDataJSON()});
        if(options.busy)return json('job_busy',409);
        if(state.malformed)return json({...f.succeeded.data,state:'unknown'});
        state.job??={...f.succeeded.data,state:'running',receipt:null,error_code:null};return json(state.job);
      }
      const after=url.searchParams.get('after')??'',all=state.history.filter(o=>o.operation_id>after),items=all.slice(0,5);
      return json({items,next_after:all.length>5?items.at(-1).operation_id:null});
    }
    if(path.endsWith('/'+id)){state.gets++;return json(state.job);}
    throw Error('unexpected sync route '+path);
  });
  await openChartData(page,'/?view=data');
  const panel=page.getByRole('region',{name:'Оновлення історії'});
  await expect(panel.getByRole('button',{name:'Перевірити налаштування'})).toBeEnabled();
  return {state,panel};
}
async function screenshots(page:Page,name:string) {
  const evidence=process.env.LIQVA_UI_R04A_EVIDENCE;if(!evidence)return;
  mkdirSync(evidence,{recursive:true});
  for(const width of [1440,1280,1024]){
    await page.setViewportSize({width,height:900});await page.evaluate(()=>scrollTo(0,0));
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:resolve(evidence,`${name}-${width}.png`),fullPage:true});
  }
}
test('configuration states, bounded manual pages, stale plan and fresh consent', {tag: '@smoke'},async({page})=>{
  const {state,panel}=await setup(page,{state:'unconfigured'});
  await expect(panel.getByText('Ручне оновлення не налаштовано.',{exact:false})).toBeVisible();expect(state.posts).toHaveLength(0);
  await page.getByRole('button',{name:'Оновити історію',exact:true}).click();
  await expect(panel.getByRole('heading',{name:'Оновлення історії'})).toBeFocused();
  await expect(panel.getByRole('button',{name:'Переглянути план'})).toBeDisabled();
  expect(state.planReads).toBe(0);
  expect(state.posts).toHaveLength(0);
  state.config={...structuredClone(f.disabled.data)};state.config.config.end='2025-02-01';
  await panel.getByRole('button',{name:'Перевірити налаштування'}).click();
  await panel.getByRole('button',{name:'Переглянути план'}).click();
  const plan=panel.getByRole('article',{name:'План оновлення'}),start=panel.getByRole('button',{name:'Підтвердити й запустити один цикл'});
  await expect(plan.locator('tbody tr')).toHaveCount(5);await expect(start).toBeDisabled();
  await expect(plan).toContainText('У плані 12 файлів · показано 5');
  await expect(plan).toContainText(/64 MiB \(67\s108\s864 байт\)/);
  await panel.getByRole('button',{name:'Наступна сторінка плану'}).click();await expect(plan).toContainText('2025-01-06');
  state.config.state='enabled';await panel.getByRole('button',{name:'Перевірити налаштування'}).click();await expect(plan).toHaveCount(0);
  await panel.getByRole('button',{name:'Переглянути план'}).click();await expect(start).toBeEnabled();
  expect(state.posts).toHaveLength(0);
  const evidence=process.env.LIQVA_UX_V2_02_EVIDENCE;
  if(evidence){
    mkdirSync(evidence,{recursive:true});
    await page.setViewportSize({width:1440,height:1000});
    await panel.screenshot({path:resolve(evidence,'manual-plan-1440.png')});
  }
  await start.focus();await expect(start).toBeFocused();await screenshots(page,'plan');
  state.config.config.fingerprint='b'.repeat(64);await start.click();await expect(plan).toHaveCount(0);expect(state.posts).toHaveLength(0);
  state.wrongPlan=true;await panel.getByRole('button',{name:'Переглянути план'}).click();await expect(panel.getByRole('alert')).toBeVisible();await expect(start).toHaveCount(0);
  await expect(page.getByRole('heading',{name:'Історичні серії'})).toBeVisible();await expect(page.getByRole('heading',{name:'Дані для графіків',exact:true})).toBeVisible();
});
test('busy admission and malformed response retain one exact pending intent without phantom job',async({page})=>{
  const {state,panel}=await setup(page,{busy:true});
  await panel.getByRole('button',{name:'Переглянути план'}).click();
  const start=panel.getByRole('button',{name:'Підтвердити й запустити один цикл'});
  await start.evaluate((b:HTMLButtonElement)=>{b.click();b.click();});
  const retry=panel.getByRole('button',{name:'Повторити той самий запит'});await expect(retry).toBeEnabled();
  expect(state.posts).toHaveLength(1);await expect(panel.getByRole('article',{name:'Поточне оновлення'})).toHaveCount(0);
  await retry.click();await expect(retry).toBeEnabled();expect(state.posts).toHaveLength(2);expect(state.posts[0]).toEqual(state.posts[1]);
  state.config.config.fingerprint='c'.repeat(64);await retry.click();await expect(retry).toBeDisabled();expect(state.posts).toHaveLength(2);
  const stored=await page.evaluate(()=>JSON.parse(sessionStorage.getItem('liqva.manual-sync.v1')!));expect(stored.body).toEqual(body);
});
test('malformed mutation success remains uncertain after reload; no implicit POST or replacement',async({page})=>{
  const {state,panel}=await setup(page);state.malformed=true;
  await panel.getByRole('button',{name:'Переглянути план'}).click();await panel.getByRole('button',{name:'Підтвердити й запустити один цикл'}).click();
  const retry=panel.getByRole('button',{name:'Повторити той самий запит'});await expect(retry).toBeEnabled();
  // The request without an answer opens its block; whoever closes the block keeps it closed.
  await page.reload();await expect(retry).toBeEnabled();expect(state.posts).toHaveLength(1);
  const block=page.locator('details.data-more');await expect(block).toHaveAttribute('open','');
  expect(await block.locator(':scope > summary').evaluate(node=>[getComputedStyle(node,'::after').content,getComputedStyle(node.firstElementChild!,'::before').content])).toEqual(['none','"▾ "']);
  await block.locator(':scope > summary').click();await expect(retry).toBeHidden();await openChartData(page);await expect(retry).toBeEnabled();
  state.malformed=false;await retry.click();await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();expect(state.posts[1]).toEqual(state.posts[0]);
});
test('known current ID, visible polling, cancel requested and late publication terminal',async({page})=>{
  const running={...f.succeeded.data,state:'running',receipt:null,error_code:null};
  const {state,panel}=await setup(page,{job:running});await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();
  await page.reload();await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();
  expect(state.posts).toHaveLength(0);await screenshots(page,'running');
  await panel.getByRole('button',{name:'Скасувати оновлення'}).click();
  await expect(panel.getByText('Скасування запитано.',{exact:false})).toBeVisible();expect(state.cancels).toEqual([id]);
  await screenshots(page,'cancel-requested');
  state.job={...f.succeeded.data,cancellation_requested:true,updated_at_us:(BigInt(running.updated_at_us)+10n).toString()};
  await expect(panel.getByRole('heading',{name:'Один цикл завершено'})).toBeVisible();
  await expect(panel.getByRole('button',{name:'Скасувати оновлення'})).toHaveCount(0);
  await panel.getByText('Звіт, точні значення та причини').click();await screenshots(page,'terminal');
  // A finished work has nothing to say by itself.
  const read=state.gets;await page.reload();await expect.poll(()=>state.gets).toBeGreaterThan(read);await expect(panel).toBeHidden();
  await openChartData(page);await expect(panel.getByRole('heading',{name:'Один цикл завершено'})).toBeVisible();
  expect(state.posts).toHaveLength(0);expect(await page.evaluate(()=>JSON.parse(sessionStorage.getItem('liqva.manual-sync.v1')!).operation_id)).toBe(id);
  await page.clock.install();const before=state.gets;await page.clock.fastForward(20000);expect(state.gets).toBe(before);
});
test('old config operation stays bound and history never auto-selects a UUID as latest',async({page})=>{
  const o={...f.succeeded.data,config_fingerprint:'d'.repeat(64)};
  const {state,panel}=await setup(page);state.history=Array.from({length:7},(_,i)=>({...o,operation_id:`00000000-0000-4000-8000-${String(i+1).padStart(12,'0')}`}));
  await panel.getByText('Збережені операції',{exact:true}).click();await panel.getByRole('button',{name:'Прочитати історію'}).click();
  await expect(panel.locator('.sync-history li')).toHaveCount(5);await expect(panel.getByRole('article',{name:'Поточне оновлення'})).toHaveCount(0);
  await panel.getByRole('button',{name:'Наступні операції'}).click();await expect(panel.locator('.sync-history li')).toHaveCount(2);expect(state.posts).toHaveLength(0);
});
test('late poll cannot undo cancel intent; polling pauses outside Data and never overlaps',async({page})=>{
  const running={...f.succeeded.data,state:'running',receipt:null,error_code:null};
  const {state,panel}=await setup(page,{job:running});await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();
  let release!:()=>void,requested!:()=>void;
  const gate=new Promise<void>(r=>{release=r;}),started=new Promise<void>(r=>{requested=r;});
  await page.route('**/api/v2/sync/operations/'+id,async route=>{requested();await gate;await route.fulfill({contentType:'application/json',body:JSON.stringify({...f.config,data:running})});},{times:1});
  try{await started;await panel.getByRole('button',{name:'Скасувати оновлення'}).click();await expect(panel.getByText('Скасування запитано.',{exact:false})).toBeVisible();}finally{release();}
  await expect(panel.getByText('Скасування запитано.',{exact:false})).toBeVisible();
  await openSection(page,'Графіки ринку');await expect(panel).toBeHidden();
  await page.clock.install();const count=state.gets;await page.clock.fastForward(30000);expect(state.gets).toBe(count);
  await openSection(page,'Дані');await expect(panel.getByText('Скасування запитано.',{exact:false})).toBeVisible();
  await expect.poll(()=>state.gets).toBeGreaterThan(count);
});
test('different current config never retargets stored operation or cancel',async({page})=>{
  const oldBody={...body,config_fingerprint:'d'.repeat(64)},oldJob={...f.succeeded.data,...oldBody,state:'running',receipt:null,error_code:null};
  const {state,panel}=await setup(page,{job:oldJob,intentBody:oldBody});
  await expect(panel.getByRole('heading',{name:'Оновлення триває'})).toBeVisible();
  await expect(panel.getByText('Збережена операція належить іншій конфігурації.',{exact:false})).toBeVisible();
  await expect(panel.getByRole('button',{name:'Скасувати оновлення'})).toHaveCount(0);
  expect(state.cancels).toHaveLength(0);expect(state.posts).toHaveLength(0);
});
test('truncated receipt renders only a bounded page and retains exact results',async({page})=>{
  const job=structuredClone(f.succeeded.data);
  job.receipt.objects=Array.from({length:100},(_,i)=>({...job.receipt.objects[0],key:`ETHUSDT/spot/no-header/${2020+Math.floor(i/12)}-${String(i%12+1).padStart(2,'0')}`}));
  job.receipt.total_objects='101';job.receipt.truncated=true;
  const {panel}=await setup(page,{job});await expect(panel.getByText('звіт обрізано до 100 результатів',{exact:false})).toBeVisible();
  await expect(panel.locator('.sync-result')).toHaveCount(0);await panel.getByText('Звіт, точні значення та причини').click();
  await expect(panel.locator('.sync-result')).toHaveCount(5);await panel.getByRole('button',{name:'Наступні результати'}).click();await expect(panel.locator('.sync-result').first()).toContainText('2020-06');
});
for(const [status,error,message] of [['retry','sync_retry','потребує повтору'],['attention','sync_attention','Потрібна увага'],['interrupted','process_interrupted','Попередній процес перервано']]){
  test(`honest ${status} outcome without automatic restart`,async({page})=>{
    const job={...f.succeeded.data,state:status==='interrupted'?'interrupted':'failed',error_code:error,receipt:status==='interrupted'?null:{...f.succeeded.data.receipt,status}};
    const {state,panel}=await setup(page,{job});await expect(panel.getByText(message,{exact:false})).toBeVisible();
    await page.clock.install();const count=state.gets;await page.clock.fastForward(30000);expect(state.gets).toBe(count);expect(state.posts).toHaveLength(0);
  });
}
