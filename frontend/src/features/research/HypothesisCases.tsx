import { Fragment, useContext, useEffect, useId, useRef, useState, type RefObject } from 'react';
import type { Setup } from '../../api/hypotheses';
import { CASES_PAGE, hypothesisCases, type CaseFilter, type CaseGroup, type CaseRow, type CasesPage } from '../../api/hypothesisCases';
import type { ChosenPlan } from '../../api/hypothesisTrades';
import { HypothesisProblem } from './HypothesisProblem';
import { caseFacts, caseGroups, CASES_NOTE, caseSteps, endingName, endingOptions, groupCases, optionKey, optionOf, originText, priceText, REPEATED, serverTime, stepName, utcTime, yearOptions,
  type Option } from './hypothesisCasesText';
import { Conditions, groupNames, layerName } from './hypothesisLayers';
import { resultProblem } from './hypothesisPresentation';
import { inPips, inR } from './hypothesisTradesText';
import { count } from './presentation';
import { useRead } from './read';

type Props = {id: string; setup: Setup; plan: ChosenPlan | undefined; back: () => void; sessionLost: (error: unknown) => void};
/** Every case of a run, one row each. Nothing is read until the section is opened. */
export function HypothesisCases({gist, block, ...props}: Props & {gist: string; block: RefObject<HTMLDetailsElement | null>}) {
  const [opened, setOpened] = useState(false);
  return <details ref={block} className="research-panel hypothesis-more hypothesis-cases" onToggle={event => { if (event.currentTarget.open) setOpened(true); }}>
    <summary><span>Список випадків</span><span className="hypothesis-gist">{gist}</span></summary><div>{opened && <Cases {...props} />}</div></details>;
}

const EVERYTHING: CaseFilter = {group: null, step: null, reason: null, year: null};
function Cases({id, setup, plan, back, sessionLost}: Props) {
  // The way back is the cursors of the pages before this one.
  const [{filter, cursors}, setPlace] = useState<{filter: CaseFilter; cursors: (string | null)[]}>({filter: EVERYTHING, cursors: [null]});
  const cursor = cursors[cursors.length - 1], key = JSON.stringify([id, filter, cursor]);
  const read = useRead(signal => hypothesisCases(id, filter, cursor, signal), key, sessionLost);
  // The last answer stays while the next one is read, so the filter keeps its place and focus.
  const last = useRef<CasesPage | undefined>(undefined), range = useRef<HTMLParagraphElement>(null), turned = useRef(false);
  if (read.data) last.current = read.data;
  const page = read.data ?? last.current, ready = !!read.data;
  useEffect(() => { if (ready && turned.current) { turned.current = false; range.current?.focus(); } }, [ready, key]);
  if (read.error) return <HypothesisProblem problem={resultProblem(read.error)} act={action => action === 'history' ? back() : read.retry()} />;
  if (!page) return <p role="status">Завантажуємо список…</p>;

  const {counts, after_spread, total, offset, rows, next_cursor} = page, group = filter.group ?? page.groups[0], texts = caseGroups[group];
  const choose = (changes: Partial<CaseFilter>) => setPlace({filter: {...filter, group, ...changes}, cursors: [null]});
  const turn = (to: (string | null)[]) => { if (ready) { turned.current = true; setPlace({filter, cursors: to}); } };
  const years = yearOptions(counts, {...filter, group});
  return <>
    <p className="hypothesis-hint">{CASES_NOTE}</p>
    <div className="hypothesis-cases-filter">
      <div className="observation-filters" role="group" aria-label="Група випадків">{page.groups.map(name =>
        <button key={name} aria-pressed={name === group} onClick={() => choose({group: name, step: null, reason: null})}>{caseGroups[name].name} · {count(groupCases(counts, name, filter.year))}</button>)}</div>
      <Choice label={texts.ending} every={texts.every} all={groupCases(counts, group, filter.year)} value={optionKey(filter)}
        options={endingOptions(counts, setup, plan, group, filter.year)} choose={value => choose(optionOf(value))} />
      {years.length > 1 && <Choice label="Рік" every="Усі роки" all={years.reduce((sum, y) => sum + y.cases, 0)} value={String(filter.year ?? '')}
        options={years} choose={value => choose({year: value ? Number(value) : null})} />}
    </div>
    {!ready ? <p role="status">Завантажуємо список…</p> : total === 0 ?
      <div className="hypothesis-note neutral" role="status"><p>{groupCases(counts, group, null) ? 'За цим фільтром випадків немає.' : texts.empty}</p></div> : <>
      <p ref={range} tabIndex={-1} className="hypothesis-cases-range">{count(offset + 1)}–{count(offset + rows.length)} з {count(total)} · від найдавнішого · час UTC
        {group === 'trade' && !after_spread && ' · у файлі немає спреду, тому R до витрат'}</p>
      <Rows key={key} {...{rows, group, setup, plan}} afterSpread={after_spread} server={page.server} />
      {(cursors.length > 1 || next_cursor !== null) && <div className="study-actions">
        <button disabled={cursors.length === 1} onClick={() => turn(cursors.slice(0, -1))}>← Попередні {CASES_PAGE}</button>
        <button disabled={next_cursor === null} onClick={() => turn([...cursors, next_cursor])}>Наступні {CASES_PAGE} →</button></div>}</>}
  </>;
}

function Choice({label, every, all, value, options, choose}: {label: string; every: string; all: number; value: string; options: Option[]; choose: (value: string) => void}) {
  return <label>{label}<select aria-label={label} value={value} onChange={event => choose(event.target.value)}>
    <option value="">{every} · {count(all)}</option>
    {options.map(option => <option key={option.value} value={option.value}>{option.label} · {count(option.cases)}</option>)}</select></label>;
}

type Shown = {setup: Setup; plan: ChosenPlan | undefined; afterSpread: boolean | null; server: string};
const PRICES = ['Ціна входу', 'Стоп', 'Ціль', 'Стоп, піпси'];
function Rows({rows, group, ...shown}: {rows: CaseRow[]; group: CaseGroup} & Shown) {
  const priced = group === 'trade' || group === 'entered', origin = rows.some(row => row.zone) ? 'Зона' : 'Рівень';
  const heads = [group === 'no_entry' ? 'Поява' : 'Вхід', origin, ...(priced ? [...PRICES, 'Завершення'] : group === 'no_trade' ? ['Де зупинився', 'Причина'] : ['Крок', 'Причина']),
    ...(group === 'trade' ? [shown.afterSpread ? 'R після спреду' : 'R до витрат'] : [])];
  return <div className="research-scroll"><table className="hypothesis-table hypothesis-cases-rows"><thead><tr>{heads.map(head => <th key={head} scope="col">{head}</th>)}</tr></thead>
    {/* One case may be in the list twice, so a row is known by its place. */}
    <tbody>{rows.map((row, i) => <Case key={i} {...shown} row={row} columns={heads.length} priced={priced} />)}</tbody></table></div>;
}

function Case({row, columns, priced, ...shown}: {row: CaseRow; columns: number; priced: boolean} & Shown) {
  const [open, setOpen] = useState(false), details = useId(), {setup, plan, afterSpread} = shown, {entry, trade} = row;
  const ending = endingName(setup, plan, row.group, row.reason);
  return <><tr>
    <th scope="row"><button aria-expanded={open} aria-controls={open ? details : undefined} onClick={() => setOpen(!open)}><span aria-hidden="true">{open ? '▾' : '▸'}</span> {utcTime(row.at)}</button>
      {row.repeated && <span className="muted">Двічі у списку</span>}</th>
    <td>{originText(row)}</td>
    {priced ? <><td>{priceText(entry?.price ?? null)}</td><td>{priceText(entry?.stop ?? null)}</td><td>{priceText(entry?.target ?? null)}</td><td>{inPips(entry?.stop_pips ?? null)}</td></> :
      <td>{row.step === null ? 'Вхід' : stepName(setup, row.step)}</td>}
    <td className="hypothesis-cases-text">{ending}</td>
    {trade && <td>{inR(((afterSpread ? trade.net : null) ?? trade.gross).r)}</td>}</tr>
    {open && <tr id={details}><td colSpan={columns}><Details {...shown} row={row} /></td></tr>}</>;
}

function Details({row, setup, plan, afterSpread, server}: {row: CaseRow} & Shown) {
  const conditions = useContext(Conditions), facts = caseFacts(row, afterSpread);
  return <div className="hypothesis-case">
    {row.repeated && <p>{REPEATED}</p>}
    <table className="hypothesis-table"><thead><tr><th scope="col">Крок</th><th scope="col">Коли, UTC</th><th scope="col">Час MT5</th><th scope="col">Свічка MT5</th><th scope="col">Ціна</th></tr></thead>
      <tbody>{caseSteps(setup, plan, row, afterSpread).map((step, i) => <tr key={i}><th scope="row">{step.name}<span>{step.note}</span></th>
        <td>{step.at ? utcTime(step.at) : '—'}</td><td>{step.at ? serverTime(step.at) : '—'}</td><td>{step.candle ? serverTime(step.candle) : '—'}</td><td>{priceText(step.price)}</td></tr>)}</tbody></table>
    <dl className="hypothesis-facts">{facts.map(([name, text]) => <Fragment key={name}><dt>{name}</dt><dd>{text}</dd></Fragment>)}
      {row.layers?.map(layer => <Fragment key={layer.timeframe_s}><dt>{layerName(layer, conditions)}</dt><dd>{groupNames[layer.state]}</dd></Fragment>)}</dl>
    <p className="hypothesis-hint">«Коли» — мить, коли крок став відомим, «Свічка MT5» — початок свічки кроку на графіку, ціна кроку сетапу — її закриття. Час MT5 — годинник сервера {server}.</p>
  </div>;
}
