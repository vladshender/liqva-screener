import { useEffect, useRef, useState, type ReactNode } from 'react';
import * as native from '../../api/native';
import { ApiError } from '../../api/client';

type Selection = { kind: 'active'; series: string; revision: string } | { kind: 'pin'; id: string };
const PAGE = 5;
const DETAILS_PAGE = 10;
const shortId = (id: string) => id.slice(0, 8) + '…';
const count = new Intl.NumberFormat('uk-UA');
function history(m: native.NativeDataset['manifest']) {
  const days = Object.keys(m.partitions).sort();
  const rows = Object.values(m.partitions).reduce((total, partition) => total + BigInt(partition.rows), 0n);
  return { days, rows: count.format(rows) };
}
function dateRange(days: string[]) {
  if (!days.length) return 'Дати відсутні';
  return days.length === 1 ? days[0] : `${days[0]} — ${days.at(-1)}`;
}
const market = (value: string) => value === 'spot' ? 'Spot' : 'USD-M';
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
function Details({data, selection, openChart}: {data: native.NativeDataset; selection: Selection; openChart: () => void}) {
  const m=data.manifest, i=m.identity;
  const [open,setOpen]=useState(false), [partitionPage,setPartitionPage]=useState(0), [sourcePage,setSourcePage]=useState(0);
  const partitions = Object.entries(m.partitions), sources = Object.entries(m.sources);
  const {days, rows} = history(m);
  const observed = observedUtc(m.observed_at_us);
  return <section className="native-details" aria-label="Деталі версії історичної серії">
    <h4>{i.instrument.symbol} · Binance {market(i.instrument.market)}</h4>
    <p className="muted">aggTrade · {dateRange(days)} UTC</p>
    <dl className="version-facts">
      <dt>Стан</dt><dd>Метадані читаються</dd>
      <dt>Метадані спостережено</dt><dd>{observed.endsWith('Z')
        ? <time className="mono" dateTime={observed} title={observed}>{observed.slice(0,10)} · {observed.slice(11,16)} UTC</time>
        : <code>{observed}</code>}</dd>
      <dt>Записів aggTrade</dt><dd className="mono">{rows}</dd>
      <dt>Покриття</dt><dd>Покриття невідоме</dd>
    </dl>
    <Copy label="Revision ID" value={m.revision_id}/>
    <p>{selection.kind === 'pin' ? 'Зафіксована ревізія pin' : 'Вибрана з каталогу активних ревізій'}</p>
    <button className="primary" onClick={openChart}>Відкрити графік</button>
    <p className="muted">Доступність метрик перевіряється для вибраного UTC-вікна.</p>
    <p className="muted">Файл маніфесту відповідає метаданим. Наявність файлів даних та їх цілісність не перевірено. Можливість повторного запуску невідома.</p>
    <details onToggle={e=>setOpen(e.currentTarget.open)}><summary>Профілі, джерела та точні значення</summary>
      {open && <div className="native-detail-scroll">
      <Copy label="Series ID" value={m.series_id}/><Copy label="Manifest SHA256" value={data.manifest_sha256}/>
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
export function NativeData({refreshToken, chartSeries, openChart}:{refreshToken:number; chartSeries:ReactNode; openChart:(dataset:native.NativeDataset)=>void}) {
  const [status,setStatus]=useState<native.NativeStatus|null>(null), [busy,setBusy]=useState(true), [error,setError]=useState('');
  const [datasets,setDatasets]=useState<native.Page<native.NativeDataset>|null>(null), [pins,setPins]=useState<native.Page<native.NativePin>|null>(null);
  const [datasetAfter,setDatasetAfter]=useState<string|undefined>(), [pinAfter,setPinAfter]=useState<string|undefined>();
  const [selection,setSelection]=useState<Selection|null>(null), [detail,setDetail]=useState<native.NativeDataset|null>(null), [detailError,setDetailError]=useState(''), [detailBusy,setDetailBusy]=useState(false);
  const [marketFilter,setMarketFilter]=useState('all');
  const selectionKey=useRef(0);
  const choose = (next: Selection) => {
    setDetail(null);
    setDetailError('');
    setDetailBusy(true);
    setSelection(next);
  };
  useEffect(()=>{const c=new AbortController(); setBusy(true);setError('');setStatus(null);setDatasets(null);setPins(null);
    native.nativeStatus(c.signal).then(async s=>{if(c.signal.aborted)return;setStatus(s);if(s.state!=='metadata_readable')return;
      const [d,p]=await Promise.all([native.nativeDatasets({after:datasetAfter,limit:PAGE},c.signal),native.nativePins({after:pinAfter,limit:PAGE},c.signal)]);
      if(!c.signal.aborted){setDatasets(d);setPins(p);}
    }).catch(e=>{if(!c.signal.aborted)setError(reason(e));}).finally(()=>{if(!c.signal.aborted)setBusy(false);});return()=>c.abort();
  },[datasetAfter,pinAfter,refreshToken]);
  useEffect(()=>{const c=new AbortController();const key=++selectionKey.current;setDetail(null);setDetailError('');
    if(!selection){setDetailBusy(false);return()=>c.abort();} setDetailBusy(true);
    const task=selection.kind==='pin'?native.nativePin(selection.id,c.signal).then(r=>r.dataset):native.nativeRevision(selection.series,selection.revision,c.signal);
    task.then(d=>{if(!c.signal.aborted&&key===selectionKey.current)setDetail(d);}).catch(e=>{if(!c.signal.aborted&&key===selectionKey.current)setDetailError(reason(e));}).finally(()=>{if(!c.signal.aborted&&key===selectionKey.current)setDetailBusy(false);});
    return()=>c.abort();
  },[selection,refreshToken]);
  const rows = datasets?.items.filter(d => marketFilter === 'all' || d.manifest.identity.instrument.market === marketFilter);
  return <>
    <section className="data-card" aria-labelledby="native-title">
      <h3 id="native-title">Історичні серії</h3>
      <p className="muted">Активні версії у сховищі історичних даних</p>
    {busy&&<p role="status">Завантаження опису історичних серій…</p>}{error&&<p role="alert" className="warning">{error}</p>}
    {status?.state==='unconfigured'&&<p className="empty">Локальне сховище історичних даних не налаштовано. Увімкніть його в налаштуваннях запуску сервера.</p>}
    {status?.state==='unavailable'&&<p className="warning">Локальне сховище історичних даних зараз недоступне. Збережені дані не змінено.</p>}{status?.state==='corrupt'&&<p className="warning">Опис історичних серій у сховищі пошкоджено або він несумісний.</p>}
      {datasets && rows && <>
        <div className="catalog-tools">
          <label>Ринок на цій сторінці <select value={marketFilter} onChange={event=>setMarketFilter(event.target.value)}>
            <option value="all">Усі</option><option value="spot">Spot</option><option value="usd_m_perpetual">USD-M</option>
          </select></label>
          <span className="muted" role="status">На сторінці показано {rows.length} із {datasets.items.length} серій</span>
        </div>
        {datasets.items.length === 0 && <p className="empty">На цій сторінці немає історичних серій.</p>}
        {datasets.items.length > 0 && rows.length === 0 && <p className="empty">На цій сторінці немає серій вибраного ринку.</p>}
        {rows.length > 0 && <table className="catalog-table">
          <thead><tr><th scope="col">Інструмент</th><th scope="col">Дані / дати UTC</th><th scope="col">Для досліджень</th><th scope="col">Для графіків</th></tr></thead>
          <tbody>{rows.map(({manifest:m})=>{
            const i = m.identity.instrument, {days, rows: records} = history(m);
            const selected = selection?.kind === 'active' && selection.series === m.series_id && selection.revision === m.revision_id;
            return <tr key={m.series_id} data-selected={selected}>
              <th scope="row">
                <button aria-controls="version-panel" aria-pressed={selected} onClick={()=>choose({kind:'active',series:m.series_id,revision:m.revision_id})}>
                  <strong>{i.symbol}</strong><span>Binance · {market(i.market)}</span><code>rev {shortId(m.revision_id)}</code>
                </button>
              </th>
              <td>
                {days.length > 0 ? <span className="mono">
                  <time>{days[0]}</time>{days.length > 1 && <> — <time>{days.at(-1)}</time></>}
                </span> : 'Дати відсутні'}
                <small>Записів aggTrade: {records} · {days.length} дн.</small>
              </td>
              <td><strong className="catalog-check">Перевірити період</strong><small>У налаштуваннях дослідження</small></td>
              <td><strong className="catalog-check">Перевірити період</strong><small>У графіку вибраної версії</small></td>
            </tr>;
          })}</tbody>
        </table>}
        {(datasetAfter || datasets.next_after) && <div className="native-pages">
          <button disabled={!datasetAfter} onClick={()=>setDatasetAfter(undefined)}>Перша сторінка</button>
          <button disabled={!datasets.next_after} onClick={()=>setDatasetAfter(datasets.next_after??undefined)}>Наступні серії</button>
        </div>}
        {datasets.items.length > 0 && <p className="warning catalog-warning"><strong>Повноту даних не підтверджено</strong><br/>Дати належать розділам маніфесту. Кількість записів aggTrade не визначає кількість виконаних угод.</p>}
      </>}
      {chartSeries}
      <p className="catalog-fx">Для Forex потрібні кваліфіковані історичні Bid/Ask-котирування й читач. Обсяг виконань, Delta, CVD та кластерні метрики потребують кваліфікованого потоку crypto-угод.</p>
    </section>
    <section id="version-panel" className="data-card" aria-labelledby="version-title">
      <h3 id="version-title">Вибрана версія</h3>
      {!selection && <p className="empty">Виберіть серію або збережену ревізію, щоб переглянути метадані.</p>}
      {detailBusy&&<p role="status">Завантаження ревізії…</p>}{detailError&&<p role="alert" className="warning">{detailError}</p>}
      {detail&&selection&&<Details key={`${detail.manifest.series_id}:${detail.manifest.revision_id}:${selection.kind}`} data={detail} selection={selection} openChart={()=>openChart(detail)}/>}
      <details className="version-pins" hidden={!pins&&!busy}><summary>Збережені версії (pins)</summary>
        {!pins&&busy&&<p role="status">Завантаження збережених версій…</p>}
        {pins&&<>
        {pins.items.length===0&&<p className="empty">Збережених pins немає.</p>}
        {pins.items.map(p=><div className="native-row" key={p.pin_id}>
          <p>Pin {shortId(p.pin_id)} · ревізія {shortId(p.revision_id)}</p>
          <button aria-pressed={selection?.kind === 'pin' && selection.id === p.pin_id} onClick={()=>choose({kind:'pin',id:p.pin_id})}>Деталі pin</button>
        </div>)}
        {(pinAfter || pins.next_after) && <div className="native-pages"><button disabled={!pinAfter} onClick={()=>setPinAfter(undefined)}>Перші pins</button><button disabled={!pins.next_after} onClick={()=>setPinAfter(pins.next_after??undefined)}>Наступні pins</button></div>}
        </>}
      </details>
    </section>
  </>;
}
