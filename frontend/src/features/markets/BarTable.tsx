import { useEffect, useState } from 'react';
import { utc, type ChartRow } from './plot';
import { coverageName } from './presentation';

export function BarTable({ rows, selected, onSelect, base }: {
  rows: ChartRow[]; selected: string; onSelect: (time: string) => void; base: string;
}) {
  const [page, setPage] = useState(0);
  useEffect(() => setPage(0), [rows]);
  return <details className="numeric-table"><summary>Таблиця <span className="sr-only">· {rows.length} UTC слотів</span></summary>
    <div className="table-scroll"><table><thead><tr><th>UTC</th><th>Якість</th><th>V · {base}</th><th>Δ · {base}</th><th>CVD · {base}</th></tr></thead>
      <tbody>{rows.slice(page * 40, page * 40 + 40).map(bar => <tr key={bar.start_us} aria-selected={bar.start_us === selected}>
        <td><button onClick={() => onSelect(bar.start_us)}>{utc(bar.start_us)}</button></td><td>{coverageName[bar.quality.coverage]}</td>
        <td>{bar.volume_base ?? '—'}</td><td>{bar.delta_base ?? '—'}</td><td>{bar.cvd_base ?? '—'}</td>
      </tr>)}</tbody></table></div>
    <button disabled={page === 0} onClick={() => setPage(p => p - 1)}>Попередня сторінка</button>
    <button disabled={(page + 1) * 40 >= rows.length} onClick={() => setPage(p => p + 1)}>Наступна сторінка</button>
  </details>;
}
