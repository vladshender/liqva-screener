import {useEffect,useRef,useState} from 'react';
import {ApiError,errorLabel} from '../../api/client';
import {nativeDatasets,nativePin,uuid,type NativeDataset} from '../../api/native';
import * as api from '../../api/studyJobs';
import {readIntent,saveIntent,STUDY_INTENT,type StudyIntent} from './studyIntent';

export function StudySetup({sessionLost,onResult}:{sessionLost:(e:unknown)=>void;onResult:(id:string|null)=>void}) {
  const [open,setOpen]=useState(false),[intent,setIntent]=useState<StudyIntent|null>(null),[storageError,setStorageError]=useState('');
  const [job,setJob]=useState<api.StudyJob|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false),[reconnect,setReconnect]=useState(0);
  const [datasets,setDatasets]=useState<NativeDataset[]>([]),[after,setAfter]=useState<string|undefined>(),[next,setNext]=useState<string|null>(null),[input,setInput]=useState<NativeDataset|null>(null),[pin,setPin]=useState('');
  const [fields,setFields]=useState({start:'2025-01-01T00:00',end:'2025-01-01T00:07',tf:'60',left:'1',right:'1',side:'high',horizons:'1,2',controls:'',delay:'0',overlap:'allow'});
  const [permit,setPermit]=useState<{body:string;available:boolean;reason:string|null;quality_sha256:string|null}|null>(null);
  const gate=useRef<AbortController|null>(null),preflight=useRef<AbortController|null>(null),generation=useRef(0),alive=useRef(true),notified=useRef(''),callback=useRef(onResult);callback.current=onResult;
  const [knownId,setKnownId]=useState<string|null>(null);
  // Ephemeral proof from the latest same-key POST, never trusted from browser storage.
  // After reload the user may explicitly recheck that original body/key.
  const [rejection,setRejection]=useState(false);
  const fail=(e:unknown)=>{if(e instanceof ApiError&&e.status===401)sessionLost(e);else setError(errorLabel(e));};
  const persist=(value:StudyIntent)=>{try{saveIntent(sessionStorage,value);setIntent(value);}catch(e){setStorageError('Browser intent не збережено. POST заблоковано; відновіть запис вкладки.');throw e;}};
  useEffect(()=>{alive.current=true;try{
    const saved=readIntent(sessionStorage);setIntent(saved);
    const params=new URLSearchParams(location.search),raw=params.get('job');
    if(raw!==null){uuid(raw);if(params.getAll('job').length!==1||saved&&saved.job_id!==raw)throw Error('job_context_conflict');setKnownId(raw);setOpen(true);}
  }catch{setStorageError('Пошкоджений browser intent або некоректний/конфліктний job link. Автоматичного POST немає; збережіть запис вкладки для recovery.');}
    return()=>{alive.current=false;gate.current?.abort();preflight.current?.abort();};},[]);
  useEffect(()=>{if(!open)return;const c=new AbortController();nativeDatasets({limit:5,after},c.signal).then(p=>{if(!c.signal.aborted){setDatasets(p.items);setNext(p.next_after);}}).catch(e=>{if(!c.signal.aborted)fail(e);});return()=>c.abort();},[open,after]);
  let body:api.StudyBody|null=null;
  try{if(input)body=api.studyBody({series_id:input.manifest.series_id,revision_id:input.manifest.revision_id,manifest_sha256:input.manifest_sha256,
    start_us:api.utcInput(fields.start),end_us:api.utcInput(fields.end),timeframe_s:fields.tf,left:fields.left,right:fields.right,side:fields.side,
    horizons_us:fields.horizons.split(',').map(x=>api.minutes(x.trim())),controls_us:fields.controls.trim()?fields.controls.split(',').map(x=>x.trim()):[],max_delay_us:api.minutes(fields.delay),overlap:fields.overlap});}catch{/* invalid form is never a request */}
  const canonical=body?JSON.stringify(body):'',id=intent?.job_id??knownId;
  const change=(key:keyof typeof fields,value:string)=>{generation.current++;preflight.current?.abort();setPermit(null);setFields(f=>({...f,[key]:value}));};
  const choose=(d:NativeDataset|null)=>{generation.current++;preflight.current?.abort();setPermit(null);setInput(d);};
  const accept=(value:api.StudyJob)=>{setJob(value);if(value.state==='succeeded'&&value.run_id&&notified.current!==value.run_id){notified.current=value.run_id;callback.current(value.run_id);}};
  useEffect(()=>{if(!id||storageError)return;const c=new AbortController();let timer:ReturnType<typeof setTimeout>|undefined;
    const poll=async()=>{if(c.signal.aborted)return;if(gate.current){timer=setTimeout(poll,1000);return;}
      gate.current=c;setBusy(true);let done=false;
      try{const value=await api.studyStatus(id,c.signal);if(!c.signal.aborted){accept(value);done=api.terminal(value);setError('');}}
      catch(e){if(!c.signal.aborted){fail(e);if(e instanceof ApiError&&[401,404,410].includes(e.status))done=true;}}finally{if(gate.current===c)gate.current=null;if(!c.signal.aborted){setBusy(false);if(!done)timer=setTimeout(poll,2000);}}};
    void poll();return()=>{c.abort();clearTimeout(timer);if(gate.current===c)gate.current=null;};
  },[id,reconnect,storageError]);
  const check=async()=>{if(!body||gate.current||storageError)return;preflight.current?.abort();const c=new AbortController();preflight.current=c;const gen=++generation.current,b=body;setPermit(null);setError('');
    try{const p=await api.studyPreflight(b,c.signal);if(!c.signal.aborted&&gen===generation.current)setPermit({body:JSON.stringify(b),available:p.available,reason:p.reason,quality_sha256:p.quality_sha256});}catch(e){if(!c.signal.aborted&&gen===generation.current)fail(e);}};
  const start=async(retry=false)=>{if(gate.current||storageError||knownId)return;const selected=retry?intent?.body:body;
    if(!selected||(!retry&&(intent!==null||!permit?.available||permit.body!==JSON.stringify(selected)))||retry&&(!intent||intent.job_id))return;
    const frozen=retry?selected:api.studyBody({...selected,...(permit?.quality_sha256?{quality_sha256:permit.quality_sha256}:{})});
    const c=new AbortController();gate.current=c;setBusy(true);setError('');setRejection(false);
    try{const attempt=retry?intent!:{version:'study-intent-v1' as const,body:frozen,key:crypto.randomUUID(),job_id:null};persist(attempt);callback.current(null);
      const value=await api.studyStart(attempt.body,attempt.key,c.signal);if(c.signal.aborted||!alive.current)return;
      persist({...attempt,job_id:value.job_id});accept(value);setPermit(null);
    }catch(e){if(!c.signal.aborted&&alive.current){if(api.rejectedBeforeCreation(e)){setRejection(true);setPermit(null);}fail(e);}}finally{if(gate.current===c)gate.current=null;if(alive.current)setBusy(false);}};
  const returnToSetup=()=>{if(gate.current||storageError||!rejection||!intent||intent.job_id||knownId)return;
    try{if(JSON.stringify(readIntent(sessionStorage))!==JSON.stringify(intent))throw Error('intent_changed');
      sessionStorage.removeItem(STUDY_INTENT);if(sessionStorage.getItem(STUDY_INTENT)!==null)throw Error('intent_not_removed');
      generation.current++;preflight.current?.abort();setIntent(null);setRejection(false);setPermit(null);setInput(null);setError('');setOpen(true);
    }catch{setStorageError('Не вдалося очистити rejected intent. Новий POST заблоковано; frozen body/key збережено в поточному контексті.');}};
  const cancel=async()=>{if(!id||gate.current||!job||api.terminal(job)||job.state==='committing')return;const c=new AbortController();gate.current=c;setBusy(true);
    try{const value=await api.studyCancel(id,c.signal);if(!c.signal.aborted)accept(value);}catch(e){if(!c.signal.aborted)fail(e);}finally{if(gate.current===c)gate.current=null;if(alive.current){setBusy(false);setReconnect(n=>n+1);}}};
  return <section className="study-setup" aria-label="Event Study setup"><button onClick={()=>setOpen(v=>!v)}>{open?'Згорнути setup':'Нове дослідження'}</button>
    {storageError&&<p role="alert" className="error">{storageError}</p>}{error&&<p role="alert" className="error">{error} Збережений intent не означає, що серверне завдання зупинено.</p>}
    {intent&&!id&&<div className="research-message"><p>{rejection?'Сервер однозначно відхилив POST до створення job. Можна явно повернутися до setup; потрібен новий preflight.':'Результат POST невідомий. Frozen body/key збережено; нову спробу не створюйте. Після reload цей самий intent можна явно перевірити повторно.'}</p><button disabled={busy||!!storageError} onClick={()=>start(true)}>Повторити той самий intent</button>
      {rejection&&<button disabled={busy||!!storageError} onClick={returnToSetup}>Повернутися до editable setup</button>}</div>}
    {id&&<article className="research-message" aria-label="Study job"><h3>Event Study / {job?.state??'відновлення status'}</h3><p className="mono">{id}</p><a href={'?'+new URLSearchParams({view:'research',job:id})}>Посилання на job status</a>
      {job&&<><p>Stage: {job.stage} · {job.error_code??'без error code'}</p><p>{job.state==='cancel_requested'?'Скасування запитано; очікуємо actual worker exit.':job.state==='committing'?'Публікація результату; скасування вже advisory.':'Стан визначає сервер; відсотки не обчислюються.'}</p>
        {job.run_id&&<button onClick={()=>callback.current(job.run_id!)}>Відкрити результат</button>}
        {!api.terminal(job)&&<button disabled={busy||job.state==='committing'||job.state==='cancel_requested'} onClick={cancel}>Скасувати дослідження</button>}
        {api.terminal(job)&&<button disabled={busy||!!storageError} onClick={()=>{try{sessionStorage.removeItem(STUDY_INTENT);if(sessionStorage.getItem(STUDY_INTENT)!==null)throw Error();const url=new URL(location.href);url.searchParams.delete('job');history.replaceState(null,'',url.pathname+url.search);setIntent(null);setKnownId(null);setJob(null);setPermit(null);setOpen(true);}catch{setStorageError('Не вдалося очистити terminal intent.');}}}>Нова спроба з новим ключем</button>}
      </>}<button disabled={busy} onClick={()=>setReconnect(n=>n+1)}>Прочитати status</button></article>}
    {intent&&<details><summary>Frozen intent / exact body та key</summary><code className="study-frozen">{JSON.stringify(intent)}</code></details>}
    {open&&<><h3>Нове Event Study</h3><p className="muted">Built-in strict swing · completed-close · latest-final, не PIT. Forward returns, не trade PnL. Eligibility визначає actual preflight; native coverage unknown не обходиться.</p>
      <div className="research-protocol"><fieldset disabled={!!intent||!!knownId||busy}><legend>Input та протокол</legend>
        <label>Native dataset <select aria-label="Native dataset" value={datasets.some(d=>d===input)?input?.manifest.revision_id:''} onChange={e=>choose(datasets.find(d=>d.manifest.revision_id===e.target.value)??null)}><option value="">Виберіть actual snapshot</option>{datasets.map(d=><option key={d.manifest.revision_id} value={d.manifest.revision_id}>{d.manifest.identity.instrument.symbol} / {d.manifest.identity.instrument.market}</option>)}</select></label>
        <button disabled={after===undefined} onClick={()=>setAfter(undefined)}>Перші inputs</button><button disabled={!next} onClick={()=>setAfter(next!)}>Наступні inputs</button>
        <label>Existing pin UUID <input value={pin} onChange={e=>setPin(e.target.value)}/></label><button onClick={async()=>{const c=new AbortController();if(gate.current)return;gate.current=c;setBusy(true);try{const p=await nativePin(pin,c.signal);if(!c.signal.aborted)choose(p.dataset);}catch(e){if(!c.signal.aborted)fail(e);}finally{if(gate.current===c)gate.current=null;if(alive.current)setBusy(false);}}}>Resolve pin</button>
        {input&&<p className="study-frozen">{input.manifest.identity.instrument.symbol} / {input.manifest.identity.instrument.market}<br/>Revision: {input.manifest.revision_id}<br/>SHA256: {input.manifest_sha256}<br/>Frozen selection; active snapshot не підміняється автоматично.</p>}
        {(['start','end'] as const).map(k=><label key={k}>{k==='start'?'Від UTC':'До UTC / exclusive'}<input type="datetime-local" value={fields[k]} onChange={e=>change(k,e.target.value)}/></label>)}
        <label>TF <select value={fields.tf} onChange={e=>change('tf',e.target.value)}><option value="60">1m</option><option value="300">5m</option><option value="900">15m</option></select></label>
        <label>Swing side <select value={fields.side} onChange={e=>change('side',e.target.value)}><option>high</option><option>low</option></select></label>
        {(['left','right','horizons'] as const).map(k=><label key={k}>{k==='horizons'?'Horizons / хв, sorted unique':k}<input value={fields[k]} onChange={e=>change(k,e.target.value)}/></label>)}
        <details><summary>Advanced protocol</summary><label>Fixed controls / UTC μs, sorted unique<input value={fields.controls} onChange={e=>change('controls',e.target.value)}/></label><label>Max delay / хв<input value={fields.delay} onChange={e=>change('delay',e.target.value)}/></label><label>Overlap<select value={fields.overlap} onChange={e=>change('overlap',e.target.value)}><option>allow</option><option>reject</option></select></label></details>
      </fieldset><div className="research-message"><h3>Перевірка перед запуском</h3><p>≤4096 TF bars · ≤8 horizons · ≤256 fixed controls · без random sampler / bootstrap.</p>
        {!body&&<p>Виберіть input і валідний epoch-aligned діапазон UTC та протокол.</p>}
        <button disabled={!body||busy||!!intent||!!knownId||!!storageError} onClick={check}>Перевірити preflight</button>
        {permit&&permit.body===canonical&&<p role="status">{permit.available?'Preflight дозволяє запуск':`Запуск недоступний: ${permit.reason}`}</p>}
        {permit?.available&&permit.quality_sha256&&<p>Published-source-complete для вибраного input/range; latest-final, не market-complete/PIT.</p>}
        <button className="primary" disabled={!body||!permit?.available||permit.body!==canonical||busy||!!intent||!!knownId||!!storageError} onClick={()=>start()}>Запустити Event Study</button>
      </div></div></>}
  </section>;
}
