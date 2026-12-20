import { Fragment, useState } from 'react';
import { Copy } from './Copy';
import type { Outcome } from './ResultOverview';
import { displayTime, horizon, percentage, reasonLabel, utc } from './presentation';

const PAGE_SIZE = 20;
const labels = {all: 'Усі', event: 'Події', control: 'Задані точки', baseline: 'Систематичні точки'};
type Filter = keyof typeof labels;

function closePrice(value: string | undefined) {
  return value === undefined ? '—' : value.replace(/(\.\d*?)0+$/, '$1').replace(/\.$/, '').replace('.', ',');
}

export function Observations({rows, quote, withDate, openDetails}: {
  rows: Outcome[]; quote: string; withDate: boolean; openDetails: () => void;
}) {
  const [filter, setFilter] = useState<Filter>('all');
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState(0);
  const events = rows.filter(row => row.cohort === 'event');
  const controls = rows.filter(row => row.cohort === 'control');
  // Page over the same displayed order for all filters. Do not merge rows across horizons.
  const filtered = filter === 'all' ? [...events, ...controls] : filter === 'event' ? events : controls;
  const shown = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const active = shown[selected];
  function changePage(index: number) { setPage(index); setSelected(0); }

  return <div className="research-observation-grid">
    <section className="research-panel">
      <h3>Спостереження</h3>
      <p className="muted">Окремий рядок для кожної точки й інтервалу оцінки.</p>
      <div className="observation-toolbar">
        <div className="observation-filters" role="group" aria-label="Вибірка">
          {(['all','event','control'] as const).map(key => <button key={key} type="button" aria-pressed={filter === key}
            onClick={() => {setFilter(key); changePage(0);}}>
            {labels[key]} {key === 'all' ? rows.length : key === 'event' ? events.length : controls.length}
          </button>)}
        </div>
        <p className="muted">{filtered.filter(row => row.return_ratio !== null).length} з {filtered.length} оцінено</p>
      </div>
      <ObservationRows shown={shown} quote={quote} withDate={withDate} selected={selected} setSelected={setSelected} />
      <div className="native-pages"><button disabled={page === 0} onClick={() => changePage(page-1)}>Попередні спостереження</button>
        <span aria-live="polite">{shown.length ? `${page * PAGE_SIZE + 1}–${page * PAGE_SIZE + shown.length} з ${filtered.length}` : '0 записів'}</span>
        <button disabled={(page+1)*PAGE_SIZE >= filtered.length} onClick={() => changePage(page+1)}>Наступні спостереження</button></div>
      <p className="muted">Недоступний результат не дорівнює нулю.</p>
    </section>
    {active && <ObservationDetails key={`${filter}:${page}:${selected}`} row={active} quote={quote} withDate={withDate} openDetails={openDetails} />}
  </div>;
}

export function ObservationRows({shown, quote, withDate, selected, setSelected, fvg = false}: {
  shown: Outcome[]; quote: string; withDate: boolean; selected: number; setSelected: (index: number) => void; fvg?: boolean;
}) {
  const at = (time: string) => displayTime(time, withDate);
  // E3-pre: path columns only for runs that asked for path outcomes.
  const withPath = shown.some(row => row.path !== undefined);
  const columns = withPath ? 8 : 6;
  return (
      shown.length > 0 ? <div className="research-scroll" tabIndex={0} aria-label="Спостереження та причини">
        <table className="research-table observation-table">
          <thead><tr><th scope="col">{fvg ? 'Маркер / точка (UTC)' : 'Час точки (UTC)'}</th>
            <th scope="col">{fvg ? 'Підтвердження / доступність (UTC)' : 'Відомо з (UTC)'}</th><th scope="col">Через</th>
            <th scope="col">Ціна закриття, {quote}</th><th scope="col">Зміна</th>
            {withPath && <><th scope="col">MFE / MAE</th><th scope="col">Перше торкання</th></>}<th scope="col">Стан</th></tr></thead>
          <tbody>{shown.map((row,i) => <Fragment key={i}>
            {(i === 0 || shown[i-1].cohort !== row.cohort) && <tr className="observation-group"><th colSpan={columns}>
              <span className={`research-cohort ${row.cohort}`}>{labels[row.cohort]}</span></th></tr>}
            <tr data-testid="study-outcome" className={selected === i ? 'research-selected' : undefined}>
            <th scope="row"><button type="button" className="research-text-button" onClick={() => setSelected(i)}
              aria-pressed={selected === i} aria-label={`${labels[row.cohort]} · ${at(row.event_time_us)} UTC · ${horizon(row.horizon_us)}`}>
              {at(row.event_time_us)}
            </button></th>
            <td>{at(row.available_at_us)}</td><td>{horizon(row.horizon_us)}</td>
            <td className="mono">{closePrice(row.start?.price)} → {closePrice(row.end?.price)}</td>
            <td className={`research-return ${returnTone(row.return_ratio)}`}>{percentage(row.return_ratio)}</td>
            {withPath && <><td className="mono">{row.path?.mfe_ratio == null ? '—' : <>
              <span className="research-return gain">{percentage(row.path.mfe_ratio)}</span> / <span className="research-return loss">{percentage(row.path.mae_ratio)}</span></>}</td>
              <td>{touchLabel(row.path?.touch ?? null)}</td></>}
            <td>{reasonLabel(row.reason)}</td>
          </tr></Fragment>)}</tbody>
        </table>
      </div> : <p className="research-message">У цій вибірці немає спостережень.</p>
  );
}

const touches = {upper: 'Ціль', lower: 'Інвалідація', ambiguous: 'Неоднозначно (обидва в одному барі)', none: 'Не зачеплено'} as const;
function touchLabel(touch: keyof typeof touches | null) {
  return touch === null ? '—' : touches[touch];
}

function returnTone(value: string | null) {
  return value === null || !/[1-9]/.test(value) ? '' : value.startsWith('-') ? 'loss' : 'gain';
}

export function ObservationDetails({row, quote, withDate, openDetails, chartHref}: {
  row: Outcome; quote: string; withDate: boolean; openDetails: () => void; chartHref?: string;
}) {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState(0);
  const at = (time: string) => displayTime(time, withDate);
  return <aside className="research-panel observation-detail" aria-label="Обране спостереження">
    <h3>Обране спостереження</h3>
    <p className="muted">{row.cohort === 'event' ? 'Подія' : row.cohort === 'baseline' ? 'Систематична точка' : 'Точка порівняння'} · {at(row.event_time_us)} UTC · {horizon(row.horizon_us)}</p>
    <p className={`observation-change ${returnTone(row.return_ratio)}`}>{percentage(row.return_ratio)}</p>
    <p>{reasonLabel(row.reason)}</p>
    <ol className="observation-timeline">
      <li><span>{at(row.event_time_us)} UTC</span> {chartHref ? 'Маркер FVG · початок C2' : 'Час точки'}</li>
      <li><span>{at(row.available_at_us)} UTC</span> {chartHref ? 'Підтвердження FVG' : 'Відомо з'}</li>
      {row.start && <li><span>{at(row.start.bar_end_us)} UTC</span> Початкове закриття · {closePrice(row.start.price)} {quote}</li>}
      {row.end && <li><span>{at(row.end.bar_end_us)} UTC</span> Кінцеве закриття · {closePrice(row.end.price)} {quote}</li>}
    </ol>
    {chartHref && <>
      <h4>Свічки формування</h4>
      <ul>{row.input_refs.map((ref, i) => <li key={ref.start_us}>C{i + 1} · <time dateTime={utc(ref.start_us)}>{at(ref.start_us)} UTC</time></li>)}</ul>
      <a href={chartHref}>Відкрити три свічки в Inspector</a>
      <p className="muted">Для меж зони потрібні свічки з доступної кваліфікованої ревізії. У збереженому результаті є їхні точні посилання.</p>
    </>}
    <h4>Точні дані</h4>
    {row.return_ratio !== null && <Copy label="Return ratio" value={row.return_ratio} />}
    <Copy label="Event UTC μs" value={row.event_time_us} /><Copy label="Available UTC μs" value={row.available_at_us} />
    <Copy label="Horizon μs" value={row.horizon_us} />{row.reason && <Copy label="Reason code" value={row.reason} />}
    <details><summary>Початкова і кінцева свічки</summary>
      {(['start','end'] as const).map(k => <div key={k}><strong>{k === 'start' ? 'Початок' : 'Кінець'}</strong>
        {row[k] ? Object.entries(row[k]).map(([field,v]) => <Copy key={field} label={`${k} ${field}`} value={v} />) : <p>Свічка недоступна</p>}
      </div>)}
    </details>
    <details onToggle={e => setOpen(e.currentTarget.open)}><summary>Вхідні свічки ({row.input_refs.length})</summary>{open && <>
      {row.input_refs.slice(page*10,(page+1)*10).map((ref,n) => <div key={n} className="research-ref" data-testid="study-input-ref">
        {Object.entries(ref).map(([k,v]) => <p key={k}>{k} <code>{v}</code></p>)}</div>)}
      {row.input_refs.length > 10 && <div className="native-pages"><button disabled={page === 0} onClick={() => setPage(n => n-1)}>Попередні вхідні</button>
        <button disabled={(page+1)*10 >= row.input_refs.length} onClick={() => setPage(n => n+1)}>Наступні вхідні</button></div>}
    </>}</details>
    <button className="research-text-button" onClick={openDetails}>Дані запуску та джерела ›</button>
  </aside>;
}
