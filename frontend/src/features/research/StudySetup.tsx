import {useEffect,useRef,useState,type ReactNode} from 'react';
import {ApiError} from '../../api/client';
import {nativeDatasets,nativePin,uuid,type NativeDataset} from '../../api/native';
import {FVG_RULE} from '../../api/research';
import * as api from '../../api/studyJobs';
import * as streamed from '../../api/streamedStudy';
import {RESERVED_START} from '../../api/hypotheses';
import {autoSource, candidates, covers, intersection, M1, seriesBounds, streamedFxSeries, TICKS,
  type FxPeriod, type FxSeries} from '../../api/fxSeries';
import {readableUtc} from './presentation';
import {allSeriesBounds, defaultFxPeriod, openFxBounds, fxCoverageText, fxCoveredPercent, fxDate, fxHorizonInput, fxInput,
  fxLimitations, fxSourceLabel, timeframeLabels} from './fxPresentation';
import {requestFailure,type FailureContext} from './LoadFailure';
import {reservedYear} from './hypothesisForm';
import {PeriodAlert} from './PeriodAlert';
import {horizonProblem, periodOrder, studyHorizon, studyLimit, type PeriodFix} from './studyChecks';
import {clearIntent,readIntent,readStudySource,saveIntent,saveStudySource,studyFormat,type NativeStudyIntent,type StudyFormat,type StudyIntent,type StudySourceDraft} from './studyIntent';

const jobLabels: Record<string, string> = {
  queued:'Очікує запуску', running:'Дослідження триває', committing:'Збереження результату', cancel_requested:'Скасування запитано',
  succeeded:'Результат збережено', failed:'Помилка дослідження', cancelled:'Дослідження скасовано', interrupted:'Дослідження перервано',
};

export type JobResult = {id: string; format: StudyFormat; expected?: NativeStudyIntent};
/** `restored`: the run had already finished when this page loaded, so it is recorded but not opened. */
export type ResultReason = 'explicit' | 'awaited' | 'restored';
type Job = api.StudyJob & {mode?: 'native' | 'synthetic'};

const SECONDS_PER_DAY = 24 * 60 * 60;
const periodPlural = new Intl.PluralRules('uk');
const barLimit = new Intl.NumberFormat('uk').format(streamed.MAX_STUDY_BARS);

function timeframePeriod(timeframe: string, fx: boolean) {
  const seconds = Number(timeframe);
  const daily = seconds === SECONDS_PER_DAY;
  const days = streamed.MAX_STUDY_BARS * seconds / SECONDS_PER_DAY;
  const period = Math.floor(daily ? days / 365 : days);
  const forms = daily ? {one: 'рік', few: 'роки'} : {one: 'день', few: 'дні'};
  const plural = periodPlural.select(period);
  const unit = plural === 'one' || plural === 'few' ? forms[plural] : daily ? 'років' : 'днів';
  return `До ${barLimit} свічок: при ${timeframeLabels[timeframe]} ≈ ${period} ${unit}.${!fx && daily ? ' Межі періоду — 00:00 UTC.' : ''}`;
}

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

const initialFields = {start:'2025-01-01T00:00',end:'2025-01-01T00:07',tf:'60',left:'1',right:'1',
  rule:'high',horizons:'1,2',controls:'',delay:'0',overlap:'reject',path:'',upper:'',lower:'',baseline:''};
const initialFxFields = {...initialFields, start: '', end: '', tf: '3600', horizons: '1, 4'};
const fxDefault: StudySourceDraft = {market:'fx', symbol:'', sourceMode:'auto'};
const coverageRefusal = 'fx_study_insufficient_coverage';

export function StudySetup({sessionLost,onResult,historyVisible,historyPanel}:{sessionLost:(e:unknown)=>void;onResult:(result:JobResult, reason:ResultReason)=>void;historyVisible:boolean;historyPanel:(capacity:ReactNode, market:StudySourceDraft['market'])=>ReactNode}) {
  const [open,setOpen]=useState(false),[intent,setIntent]=useState<StudyIntent|null>(null),[storageError,setStorageError]=useState('');
  const [job,setJob]=useState<Job|null>(null),[error,setError]=useState<ReturnType<typeof requestFailure>|null>(null),[busy,setBusy]=useState(false),[reconnect,setReconnect]=useState(0);
  const [datasets,setDatasets]=useState<NativeDataset[]>([]),[after,setAfter]=useState<string|undefined>(),[next,setNext]=useState<string|null>(null),[input,setInput]=useState<NativeDataset|null>(null),[pin,setPin]=useState('');
  const [draft,setDraft]=useState<StudySourceDraft>(fxDefault);
  const [catalog,setCatalog]=useState<FxSeries[]|null>(null),[catalogFailed,setCatalogFailed]=useState(false);
  const [catalogVersion,reloadCatalog]=useState(0),[missingSource,setMissingSource]=useState(false);
  const [cryptoFields,setCryptoFields]=useState(initialFields),[fxFields,setFxFields]=useState(initialFxFields);
  const from=useRef<HTMLInputElement>(null);
  const fx=draft.market==='fx';
  const fields=fx?fxFields:cryptoFields;
  const setFields=fx?setFxFields:setCryptoFields;
  const [permit,setPermit]=useState<{body:string;proof:ReturnType<typeof streamed.parseStreamedPreflight>}|null>(null);
  const [checking,setChecking]=useState(false);
  const gate=useRef<AbortController|null>(null),preflight=useRef<AbortController|null>(null),generation=useRef(0),alive=useRef(true),notified=useRef(''),awaited=useRef(false),callback=useRef(onResult);callback.current=onResult;
  const [knownJob,setKnownJob]=useState<{id:string;format:StudyFormat}|null>(null);
  // Ephemeral proof from the latest same-key POST, never trusted from browser storage.
  // After reload the user may explicitly recheck that original body/key.
  const [rejection,setRejection]=useState(false);
  // LQA-R2-04: a confirmed 404/410 for a known job id (e.g. pruned by ledger retention).
  const [missing,setMissing]=useState(false);
  const [capacity,setCapacity]=useState<streamed.StudyCapacity|null>(null);
  const fail=(e:unknown,context?:FailureContext)=>{if(e instanceof ApiError&&e.status===401)sessionLost(e);else setError(requestFailure(e,context));};
  const persist=(value:StudyIntent)=>{try{saveIntent(sessionStorage,value);setIntent(value);}catch(e){setStorageError('Не вдалося зберегти відомості про запуск у вкладці. Наступні запити на запуск заблоковано, щоб уникнути дубля.');throw e;}};
  useEffect(()=>{alive.current=true;try{
    const saved=readIntent(sessionStorage);setIntent(saved);
    let source:StudySourceDraft=fxDefault;
    try{source=readStudySource(sessionStorage);}catch{/* editable source preferences can be recreated */}
    if(saved)source='market' in saved?{market:saved.market,symbol:saved.symbol,sourceMode:saved.sourceMode}:{market:'crypto'};
    setDraft(source);
    if(saved&&'market' in saved)setFxFields(f=>({...f,start:fxInput(BigInt(saved.body.start_us)),
      end:fxInput(BigInt(saved.body.end_us)),tf:saved.body.timeframe_s,
      horizons:saved.body.horizons_us.map(fxHorizonInput).join(', ')}));
    const params=new URLSearchParams(location.search),raw=params.get('job');
    const format=params.has('job_format')?'streamed':'legacy';
    if(params.has('job_format')&&(raw===null||params.getAll('job_format').length!==1||params.get('job_format')!=='streamed'))throw Error('job_context_conflict');
    if(raw!==null){uuid(raw);if(params.getAll('job').length!==1||saved&&(saved.job_id!==raw||studyFormat(saved)!==format))throw Error('job_context_conflict');setKnownJob({id:raw,format});awaited.current=true;setOpen(true);}
  }catch{setStorageError('Збережені параметри пошкоджено або посилання на запуск некоректне чи суперечить їм. Автоматично нічого не надіслано. Збережіть дані вкладки для відновлення.');}
    return()=>{alive.current=false;gate.current?.abort();preflight.current?.abort();};},[]);
  useEffect(()=>{if(!open||fx)return;const c=new AbortController();nativeDatasets({limit:5,after},c.signal).then(p=>{if(!c.signal.aborted){setDatasets(p.items);setNext(p.next_after);}}).catch(e=>{if(!c.signal.aborted)fail(e);});return()=>c.abort();},[open,after,fx]);
  const updateDraft=(value:StudySourceDraft)=>{
    setDraft(value);
    try{saveStudySource(sessionStorage,value);}catch{/* a preference failure does not change the frozen attempt */}
  };
  const invalidate=()=>{generation.current++;preflight.current?.abort();setPermit(null);setChecking(false);};
  const refreshCatalog=()=>{invalidate();setError(null);reloadCatalog(n=>n+1);};
  useEffect(()=>{
    if(!open||!fx)return;
    const c=new AbortController();
    invalidate();setCatalog(null);setCatalogFailed(false);
    streamedFxSeries(c.signal).then(series=>{
      if(c.signal.aborted)return;
      setCatalog(series);
    }).catch(e=>{if(!c.signal.aborted){setCatalogFailed(true);fail(e,'fx-catalog');}});
    return()=>c.abort();
  },[open,fx,catalogVersion]);
  const symbols=[...new Set(catalog?.map(s=>s.profile.symbol))].sort();
  const symbol=fx&&symbols.includes(draft.symbol)?draft.symbol:symbols[0]??'';
  const options=candidates(catalog??[],symbol);
  const mode=fx&&draft.symbol===symbol?draft.sourceMode:'auto';
  const manual=options.find(s=>s.series_id===mode);
  const loaded=manual?seriesBounds(manual):allSeriesBounds(options);
  const bounds=loaded&&openFxBounds(loaded);
  const loadedTicks=allSeriesBounds(options.filter(s=>s.series_family===TICKS));
  const tickBounds=loadedTicks&&openFxBounds(loadedTicks);
  const setDefaultPeriod=(series:FxSeries[])=>{
    const preferred=series.find(s=>s.series_family===M1)??series[0];
    if(!preferred)return;
    const period=defaultFxPeriod(openFxBounds(seriesBounds(preferred)));
    setFxFields(f=>({...f,start:fxInput(period.start),end:fxInput(period.end)}));
  };
  useEffect(()=>{
    if(!fx||!catalog||intent)return;
    if(draft.sourceMode!=='auto'&&!manual){
      invalidate();setMissingSource(true);updateDraft({market:'fx',symbol,sourceMode:'auto'});
    }else if(draft.symbol!==symbol)updateDraft({market:'fx',symbol,sourceMode:'auto'});
    if((!fxFields.start&&!fxFields.end)||draft.symbol!==symbol)setDefaultPeriod(manual?[manual]:options);
  },[catalog,draft,intent,symbol]);
  const switchMarket=(market:'fx'|'crypto')=>{
    if(market===draft.market)return;
    invalidate();setError(null);setMissingSource(false);
    updateDraft(market==='fx'?fxDefault:{market});
  };
  const chooseSymbol=(nextSymbol:string)=>{
    invalidate();setMissingSource(false);setError(null);
    updateDraft({market:'fx',symbol:nextSymbol,sourceMode:'auto'});
    setDefaultPeriod(candidates(catalog??[],nextSymbol));
  };
  const chooseSource=(sourceMode:string)=>{
    invalidate();setMissingSource(false);setError(null);
    updateDraft({market:'fx',symbol,sourceMode});
  };
  const usePeriod=(period:FxPeriod)=>{
    invalidate();setError(null);
    setFxFields(f=>({...f,start:fxInput(period.start),end:fxInput(period.end)}));
  };
  let period:FxPeriod|null=null;
  try{period={start:BigInt(api.utcInput(fields.start)),end:BigInt(api.utcInput(fields.end))};}
  catch{/* the date inputs may be incomplete */}
  const auto=period?autoSource(options,symbol,period):null;
  const source=period&&manual?(covers(manual,period)?manual:null):auto?.source??null;
  const narrow=period&&auto?.partial?intersection(seriesBounds(auto.partial),period):null;
  const canNarrow=!!(narrow&&narrow.end-narrow.start>=BigInt(fields.tf)*1_000_000n);
  const reserved=!!(fx&&bounds&&period&&period.end>RESERVED_START);
  const outside=reserved?'reserved':fx&&bounds&&period?(period.end>bounds.end?'end':period.start<bounds.start?'start':null):null;
  const order=period&&periodOrder(period);
  const limit=period&&!order&&!outside?studyLimit(period,fields.tf,fx):null;
  const periodIssue=order?'order':outside??(fx&&bounds&&period&&!limit&&!source?'gap':null);
  const horizonIssue=horizonProblem(fields.horizons,fx,period);
  const applyFix=({end,timeframe}:PeriodFix)=>{
    invalidate();setError(null);
    setFields(f=>({...f,...(end===undefined?{}:{end:fxInput(end)}),...(timeframe===undefined?{}:{tf:timeframe})}));
  };
  // Informational only: an unavailable count never blocks the form.
  useEffect(()=>{if(!historyVisible)return;const c=new AbortController();streamed.streamedCapacity(c.signal).then(v=>{if(!c.signal.aborted)setCapacity(v);}).catch(()=>{if(!c.signal.aborted)setCapacity(null);});return()=>c.abort();},[historyVisible,job?.job_id,job?.state]);
  const frozen=intent?.body;
  const selectedRule=frozen?('direction' in frozen?frozen.direction:frozen.side):fields.rule;
  const fvg=selectedRule==='bullish'||selectedRule==='bearish';
  let body:streamed.StreamedBody|null=null;
  const sourceFields=fx?(source&&!reserved?{
    series_family:source.series_family,series_id:source.series_id,revision_id:source.revision_id,
    manifest_sha256:source.manifest_sha256,
  }:null):input?{series_id:input.manifest.series_id,revision_id:input.manifest.revision_id,manifest_sha256:input.manifest_sha256}:null;
  try{if(sourceFields&&!periodIssue&&!limit&&!horizonIssue)body=streamed.streamedBody({...sourceFields,
    start_us:api.utcInput(fields.start),end_us:api.utcInput(fields.end),timeframe_s:fields.tf,
    ...(fvg?{rule:FVG_RULE,direction:selectedRule}:{left:fields.left,right:fields.right,side:selectedRule}),
    horizons_us:fields.horizons.split(',').map(x=>studyHorizon(x,fx)),controls_us:fields.controls.trim()?fields.controls.split(',').map(x=>x.trim()):[],max_delay_us:api.minutes(fields.delay),overlap:fields.overlap,...pathRequest(fields),...(fields.baseline==='on'?{baseline:true}:{})});}catch{/* invalid form is never a request */}
  const canonical=body?JSON.stringify(body):'',id=intent?.job_id??knownJob?.id;
  const format=intent?studyFormat(intent):knownJob?.format??'streamed';
  const fxDiagnostics=intent?'market' in intent:fx&&!knownJob;
  const change=(key:keyof typeof fields,value:string)=>{invalidate();setFields(f=>({...f,[key]:value}));};
  const choose=(d:NativeDataset|null)=>{invalidate();setInput(d);};
  const result=(runId:string,attempt:StudyIntent|null):JobResult=>({
    id:runId,format:attempt?studyFormat(attempt):format,
    expected:attempt?.version==='study-intent-streamed-v1'?attempt:undefined,
  });
  const accept=(value:Job,attempt=intent)=>{
    if(attempt?.version==='study-intent-streamed-v1'&&value.mode!=='native')throw Error('invalid_response');
    setJob(value);
    if(!api.terminal(value))awaited.current=true;
    if(value.run_id&&notified.current!==value.run_id){
      notified.current=value.run_id;callback.current(result(value.run_id,attempt),awaited.current?'awaited':'restored');
    }
  };
  useEffect(()=>{if(!id||storageError)return;const c=new AbortController();let timer:ReturnType<typeof setTimeout>|undefined;
    const poll=async()=>{if(c.signal.aborted)return;if(gate.current){timer=setTimeout(poll,1000);return;}
      gate.current=c;setBusy(true);let done=false;
      try{const status=format==='streamed'?streamed.streamedStatus:api.studyStatus;
        const value=await status(id,c.signal);if(!c.signal.aborted){accept(value);setMissing(false);done=api.terminal(value);setError(null);}}
      catch(e){if(!c.signal.aborted){fail(e);if(e instanceof ApiError&&[401,404,410].includes(e.status))done=true;
        if(e instanceof ApiError&&[404,410].includes(e.status))setMissing(true);}}finally{if(gate.current===c)gate.current=null;if(!c.signal.aborted){setBusy(false);if(!done)timer=setTimeout(poll,2000);}}};
    void poll();return()=>{c.abort();clearTimeout(timer);if(gate.current===c)gate.current=null;};
  },[id,format,reconnect,storageError]);
  const check=async()=>{if(!body||gate.current||storageError)return;preflight.current?.abort();const c=new AbortController();preflight.current=c;const gen=++generation.current,b=body;setPermit(null);setError(null);
    setChecking(true);
    try{
      const proof=await streamed.streamedPreflight(b,c.signal);
      if(proof.fx_evidence&&(proof.fx_evidence.profile.symbol!==symbol||proof.fx_evidence.profile.server!==source?.profile.server)) throw Error('invalid_response');
      if(!c.signal.aborted&&gen===generation.current)setPermit({body:JSON.stringify(b),proof});
    }
    catch(e){if(!c.signal.aborted&&gen===generation.current)fail(e,'study-preflight');}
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
      const frozen={version:'study-intent-streamed-v1' as const,body:{...body,quality_sha256},key:crypto.randomUUID(),job_id:null};
      if(source_record_sha256===null){
        if(!fx||!source)return;
        attempt={...frozen,market:'fx',symbol,sourceMode:mode,proof:{protocol_id,input_ref_id,source_record_sha256}};
      }else attempt={...frozen,proof:{protocol_id,input_ref_id,source_record_sha256}};
    }
    const c=new AbortController();gate.current=c;setBusy(true);setError(null);setRejection(false);
    try{persist(attempt);
      const value=attempt.version==='study-intent-streamed-v1'
        ? await streamed.streamedStart(attempt.body,attempt.key,c.signal)
        : await api.studyStart(attempt.body,attempt.key,c.signal);
      if(c.signal.aborted||!alive.current)return;
      const accepted={...attempt,job_id:value.job_id};
      persist(accepted);awaited.current=true;accept(value,accepted);setPermit(null);
    }catch(e){if(!c.signal.aborted&&alive.current){if(api.rejectedBeforeCreation(e)){setRejection(true);setPermit(null);}fail(e,'study-start');}}finally{if(gate.current===c)gate.current=null;if(alive.current)setBusy(false);}};
  const returnToSetup=()=>{if(gate.current||storageError||!rejection||!intent||intent.job_id||knownJob)return;
    try{clearIntent(sessionStorage,intent);
      invalidate();setIntent(null);setRejection(false);setInput(null);setError(null);setOpen(true);
    }catch{setStorageError('Не вдалося очистити параметри відхиленого запуску. Нова спроба заблокована. Попередній запит збережено в цій вкладці.');}};
  // Leaves a terminal or confirmed-missing job: clears the intent and the job link, never POSTs.
  const leaveJob=()=>{if(gate.current)return;try{
    clearIntent(sessionStorage,intent);const url=new URL(location.href);
    url.searchParams.delete('job');url.searchParams.delete('job_format');
    history.replaceState(null,'',url.pathname+url.search);setIntent(null);setKnownJob(null);setJob(null);setMissing(false);
    notified.current='';awaited.current=false;invalidate();setError(null);setOpen(true);
  }catch{setStorageError('Не вдалося очистити збережені відомості про завершений запуск.');}};
  const cancel=async()=>{if(!id||gate.current||!job||api.terminal(job)||job.state==='committing')return;const c=new AbortController();gate.current=c;setBusy(true);
    try{const cancelJob=format==='streamed'?streamed.streamedCancel:api.studyCancel;
      const value=await cancelJob(id,c.signal);if(!c.signal.aborted)accept(value);}
    catch(e){if(!c.signal.aborted)fail(e);}finally{if(gate.current===c)gate.current=null;if(alive.current){setBusy(false);setReconnect(n=>n+1);}}};
  // Busy server at launch: the request stays frozen, so only the wait-and-retry hint applies.
  const startBusy=!!error?.startBusy&&!!intent&&!id;
  return <section className="study-setup" aria-label="Створення та історія">
    <div className="study-messages">
    {storageError&&<p role="alert" className="error">{storageError}</p>}{error&&<div><p role="alert" className="error">{error.message}
      {(intent||id)&&!startBusy&&' Збережені параметри не зупиняють дослідження на сервері.'}</p>
      {!fxDiagnostics&&error.code&&<details><summary>Технічні деталі</summary><code>{error.code}</code></details>}</div>}
    {intent&&!id&&<div className="research-message"><p>{startBusy?'Параметри збережено. Коли сервер звільниться, натисніть «Повторити той самий запит».':rejection?'Сервер відхилив запит до створення запуску. Поверніться до форми та перевірте дані перед новою спробою.':'Невідомо, чи сервер прийняв запуск. Не створюйте нову спробу. Повторіть збережений запит. Після оновлення сторінки він залишиться доступним. Автоматично запит не повторюється.'}</p><button disabled={busy||!!storageError} onClick={()=>start(true)}>Повторити той самий запит</button>
      {rejection&&<button disabled={busy||!!storageError} onClick={returnToSetup}>Повернутися до форми</button>}</div>}
    {id&&<article className="research-message" aria-label="Стан запуску"><h3>{missing ? 'Запуск не знайдено' : job ? jobLabels[job.state] : 'Відновлення стану запуску'}</h3>
      <details><summary>Ідентифікатор та стан сервера</summary><p className="mono">{id}</p><a href={'?'+new URLSearchParams({view:'research',job:id,...(format==='streamed'?{job_format:'streamed'}:{})})}>Посилання на стан запуску</a>
        {job&&!missing&&<p>{format==='legacy'?'Legacy':job.mode==='native'?'Native · Streamed':'Внутрішні синтетичні · Streamed'} · {job.state} · {job.stage}</p>}</details>
      {job&&!missing&&<><p>{job.state==='cancel_requested'?'Очікуємо завершення поточної роботи.':job.state==='committing'?'Результат зберігається. Скасування вже недоступне.':'Оновлення стану надходять із сервера.'}</p>
        {!fxDiagnostics&&job.error_code&&<details><summary>Технічні деталі</summary><code>{job.error_code}</code></details>}
        {job.run_id&&<button onClick={()=>callback.current(result(job.run_id!,intent),'explicit')}>Відкрити результат</button>}
        {!api.terminal(job)&&<button disabled={busy||job.state==='committing'||job.state==='cancel_requested'} onClick={cancel}>Скасувати дослідження</button>}
        {api.terminal(job)&&<button disabled={busy||!!storageError} onClick={leaveJob}>Нова спроба</button>}
      </>}
      {missing&&<><p>Сервер не знає цього запуску: його могли видалити автоочищенням журналу (невдалі спроби без результату, старші за 30 днів). Автоматичного повтору немає.</p>
        <button disabled={busy||!!storageError} onClick={leaveJob}>Повернутися до форми</button></>}<button disabled={busy} onClick={()=>setReconnect(n=>n+1)}>Оновити стан</button></article>}
    {intent&&!('market' in intent)&&<details><summary>Технічні деталі збереженого запиту</summary>
      {!id&&<p>Повтор використовує ті самі параметри й той самий ключ запиту.</p>}
      <code className="study-frozen">{JSON.stringify(intent)}</code></details>}
    </div>
    <div className="study-layout">
      <section className="research-panel study-form" aria-label="Нове дослідження">
        <div className="section-heading"><h3>Нове дослідження</h3><button className={open?'':'primary'} aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?'Згорнути налаштування':'Налаштувати дослідження'}</button></div>
        {!open&&<p className="muted">Досліджуйте локальні максимуми, мінімуми або формування FVG на історичних даних.</p>}
        {open&&<fieldset disabled={!!intent||!!knownJob||busy||!!storageError}>
        <legend className="sr-only">Дані та параметри</legend>
        <h4>Тип і правило</h4><div className="study-rule">Event Study · дослідження подій</div>
        <div className="study-fields">
        <label>Вбудоване правило <select disabled={fx&&!bounds} value={selectedRule} onChange={e=>change('rule',e.target.value)}>
          <option value="high">Swing High (локальна вершина)</option>
          <option value="low">Swing Low (локальна западина)</option>
          <option value="bullish">FVG Bullish (формування)</option>
          <option value="bearish">FVG Bearish (формування)</option>
        </select></label>
        {!fx&&<label>Версія правила<input readOnly value={fvg?FVG_RULE:'strict-window-swing-v1'} className="mono" /></label>}
        {fvg ? <p className="muted">Три суміжні завершені свічки. Маркер — початок C2, підтвердження — після закриття C3.</p>
          : (['left','right'] as const).map(k=><label key={k}>{k==='left'?'Свічок до події':'Свічок після події'}
            <input disabled={fx&&!bounds} value={frozen&&'side' in frozen?frozen[k]:fields[k]} onChange={e=>change(k,e.target.value)}/></label>)}
        </div>
        <h4>Ринок і дані</h4>
        <div className="observation-filters" role="group" aria-label="Ринок">
          <button aria-pressed={fx} onClick={()=>switchMarket('fx')}>FX · валютні пари</button>
          <button aria-pressed={!fx} onClick={()=>switchMarket('crypto')}>Crypto</button>
        </div>
        {fx ? <>
          {catalog===null&&!catalogFailed&&<p role="status">Завантажуємо список даних…</p>}
          {catalogFailed&&<button onClick={()=>{setError(null);reloadCatalog(n=>n+1);}}>Повторити завантаження каталогу</button>}
          {catalog?.length===0&&<div className="research-message">
            <p>FX-даних ще немає. Імпортуйте хвилинні бари MT5 у розділі «Дані».</p>
            <button onClick={refreshCatalog}>Оновити список даних</button> <button onClick={()=>switchMarket('crypto')}>Перейти на Crypto</button>
          </div>}
          <label>Інструмент <select aria-label="Інструмент" disabled={!symbols.length} value={symbol} onChange={e=>chooseSymbol(e.target.value)}>
            {!symbols.length&&<option value="">—</option>}
            {symbols.map(item=><option key={item} value={item}>{item}</option>)}
          </select></label>
          {(source??manual)&&<p className="study-source-label"><strong>{fxSourceLabel((source??manual)!.series_family)}</strong>
            {mode==='auto'&&<span className="muted"> · вибрано автоматично</span>}</p>}
          <p className="muted">{fxLimitations}</p>
          {missingSource&&<p role="status">Вибрані дані більше недоступні</p>}
          {!periodIssue&&auto?.partialTicks&&mode==='auto'&&<div className="study-source-note">
            <p>Тіки лише частково покривають вибраний період.
              {source?.series_family===M1&&' Тому дослідження піде на хвилинних барах MT5.'}</p>
            {canNarrow&&<button onClick={()=>usePeriod(narrow!)}>Звузити період до тиків</button>}
          </div>}
          {!!options.length&&<details className="study-advanced"><summary>Технічні деталі джерела</summary>
            <p>Версія правила · <code>{fvg?FVG_RULE:'strict-window-swing-v1'}</code></p>
            <label className="study-check"><input type="radio" name="fx-source" checked={!manual} onChange={()=>chooseSource('auto')}/> Автоматично</label>
            {options.map(item=><label className="study-check" key={item.series_id}>
              <input type="radio" name="fx-source" checked={manual?.series_id===item.series_id} onChange={()=>chooseSource(item.series_id)}/>
              <span>{fxSourceLabel(item.series_family)} · {item.profile.server} · {readableUtc(item.coverage.start_us)} — {readableUtc(item.coverage.end_us)} UTC
                <small className="study-frozen">Родина {item.series_family} · серія {item.series_id.slice(0,11)}… · ревізія {item.revision_id.slice(0,8)}… · маніфест {item.manifest_sha256.slice(0,8)}…</small>
              </span>
            </label>)}
            <button onClick={refreshCatalog}>Оновити список даних</button>
          </details>}
        </> : <>
        <label>Інструмент і версія даних <select aria-label="Інструмент і версія даних" value={input?.manifest.revision_id??''} onChange={e=>choose(datasets.find(d=>d.manifest.revision_id===e.target.value)??null)}><option value="">Виберіть збережену версію</option>
          {input&&!datasets.some(d=>d.manifest.revision_id===input.manifest.revision_id)&&<option value={input.manifest.revision_id}>{input.manifest.identity.instrument.symbol} · {input.manifest.revision_id.slice(0,8)}… (pin)</option>}
          {datasets.map(d=><option key={d.manifest.revision_id} value={d.manifest.revision_id}>{d.manifest.identity.instrument.symbol} · {d.manifest.identity.instrument.venue} · {d.manifest.identity.instrument.market==='spot'?'Spot':'USD-M Perpetual'} · {d.manifest.revision_id.slice(0,8)}…</option>)}</select></label>
        <button disabled={after===undefined} onClick={()=>{choose(null);setAfter(undefined);}}>Перші версії</button><button disabled={!next} onClick={()=>{choose(null);setAfter(next!);}}>Наступні версії</button>
        <details><summary>Відкрити закріплену версію</summary>
        <label>UUID закріплення <input value={pin} onChange={e=>setPin(e.target.value)}/></label><button onClick={async()=>{const c=new AbortController();if(gate.current)return;gate.current=c;setBusy(true);try{const p=await nativePin(pin,c.signal);if(!c.signal.aborted)choose(p.dataset);}catch(e){if(!c.signal.aborted)fail(e);}finally{if(gate.current===c)gate.current=null;if(alive.current)setBusy(false);}}}>Знайти за ID</button></details>
        {input&&<details><summary>Вибрана версія · {input.manifest.revision_id.slice(0,8)}…</summary><p className="study-frozen">{input.manifest.identity.instrument.symbol} / {input.manifest.identity.instrument.market}<br/>Версія  {input.manifest.revision_id}<br/>SHA256: {input.manifest_sha256}<br/>Вибір зафіксовано до наступної зміни.</p></details>}
        </>}
        <h4>Період і параметри</h4>
        <div className="study-fields">
        {(['start','end'] as const).map(k=><label key={k}>{k==='start'?'Від (UTC)':'До (UTC, не включно)'}
          <input ref={k==='start'?from:undefined} type="datetime-local" value={fields[k]} disabled={fx&&!bounds}
            min={fx&&bounds?fxInput(bounds.start):undefined} max={fx&&bounds?fxInput(bounds.end):undefined}
            aria-invalid={periodIssue===k||periodIssue==='gap'||k==='end'&&(!!order||reserved||limit?.field==='end')}
            aria-describedby={fx&&bounds?'fx-period-hint':undefined} onChange={e=>change(k,e.target.value)}/></label>)}
        {fx&&bounds&&<div className="study-period-note">
          <p id="fx-period-hint" className="muted">Дані {symbol} є з {fxDate(bounds.start)} до {fxDate(bounds.end-1n)} (UTC)
            {!manual&&tickBounds&&(tickBounds.start>bounds.start||tickBounds.end<bounds.end)&&
              `; тіки — з ${fxDate(tickBounds.start,false)} до ${fxDate(tickBounds.end-1n)}`}{loaded&&loaded.end>RESERVED_START&&`. ${reservedYear}`}</p>
          {outside==='reserved'&&period&&<PeriodAlert title="Період зачіпає 2026 рік" actions={bounds.end<=RESERVED_START
            &&<button onClick={()=>usePeriod(period.start<bounds.end?{...period,end:bounds.end}:defaultFxPeriod(bounds))}>Поставити {fxDate(bounds.end-1n)}</button>}>
            <p>{reservedYear}. Виберіть кінець не пізніше 31.12.2025.</p></PeriodAlert>}
          {outside&&outside!=='reserved'&&period&&<PeriodAlert title="Період поза даними" actions={outside==='end'
            ?<button onClick={()=>usePeriod({...period,end:bounds.end})}>Поставити кінець даних</button>
            :<button onClick={()=>usePeriod({...period,start:bounds.start})}>Поставити початок даних</button>}>
            <p>{outside==='end'
              ?`Дані ${symbol} закінчуються ${fxDate(bounds.end-1n)}. Виберіть кінець не пізніше ${readableUtc(String(bounds.end))} (UTC).`
              :`Дані ${symbol} починаються ${fxDate(bounds.start)}. Виберіть початок не раніше ${readableUtc(String(bounds.start))} (UTC).`}</p>
          </PeriodAlert>}
          {periodIssue==='gap'&&<PeriodAlert title="Період поза даними">
            <p>Виберіть період, який покриває одне з доступних джерел.</p></PeriodAlert>}
        </div>}
        {order&&<div className="study-period-note"><PeriodAlert title={order.title}><p>{order.text}</p></PeriodAlert></div>}
        <div><label>Таймфрейм свічок <select disabled={fx&&!bounds} value={fields.tf} onChange={e=>change('tf',e.target.value)} aria-invalid={limit?.field==='tf'} aria-describedby="study-timeframe-period">
          {Object.entries(timeframeLabels).map(([value,label])=><option key={value} value={value}>{label}</option>)}
        </select></label>
          <p id="study-timeframe-period" className="muted">{timeframePeriod(fields.tf,fx)}</p>
        </div>
        <div><label>Час оцінки ({fx?'год':'хв'}, через кому)<input disabled={fx&&!bounds} value={fields.horizons} onChange={e=>change('horizons',e.target.value)}
            aria-invalid={!!horizonIssue} aria-describedby={horizonIssue?'study-horizons-error':undefined}/>{fx&&<small>Для хвилин додайте «хв» після числа.</small>}</label>
          {horizonIssue&&<p id="study-horizons-error" className="study-field-error">{horizonIssue}</p>}
        </div>
        {limit&&<div className="study-period-note"><PeriodAlert title={limit.title}
          actions={limit.fixes.map(fix=><button key={fix.label} onClick={()=>applyFix(fix)}>{fix.label}</button>)}><p>{limit.text}</p></PeriodAlert></div>}
        </div>
        <label>Точки порівняння (UTC μs, необов’язково)<input disabled={fx&&!bounds} value={fields.controls} onChange={e=>change('controls',e.target.value)}/></label>
        <p className="muted">Вводьте час як мікросекунди UTC. Точки й інтервали мають іти за зростанням без повторів.</p>
        {(!fx||bounds)&&<details className="study-advanced"><summary>Додаткові параметри</summary><div className="study-fields">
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
        </div></details>}
      </fieldset>}
      </section>
      <div className="study-side">
      {open&&<section className="research-panel study-preflight"><h3>Перевірка перед запуском</h3><p>До 20 480 свічок, 8 інтервалів оцінки і 256 заданих точок.</p>
        {!body&&!fx&&<p>Виберіть версію й коректні межі UTC, вирівняні за таймфреймом.</p>}
        {checking&&<p role="status">Перевірка вибраного діапазону…</p>}
        {fx&&!body&&source&&!periodIssue&&!limit&&!horizonIssue&&<p>Перевірте період та інтервали оцінки.</p>}
        {permit&&permit.body===canonical&&(fx?<div role="status" className={permit.proof.available?'study-checked':'research-warning'}>
          {permit.proof.available&&permit.proof.fx_evidence ? <>
            <strong>Перевірку пройдено</strong>
            <p>Повних даних {fxCoveredPercent(permit.proof.fx_evidence)}% · потрібно щонайменше 90%</p>
            {fxCoverageText(permit.proof.fx_evidence)&&<p className="research-coverage-warning">{fxCoverageText(permit.proof.fx_evidence)}</p>}
            <p className="muted">Вихідні й закриття ринку не рахуються: враховано лише бари торгової сесії.</p>
          </> : !permit.proof.available && <>
            <strong>{permit.proof.reason===coverageRefusal?'Перевірка не пройдена: забагато пропусків':'Запуск недоступний'}</strong>
            <p>{permit.proof.message??'Сервер не дозволив запуск для вибраних даних.'}</p>
            {permit.proof.reason===coverageRefusal&&<>
              <p>У цьому періоді були перебої постачальника даних. Неповні бари не заповнюються — їх можна лише виключити, а тут їх забагато.</p>
              <button onClick={()=>from.current?.focus()}>Змінити період</button>
              {source?.series_family===TICKS&&auto?.m1&&<button onClick={()=>chooseSource(auto.m1!.series_id)}>Спробувати хвилинні бари MT5</button>}
            </>}
          </>}
        </div>:<div role="status" className={permit.proof.available?'study-checked':'research-warning'}>
          <strong>{permit.proof.available?'Перевірку пройдено':'Запуск недоступний'}</strong>
          <p>{permit.proof.available?'Повноту підтверджено лише для вибраного джерела та діапазону. Остання виправлена історія, без версій «на той момент».':permit.proof.reason==='native_coverage_unknown'?'Повноту вибраних даних не підтверджено.':permit.proof.reason==='native_store_unconfigured'?'Сховище історичних даних не налаштовано.':'Сервер не дозволив запуск для вибраних даних.'}</p>
          {!permit.proof.available&&<details><summary>Код причини</summary><code>{permit.proof.reason}</code></details>}</div>)}
        {capacity&&<CapacityNote capacity={capacity} warningOnly />}
        <div className="study-actions">
          <button disabled={!body||busy||checking||!!intent||!!knownJob||!!storageError} onClick={check}>Перевірити дані</button>
          <button className="primary" disabled={!body||!permit?.proof.available||permit.body!==canonical||busy||!!intent||!!knownJob||!!storageError} onClick={()=>start()}>Запустити дослідження</button>
        </div>
      </section>}
      {historyPanel(capacity && <CapacityNote capacity={capacity} />,draft.market)}
      </div>
    </div>
  </section>;
}

function CapacityNote({capacity, warningOnly = false}:{capacity:streamed.StudyCapacity; warningOnly?:boolean}){
  const {jobs,runs,retention_days}=capacity;
  const near=(used:string,limit:string)=>BigInt(used)*10n>=BigInt(limit)*9n;
  const full=BigInt(jobs.used)>=BigInt(jobs.limit)&&jobs.prunable==='0';
  const warn = near(jobs.used,jobs.limit)||near(runs.used,runs.limit);
  if (warningOnly && !warn) return null;
  return <div className="study-capacity" role="note" aria-label="Місткість журналу досліджень">
    {!warningOnly&&<p className="muted">Запусків {jobs.used} з {jobs.limit} · результатів {runs.used} з {runs.limit}</p>}
    {warn&&<p className="warning">{warningOnly
      ? full
        ? 'Журнал запусків заповнений · новий запуск може бути відхилено, деталі в історії запусків'
        : 'Журнал майже заповнений · деталі в історії запусків'
      : full
      ?`Журнал запусків заповнений. Невдалі, скасовані й перервані спроби без результату звільняють місце через ${retention_days} днів; збережені результати не видаляються.`
      :`Журнал майже заповнений. Коли місця не стане, буде прибрано невдалі, скасовані й перервані спроби без результату, старші за ${retention_days} днів (зараз ${jobs.prunable}). Збережені результати не видаляються.`}</p>}
  </div>;
}
