import { useEffect, useState } from 'react';
import type { LogicalRange } from 'lightweight-charts';
import * as api from '../../api/client';
import { marketName } from '../import/Data';
import { Chart } from './Chart';
import { localTime, utc } from './plot';

export const qualityLabel: Record<api.Coverage, string> = {
  complete: 'Покриття перевірено за вказаним критерієм', recovered: 'Відновлено, звірено',
  unknown: 'Невідоме покриття / пропуск', excluded: 'Виключено дослідницькою маскою',
};
type Panel = { rows: api.Bar[]; loading: boolean; error: string; config: string; key: string };
const blank = (key = ''): Panel => ({ rows: [], loading: false, error: '', config: '', key });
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
const labels: Record<api.Metric, string> = { open: 'Open · USDT/BTC', high: 'High · USDT/BTC', low: 'Low · USDT/BTC', close: 'Close · USDT/BTC',
  buy_base: 'Buy · BTC', sell_base: 'Sell · BTC', volume_base: 'Volume · BTC', delta_base: 'Delta · BTC', quote_volume: 'Quote volume · USDT',
  delta_percent: 'Delta · %', cvd_base: 'CVD · BTC' };

function MarketCard({ market, source, options, choose, state, selected, setSelected, sync, range, onRange, kyiv }:
  { market: api.Market; source: api.Series | undefined; options: api.Series[]; choose: (id: string) => void; state: Panel;
    selected: string; setSelected: (t: string) => void; sync: boolean; range: LogicalRange | null; onRange: (r: LogicalRange) => void; kyiv: boolean }) {
  const [tablePage, setTablePage] = useState(0);
  useEffect(() => setTablePage(0), [state.rows]);
  const row = state.rows.find(b => b.start_us === selected);
  const counts = state.rows.reduce((acc, b) => { acc[b.quality.coverage] = (acc[b.quality.coverage] ?? 0) + 1; return acc; }, {} as Record<string, number>);
  return <article className="market-card" data-testid={`market-${market}`}>
    <header><h2>{marketName(market)} <span className="badge">{source?.feed.toUpperCase() ?? 'RAW'}</span></h2>
      <label>Dataset {marketName(market)}<select aria-label={`Dataset ${marketName(market)}`} value={source?.series_id ?? ''} onChange={e => choose(e.target.value)}>
        <option value="">Не вибрано</option>{options.map(s => <option value={s.series_id} key={s.series_id}>{s.feed.toUpperCase()} · {s.source_profile} · {s.revision_id.slice(0, 8)}</option>)}
      </select></label></header>
    {!source && <p className="empty">Імпортуйте dataset {marketName(market)} або виберіть наявний. Інший ринок доступний незалежно.</p>}
    {source && <><p className="source-label">Standalone · BTCUSDT · {source.feed.toUpperCase()} · {source.source_profile} · precision {market === 'spot' ? 'µs' : 'ms → µs'}</p>
      <details><summary>Revision і метод розрахунку</summary><p className="mono break">Series {source.series_id}<br />Revision {source.revision_id}<br />Config {state.config || '—'}<br />Metadata {source.metadata_version} · normalizer {source.normalizer_version}</p><p>Критерій покриття: {source.validation_methods.join(', ')}<br />Фактично імпортовано: {utc(source.observed_at_us)} · історична theoretical availability кожного бару — його UTC end.</p></details>
      {state.loading && <p role="status">Завантаження {marketName(market)}…</p>}
      {state.error && <p role="alert" className="error">{state.error}</p>}
      {!state.loading && !state.error && state.rows.length > 0 && <>
        <p className="quality-summary">{Object.entries(counts).map(([k, n]) => `${k}: ${n}`).join(' · ')} · UTC-day CVD; gap → новий сегмент</p>
        <Chart rows={state.rows} selected={selected} onSelect={setSelected} sync={sync} range={range} onRange={onRange} market={market} />
        <div className="exact" data-testid={`exact-${market}`} aria-live="polite"><h3>Точні значення · {row ? utc(row.start_us) : 'Оберіть UTC бар'}</h3>
          {row && <><p className={`quality-note ${row.quality.coverage}`}>{qualityLabel[row.quality.coverage]}{row.partial_start && ' · CVD partial start'}</p>
            {kyiv && <p>Kyiv: {localTime(row.start_us)} (відображення; UTC selection не змінюється)</p>}
            <dl className="metric-grid">{api.metrics.map(key => <div key={key}><dt>{labels[key]}</dt><dd>{row[key] ?? '—'}</dd></div>)}</dl>
            <p>Execution count: {row.execution_count ?? '—'} · Aggregate message count: {row.aggregate_event_count ?? '—'}</p>
            <p>Причина unavailable: {row.unavailable_reason ?? '—'} · E1: недоступно (not_enabled)</p>
            <p className="mono break">CVD anchor {utc(row.anchor_us)} · Segment {row.segment_id ?? '—'}</p></>}
        </div>
        <details className="numeric-table"><summary>Точна таблиця · {state.rows.length} UTC слотів</summary>
          <div className="table-scroll"><table><thead><tr><th>UTC</th><th>Quality</th><th>V · BTC</th><th>Δ · BTC</th><th>CVD · BTC</th></tr></thead>
            <tbody>{state.rows.slice(tablePage * 40, tablePage * 40 + 40).map(b => <tr key={b.start_us} aria-selected={b.start_us === selected}>
              <td><button onClick={() => setSelected(b.start_us)}>{utc(b.start_us)}</button></td><td>{b.quality.coverage}</td><td>{b.volume_base ?? '—'}</td><td>{b.delta_base ?? '—'}</td><td>{b.cvd_base ?? '—'}</td></tr>)}</tbody></table></div>
          <button disabled={tablePage === 0} onClick={() => setTablePage(p => p - 1)}>Попередня сторінка</button>
          <button disabled={(tablePage + 1) * 40 >= state.rows.length} onClick={() => setTablePage(p => p + 1)}>Наступна сторінка</button>
        </details>
      </>}
    </>}
  </article>;
}

export function Lab({ datasets, selection, choose, refresh }: { datasets: api.Series[]; selection: Record<api.Market, string>;
  choose: (market: api.Market, id: string) => void; refresh: () => Promise<void> }) {
  const spot = datasets.find(s => s.series_id === selection.spot), perp = datasets.find(s => s.series_id === selection.usd_m_perpetual);
  const initial = spot?.from_us ?? perp?.from_us ?? '1794873600000000';
  const [query, setQuery] = useState(() => restoredQuery(initial));
  const [from, setFrom] = useState(inputTime(query.start)), [to, setTo] = useState(inputTime(query.end)), [tf, setTF] = useState<api.TF>(query.tf);
  const [panels, setPanels] = useState<Record<api.Market, Panel>>({ spot: blank(), usd_m_perpetual: blank() });
  const [selected, setSelected] = useState(initial), [sync, setSync] = useState(true), [kyiv, setKyiv] = useState(false), [paired, setPaired] = useState(false);
  const [pairResult, setPairResult] = useState<{ data: api.Pair[]; meta: api.PairMeta } | null>(null), [pairError, setPairError] = useState(''), [pairLoading, setPairLoading] = useState(false);
  const [range, setRange] = useState<{ key: string; value: LogicalRange } | null>(null), [validation, setValidation] = useState('');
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
          if (!c.signal.aborted) setPanels(p => ({ ...p, [market]: { rows: result.data, loading: false, error: '', config: result.meta.config_hash ?? '', key: queryKey } }));
        } catch (e) { if (!c.signal.aborted) setPanels(p => ({ ...p, [market]: { ...blank(queryKey), error: api.errorLabel(e) } })); }
      }
      if (paired && spot && perp && !c.signal.aborted) {
        setPairLoading(true);
        try { const result = await api.pairs(spot, perp, query.start, query.end, query.tf, c.signal); if (!c.signal.aborted) setPairResult(result); }
        catch (e) { if (!c.signal.aborted) setPairError(api.errorLabel(e)); }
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
  const allRows = panels.spot.rows.length ? panels.spot.rows : panels.usd_m_perpetual.rows;
  const selectedIndex = allRows.findIndex(b => b.start_us === selected), pair = pairResult?.data.find(b => b.start_us === selected);
  return <section aria-labelledby="lab-title"><div className="section-heading"><div><h2 id="lab-title">Historical Trade Lab</h2><p>BTCUSDT · executed volume · BTC / USDT · historical research only</p></div><button onClick={() => refresh().catch(e => setValidation(api.errorLabel(e)))}>Оновити datasets</button></div>
    {!datasets.length && <p className="empty">Імпортуйте dataset у розділі «Дані».</p>}
    <div className="toolbar"><label>Від UTC<input type="datetime-local" value={from} min="2025-01-01T00:00" max="2099-12-31T23:59" onChange={e => setFrom(e.target.value)} /></label>
      <label>До UTC (не включно)<input type="datetime-local" value={to} onChange={e => setTo(e.target.value)} /></label>
      <label>TF<select aria-label="TF" value={tf} onChange={e => setTF(e.target.value as api.TF)}><option>1m</option><option>5m</option><option>15m</option></select></label>
      <button onClick={apply}>Застосувати</button><button onClick={() => { const day = BigInt(query.start) / 86400000000n * 86400000000n; setFrom(inputTime(day.toString())); setTo(inputTime((day + 86400000000n).toString())); }}>Повний UTC день</button>
      <button onClick={() => setQuery(q => ({ ...q, run: q.run + 1 }))}>Повторити запит</button>
    </div>
    {validation && <p role="alert" className="error">{validation}</p>}
    <p className="mono">Активний interval: [{utc(query.start)}, {utc(query.end)}) · {query.tf} · CVD UTC-day · E1 not_enabled</p>
    <div className="toggles"><label><input type="checkbox" checked={sync} onChange={e => setSync(e.target.checked)} />Зв’язати pan/zoom</label><label><input type="checkbox" checked={kyiv} onChange={e => setKyiv(e.target.checked)} />Kyiv display</label>
      <label><input type="checkbox" checked={paired} onChange={e => setPaired(e.target.checked)} />Paired comparison</label></div>
    <div className="cursor-toolbar"><button disabled={selectedIndex <= 0} onClick={() => setSelected(allRows[selectedIndex - 1].start_us)}>Попередній бар</button>
      <span data-testid="utc-cursor">UTC cursor: {utc(selected)}</span><button disabled={selectedIndex < 0 || selectedIndex >= allRows.length - 1} onClick={() => setSelected(allRows[selectedIndex + 1].start_us)}>Наступний бар</button></div>
    {paired && <article className="pair-card"><h3>Paired comparison · shared union mask</h3>
      {(!spot || !perp) && <p>Оберіть обидва datasets. Standalone панелі працюють незалежно.</p>}{pairLoading && <p role="status">Перерахунок paired CVD…</p>}{pairError && <p role="alert">{pairError}</p>}
      {pair && <><p data-testid="opposite">Opposite delta: {pair.opposite_delta === null ? 'недоступно (unknown/excluded)' : pair.opposite_delta ? 'так' : 'ні'} · {qualityLabel[pair.shared_coverage]}</p>
        <p>Paired Spot Δ {pair.spot.delta_base ?? '—'} · CVD {pair.spot.cvd_base ?? '—'} BTC | Paired Perpetual Δ {pair.perp.delta_base ?? '—'} · CVD {pair.perp.cvd_base ?? '—'} BTC</p>
        <details><summary>Pair revisions / config / mask</summary><p className="mono break">Spot {pairResult!.meta.spot_revision_id} · {pairResult!.meta.spot_config_hash}<br />Perp {pairResult!.meta.perp_revision_id} · {pairResult!.meta.perp_config_hash}<br />Mask {pairResult!.meta.mask_version}</p></details></>}
    </article>}
    <div className="markets">{(['spot', 'usd_m_perpetual'] as const).map(market => <MarketCard key={market} market={market} source={market === 'spot' ? spot : perp}
      options={datasets.filter(s => s.market === market)} choose={id => choose(market, id)} state={panels[market].key === queryKey ? panels[market] : { ...blank(queryKey), loading: true }} selected={selected} setSelected={setSelected}
      sync={sync} range={range?.key === queryKey ? range.value : null} onRange={value => setRange({ key: queryKey, value })} kyiv={kyiv} />)}</div>
  </section>;
}
