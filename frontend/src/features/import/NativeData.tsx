import { useEffect, useRef, useState } from 'react';
import * as native from '../../api/native';
import { ApiError } from '../../api/client';

type Selection = { kind: 'active'; series: string; revision: string } | { kind: 'pin'; id: string };
const PAGE = 5;
const DETAILS_PAGE = 10;
const shortId = (id: string) => id.slice(0, 8) + '…';
// Display retains all six microsecond digits; out-of-range values keep their exact string.
export function observedUtc(value: string): string {
  try {
    if (!/^(0|[1-9][0-9]*)$/.test(value)) return `UTC µs ${value}`;
    const us = BigInt(value), ms = us / 1000n;
    if (ms > 8640000000000000n) return `UTC µs ${value}`;
    const iso = new Date(Number(ms)).toISOString();
    if (!/^\d{4}-/.test(iso)) return `UTC µs ${value}`;
    return iso.slice(0, -1) + (us % 1000n).toString().padStart(3, '0') + 'Z';
  } catch { return `UTC µs ${value}`; }
}
const reason = (e: unknown) => e instanceof ApiError && (e.status === 410 || e.status === 404)
  ? 'Зафіксована ревізія або manifest недоступні. Іншу ревізію не підставлено.'
  : 'Не вдалося прочитати metadata. Перевірте доступність сховища та повторіть.';
function Copy({ label, value }: {label: string; value: string}) {
  const [message, setMessage] = useState('');
  return <div className="native-copy"><span>{label}: <code>{value}</code></span><button onClick={() => navigator.clipboard.writeText(value).then(() => setMessage('Скопійовано')).catch(() => setMessage('Не вдалося скопіювати'))} aria-label={`Копіювати ${label}`}>Копіювати</button><span role="status">{message}</span></div>;
}
function Details({data, selection}: {data: native.NativeDataset; selection: Selection}) {
  const m=data.manifest, i=m.identity;
  const [open,setOpen]=useState(false), [partitionPage,setPartitionPage]=useState(0), [sourcePage,setSourcePage]=useState(0);
  const partitions = Object.entries(m.partitions), sources = Object.entries(m.sources);
  return <section className="native-details" aria-label="Деталі native ревізії"><h3>{i.instrument.symbol} · {i.instrument.market === 'spot' ? 'Spot' : 'USD-M'} / {i.feed.toUpperCase()}</h3>
    <p>{selection.kind === 'pin' ? 'Зафіксована ревізія pin' : 'Вибрана активна ревізія'} · metadata доступні</p>
    <p>Файл manifest відповідає metadata. Наявність файлів даних та їх цілісність не перевірено; можливість повторного запуску невідома.</p>
    <p>Покриття невідоме: дати спостережень не доводять повноту. Native графіки та Inspector ще недоступні.</p>
    <details onToggle={e=>setOpen(e.currentTarget.open)}><summary>Профілі, джерела та точні значення</summary>
      {open && <div className="native-detail-scroll">
      <Copy label="Series ID" value={m.series_id}/><Copy label="Revision ID" value={m.revision_id}/><Copy label="Manifest SHA256" value={data.manifest_sha256}/>
      <Copy label="Observed UTC µs" value={m.observed_at_us}/>
      {selection.kind === 'pin' && <Copy label="Pin ID" value={selection.id}/>}
      <p>Джерело: {i.source_profile} · {i.source_profile_version}<br/>Час: {i.time_profile}<br/>Специфікація: {i.instrument_spec_version}<br/>Числовий профіль: {i.numeric_profile.id} · precision {i.numeric_profile.precision} · price scale {i.numeric_profile.price_scale} · qty scale {i.numeric_profile.qty_scale}<br/>Writer: {m.writer.id} · schema {i.schema_version} · normalizer {i.normalizer_version} · {m.writer.compression}</p>
      <h4>Спостережені partitions</h4><div aria-label="Сторінка partitions">{partitions.slice(partitionPage*DETAILS_PAGE,(partitionPage+1)*DETAILS_PAGE).map(([day,p])=><div key={day} data-testid="native-partition"><p>{day} · записів {p.rows} · покриття {p.coverage}</p><Copy label={`SHA256 ${day}`} value={p.sha256}/><Copy label={`Semantic SHA256 ${day}`} value={p.semantic_sha256}/></div>)}</div>
      <div className="native-pages"><button disabled={partitionPage===0} onClick={()=>setPartitionPage(n=>n-1)}>Попередні partitions</button><span>Сторінка {partitionPage+1}</span><button disabled={(partitionPage+1)*DETAILS_PAGE>=partitions.length} onClick={()=>setPartitionPage(n=>n+1)}>Наступні partitions</button></div>
      <h4>Походження</h4><div aria-label="Сторінка джерел">{sources.slice(sourcePage*DETAILS_PAGE,(sourcePage+1)*DETAILS_PAGE).map(([key,s])=><div key={key} data-testid="native-source"><p>{s.period} · {s.profile} · {s.variant} · {s.qualification}</p><Copy label={`Source SHA256 ${s.period}`} value={s.sha256}/></div>)}</div>
      <div className="native-pages"><button disabled={sourcePage===0} onClick={()=>setSourcePage(n=>n-1)}>Попередні джерела</button><span>Сторінка {sourcePage+1}</span><button disabled={(sourcePage+1)*DETAILS_PAGE>=sources.length} onClick={()=>setSourcePage(n=>n+1)}>Наступні джерела</button></div>
      </div>}
    </details>
  </section>;
}
export function NativeData({refreshToken=0}:{refreshToken?:number}) {
  const [status,setStatus]=useState<native.NativeStatus|null>(null), [busy,setBusy]=useState(true), [error,setError]=useState('');
  const [datasets,setDatasets]=useState<native.Page<native.NativeDataset>|null>(null), [pins,setPins]=useState<native.Page<native.NativePin>|null>(null);
  const [datasetAfter,setDatasetAfter]=useState<string|undefined>(), [pinAfter,setPinAfter]=useState<string|undefined>();
  const [selection,setSelection]=useState<Selection|null>(null), [detail,setDetail]=useState<native.NativeDataset|null>(null), [detailError,setDetailError]=useState(''), [detailBusy,setDetailBusy]=useState(false);
  const [refresh,setRefresh]=useState(0); const selectionKey=useRef(0);
  useEffect(()=>{const c=new AbortController(); setBusy(true);setError('');setStatus(null);setDatasets(null);setPins(null);
    native.nativeStatus(c.signal).then(async s=>{if(c.signal.aborted)return;setStatus(s);if(s.state!=='metadata_readable')return;
      const [d,p]=await Promise.all([native.nativeDatasets({after:datasetAfter,limit:PAGE},c.signal),native.nativePins({after:pinAfter,limit:PAGE},c.signal)]);
      if(!c.signal.aborted){setDatasets(d);setPins(p);}
    }).catch(e=>{if(!c.signal.aborted)setError(reason(e));}).finally(()=>{if(!c.signal.aborted)setBusy(false);});return()=>c.abort();
  },[datasetAfter,pinAfter,refresh,refreshToken]);
  useEffect(()=>{const c=new AbortController();const key=++selectionKey.current;setDetail(null);setDetailError('');
    if(!selection){setDetailBusy(false);return()=>c.abort();} setDetailBusy(true);
    const task=selection.kind==='pin'?native.nativePin(selection.id,c.signal).then(r=>r.dataset):native.nativeRevision(selection.series,selection.revision,c.signal);
    task.then(d=>{if(!c.signal.aborted&&key===selectionKey.current)setDetail(d);}).catch(e=>{if(!c.signal.aborted&&key===selectionKey.current)setDetailError(reason(e));}).finally(()=>{if(!c.signal.aborted&&key===selectionKey.current)setDetailBusy(false);});
    return()=>c.abort();
  },[selection,refresh,refreshToken]);
  return <section className="native-hub" aria-labelledby="native-title"><div className="section-heading"><div><p className="eyebrow">CRYPTO V2 / METADATA</p><h2 id="native-title">Native datasets</h2><p className="muted">Окреме сховище історичних серій</p></div><button onClick={()=>{setDatasetAfter(undefined);setPinAfter(undefined);setRefresh(n=>n+1);}}>Оновити native</button></div>
    {busy&&<p role="status">Завантаження native metadata…</p>}{error&&<p role="alert" className="warning">{error}</p>}
    {status?.state==='unconfigured'&&<p className="empty">Native сховище не налаштовано. Увімкніть його в налаштуваннях запуску сервера.</p>}
    {status?.state==='unavailable'&&<p className="warning">Native сховище зараз недоступне.</p>}{status?.state==='corrupt'&&<p className="warning">Metadata native сховища пошкоджені або несумісні.</p>}
    {datasets&&<><h3>Активні серії</h3>{datasets.items.length===0&&<p className="empty">Native datasets відсутні.</p>}
      {datasets.items.map(d=><article className="native-row" key={d.manifest.series_id}><div><h3>{d.manifest.identity.instrument.symbol} · {d.manifest.identity.instrument.market==='spot'?'Spot':'USD-M'} / AGG</h3><p className="muted">Ревізія {shortId(d.manifest.revision_id)} · спостережено {observedUtc(d.manifest.observed_at_us)} · покриття невідоме</p></div><button onClick={()=>setSelection({kind:'active',series:d.manifest.series_id,revision:d.manifest.revision_id})}>Деталі</button></article>)}
      <div className="native-pages"><button disabled={!datasetAfter} onClick={()=>setDatasetAfter(undefined)}>Перша сторінка</button><button disabled={!datasets.next_after} onClick={()=>setDatasetAfter(datasets.next_after??undefined)}>Наступні datasets</button></div></>}
    {pins&&<><h3>Збережені pins</h3>{pins.items.length===0&&<p className="empty">Збережених pins немає.</p>}{pins.items.map(p=><article className="native-row" key={p.pin_id}><div><p>Pin {shortId(p.pin_id)} · ревізія {shortId(p.revision_id)}</p></div><button onClick={()=>setSelection({kind:'pin',id:p.pin_id})}>Деталі pin</button></article>)}
      <div className="native-pages"><button disabled={!pinAfter} onClick={()=>setPinAfter(undefined)}>Перші pins</button><button disabled={!pins.next_after} onClick={()=>setPinAfter(pins.next_after??undefined)}>Наступні pins</button></div></>}
    {detailBusy&&<p role="status">Завантаження ревізії…</p>}{detailError&&<p role="alert" className="warning">{detailError}</p>}{detail&&selection&&<Details key={`${detail.manifest.series_id}:${detail.manifest.revision_id}:${selection.kind}`} data={detail} selection={selection}/>}
  </section>;
}
