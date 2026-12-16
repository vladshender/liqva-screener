import { useState } from 'react';
import * as api from '../../api/client';
import type { Instrument } from '../../api/v2';
import { utc } from './plot';

const labels: Record<api.Metric, string> = { open: 'Open', high: 'High', low: 'Low', close: 'Close',
  buy_base: 'Buy', sell_base: 'Sell', volume_base: 'Volume', delta_base: 'Delta', quote_volume: 'Quote volume',
  delta_percent: 'Delta', cvd_base: 'CVD' };

type ExactRow = Pick<api.Bar, api.Metric | 'start_us' | 'end_us' | 'execution_count' | 'aggregate_event_count' |
  'unavailable_reason' | 'anchor_us' | 'segment_id'>;

export function Exact<T extends ExactRow>({ row, market, instrument, copyPayload }: {
  row: T | undefined; market: api.Market; instrument: Instrument; copyPayload?: (row: T) => object;
}) {
  const [copyState, setCopyState] = useState('');
  const { base_currency: base, quote_currency: quote } = instrument;
  const price = `${quote}/${base}`;
  const units: Record<api.Metric, string> = { open: price, high: price, low: price, close: price,
    buy_base: base, sell_base: base, volume_base: base, delta_base: base, quote_volume: quote, delta_percent: '%', cvd_base: base };
  const copy = async () => {
    if (!row) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(copyPayload ? copyPayload(row) : { instrument, market, ...row }, null, 2));
      setCopyState('Точні значення скопійовано');
    } catch { setCopyState('Копіювання недоступне. Виділіть точний текст нижче.'); }
  };
  return <div className="exact" data-testid={`exact-${market}`}>
    <div className="section-heading"><h3>Точні значення · {row ? utc(row.start_us) : 'Оберіть UTC бар'}</h3>
      <button disabled={!row} onClick={copy}>Копіювати exact</button></div>
    {copyState && <p role="status">{copyState}</p>}
    {row && <><dl className="metric-grid">{api.metrics.map(key => <div key={key}><dt>{labels[key]} · {units[key]}</dt><dd>{row[key] ?? '—'}</dd></div>)}</dl>
      <p className="mono break">UTC [{utc(row.start_us)}, {utc(row.end_us)})</p>
      <p>Виконання (RAW): {row.execution_count ?? '—'} · Повідомлення (AGG): {row.aggregate_event_count ?? '—'}</p>
      <p>Причина недоступності: <span className="mono">{row.unavailable_reason ?? '—'}</span></p>
      <p className="mono break">CVD anchor {utc(row.anchor_us)} · Segment {row.segment_id ?? '—'}</p>
    </>}
  </div>;
}
