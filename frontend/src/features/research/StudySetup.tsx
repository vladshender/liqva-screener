import {useEffect,useRef,useState,type ReactNode} from 'react';
import {ApiError,errorLabel} from '../../api/client';
import {nativeDatasets,nativePin,uuid,type NativeDataset} from '../../api/native';
import {FVG_RULE} from '../../api/research';
import * as api from '../../api/studyJobs';
import * as streamed from '../../api/streamedStudy';
import {clearIntent,readIntent,saveIntent,studyFormat,type NativeStudyIntent,type StudyFormat,type StudyIntent} from './studyIntent';

const jobLabels: Record<string, string> = {
  queued:'Очікує запуску', running:'Дослідження триває', committing:'Збереження результату', cancel_requested:'Скасування запитано',
  succeeded:'Результат збережено', failed:'Помилка дослідження', cancelled:'Дослідження скасовано', interrupted:'Дослідження перервано',
};

export type JobResult = {id: string; format: StudyFormat; expected?: NativeStudyIntent};
type Job = api.StudyJob & {mode?: 'native' | 'synthetic'};


// Percent with up to two decimals → basis points; an invalid value invalidates the form.
const bps = (value: string, max: number) => {
  const text = value.trim();
  if (!text) return undefined;
  if (!/^\d{1,4}(\.\d{1,2})?$/.test(text)) throw Error('invalid_barrier');
  const [whole, part = ''] = text.split('.');
  const units = Number(whole) * 100 + Number(part.padEnd(2, '0'));
  if (units < 1 || units > max) throw Error('invalid_barrier');
  return String(units);
};
const pathRequest = (f: {path: string; upper: string; lower: string}) => {
  if (f.path !== 'on') return {};
  const upper = bps(f.upper, 100000), lower = bps(f.lower, 9999);
  return {path: {...(upper ? {upper_bps: upper} : {}), ...(lower ? {lower_bps: lower} : {})}};
};

export function StudySetup({sessionLost,onResult,historyPanel}:{sessionLost:(e:unknown)=>void;onResult:(result:JobResult, explicit?:boolean)=>void;historyPanel:ReactNode}) {
  const [open,setOpen]=useState(false),[intent,setIntent]=useState<StudyIntent|null>(null),[storageError,setStorageError]=useState('');
  const [job,setJob]=useState<Job|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[reconnect,setReconnect]=useState(0);
  const [datasets,setDatasets]=useState<NativeDataset[]>([]),[after,setAfter]=useState<string|undefined>(),[next,setNext]=useState<string|null>(null),[input,setInput]=useState<NativeDataset|null>(null),[pin,setPin]=useState('');
  const [fields,setFields]=useState({start:'2025-01-01T00:00',end:'2025-01-01T00:07',tf:'60',left:'1',right:'1',rule:'high',horizons:'1,2',controls:'',delay:'0',overlap:'reject',path:'',upper:'',lower:'',baseline:''});
  const [permit,setPermit]=useState<{body:string;proof:ReturnType<typeof streamed.parseStreamedPreflight>}|null>(null);
  const [checking,setChecking]=useState(false);
  const gate=useRef<AbortController|null>(null),preflight=useRef<AbortController|null>(null),generation=useRef(0),alive=useRef(true),notified=useRef(''),callback=useRef(onResult);callback.current=onResult;
  const [knownJob,setKnownJob]=useState<{id:string;format:StudyFormat}|null>(null);
  // Ephemeral proof from the latest same-key POST, never trusted from browser storage.
  // After reload the user may explicitly recheck that original body/key.
  const [rejection,setRejection]=useState(false);
  // LQA-R2-04: a confirmed 404/410 for a known job id (e.g. pruned by ledger retention).
  const [missing,setMissing]=useState(false);
  const [capacity,setCapacity]=useState<streamed.StudyCapacity|null>(null);
  const fail=(e:unknown)=>{if(e instanceof ApiError&&e.status===401)sessionLost(e);else setError(errorLabel(e));};
  const persist=(value:StudyIntent)=>{try{saveIntent(sessionStorage,value);setIntent(value);}catch(e){setStorageError('Browser intent не збережено. POST заблоковано; відновіть запис вкладки.');throw e;}};
  useEffect(()=>{alive.current=true;try{
    const saved=readIntent(sessionStorage);setIntent(saved);
    const params=new URLSearchParams(location.search),raw=params.get('job');
    const format=params.has('job_format')?'streamed':'legacy';
    if(params.has('job_format')&&(raw===null||params.getAll('job_format').length!==1||params.get('job_format')!=='streamed'))throw Error('job_context_conflict');
    if(raw!==null){uuid(raw);if(params.getAll('job').length!==1||saved&&(saved.job_id!==raw||studyFormat(saved)!==format))throw Error('job_context_conflict');setKnownJob({id:raw,format});setOpen(true);}
  }catch{setStorageError('Пошкоджений browser intent або некоректний/конфліктний job link. Автоматичного POST немає; збережіть запис вкладки для recovery.');}
    return()=>{alive.current=false;gate.current?.abort();preflight.current?.abort();};},[]);
  useEffect(()=>{if(!open)return;const c=new AbortController();nativeDatasets({limit:5,after},c.signal).then(p=>{if(!c.signal.aborted){setDatasets(p.items);setNext(p.next_after);}}).catch(e=>{if(!c.signal.aborted)fail(e);});return()=>c.abort();},[open,after]);
  // Informational only: an unavailable count never blocks the form.
  useEffect(()=>{if(!open)return;const c=new AbortController();streamed.streamedCapacity(c.signal).then(v=>{if(!c.signal.aborted)setCapacity(v);}).catch(()=>{if(!c.signal.aborted)setCapacity(null);});return()=>c.abort();},[open,job?.job_id,job?.state]);
  const frozen=intent?.body;
  const selectedRule=frozen?('direction' in frozen?frozen.direction:frozen.side):fields.rule;
  const fvg=selectedRule==='bullish'||selectedRule==='bearish';
  let body:streamed.StreamedBody|null=null;
  try{if(input)body=streamed.streamedBody({series_id:input.manifest.series_id,revision_id:input.manifest.revision_id,manifest_sha256:input.manifest_sha256,
    start_us:api.utcInput(fields.start),end_us:api.utcInput(fields.end),timeframe_s:fields.tf,
    ...(fvg?{rule:FVG_RULE,direction:selectedRule}:{left:fields.left,right:fields.right,side:selectedRule}),
    horizons_us:fields.horizons.split(',').map(x=>api.minutes(x.trim())),controls_us:fields.controls.trim()?fields.controls.split(',').map(x=>x.trim()):[],max_delay_us:api.minutes(fields.delay),overlap:fields.overlap,...pathRequest(fields),...(fields.baseline==='on'?{baseline:true}:{})});}catch{/* invalid form is never a request */}
  const canonical=body?JSON.stringify(body):'',id=intent?.job_id??knownJob?.id;
  const format=intent?studyFormat(intent):knownJob?.format??'streamed';
  const invalidate=()=>{generation.current++;preflight.current?.abort();setPermit(null);setChecking(false);};
  const change=(key:keyof typeof fields,value:string)=>{invalidate();setFields(f=>({...f,[key]:value}));};
  const choose=(d:NativeDataset|null)=>{invalidate();setInput(d);};
  const result=(runId:string,attempt:StudyIntent|null):JobResult=>({
    id:runId,format:attempt?studyFormat(attempt):format,
    expected:attempt?.version==='study-intent-streamed-v1'?attempt:undefined,
  });
  const accept=(value:Job,attempt=intent)=>{
    if(attempt?.version==='study-intent-streamed-v1'&&value.mode!=='native')throw Error('invalid_response');
    setJob(value);
    if(value.run_id&&notified.current!==value.run_id){
      notified.current=value.run_id;callback.current(result(value.run_id,attempt));
    }
  };
  useEffect(()=>{if(!id||storageError)return;const c=new AbortController();let timer:ReturnType<typeof setTimeout>|undefined;
    const poll=async()=>{if(c.signal.aborted)return;if(gate.current){timer=setTimeout(poll,1000);return;}
      gate.current=c;setBusy(true);let done=false;
      try{const status=format==='streamed'?streamed.streamedStatus:api.studyStatus;
        const value=await status(id,c.signal);if(!c.signal.aborted){accept(value);setMissing(false);done=api.terminal(value);setError('');}}
      catch(e){if(!c.signal.aborted){fail(e);if(e instanceof ApiError&&[401,404,410].includes(e.status))done=true;
        if(e instanceof ApiError&&[404,410].includes(e.status))setMissing(true);}}finally{if(gate.current===c)gate.current=null;if(!c.signal.aborted){setBusy(false);if(!done)timer=setTimeout(poll,2000);}}};
    void poll();return()=>{c.abort();clearTimeout(timer);if(gate.current===c)gate.current=null;};
  },[id,format,reconnect,storageError]);
  const check=async()=>{if(!body||gate.current||storageError)return;preflight.current?.abort();const c=new AbortController();preflight.current=c;const gen=++generation.current,b=body;setPermit(null);setError('');
    setChecking(true);
    try{const proof=await streamed.streamedPreflight(b,c.signal);if(!c.signal.aborted&&gen===generation.current)setPermit({body:JSON.stringify(b),proof});}
    catch(e){if(!c.signal.aborted&&gen===generation.current)fail(e);}
    finally{if(!c.signal.aborted&&gen===generation.current)setChecking(false);}};
  const start=async(retry=false)=>{
    if(gate.current||storageError||knownJob)return;
    let attempt:StudyIntent;
    if(retry){
      if(!intent||intent.job_id)return;
      attempt=intent;
    }else{
      if(intent||!body||!permit?.proof.available||permit.body!==canonical)return;
      const {quality_sha256,protocol_id,input_ref_id,source_record_sha256}=permit.proof;
      attempt={version:'study-intent-streamed-v1',body:{...body,quality_sha256},
        proof:{protocol_id,input_ref_id,source_record_sha256},key:crypto.randomUUID(),job_id:null};
    }
    const c=new AbortController();gate.current=c;setBusy(true);setError('');setRejection(false);
    try{persist(attempt);
      const value=attempt.version==='study-intent-streamed-v1'
        ? await streamed.streamedStart(attempt.body,attempt.key,c.signal)
        : await api.studyStart(attempt.body,attempt.key,c.signal);
      if(c.signal.aborted||!alive.current)return;
      const accepted={...attempt,job_id:value.job_id};
      persist(accepted);accept(value,accepted);setPermit(null);
    }catch(e){if(!c.signal.aborted&&alive.current){if(api.rejectedBeforeCreation(e)){setRejection(true);setPermit(null);}fail(e);}}finally{if(gate.current===c)gate.current=null;if(alive.current)setBusy(false);}};
  const returnToSetup=()=>{if(gate.current||storageError||!rejection||!intent||intent.job_id||knownJob)return;
    try{clearIntent(sessionStorage,intent);
      invalidate();setIntent(null);setRejection(false);setInput(null);setError('');setOpen(true);
    }catch{setStorageError('Не вдалося очистити rejected intent. Новий POST заблоковано; frozen body/key збережено в поточному контексті.');}};
  // Leaves a terminal or confirmed-missing job: clears the intent and the job link, never POSTs.
  const leaveJob=()=>{if(gate.current)return;try{
    clearIntent(sessionStorage,intent);const url=new URL(location.href);
    url.searchParams.delete('job');url.searchParams.delete('job_format');
    history.replaceState(null,'',url.pathname+url.search);setIntent(null);setKnownJob(null);setJob(null);setMissing(false);
    notified.current='';invalidate();setError('');setOpen(true);
  }catch{setStorageError('Не вдалося очистити terminal intent.');}};
  const cancel=async()=>{if(!id||gate.current||!job||api.terminal(job)||job.state==='committing')return;const c=new AbortController();gate.current=c;setBusy(true);
    try{const cancelJob=format==='streamed'?streamed.streamedCancel:api.studyCancel;
      const value=await cancelJob(id,c.signal);if(!c.signal.aborted)accept(value);}
    catch(e){if(!c.signal.aborted)fail(e);}finally{if(gate.current===c)gate.current=null;if(alive.current){setBusy(false);setReconnect(n=>n+1);}}};
  return <section className="study-setup" aria-label="Створення та історія">
    <div className="study-messages">
    {storageError&&<p role="alert" className="error">{storageError}</p>}{error&&<p role="alert" className="error">{error} Збережений intent не означає, що серверне завдання зупинено.</p>}
    {intent&&!id&&<div className="research-message"><p>{rejection?'Сервер однозначно відхилив POST до створення job. Можна явно повернутися до setup; потрібен новий preflight.':'Результат POST невідомий. Frozen body/key збережено; нову спробу не створюйте. Після reload цей самий intent можна явно перевірити повторно.'}</p><button disabled={busy||!!storageError} onClick={()=>start(true)}>Повторити той самий запит</button>
      {rejection&&<button disabled={busy||!!storageError} onClick={returnToSetup}>Повернутися до форми</button>}</div>}
    {id&&<article className="research-message" aria-label="Study job"><h3>{missing ? 'Запуск не знайдено' : job ? jobLabels[job.state] : 'Відновлення стану запуску'}</h3>
      <details><summary>Ідентифікатор та стан сервера</summary><p className="mono">{id}</p><a href={'?'+new URLSearchParams({view:'research',job:id,...(format==='streamed'?{job_format:'streamed'}:{})})}>Посилання на стан запуску</a>
        {job&&!missing&&<p>{format==='legacy'?'Legacy':job.mode==='native'?'Native · Streamed':'Внутрішні синтетичні · Streamed'} · {job.state} · {job.stage}</p>}</details>
      {job&&!missing&&<><p>{job.state==='cancel_requested'?'Очікуємо завершення поточної роботи.':job.state==='committing'?'Результат зберігається. Скасування вже недоступне.':'Оновлення стану надходять із сервера.'}</p>
        {job.error_code&&<p className="mono">{job.error_code}</p>}
        {job.run_id&&<button onClick={()=>callback.current(result(job.run_id!,intent),true)}>Відкрити результат</button>}
        {!api.terminal(job)&&<button disabled={busy||job.state==='committing'||job.state==='cancel_requested'} onClick={cancel}>Скасувати дослідження</button>}
        {api.terminal(job)&&<button disabled={busy||!!storageError} onClick={leaveJob}>Нова спроба з новим ключем</button>}
      </>}
      {missing&&<><p>Сервер не знає цього запуску: його могли видалити автоочищенням журналу (невдалі спроби без результату, старші за 30 днів). Автоматичного повтору немає.</p>
        <button disabled={busy||!!storageError} onClick={leaveJob}>Повернутися до форми</button></>}<button disabled={busy} onClick={()=>setReconnect(n=>n+1)}>Оновити стан</button></article>}
    {intent&&<details><summary>Збережені параметри та ключ запиту</summary><code className="study-frozen">{JSON.stringify(intent)}</code></details>}
    </div>
    <div className="study-layout">
      <section className="research-panel study-form" aria-label="Нове дослідження">
        <div className="section-heading"><h3>Нове дослідження</h3><button className={open?'':'primary'} aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?'Згорнути налаштування':'Налаштувати дослідження'}</button></div>
        {!open&&<p className="muted">Досліджуйте локальні максимуми, мінімуми або формування FVG на історичних даних.</p>}
        {open&&<fieldset disabled={!!intent||!!knownJob||busy||!!storageError}>
        <legend className="sr-only">Дані та параметри</legend>
        <h4>Тип і правило</h4><div className="study-rule">Event Study · дослідження подій</div>
        <div className="study-fields">
        <label>Вбудоване правило <select value={selectedRule} onChange={e=>change('rule',e.target.value)}>
          <option value="high">Swing High (локальна вершина)</option>
          <option value="low">Swing Low (локальна западина)</option>
          <option value="bullish">FVG Bullish (формування)</option>
          <option value="bearish">FVG Bearish (формування)</option>
        </select></label>
        <label>Версія правила<input readOnly value={fvg?FVG_RULE:'strict-window-swing-v1'} className="mono" /></label>
        {fvg ? <p className="muted">Три суміжні завершені свічки. Маркер — початок C2, підтвердження — після закриття C3.</p>
          : (['left','right'] as const).map(k=><label key={k}>{k==='left'?'Свічок до події':'Свічок після події'}
            <input value={frozen&&'side' in frozen?frozen[k]:fields[k]} onChange={e=>change(k,e.target.value)}/></label>)}
        </div>
        <h4>Історичні дані</h4>
        <label>Інструмент і версія даних <select aria-label="Інструмент і версія даних" value={input?.manifest.revision_id??''} onChange={e=>choose(datasets.find(d=>d.manifest.revision_id===e.target.value)??null)}><option value="">Виберіть збережену версію</option>
          {input&&!datasets.some(d=>d.manifest.revision_id===input.manifest.revision_id)&&<option value={input.manifest.revision_id}>{input.manifest.identity.instrument.symbol} · {input.manifest.revision_id.slice(0,8)}… (pin)</option>}
          {datasets.map(d=><option key={d.manifest.revision_id} value={d.manifest.revision_id}>{d.manifest.identity.instrument.symbol} · {d.manifest.identity.instrument.venue} · {d.manifest.identity.instrument.market==='spot'?'Spot':'USD-M Perpetual'} · {d.manifest.revision_id.slice(0,8)}…</option>)}</select></label>
        <button disabled={after===undefined} onClick={()=>{choose(null);setAfter(undefined);}}>Перші версії</button><button disabled={!next} onClick={()=>{choose(null);setAfter(next!);}}>Наступні версії</button>
        <details><summary>Відкрити закріплену версію</summary>
        <label>UUID закріплення <input value={pin} onChange={e=>setPin(e.target.value)}/></label><button onClick={async()=>{const c=new AbortController();if(gate.current)return;gate.current=c;setBusy(true);try{const p=await nativePin(pin,c.signal);if(!c.signal.aborted)choose(p.dataset);}catch(e){if(!c.signal.aborted)fail(e);}finally{if(gate.current===c)gate.current=null;if(alive.current)setBusy(false);}}}>Знайти за ID</button></details>
        {input&&<details><summary>Вибрана версія · {input.manifest.revision_id.slice(0,8)}…</summary><p className="study-frozen">{input.manifest.identity.instrument.symbol} / {input.manifest.identity.instrument.market}<br/>Версія  {input.manifest.revision_id}<br/>SHA256: {input.manifest_sha256}<br/>Вибір зафіксовано до наступної зміни.</p></details>}
        <h4>Період і параметри</h4>
        <div className="study-fields">
        {(['start','end'] as const).map(k=><label key={k}>{k==='start'?'Від (UTC)':'До (UTC, не включно)'}<input type="datetime-local" value={fields[k]} onChange={e=>change(k,e.target.value)}/></label>)}
        <label>Таймфрейм свічок <select value={fields.tf} onChange={e=>change('tf',e.target.value)}><option value="60">1 хв</option><option value="300">5 хв</option><option value="900">15 хв</option><option value="3600">1 год</option><option value="14400">4 год</option><option value="86400">1 день</option></select></label>
        <label>Час оцінки (хв, через кому)<input value={fields.horizons} onChange={e=>change('horizons',e.target.value)}/></label>
        </div>
        <label>Точки порівняння (UTC μs, необов’язково)<input value={fields.controls} onChange={e=>change('controls',e.target.value)}/></label>
        <p className="muted">Вводьте час як мікросекунди UTC. Точки й інтервали мають іти за зростанням без повторів.</p>
        <details className="study-advanced"><summary>Додаткові параметри</summary><div className="study-fields">
        <label>Максимальна затримка (хв)<input value={fields.delay} onChange={e=>change('delay',e.target.value)}/></label>
        <label>Перетин спостережень<select value={fields.overlap} onChange={e=>change('overlap',e.target.value)}><option value="reject">Відхиляти</option><option value="allow">Дозволяти</option></select></label>
        {fields.overlap==='allow'&&<p className="muted" role="note">Перетин дозволено: вікна спостережень можуть накладатися, тож n не дорівнює кількості незалежних подій.</p>}
        <label className="study-check"><input type="checkbox" checked={fields.path==='on'} onChange={e=>change('path',e.target.checked?'on':'')}/> Шлях ціни: MFE/MAE і перше торкання</label>
        {fields.path==='on'&&<>
          <label>Ціль, % від ціни старту (необов'язково)<input inputMode="decimal" placeholder="напр. 1.5" value={fields.upper} onChange={e=>change('upper',e.target.value)}/></label>
          <label>Інвалідація, % від ціни старту (необов'язково)<input inputMode="decimal" placeholder="напр. 1" value={fields.lower} onChange={e=>change('lower',e.target.value)}/></label>
          <p className="muted" role="note">Описові мітки шляху, не результат угоди: ціна старту не є ціною виконання. Якщо ціль і інвалідацію зачеплено в одному барі — «неоднозначно».</p></>}
        <label className="study-check"><input type="checkbox" checked={fields.baseline==='on'} onChange={e=>change('baseline',e.target.checked?'on':'')}/> Систематичні точки (baseline)</label>
        {fields.baseline==='on'&&<p className="muted" role="note">До 256 рівномірно розподілених точок у межах періоду, незалежно від подій. Порівняння «події − систематичні точки» показує, чим події відрізняються від звичайного ходу ціни; це не «ринок у середньому» і не контроль.</p>}
        </div></details>
      </fieldset>}
      </section>
      <div className="study-side">
      {open&&<section className="research-panel study-preflight"><h3>Перевірка перед запуском</h3><p>До 20 480 свічок, 8 інтервалів оцінки і 256 заданих точок.</p>
        {!body&&<p>Виберіть версію й коректні межі UTC, вирівняні за таймфреймом.</p>}
        {checking&&<p role="status">Перевірка вибраного діапазону…</p>}
        {permit&&permit.body===canonical&&<div role="status" className={permit.proof.available?'study-checked':'research-warning'}>
          <strong>{permit.proof.available?'Перевірку пройдено':'Запуск недоступний'}</strong>
          <p>{permit.proof.available?'Повноту підтверджено лише для вибраного джерела та діапазону. Остання виправлена історія, без версій «на той момент».':permit.proof.reason==='native_coverage_unknown'?'Повноту вибраних даних не підтверджено.':permit.proof.reason==='native_store_unconfigured'?'Сховище історичних даних не налаштовано.':'Сервер не дозволив запуск для вибраних даних.'}</p>
          {!permit.proof.available&&<details><summary>Код причини</summary><code>{permit.proof.reason}</code></details>}</div>}
        {capacity&&<CapacityNote capacity={capacity}/>}
        <div className="study-actions">
          <button disabled={!body||busy||checking||!!intent||!!knownJob||!!storageError} onClick={check}>Перевірити дані</button>
          <button className="primary" disabled={!body||!permit?.proof.available||permit.body!==canonical||busy||!!intent||!!knownJob||!!storageError} onClick={()=>start()}>Запустити дослідження</button>
        </div>
      </section>}
      {historyPanel}
      </div>
    </div>
  </section>;
}

function CapacityNote({capacity}:{capacity:streamed.StudyCapacity}){
  const {jobs,runs,retention_days}=capacity;
  const near=(used:string,limit:string)=>BigInt(used)*10n>=BigInt(limit)*9n;
  const full=BigInt(jobs.used)>=BigInt(jobs.limit)&&jobs.prunable==='0';
  return <div className="muted" role="note" aria-label="Місткість журналу досліджень">
    <p>Запусків у журналі: {jobs.used} з {jobs.limit} · збережених результатів: {runs.used} з {runs.limit}.</p>
    {(near(jobs.used,jobs.limit)||near(runs.used,runs.limit))&&<p>{full
      ?`Журнал запусків заповнений. Невдалі, скасовані й перервані спроби без результату звільняють місце через ${retention_days} днів; збережені результати не видаляються.`
      :`Журнал майже заповнений. Коли місця не стане, буде прибрано невдалі, скасовані й перервані спроби без результату, старші за ${retention_days} днів (зараз ${jobs.prunable}). Збережені результати не видаляються.`}</p>}
  </div>;
}
