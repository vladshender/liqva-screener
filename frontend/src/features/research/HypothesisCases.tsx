import { useContext, useEffect, useId, useRef, useState, type ReactNode } from 'react';
import type { HypothesisDetail } from '../../api/hypotheses';
import { CASES_PAGE, hypothesisCases, type CaseCount, type CaseFilter, type CaseGroup, type CaseRow, type CasesPage } from '../../api/hypothesisCases';
import { Copy } from './Copy';
import { HypothesisProblem } from './HypothesisProblem';
import { candleTime, caseFacts, caseGroups, CASES_NOTE, caseSteps, endingName, endingOptions, groupCases, optionKey, optionOf, orderKeys, orderOf, originText, priceText, REPEATED, serverTime,
  stepName, utcFacts, whereToFind, yearOptions, type Option, type OrderKey } from './hypothesisCasesText';
import { endingShort, lossNote, shownSide, tradeReason } from './hypothesisReason';
import { Conditions } from './hypothesisLayers';
import { resultProblem, ruleName } from './hypothesisPresentation';
import { DISCLAIMER, runLine } from './hypothesisResultText';
import { inR } from './hypothesisTradesText';
import { count } from './presentation';
import { useRead } from './read';

type Props = {id: string; value: HypothesisDetail; visible: boolean; back: () => void; history: () => void; sessionLost: (error: unknown) => void};
/** The page of a run with its trades, one row each. A run without a plan has cases with an entry in their place. */
export function HypothesisCases({id, value, visible, back, history, sessionLost}: Props) {
  const {setup, request: {plan, direction}, trades} = value, group: CaseGroup = plan ? 'trade' : 'entered', texts = caseGroups[group];
  const [year, setYear] = useState<number | null>(null), title = useRef<HTMLHeadingElement>(null), heading = useId();
  const list = useCases(id, group, year, sessionLost), {page, filter, choose} = list, counts = page?.counts;
  useEffect(() => { if (visible) title.current?.focus(); }, [visible]);
  const all = trades?.trades ?? (counts && groupCases(counts, group, null)), order = orderOf(filter.order);
  const years = counts ? [...new Set(counts.map(c => c.year))].length : 0;
  const rest = (['no_trade', 'no_entry'] as const).filter(name => page?.groups.includes(name));
  return <section className="research-result hypothesis-result hypothesis-cases" aria-labelledby={heading} data-run-id={id}>
    <div className="research-result-top"><span>Перевірка сетапів <span aria-hidden="true">/</span> Результат <span aria-hidden="true">/</span> <strong>{texts.name}</strong></span>
      <button onClick={back}>← До результату</button></div>
    <header><h2 ref={title} id={heading} tabIndex={-1}>{texts.name}{all !== undefined && ` · ${count(all)}`}</h2>
      <p>{ruleName(setup, plan)} · {runLine(value)}</p>
      <p className="hypothesis-hint">{CASES_NOTE}</p></header>
    {counts && <div className="hypothesis-cases-filter">
      {years > 1 && <Choice label="Рік (UTC)" every="Усі роки" all={yearOptions(counts, {...filter, year: null}).reduce((sum, y) => sum + y.cases, 0)} value={String(year ?? '')}
        options={yearOptions(counts, filter)} choose={value => setYear(value ? Number(value) : null)} />}
      <Endings {...{list, counts, value, group, year}} />
      {group === 'trade' && <label>Порядок<select aria-label="Порядок" value={filter.order ?? 'date'} onChange={event => { const to = event.target.value as OrderKey; choose({order: to === 'date' ? null : to}); }}>
        {orderKeys.map(key => <option key={key} value={key}>{orderOf(key === 'date' ? null : key).name}</option>)}</select></label>}
      {order.note && <p className="hypothesis-note warning" role="status">{order.note}</p>}
    </div>}
    <section className="research-panel" aria-label={texts.name}>
      <Listed {...{list, group, value, history}} />
      {trades && <p className="hypothesis-hint">{lossNote(direction, page?.after_spread === true)}</p>}
    </section>
    {counts && rest.map(name => <Fold key={name} title={caseGroups[name].name} gist={count(groupCases(counts, name, year))}>
      <Rest {...{id, group: name, year, value, history, sessionLost}} /></Fold>)}
    <p className="hypothesis-hint">{DISCLAIMER}</p>
  </section>;
}
/** Nothing is read until it is opened. */
function Fold({title, gist, children}: {title: string; gist: string; children: ReactNode}) {
  const [opened, setOpened] = useState(false);
  return <details className="research-panel hypothesis-more" onToggle={event => { if (event.currentTarget.open) setOpened(true); }}>
    <summary><span>{title}</span><span className="hypothesis-gist">{gist}</span></summary><div>{opened && children}</div></details>;
}
function Rest({id, group, year, value, history, sessionLost}: {group: CaseGroup; year: number | null} & Pick<Props, 'id' | 'value' | 'history' | 'sessionLost'>) {
  const list = useCases(id, group, year, sessionLost), counts = list.page?.counts;
  return <>{counts && <div className="hypothesis-cases-filter"><Endings {...{list, counts, value, group, year}} /></div>}<Listed {...{list, group, value, history}} /></>;
}

type Filter = Pick<CaseFilter, 'step' | 'reason' | 'order'>;
type List = ReturnType<typeof useCases>;
/** One group of cases with a filter, an order and pages of its own; the year is chosen for all of them. */
function useCases(id: string, group: CaseGroup, year: number | null, sessionLost: Props['sessionLost']) {
  // The way back is the cursors of the pages before this one; they belong to one filter, order and year.
  const [kept, setPlace] = useState<{filter: Filter; year: number | null; cursors: (string | null)[]}>({filter: {step: null, reason: null, order: null}, year, cursors: [null]});
  const place = kept.year === year ? kept : {...kept, year, cursors: [null]}, {cursors} = place;
  const filter: CaseFilter = {group, year, ...place.filter}, cursor = cursors[cursors.length - 1], key = JSON.stringify([id, filter, cursor]);
  const read = useRead(signal => hypothesisCases(id, filter, cursor, signal), key, sessionLost);
  // The last answer stays while the next one is read, so the filter keeps its place and focus.
  const last = useRef<CasesPage | undefined>(undefined), range = useRef<HTMLParagraphElement>(null), turned = useRef(false);
  if (read.data) last.current = read.data;
  const ready = !!read.data;
  useEffect(() => { if (ready && turned.current) { turned.current = false; range.current?.focus(); } }, [ready, key]);
  return {filter, cursors, key, range, ready, page: read.data ?? last.current, error: read.error, retry: read.retry,
    choose: (changes: Partial<Filter>) => setPlace({filter: {...place.filter, ...changes}, year, cursors: [null]}),
    turn: (to: (string | null)[]) => { if (ready) { turned.current = true; setPlace({...place, cursors: to}); } }};
}

function Endings({list: {filter, choose}, counts, value: {setup, request: {plan}}, group, year}: {list: List; counts: CaseCount[]; value: HypothesisDetail; group: CaseGroup; year: number | null}) {
  const {ending, every} = caseGroups[group];
  return <Choice label={ending} every={every} all={groupCases(counts, group, year)} value={optionKey(filter)}
    options={endingOptions(counts, setup, plan, group, year)} choose={value => choose(optionOf(value))} />;
}
function Choice({label, every, all, value, options, choose}: {label: string; every: string; all: number; value: string; options: Option[]; choose: (value: string) => void}) {
  return <label>{label}<select aria-label={label} value={value} onChange={event => choose(event.target.value)}>
    <option value="">{every} · {count(all)}</option>
    {options.map(option => <option key={option.value} value={option.value}>{option.label} · {count(option.cases)}</option>)}</select></label>;
}

function Listed({list, group, value, history}: {list: List; group: CaseGroup; value: HypothesisDetail; history: () => void}) {
  const {page, ready, error, retry, filter, cursors, key, range, turn} = list;
  if (error) return <HypothesisProblem problem={resultProblem(error)} act={action => action === 'history' ? history() : retry()} />;
  if (!page || !ready) return <p role="status">Завантажуємо список…</p>;
  const {counts, after_spread, total, offset, rows, next_cursor} = page;
  if (total === 0) return <div className="hypothesis-note neutral" role="status"><p>{groupCases(counts, group, null) ? 'За цим фільтром нічого немає.' : caseGroups[group].empty}</p></div>;
  return <>
    <p ref={range} tabIndex={-1} className="hypothesis-cases-range">{count(offset + 1)}–{count(offset + rows.length)} з {count(total)} · {group === 'trade' ? orderOf(filter.order).line : 'від найдавнішого'} · час
      MT5 (сервер {page.server}){group === 'trade' && !after_spread && ' · у файлі немає спреду, тому R до витрат'}</p>
    <Rows key={key} {...{rows, group, value}} afterSpread={after_spread} />
    {(cursors.length > 1 || next_cursor !== null) && <div className="study-actions">
      <button disabled={cursors.length === 1} onClick={() => turn(cursors.slice(0, -1))}>← Попередні {CASES_PAGE}</button>
      <button disabled={next_cursor === null} onClick={() => turn([...cursors, next_cursor])}>Наступні {CASES_PAGE} →</button></div>}
  </>;
}

function Rows({rows, group, value, afterSpread}: {rows: CaseRow[]; group: CaseGroup; value: HypothesisDetail; afterSpread: boolean | null}) {
  const origin = rows.some(row => row.zone) ? 'Зона' : 'Рівень', heads = {
    trade: ['Вхід, час MT5', 'Ціна входу', 'Стоп', 'Ціль', 'Ціна виходу', 'Чим завершилася', afterSpread ? 'R після спреду' : 'R до витрат'],
    entered: ['Вхід, час MT5', origin, 'Ціна входу', 'Стоп', 'Ціль', 'Чим завершився'], no_trade: ['Вхід, час MT5', origin, 'Причина'], no_entry: ['Поява, час MT5', origin, 'Крок', 'Причина'],
  }[group];
  return <div className="research-scroll"><table className="hypothesis-table hypothesis-cases-rows" data-group={group}><thead><tr>{heads.map(head => <th key={head} scope="col">{head}</th>)}</tr></thead>
    {/* One case may be in the list twice, so a row is known by its place. */}
    <tbody>{rows.map((row, i) => <Case key={i} {...{row, value}} columns={heads.length} />)}</tbody></table></div>;
}

function Case({row, value, columns}: {row: CaseRow; value: HypothesisDetail; columns: number}) {
  const [open, setOpen] = useState(false), details = useId(), {setup, request: {plan, direction}} = value, {entry, group} = row, side = shownSide(row);
  const prices = [entry?.price, entry?.stop, entry?.target].map((price, i) => <td key={i}>{priceText(price ?? null)}</td>);
  return <><tr>
    <th scope="row"><button aria-expanded={open} aria-controls={open ? details : undefined} onClick={() => setOpen(!open)}><span aria-hidden="true">{open ? '▾' : '▸'}</span> {serverTime(row.at)}</button>
      {row.repeated && <span className="muted">Двічі у списку</span>}</th>
    {group !== 'trade' && <td>{originText(row)}</td>}
    {(group === 'trade' || group === 'entered') && prices}
    {group === 'no_entry' && row.step !== null && <td>{stepName(setup, row.step)}</td>}
    {side ? <><td>{priceText(side.price)}</td><td className="hypothesis-cases-text">{endingShort({direction, row})}</td><td>{inR(side.r)}</td></> :
      <td className="hypothesis-cases-text">{endingName(setup, plan, group, row.reason)}</td>}</tr>
    {open && <tr id={details}><td colSpan={columns}><Details {...{row, value}} /></td></tr>}</>;
}

function Details({row, value}: {row: CaseRow; value: HypothesisDetail}) {
  const {setup, request: {plan, direction}} = value, reason = tradeReason({direction, row}), steps = caseSteps(setup, plan, row, direction), where = whereToFind(row, value), conditions = useContext(Conditions);
  return <div className="hypothesis-case">
    {reason && <div className="hypothesis-why"><h3>{reason.title}</h3><p>{reason.text}</p></div>}
    {row.repeated && <p>{REPEATED}</p>}
    <table className="hypothesis-table"><thead><tr><th scope="col">Крок</th><th scope="col">Час MT5</th><th scope="col">Свічка на графіку</th><th scope="col">Ціна</th></tr></thead>
      <tbody>{steps.map((step, i) => <tr key={i}><th scope="row">{step.name}<span>{step.note}</span></th>
        <td>{step.at ? serverTime(step.at) : '—'}</td><td>{candleTime(step)}</td><td>{priceText(step.price)}{step.closing && <span>закриття свічки</span>}</td></tr>)}</tbody></table>
    <dl className="hypothesis-case-facts">{caseFacts(row, conditions).map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
    {where && <p><strong>Де знайти.</strong> {where}</p>}
    <details className="hypothesis-details"><summary>Технічні деталі</summary>
      <dl className="hypothesis-facts">{utcFacts(steps, row).map(([name, text], i) => <div key={i}><dt>{name}, UTC</dt><dd>{text}</dd></div>)}</dl>
      <p className="hypothesis-hint">Час кроку — мить, коли він став відомим; «Свічка на графіку» — її початок.</p>
      <Copy label="Номер випадку" value={row.candidate} /></details>
  </div>;
}
