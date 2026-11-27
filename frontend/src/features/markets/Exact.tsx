import { useState } from 'react';
import * as api from '../../api/client';
import type { Instrument } from '../../api/v2';
import { utc } from './plot';

const labels: Record<api.Metric, string> = { open: 'Open · USDT/BTC', high: 'High · USDT/BTC', low: 'Low · USDT/BTC', close: 'Close · USDT/BTC',
  buy_base: 'Buy · BTC', sell_base: 'Sell · BTC', volume_base: 'Volume · BTC', delta_base: 'Delta · BTC', quote_volume: 'Quote volume · USDT',
  delta_percent: 'Delta · %', cvd_base: 'CVD · BTC' };

export function Exact({ row, market, instrument }: { row: api.Bar | undefined; market: api.Market; instrument: Instrument }) {
  const [copyState, setCopyState] = useState('');
  const copy = async () => {
    if (!row) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify({ instrument, market, ...row }, null, 2));
      setCopyState('Точні значення скопійовано');
    } catch { setCopyState('Копіювання недоступне. Виділіть точний текст нижче.'); }
  };
  return <div className="exact" data-testid={`exact-${market}`}>
    <div className="section-heading"><h3>Точні значення · {row ? utc(row.start_us) : 'Оберіть UTC бар'}</h3>
      <button disabled={!row} onClick={copy}>Копіювати exact</button></div>
    {copyState && <p role="status">{copyState}</p>}
    {row && <><dl className="metric-grid">{api.metrics.map(key => <div key={key}><dt>{labels[key].replaceAll('BTC', instrument.base_currency).replaceAll('USDT', instrument.quote_currency)}</dt><dd>{row[key] ?? '—'}</dd></div>)}</dl>
      <p className="mono break">UTC [{utc(row.start_us)}, {utc(row.end_us)})</p>
      <p>Виконання (RAW): {row.execution_count ?? '—'} · Повідомлення (AGG): {row.aggregate_event_count ?? '—'}</p>
      <p>Причина недоступності: <span className="mono">{row.unavailable_reason ?? '—'}</span></p>
      <p className="mono break">CVD anchor {utc(row.anchor_us)} · Segment {row.segment_id ?? '—'}</p>
    </>}
  </div>;
}
