import { useEffect, useState } from 'react';
import type { LogicalRange } from 'lightweight-charts';
import * as api from '../../api/v2';
import { marketName } from '../import/Data';
import { Chart } from './Chart';
import { localTime, utc } from './plot';
import { Exact } from './Exact';
import { coverageName, cursorKeyTarget, rangeCoverage } from './presentation';

export const qualityLabel: Record<api.Coverage, string> = {
  complete: 'Покриття перевірено за вказаним критерієм', recovered: 'Відновлено, звірено',
  unknown: 'Невідоме покриття / пропуск', excluded: 'Виключено дослідницькою маскою',
};
type Panel = { rows: api.Bar[]; loading: boolean; error: string; code: string; config: string; key: string };
const blank = (key = ''): Panel => ({ rows: [], loading: false, error: '', code: '', config: '', key });
const micros = (date: string) => { const ms = Date.parse(date + 'Z'); if (!Number.isFinite(ms)) throw Error('invalid_date'); return (BigInt(ms) * 1000n).toString(); };
const inputTime = (us: string) => utc(us).slice(0, 16);
function restoredQuery(fallback: string) {
  const params = new URLSearchParams(location.search), start = params.get('from_us') ?? fallback;
  const end = params.get('to_us') ?? (BigInt(fallback) + 15n * 60000000n).toString();
  const tf = params.get('tf') ?? '1m';
  try {
    if (!['1m', '5m', '15m'].includes(tf) || !/^[0-9]{16}$/.test(start) || !/^[0-9]{16}$/.test(end)) throw Error();
    const width = { '1m': 60000000n, '5m': 300000000n, '15m': 900000000n }[tf as api.TF];
    if (BigInt(start) < 1735689600000000n || BigInt(end) > 4102444800000000n || BigInt(start) >= BigInt(end) || BigInt(start) % width || BigInt(end) % width || (BigInt(end) - BigInt(start)) / width > 2000n) throw Error();
    return { start, end, tf: tf as api.TF, run: 0 };
  } catch { return { start: fallback, end: (BigInt(fallback) + 15n * 60000000n).toString(), tf: '1m' as api.TF, run: 0 }; }
}
function MarketCard({ market, source, options, choose, state, selected, setSelected, sync, range, onRange, kyiv }:
  { market: api.Market; source: api.Series | undefined; options: api.Series[]; choose: (id: string) => void; state: Panel;
    selected: string; setSelected: (t: string) => void; sync: boolean; range: LogicalRange | null; onRange: (r: LogicalRange) => void; kyiv: boolean }) {
  const [tablePage, setTablePage] = useState(0);
  useEffect(() => setTablePage(0), [state.rows]);
  const row = state.rows.find(b => b.start_us === selected);
  const counts = rangeCoverage(state.rows);
  return <article className="market-card" data-testid={`market-${market}`}>
    <header><h2>{marketName(market)} <span className="badge">{source?.feed.toUpperCase() ?? 'RAW'}</span></h2>
      <span className="bar-status">Бар: {row ? coverageName[row.quality.coverage] : '—'}</span>
      <label className="dataset-select"><span className="sr-only">Dataset {marketName(market)}</span><select aria-label={`Dataset ${marketName(market)}`} value={source?.series_id ?? ''} onChange={e => choose(e.target.value)}>
        <option value="">Не вибрано</option>{options.map(s => <option value={s.series_id} key={s.series_id}>{s.feed.toUpperCase()} · {s.source_profile} · {s.revision_id.slice(0, 8)}</option>)}
      </select></label></header>
    {!source && <p className="empty">Імпортуйте dataset {marketName(market)} або виберіть наявний. Інший ринок доступний незалежно.</p>}
    {source && <>
      {state.loading && <div role="status" className="loading-panel"><span className="activity" aria-hidden="true">● ● ●</span> Завантаження {marketName(market)}… Метрики з’являться після відповіді.</div>}
      {state.error && <p role="alert" className="error">{state.error}{state.code && <span className="error-code"> Код: {state.code}</span>}</p>}
      {!state.loading && !state.error && !state.rows.length && <p className="empty">У відповіді немає барів для вибраного UTC інтервалу.</p>}
      {!state.loading && !state.error && state.rows.length > 0 && <>
        <p className={`quality-summary ${counts.unavailable ? 'warning' : ''}`} data-testid={`coverage-${market}`} aria-label="Покриття інтервалу">Покриття інтервалу: {counts.verified}/{counts.total} перевірено · недоступні {counts.unavailable} (невідомі {counts.unknown} / виключені {counts.excluded})</p>
        <Chart rows={state.rows} selected={selected} onSelect={setSelected} sync={sync} range={range} onRange={onRange} market={market} />
        {row && <div className={`selected-quality ${row.quality.coverage}`} data-testid={`quality-${market}`}>
          {(row.quality.coverage === 'unknown' || row.quality.coverage === 'excluded') && <p className="warning">{qualityLabel[row.quality.coverage]} · [{utc(row.start_us)}, {utc(row.end_us)}) UTC.{row.quality_reasons.includes('unknown') && row.quality.coverage === 'excluded' && ' Також невідоме покриття.'} Метрики недоступні; CVD розірвано.</p>}
          {row.unavailable_reason === 'zero_volume' && <p>Перевірений бар без виконань · Volume = 0 · Delta = 0 · Delta% недоступна через нульовий обсяг. OHLC відсутні, CVD збережено.</p>}
          {row.partial_start && <p className="warning">CVD: неповний початок сегмента.</p>}
          {kyiv && <p>Kyiv / Київ: {localTime(row.start_us)} (лише відображення; UTC selection не змінюється)</p>}
        </div>}
        <div className="panel-details">
        <details className="exact-details"><summary>Точні значення</summary><Exact row={row} market={market} instrument={source.instrument} /></details>
        <details className="numeric-table"><summary>Таблиця <span className="sr-only">· {state.rows.length} UTC слотів</span></summary>
          <div className="table-scroll"><table><thead><tr><th>UTC</th><th>Якість</th><th>V · {source.instrument.base_currency}</th><th>Δ · {source.instrument.base_currency}</th><th>CVD · {source.instrument.base_currency}</th></tr></thead>
            <tbody>{state.rows.slice(tablePage * 40, tablePage * 40 + 40).map(b => <tr key={b.start_us} aria-selected={b.start_us === selected}>
              <td><button onClick={() => setSelected(b.start_us)}>{utc(b.start_us)}</button></td><td>{coverageName[b.quality.coverage]}</td><td>{b.volume_base ?? '—'}</td><td>{b.delta_base ?? '—'}</td><td>{b.cvd_base ?? '—'}</td></tr>)}</tbody></table></div>
          <button disabled={tablePage === 0} onClick={() => setTablePage(p => p - 1)}>Попередня сторінка</button>
          <button disabled={(tablePage + 1) * 40 >= state.rows.length} onClick={() => setTablePage(p => p + 1)}>Наступна сторінка</button>
        </details>
        <details className="source-details"><summary>Джерело та якість</summary><p className="source-label">Самостійна серія · {source.instrument.symbol} · {source.feed.toUpperCase()} · {source.source_profile}<br />Canonical precision: µs · {source.identity.time_profile} · price/qty scales {source.numeric_profile.price_scale}/{source.numeric_profile.qty_scale}.</p>
          <p className="mono break">Series {source.series_id}<br />Revision {source.revision_id}<br />Config {state.config || '—'}<br />Metadata {source.metadata_version} · normalizer {source.normalizer_version}</p>
          <p>Критерій покриття: {source.validation_methods.join(', ')}<br />Фактично імпортовано: {utc(source.observed_at_us)} · історична теоретична доступність бару — його UTC end.</p>
          {row && <><p>{qualityLabel[row.quality.coverage]} · Причини: <span className="mono">{row.quality_reasons.join(', ') || '—'}</span></p><p className="mono break">CVD anchor {utc(row.anchor_us)} · Segment {row.segment_id ?? '—'}</p></>}
        </details></div>
      </>}
    </>}
  </article>;
}

export function Lab({ datasets, selection, choose, refresh, goData }: { datasets: api.Series[]; selection: Record<api.Market, string>;
  choose: (market: api.Market, id: string) => void; refresh: () => Promise<void>; goData: () => void }) {
  const spot = datasets.find(s => s.series_id === selection.spot), perp = datasets.find(s => s.series_id === selection.usd_m_perpetual);
  const initial = spot?.from_us ?? perp?.from_us ?? (BigInt(Date.now()) / 86400000n * 86400000000n).toString();
  const [query, setQuery] = useState(() => restoredQuery(initial));
  const [from, setFrom] = useState(inputTime(query.start)), [to, setTo] = useState(inputTime(query.end)), [tf, setTF] = useState<api.TF>(query.tf);
  const [panels, setPanels] = useState<Record<api.Market, Panel>>({ spot: blank(), usd_m_perpetual: blank() });
  const [selected, setSelected] = useState(initial), [sync, setSync] = useState(true), [kyiv, setKyiv] = useState(false), [paired, setPaired] = useState(true);
  const [pairResult, setPairResult] = useState<{ data: api.Pair[]; meta: api.PairMeta; key: string } | null>(null), [pairError, setPairError] = useState(''), [pairLoading, setPairLoading] = useState(false);
  const [range, setRange] = useState<{ key: string; value: LogicalRange } | null>(null), [validation, setValidation] = useState('');
  const [retryAt, setRetryAt] = useState(0);
  useEffect(() => { if (!retryAt) return; const timer = setTimeout(() => setRetryAt(0), Math.max(0, retryAt - Date.now())); return () => clearTimeout(timer); }, [retryAt]);
  const queryKey = JSON.stringify([query, spot?.revision_id, perp?.revision_id, paired]);
  useEffect(() => {
    const params = new URLSearchParams({ view: 'lab', from_us: query.start, to_us: query.end, tf: query.tf,
      spot: spot?.series_id ?? '', perp: perp?.series_id ?? '' });
    history.replaceState(null, '', location.pathname + '?' + params);
  }, [query, spot?.series_id, perp?.series_id]);
  useEffect(() => {
    const c = new AbortController(); setPairResult(null); setPairError(''); setRange(null); setSelected(query.start);
    setPanels({ spot: { ...blank(queryKey), loading: !!spot }, usd_m_perpetual: { ...blank(queryKey), loading: !!perp } });
    const load = async () => {
      for (const [market, source] of [['spot', spot], ['usd_m_perpetual', perp]] as const) {
        if (!source || c.signal.aborted) continue;
        try {
          const result = await api.bars(source, query.start, query.end, query.tf, c.signal);
          if (!c.signal.aborted) setPanels(p => ({ ...p, [market]: { rows: result.data, loading: false, error: '', code: '', config: result.meta.config_hash ?? '', key: queryKey } }));
        } catch (e) { if (!c.signal.aborted) {
          if (e instanceof api.ApiError && e.status === 429) setRetryAt(t => Math.max(t, Date.now() + e.retryAfter * 1000));
          setPanels(p => ({ ...p, [market]: { ...blank(queryKey), error: api.errorLabel(e), code: e instanceof api.ApiError ? e.code : '' } }));
        } }
      }
      if (paired && spot && perp && !api.compatible(spot, perp) && !c.signal.aborted) setPairError('Несумісні instruments / feeds / profiles. Панелі працюють незалежно.');
      if (paired && spot && perp && api.compatible(spot, perp) && !c.signal.aborted) {
        setPairLoading(true);
        try { const result = await api.pairs(spot, perp, query.start, query.end, query.tf, c.signal); if (!c.signal.aborted) setPairResult({ ...result, key: queryKey }); }
        catch (e) { if (!c.signal.aborted) { setPairError(api.errorLabel(e)); if (e instanceof api.ApiError && e.status === 429) setRetryAt(t => Math.max(t, Date.now() + e.retryAfter * 1000)); } }
        finally { if (!c.signal.aborted) setPairLoading(false); }
      }
    };
    setPairLoading(false); void load();
    return () => c.abort();
  }, [spot?.series_id, spot?.revision_id, perp?.series_id, perp?.revision_id, query, paired]);
  const apply = () => {
    try {
      const start = micros(from), end = micros(to), width = { '1m': 60000000n, '5m': 300000000n, '15m': 900000000n }[tf];
      if (BigInt(start) < 1735689600000000n || BigInt(end) > 4102444800000000n || BigInt(start) >= BigInt(end) || BigInt(start) % width || BigInt(end) % width || (BigInt(end) - BigInt(start)) / width > 2000n) throw Error();
      setValidation(''); setQuery({ start, end, tf, run: query.run + 1 });
    } catch { setValidation('Вкажіть UTC [від, до) на межах TF, у 2025–2099, максимум 2000 слотів.'); }
  };
  const currentPanels = { spot: panels.spot.key === queryKey ? panels.spot : { ...blank(queryKey), loading: !!spot }, usd_m_perpetual: panels.usd_m_perpetual.key === queryKey ? panels.usd_m_perpetual : { ...blank(queryKey), loading: !!perp } };
  const allRows = currentPanels.spot.rows.length ? currentPanels.spot.rows : currentPanels.usd_m_perpetual.rows;
  const selectedIndex = allRows.findIndex(b => b.start_us === selected), pair = pairResult?.key === queryKey ? pairResult.data.find(b => b.start_us === selected) : undefined;
  const moveCursor = (offset: number) => { const row = allRows[selectedIndex + offset]; if (row) setSelected(row.start_us); };
  return <section aria-labelledby="lab-title" className="lab" data-loading={Object.values(currentPanels).some(p => p.loading) || pairLoading} tabIndex={0} onKeyDown={e => {
    if (cursorKeyTarget(e.target) || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); moveCursor(e.key === 'ArrowLeft' ? -1 : 1); }
  }}><h2 id="lab-title" className="sr-only">Historical Trade Lab</h2>
    {!datasets.length && <div className="empty"><p>Імпортуйте dataset у розділі «Дані».</p><button onClick={goData}>Перейти до Даних →</button></div>}
    <div className="toolbar"><label>Від UTC<input type="datetime-local" value={from} min="2025-01-01T00:00" max="2099-12-31T23:59" onChange={e => setFrom(e.target.value)} /></label>
      <label>До UTC<input aria-label="До UTC (не включно)" type="datetime-local" value={to} onChange={e => setTo(e.target.value)} /></label>
      <label>TF<select aria-label="TF" value={tf} onChange={e => setTF(e.target.value as api.TF)}><option>1m</option><option>5m</option><option>15m</option></select></label>
      <button className="primary" onClick={apply}>Застосувати</button><button onClick={() => { const day = BigInt(query.start) / 86400000000n * 86400000000n; setFrom(inputTime(day.toString())); setTo(inputTime((day + 86400000000n).toString())); }}>Повний UTC день</button>
      <button disabled={!!retryAt || Object.values(currentPanels).some(p => p.loading) || pairLoading || Object.values(currentPanels).some(p => p.code === 'revision_unavailable')} onClick={() => setQuery(q => ({ ...q, run: q.run + 1 }))}>Повторити запит</button>
    </div>
    {validation && <p role="alert" className="error">{validation}</p>}
    {!!retryAt && <p className="warning" role="status">Очікування Retry-After перед повторним запитом.</p>}
    <div className="view-controls"><div className="toggles"><label><input type="checkbox" checked={kyiv} onChange={e => setKyiv(e.target.checked)} />Час Києва</label><label><input type="checkbox" checked={sync} onChange={e => setSync(e.target.checked)} />Зв’язати pan/zoom</label>
      <label><input type="checkbox" checked={paired} onChange={e => setPaired(e.target.checked)} />Парне порівняння</label></div>
    <div className="cursor-toolbar"><button aria-label="Попередній бар" disabled={selectedIndex <= 0} onClick={() => moveCursor(-1)}>‹</button>
      <span data-testid="utc-cursor" className="mono">UTC cursor: {utc(selected)}</span><button aria-label="Наступний бар" disabled={selectedIndex < 0 || selectedIndex >= allRows.length - 1} onClick={() => moveCursor(1)}>›</button></div></div>
    <div className="markets">{(['spot', 'usd_m_perpetual'] as const).map(market => <MarketCard key={market} market={market} source={market === 'spot' ? spot : perp}
      options={datasets.filter(s => s.market === market)} choose={id => choose(market, id)} state={currentPanels[market]} selected={selected} setSelected={setSelected}
      sync={sync} range={range?.key === queryKey ? range.value : null} onRange={value => setRange({ key: queryKey, value })} kyiv={kyiv} />)}</div>
    {paired && <article className="pair-card"><h3 className="sr-only">Парне порівняння · спільна маска</h3>
      {(!spot || !perp) && <p>Оберіть обидва datasets. Панелі працюють незалежно.</p>}{pairLoading && <p role="status">Завантаження парного CVD…</p>}{pairError && <p role="alert">{pairError}</p>}
      {pair && <><p data-testid="opposite">Парне · Delta різного знаку: {pair.opposite_delta === null ? 'недоступно (невідоме / виключене покриття)' : pair.opposite_delta ? 'так' : 'ні'}</p>
        <p>Spot Δ {pair.spot.delta_base ?? '—'} · CVD {pair.spot.cvd_base ?? '—'} {spot?.instrument.base_currency} | Perpetual Δ {pair.perp.delta_base ?? '—'} · CVD {pair.perp.cvd_base ?? '—'} {perp?.instrument.base_currency}</p>
        <details><summary>Маска / ревізії</summary><p>{qualityLabel[pair.shared_coverage]}</p><p className="mono break">Spot {pairResult!.meta.spot_revision_id} · {pairResult!.meta.spot_config_hash}<br />Perp {pairResult!.meta.perp_revision_id} · {pairResult!.meta.perp_config_hash}<br />Mask {pairResult!.meta.mask_version}</p><p>Причини Spot: {pair.spot.quality_reasons.join(', ') || '—'} · Perpetual: {pair.perp.quality_reasons.join(', ') || '—'}</p></details></>}
    </article>}
    <details className="query-details"><summary>UTC запит / datasets</summary><p className="mono break">Активний інтервал: [{utc(query.start)}, {utc(query.end)}) · {query.tf} · CVD UTC-day</p><button onClick={() => refresh().catch(e => setValidation(api.errorLabel(e)))}>Оновити datasets</button></details>
  </section>;
}
