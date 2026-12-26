import { useEffect, useRef, useState, type Ref } from 'react';
import * as sync from '../../api/sync';
import { ApiError, errorLabel } from '../../api/client';
import { readIntent, saveIntent, type Intent } from './syncIntent';
import { observedUtc } from './NativeData';

const PAGE=5;
const number = new Intl.NumberFormat('uk-UA', {maximumFractionDigits: 2});
function cycleLimits({max_objects, max_seconds, max_download_bytes}:sync.SyncConfig['limits']) {
  const bytes = Number(max_download_bytes);
  const size = bytes >= 2 ** 20 ? `${number.format(bytes / 2 ** 20)} MiB (${number.format(bytes)} байт)`
    : bytes >= 2 ** 10 ? `${number.format(bytes / 2 ** 10)} KiB (${number.format(bytes)} байт)` : `${number.format(bytes)} байт`;
  return `Ліміт файлів за цикл — ${max_objects} · ${max_seconds} с · ${size}`;
}
const statusLabel:Record<sync.Operation['state'],string>={accepted:'Цикл прийнято',running:'Оновлення триває',succeeded:'Один цикл завершено',failed:'Цикл не завершено',cancelled:'Цикл зупинено',interrupted:'Процес перервано'};
export function outcome(o:sync.Operation):string {
  if(!sync.isTerminal(o))return o.cancellation_requested?'Скасування запитано. Очікуємо завершення поточної роботи; ресурс ще може бути зайнятий.':'Виконується один обмежений цикл історичного оновлення.';
  if(o.state==='succeeded')return 'Завершено один обмежений цикл. Це не підтверджує завантаження всього архіву або повноту покриття.';
  if(o.state==='cancelled')return 'Поточну роботу зупинено. Уже опубліковані ревізії збережено; скасування не відкочує їх.';
  if(o.state==='interrupted')return 'Попередній процес перервано. Автоматичного повтору немає; перевірте результат перед новою спробою.';
  if(o.receipt?.status==='retry')return 'Цикл потребує повтору після усунення причини або завершення періоду очікування. Повтор лише за вашою дією.';
  if(o.receipt?.status==='attention')return 'Потрібна увага до джерела або сховища. Перевірте причини перед новою спробою.';
  return 'Перевірте діагностику перед новою спробою. Автоматичного повтору немає.';
}
function Exact({label,value}:{label:string;value:string}) {
  const [message,setMessage]=useState('');return <div className="sync-exact"><span>{label}: <code>{value}</code></span><button aria-label={`Копіювати ${label}`} onClick={()=>navigator.clipboard.writeText(value).then(()=>setMessage('Скопійовано')).catch(()=>setMessage('Не вдалося скопіювати'))}>Копіювати</button><span role="status">{message}</span></div>;
}
function Job({job,canCancel,cancelling,cancel,refreshNative}:{job:sync.Operation;canCancel:boolean;cancelling:boolean;cancel:()=>void;refreshNative:()=>void}) {
  const [receiptPage,setReceiptPage]=useState(0),[open,setOpen]=useState(false), r=job.receipt;
  return <article className="sync-job" aria-label="Поточне оновлення"><div className="section-heading"><h3>{statusLabel[job.state]}</h3>{canCancel&&<button disabled={cancelling||job.cancellation_requested} onClick={cancel}>Скасувати оновлення</button>}</div>
    <p role="status">{outcome(job)}</p><p className="muted">Покриття невідоме. Результати циклу не є pins дослідницького запуску.</p>
    {job.error_code&&<p className="warning">Код: <code>{job.error_code}</code></p>}
    {r&&<p>Спроб обробки: <strong>{r.attempted}</strong> · результатів у звіті: {r.total_objects}{r.truncated?' · звіт обрізано до 100 результатів':''}.</p>}
    {job.state==='succeeded'&&<button onClick={refreshNative}>Оновити список історичних серій</button>}
    <details onToggle={e=>setOpen(e.currentTarget.open)}><summary>Звіт, точні значення та причини</summary>{open&&<div className="sync-detail-scroll">
      <Exact label="Operation ID" value={job.operation_id}/><Exact label="Config ID" value={job.config_id}/><Exact label="Config fingerprint" value={job.config_fingerprint}/><p>Версія: {job.config_version}<br/>Створено: {observedUtc(job.created_at_us)}<br/>Оновлено: {observedUtc(job.updated_at_us)}</p>
      {r&&<><p>Результат циклу: {r.status} · причина: {r.reason??'—'}</p><p>{Object.entries(r.states).map(([s,n])=>`${s}: ${n}`).join(' · ')}</p>
        {r.objects.slice(receiptPage*PAGE,(receiptPage+1)*PAGE).map((o,i)=><div className="sync-result" key={receiptPage*PAGE+i}><p className="mono break">{o.key}</p><p>{o.state} · спроб {o.attempts} · причина {o.reason??'—'} · наступний дозволений повтор epoch s: {o.next_retry}</p>{o.revision_id&&<Exact label={`Revision ${receiptPage*PAGE+i+1}`} value={o.revision_id}/>}</div>)}
        <div className="native-pages"><button disabled={!receiptPage} onClick={()=>setReceiptPage(n=>n-1)}>Попередні результати</button><span>Сторінка {receiptPage+1}</span><button disabled={(receiptPage+1)*PAGE>=r.objects.length} onClick={()=>setReceiptPage(n=>n+1)}>Наступні результати</button></div></>}
    </div>}</details>
  </article>;
}
export function ManualSync({visible,refreshNative,headingRef,working}:{visible:boolean;refreshNative:()=>void;headingRef:Ref<HTMLHeadingElement>;/** A cycle goes on or its request has no answer yet: the block around must not hide it. */working:()=>void}) {
  const [summary,setSummary]=useState<sync.Summary|null>(null),[plan,setPlan]=useState<sync.Plan|null>(null),[after,setAfter]=useState('0');
  const [intent,setIntent]=useState<Intent|null>(null),[job,setJob]=useState<sync.Operation|null>(null),[storageError,setStorageError]=useState(false);
  const [error,setError]=useState(''),[busy,setBusy]=useState(false),[cancelBusy,setCancelBusy]=useState(false),[ready,setReady]=useState(false);
  const [history,setHistory]=useState<Awaited<ReturnType<typeof sync.syncOperations>>|null>(null),[historyAfter,setHistoryAfter]=useState('');
  const [tabVisible,setTabVisible]=useState(document.visibilityState==='visible'),[reconnect,setReconnect]=useState(0);
  const gate=useRef(false), generation=useRef(0), controller=useRef<AbortController|null>(null), cancelController=useRef<AbortController|null>(null);
  const currentId=useRef<string|null>(null);
  const config=summary?.config??null, unresolved=!!intent&&!job, nonterminal=!!job&&!sync.isTerminal(job);
  const bound=!!config&&!!intent&&sync.sameConfig(sync.bodyFor(config),intent.body);
  const persist=(value:Intent)=>{try{saveIntent(sessionStorage,value);currentId.current=value.operation_id;setIntent(value);}catch(e){setStorageError(true);throw e;}};
  useEffect(()=>{try{const saved=readIntent(sessionStorage);currentId.current=saved?.operation_id??null;setIntent(saved);}catch{setStorageError(true);}setReady(true);
    const change=()=>setTabVisible(document.visibilityState==='visible');document.addEventListener('visibilitychange',change);
    return()=>{generation.current++;controller.current?.abort();cancelController.current?.abort();document.removeEventListener('visibilitychange',change);};
  },[]);
  const unfinished=nonterminal||unresolved&&!intent.operation_id;
  // Once for each of them, so whoever closes the block afterwards keeps it closed.
  useEffect(()=>{if(unfinished)working();},[unfinished]);
  const begin=()=>{if(gate.current)return null;gate.current=true;const c=new AbortController();controller.current?.abort();controller.current=c;setBusy(true);setError('');return {c,g:++generation.current};};
  const valid=(t:{c:AbortController;g:number})=>!t.c.signal.aborted&&t.g===generation.current;
  const finish=(t:{c:AbortController;g:number})=>{if(valid(t)){gate.current=false;setBusy(false);}};
  const acceptConfig=(s:sync.Summary)=>{setSummary(s);setPlan(null);setAfter('0');};
  const loadConfig=async()=>{const t=begin();if(!t)return;try{const s=await sync.syncConfig(t.c.signal);if(valid(t))acceptConfig(s);}catch(e){if(valid(t)){setSummary(null);setPlan(null);setError(errorLabel(e));}}finally{finish(t);}};
  useEffect(()=>{if(ready)void loadConfig();},[ready]);
  // Reconnect only the explicitly persisted/selected ID, never an arbitrary history row.
  useEffect(()=>{
    if(!ready||!intent?.operation_id||!visible||!tabVisible||busy)return;
    const c=new AbortController();let timer:ReturnType<typeof setTimeout>|undefined, delay=1500;
    const id=intent.operation_id,body=intent.body;
    const poll=async()=>{try{const o=await sync.syncOperation(id,body,c.signal);if(c.signal.aborted||currentId.current!==id)return;setJob(previous=>previous?.operation_id===id&&(BigInt(previous.updated_at_us)>BigInt(o.updated_at_us)||sync.isTerminal(previous)&&!sync.isTerminal(o)||previous.cancellation_requested&&!o.cancellation_requested)?previous:o);delay=1500;if(!sync.isTerminal(o))timer=setTimeout(poll,delay);}
      catch(e){if(!c.signal.aborted){setError(errorLabel(e));delay=Math.min(delay*2,15000);timer=setTimeout(poll,delay);}}};
    // A terminal job is read once on reload/selection, then polling stops.
    void poll();return()=>{c.abort();clearTimeout(timer);};
  },[ready,intent,visible,tabVisible,busy,reconnect]);
  const loadPlan=async(offset='0')=>{if(!config)return;const t=begin();if(!t)return;setPlan(null);
    try{const s=await sync.syncConfig(t.c.signal);if(!valid(t))return;
      if(!s.config||!sync.sameConfig(sync.bodyFor(config),sync.bodyFor(s.config))){acceptConfig(s);throw Error('config_changed');}
      setSummary(s);const p=await sync.syncPlan(s.config,offset,PAGE,t.c.signal);if(valid(t)){setPlan(p);setAfter(offset);}
    }catch(e){if(valid(t))setError(e instanceof Error&&e.message==='config_changed'?'Налаштування сервера змінилися. Перегляньте новий план.':errorLabel(e));}finally{finish(t);}};
  const start=async(recover=false)=>{
    if(storageError||!config||(!recover&&!plan))return;const t=begin();if(!t)return;
    // An uncertain mutation owns its exact original key/body until resolved.
    try{const s=await sync.syncConfig(t.c.signal);if(!valid(t))return;
      const body=recover?intent?.body:sync.bodyFor(config);
      if(!body||!s.config||s.state!=='enabled'||!sync.sameConfig(body,sync.bodyFor(s.config))){acceptConfig(s);throw Error('config_changed');}
      setSummary(s);let attempt:Intent;
      if(recover){if(!intent?.key||intent.operation_id)return;attempt=intent;}
      else{if(intent&&!job||job&&!sync.isTerminal(job))return;attempt={body,key:crypto.randomUUID(),operation_id:null};persist(attempt);setJob(null);}
      // Storage is durable before the POST. A response/storage failure retains this key.
      const o=await sync.syncStart(attempt.body,attempt.key!,t.c.signal);if(!valid(t))return;
      persist({...attempt,operation_id:o.operation_id});setJob(o);setPlan(null);
    }catch(e){if(valid(t)){if(e instanceof ApiError&&['sync_config_conflict','idempotency_conflict','sync_disabled'].includes(e.code))setPlan(null);
      setError(e instanceof Error&&e.message==='config_changed'?'Налаштування сервера змінилися або запуск вимкнено. Стару спробу збережено; новий план потребує перегляду.':errorLabel(e));}}
    finally{finish(t);}
  };
  const cancel=async()=>{if(!intent?.operation_id||!job||!bound||cancelController.current)return;
    const c=new AbortController();cancelController.current=c;setCancelBusy(true);setError('');
    try{const o=await sync.syncCancel(intent.operation_id,intent.body,c.signal);if(!c.signal.aborted&&currentId.current===o.operation_id)setJob(previous=>previous?.operation_id===o.operation_id&&sync.isTerminal(previous)&&!sync.isTerminal(o)?previous:o);}
    catch(e){if(!c.signal.aborted&&currentId.current===intent.operation_id)setError(errorLabel(e));}finally{if(!c.signal.aborted){cancelController.current=null;setCancelBusy(false);setReconnect(n=>n+1);}}};
  const loadHistory=async(offset='')=>{const t=begin();if(!t)return;try{const p=await sync.syncOperations(offset,PAGE,t.c.signal);if(valid(t)){setHistory(p);setHistoryAfter(offset);}}catch(e){if(valid(t))setError(errorLabel(e));}finally{finish(t);}};
  const selectHistory=(o:sync.Operation)=>{if(gate.current||unresolved||nonterminal||storageError)return;try{persist({body:{config_id:o.config_id,config_version:o.config_version,config_fingerprint:o.config_fingerprint},key:null,operation_id:o.operation_id});setJob(o);}catch{setStorageError(true);}};
  return <section className="manual-sync data-card" aria-labelledby="sync-title">
    <h3 id="sync-title" ref={headingRef} tabIndex={-1}>Оновлення історії</h3>
    <p className="muted">Перегляньте план і підтвердьте один обмежений цикл.</p>
    <ol className="sync-steps" aria-label="Етапи підготовки">
      <li aria-current={!config?'step':undefined}>Налаштування</li>
      <li aria-current={config&&!plan?'step':undefined}>План</li>
      <li aria-current={plan?'step':undefined}>Підтвердження</li>
    </ol>
    {busy&&<p role="status">Очікування відповіді сервера…</p>}{error&&<p className="warning" role="alert">{error} Невизначений запит запуску повторюється лише з тим самим ключем.</p>}
    {storageError&&<p role="alert" className="error">Не вдалося прочитати або зберегти поточну спробу в браузері. Запуск заблоковано: спочатку відновіть запис цієї вкладки.</p>}
    {summary?.state==='unconfigured'&&<p className="empty">Ручне оновлення не налаштовано. Зареєструйте конфігурацію під час запуску локального сервера.</p>}
    {config&&<div className="sync-config"><p className="sync-summary"><span className="badge">{summary?.state==='enabled'?'Запуск дозволено':'Запуск вимкнено'}</span> UTC {config.start} — {config.end} (кінець не включено)</p><p>{config.instruments.map(i=>`${i.symbol} · Binance ${i.market==='spot'?'Spot':'USD-M'} / aggTrade`).join(' · ')}</p>
      {!plan && <p>{cycleLimits(config.limits)}</p>}
      {summary?.state==='disabled'&&<p className="muted">Можна переглянути план. Для запуску потрібне ввімкнення на сервері.</p>}
      <details><summary>Профілі та обмеження</summary><div className="sync-detail-scroll"><Exact label="Registered config ID" value={config.config_id}/><Exact label="Registered fingerprint" value={config.fingerprint}/><p>{config.version} · покриття невідоме · оновлення перевірених об’єктів: {config.refresh_verified?'так':'ні'}</p><p>Спроб на об’єкт: {config.limits.max_attempts} · timeout {config.limits.timeout} с · пауза повтору {config.limits.retry_seconds} с</p>{config.instruments.map(i=><p key={i.symbol+i.market}>{i.symbol} / {i.market} · {i.variant} · {i.identity.source_profile_version} · {i.identity.time_profile} · {i.identity.numeric_profile.id} · {i.identity.instrument_spec_version}</p>)}</div></details>
    </div>}
    {!plan&&!busy&&config&&<p className="empty">План ще не прочитано. До перевірки плану кількість джерел невідома.</p>}
    <div className="data-actions">
      <button className={config?undefined:'primary'} disabled={busy} onClick={loadConfig}>Перевірити налаштування</button>
      <button className={config&&!plan?'primary':undefined} disabled={busy||!config} onClick={()=>loadPlan()}>Переглянути план</button>
    </div>
    {plan&&config&&<article className="sync-plan" aria-label="План оновлення">
      <h4>План одного циклу</h4>
      <div className="sync-plan-summary"><strong>У плані {plan.total} файлів · показано {plan.items.length}</strong><p>{cycleLimits(config.limits)}</p></div>
      {plan.items.length > 0 && <table className="sync-plan-table"><thead><tr><th scope="col">Період UTC</th><th scope="col">Інструмент / потік</th></tr></thead><tbody>
        {plan.items.map(i=><tr key={i.key}><td className="mono">{i.period}</td><td>{i.symbol} · {i.market==='spot'?'Spot':'USD-M'} · aggTrade</td></tr>)}
      </tbody></table>}
      <p className="catalog-check">Доступність файлів не перевірено. Покриття невідоме.</p>
      <div className="data-actions sync-plan-actions"><button disabled={busy||after==='0'} onClick={()=>loadPlan()}>Початок плану</button><button disabled={busy||!plan.next_after} onClick={()=>loadPlan(plan.next_after!)}>Наступна сторінка плану</button>
      <button className="primary" disabled={busy||storageError||summary?.state!=='enabled'||unresolved||nonterminal||plan.total==='0'} onClick={()=>start()}>Підтвердити й запустити один цикл</button>
      </div>
    </article>}
    {intent&&!job&&<div className="sync-pending"><p role="status">{intent.operation_id?'Відновлення відомої операції…':'Результат попередньої спроби невідомий. Нову операцію не створено в інтерфейсі.'}</p>{!intent.operation_id&&<button disabled={busy||!bound||storageError||summary?.state!=='enabled'} onClick={()=>start(true)}>Повторити той самий запит</button>}</div>}
    {intent&&config&&!bound&&<p className="warning">Збережена операція належить іншій конфігурації. Її ключ і параметри збережено без підміни; запуск і скасування тут недоступні.</p>}
    {job&&<Job key={job.operation_id} job={job} canCancel={bound&&!sync.isTerminal(job)} cancelling={cancelBusy} cancel={cancel} refreshNative={refreshNative}/>}
    <details><summary>Збережені операції</summary><p className="muted">Список за ідентифікатором, не за часом. Виберіть потрібну операцію явно.</p><button disabled={busy} onClick={()=>loadHistory()}>Прочитати історію</button>{history&&<><ul className="sync-history">{history.items.map(o=><li key={o.operation_id}><div><span>{statusLabel[o.state]} · {observedUtc(o.created_at_us)}</span><code>{o.operation_id}</code></div><button disabled={busy||unresolved||nonterminal||storageError} onClick={()=>selectHistory(o)}>Вибрати операцію</button></li>)}</ul><div className="native-pages"><button disabled={busy||!historyAfter} onClick={()=>loadHistory()}>Початок історії</button><button disabled={busy||!history.next_after} onClick={()=>loadHistory(history.next_after!)}>Наступні операції</button></div>{history.next_after&&<p className="muted">Показано лише сторінку історії.</p>}</>}</details>
  </section>;
}
