import { useEffect, useMemo, useState } from 'react';
import { ApiError, errorLabel } from '../../api/client';
import { nativeRevision, type NativeDataset, type NativeReference } from '../../api/native';
import { nativeBars, nativeRange, type NativeBars, type NativeRange, type NativeTF } from '../../api/nativeBars';
import { BarTable } from './BarTable';
import { Chart } from './Chart';
import { Exact } from './Exact';
import { nativeInputUs } from './nativeRange';
import { utc, type ChartRow } from './plot';
import { coverageName, cursorKeyTarget } from './presentation';

interface Links { goData: () => void; goLegacy: () => void }
function InspectorLinks({ goData, goLegacy }: Links) {
  return <div className="toolbar"><button onClick={goData}>До Даних</button><button onClick={goLegacy}>Графіки імпортованих серій</button></div>;
}

export function InvalidNativeInspector(links: Links) {
  return <section className="lab">
    <header className="inspector-heading"><h2>Графік історичної серії</h2><InspectorLinks {...links} /></header>
    <p className="inspector-state warning" role="alert">Посилання має вказувати історичну серію, її версію та допустимий діапазон UTC.</p>
  </section>;
}

const unavailableRevision = (error: unknown) => error instanceof ApiError && [404, 410].includes(error.status);
function chartError(error: unknown) {
  if (unavailableRevision(error)) return 'Вибрана ревізія недоступна в цій серії. Виберіть ревізію в Даних.';
  if (error instanceof ApiError) {
    if (error.status === 429) return errorLabel(error);
    if (error.status === 413) return 'Діапазон перевищує ліміт читання. Скоротіть UTC-вікно.';
    if (error.status === 503) return 'Локальне сховище історичних даних зараз недоступне. Збережені дані не змінено.';
    if (error.status === 409 && error.code !== 'query_cancelled') return 'Не вдалося прочитати дані вибраної ревізії.';
  }
  if (error instanceof Error && error.message === 'response_identity_mismatch') return 'Відповідь має іншу ідентичність ревізії або маніфесту.';
  return errorLabel(error);
}

function ChartFailure({error}: {error: unknown}) {
  return <div className="inspector-state warning">
    <p role="alert">{chartError(error)}</p>
    {error instanceof ApiError && <details><summary>Технічні деталі</summary><code>{error.code}</code></details>}
  </div>;
}

export function NativeInspector({ reference, range, expected, setRange, ...links }: Links & {
  reference: NativeReference; range: NativeRange; expected?: NativeDataset; setRange: (range: NativeRange) => void;
}) {
  const [lookup, setLookup] = useState<{ data: NativeDataset } | { error: unknown } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const { series_id, revision_id } = reference;
  useEffect(() => {
    if (expected) return;
    const c = new AbortController();
    nativeRevision(series_id, revision_id, c.signal).then(data => {
      if (!c.signal.aborted) setLookup({ data });
    }, error => {
      if (!c.signal.aborted) setLookup({ error });
    });
    return () => c.abort();
  }, [series_id, revision_id, expected, attempt]);
  const dataset = expected ?? (lookup && 'data' in lookup ? lookup.data : null);
  const instrument = dataset?.manifest.identity.instrument;
  return <section className="lab" aria-labelledby="native-chart-title">
    <header className="inspector-heading"><div><h2 id="native-chart-title">{instrument ? `${instrument.symbol} · ${instrument.market === 'spot' ? 'Spot' : 'USD-M Perpetual'}` : 'Графік історичної серії'}</h2>
      <p>Історичний графік · Binance AGG</p></div><InspectorLinks {...links} /></header>
    {dataset ? <NativeWindow dataset={dataset} range={range} setRange={setRange} /> :
      lookup && 'error' in lookup ? <div><ChartFailure error={lookup.error} />
        {!unavailableRevision(lookup.error) && <button onClick={() => { setLookup(null); setAttempt(n => n + 1); }}>Повторити запит</button>}</div>
      : <p className="inspector-state" role="status">Завантаження вибраної ревізії…</p>}
  </section>;
}

type ChartLoad = { key: string; result: NativeBars } | { key: string; error: unknown; retryAt: number };
const inputTime = (us: string) => utc(us).slice(0, 16);
function NativeWindow({ dataset, range, setRange }: { dataset: NativeDataset; range: NativeRange; setRange: (range: NativeRange) => void }) {
  const [draftTF, setDraftTF] = useState(range.tf);
  const [from, setFrom] = useState(inputTime(range.start)), [to, setTo] = useState(inputTime(range.end));
  const [validation, setValidation] = useState('');
  const [attempt, setAttempt] = useState(0), [load, setLoad] = useState<ChartLoad | null>(null), [readyAt, setReadyAt] = useState(0);
  const { series_id, revision_id } = dataset.manifest;
  const { start, end, tf } = range;
  const key = JSON.stringify([series_id, revision_id, dataset.manifest_sha256, start, end, tf, attempt]);
  useEffect(() => {
    const c = new AbortController();
    nativeBars({ series_id, revision_id }, { start, end, tf, asOf: end }, c.signal, dataset).then(result => {
      if (!c.signal.aborted) setLoad({ key, result });
    }, error => {
      if (c.signal.aborted) return;
      const retryAt = error instanceof ApiError && error.status === 429 ? Date.now() + error.retryAfter * 1000 : 0;
      setLoad({ key, error, retryAt });
    });
    return () => c.abort();
  }, [dataset, key, series_id, revision_id, start, end, tf]);
  useEffect(() => { setDraftTF(tf); setFrom(inputTime(start)); setTo(inputTime(end)); setValidation(''); }, [start, end, tf]);
  const current = load?.key === key ? load : null;
  const retryAt = current && 'retryAt' in current ? current.retryAt : 0;
  useEffect(() => {
    if (!retryAt) return;
    const timer = setTimeout(() => setReadyAt(retryAt), Math.max(0, retryAt - Date.now()));
    return () => clearTimeout(timer);
  }, [retryAt]);
  const waiting = retryAt > readyAt;
  const apply = () => {
    try {
      const next = nativeRange(from === inputTime(start) ? start : nativeInputUs(from),
        to === inputTime(end) ? end : nativeInputUs(to), draftTF);
      if (!next) throw Error('invalid_range');
      setValidation('');
      if (next.start === start && next.end === end && next.tf === tf) setAttempt(n => n + 1);
      else setRange(next);
    } catch { setValidation('Вкажіть UTC-вікно між 1970 і 2100 роками, до 2 000 кроків вибраного TF.'); }
  };
  return <>
    <form className="inspector-query native-chart-query" onSubmit={e => { e.preventDefault(); if (!waiting) apply(); }}>
      <div className="toolbar">
        <div className="inspector-dates"><label>Від UTC<input type="datetime-local" value={from} min="1970-01-01T00:00" max="2099-12-31T23:59" onChange={e => setFrom(e.target.value)} /></label>
          <label>До UTC<input aria-label="До UTC (не включно)" type="datetime-local" value={to} min="1970-01-01T00:00" max="2100-01-01T00:00" onChange={e => setTo(e.target.value)} /></label></div>
        <label><span className="sr-only">TF</span><select aria-label="TF" value={draftTF} onChange={e => setDraftTF(e.target.value as NativeTF)}>
          <option value="1m">1 хв</option><option value="5m">5 хв</option><option value="15m">15 хв</option>
          <option value="1h">1 год</option><option value="4h">4 год</option><option value="1d">1 день</option></select></label>
        <button className="primary" disabled={waiting}>Застосувати</button>
        {current && 'error' in current && !unavailableRevision(current.error) &&
          <button type="button" disabled={waiting} onClick={() => setAttempt(n => n + 1)}>Повторити запит</button>}
      </div>
      {validation && <p role="alert" className="error">{validation}</p>}
    </form>
    {!current ? <p className="inspector-state" role="status">Читання завершених свічок…</p> :
      'error' in current ? <ChartFailure error={current.error} /> :
      <NativeValues key={key} response={current.result} />}
  </>;
}

function NativeValues({ response }: { response: NativeBars }) {
  const { bars, dataset, request, quality, ...semantics } = response.data;
  const { instrument } = dataset.identity;
  const [selected, setSelected] = useState(bars[0]?.start_us ?? '');
  const [copyStatus, setCopyStatus] = useState('');
  const rows = useMemo<ChartRow[]>(() => bars.map(bar => ({ ...bar, quality: { coverage: bar.coverage } })), [bars]);
  const selectedIndex = bars.findIndex(bar => bar.start_us === selected), current = bars[selectedIndex];
  const count = (coverage: 'complete' | 'unknown' | 'excluded') => bars.filter(bar => bar.coverage === coverage).length;
  const move = (offset: number) => { const bar = bars[selectedIndex + offset]; if (bar) setSelected(bar.start_us); };
  const copyResponse = async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(response, null, 2));
      setCopyStatus('Відповідь API скопійовано');
    } catch { setCopyStatus('Копіювання недоступне'); }
  };
  const proof = quality.source_admission;
  return <article className="market-card" data-testid="native-market" tabIndex={0} onKeyDown={e => {
    if (cursorKeyTarget(e.target) || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); move(e.key === 'ArrowLeft' ? -1 : 1); }
  }}>
    <header><p className="muted">Остаточна ревізія · CVD від початку вікна</p>
      {bars.length > 0 && <strong className={count('complete') < bars.length ? 'coverage-badge warning' : 'coverage-badge'}>{count('complete')}/{bars.length} перевірено</strong>}</header>
    {!bars.length && <p className="inspector-state">У цьому UTC-вікні немає завершених слотів вибраного TF.</p>}
    {bars.length > 0 && <>
      <p className="quality-summary">Невідоме покриття {count('unknown')} · Виключені {count('excluded')}</p>
      <Chart rows={rows} selected={selected} onSelect={setSelected} market={instrument.market} instrument={instrument} retainRangeOnResize />
      {current && <div className={`selected-quality ${current.coverage}`}>
        <div className="cursor-toolbar">
          <button aria-label="Попередній бар" disabled={selectedIndex <= 0} onClick={() => move(-1)}>‹</button>
          <div className="cursor-time"><time className="mono" data-testid="utc-cursor" dateTime={utc(selected)}>{utc(selected)}</time><span>{coverageName[current.coverage]}</span></div>
          <button aria-label="Наступний бар" disabled={selectedIndex >= bars.length - 1} onClick={() => move(1)}>›</button>
        </div>
        {current.coverage !== 'complete' && <p className="warning">Метрики недоступні · розрив CVD.</p>}
        {current.aggregate_event_count === '0' && <p>Перевірений слот без aggTrade. OHLC відсутні, Volume і Delta дорівнюють нулю.</p>}
        {current.open !== null && <p className="selected-ohlc">O {current.open} · H {current.high} · L {current.low} · C {current.close}</p>}
        {current.partial_start && current.cvd_base !== null && <p className="warning">CVD після розриву · окремий локальний сегмент.</p>}
      </div>}
    </>}
    <div className="panel-details">
      {bars.length > 0 && <>
        <details className="exact-details"><summary>Точні значення</summary>
          <Exact row={current} instrument={instrument} market={instrument.market}
            copyPayload={bar => ({ meta: response.meta, dataset, request, quality, ...semantics, bar })} /></details>
        <BarTable rows={rows} selected={selected} onSelect={setSelected} base={instrument.base_currency} />
      </>}
      <details className="source-details"><summary>Джерело та якість</summary>
        <p>Остаточна версія архіву (latest-final). Cutoff визначає завершення свічок за UTC; час появи даних у джерелі невідомий.</p>
        <p className="mono break">Series {dataset.series_id}<br />Revision {dataset.revision_id}<br />Manifest SHA256 {dataset.manifest_sha256}<br />
          UTC µs [{request.range_start_us}, {request.range_end_us}) · as_of {request.as_of_us}<br />CVD anchor {utc(request.anchor_us)}<br />Quality {quality.policy}</p>
        {proof && <p className="mono break">Доказ {proof.record_sha256}<br />Допуск {proof.quality_sha256}<br />UTC µs [{proof.range.start_us}, {proof.range.end_us})</p>}
        {current && <p className="mono break">UTC close {utc(current.algorithm_available_at_us)}<br />Segment {current.segment_id ?? '—'}<br />
          Початок сегмента {current.segment_start_us === null ? '—' : utc(current.segment_start_us)}<br />CVD {current.cvd_unavailable_reason ?? 'доступний'}</p>}
        <button onClick={copyResponse}>Копіювати відповідь API</button>{copyStatus && <p role="status">{copyStatus}</p>}
      </details>
    </div>
  </article>;
}
