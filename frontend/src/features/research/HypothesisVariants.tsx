import { useContext, useEffect, useId, useRef } from 'react';
import type { Setup } from '../../api/hypotheses';
import { hypothesisVariants, type Variant, type VariantComparison } from '../../api/hypothesisVariants';
import { Copy } from './Copy';
import { RunLink } from './HypothesisFinal';
import { Conditions } from './hypothesisLayers';
import { HypothesisProblem } from './HypothesisProblem';
import { Section } from './HypothesisResult';
import { directionLabel, formationName, ruleName, runPeriod, sourceName, timeframesLabel, triedVariants, yearsText } from './hypothesisPresentation';
import { inR } from './hypothesisTradesText';
import { changeText, intervalText, ownAnswer, refusalText, tableRows, triedText, variantsProblem, verdictText, yearsBetter } from './hypothesisVariantsText';
import { count, historyTime, utc } from './presentation';
import { useRead } from './read';

/** Two saved runs with a plan side by side. The server puts the one saved earlier first, whichever of them was open. */
export function HypothesisVariants({setups, id, other, visible, back, history, open, sessionLost}: {
  setups: Setup[]; id: string; other: string; visible: boolean; back: () => void; history: () => void; open: (id: string) => void; sessionLost: (error: unknown) => void;
}) {
  const read = useRead(signal => hypothesisVariants(setups, id, other, signal), id + other, sessionLost), {data} = read;
  const title = useRef<HTMLHeadingElement>(null), ready = !!data || !!read.error;
  useEffect(() => { if (visible && ready) title.current?.focus(); }, [visible, ready]);
  return <section className="research-result hypothesis-result hypothesis-variants" aria-label="Порівняння запусків">
    <div className="research-result-top"><span>Дослідження <span aria-hidden="true">/</span> <strong>Гіпотеза</strong></span>
      <button onClick={back}>← До запуску</button></div>
    {data?.comparison ? <Comparison setups={setups} value={data.comparison} title={title} open={open} /> :
      data || read.error ? <section className="research-panel"><h2 ref={title} tabIndex={-1}>Порівняння запусків</h2>
        {data ? <div className="hypothesis-problem"><div className="hypothesis-note neutral"><strong>Ці запуски не порівнюємо</strong><p>{refusalText(data.reason!)}</p></div>
          <div className="study-actions"><button onClick={back}>До запуску</button><button onClick={history}>До історії</button></div></div> :
          <HypothesisProblem problem={variantsProblem(read.error)} act={read.retry} />}</section> :
        <p role="status">Порівнюємо угоди обох запусків…</p>}
  </section>;
}

function Comparison({setups, value, title, open}: {
  setups: Setup[]; value: VariantComparison; title: React.RefObject<HTMLHeadingElement | null>; open: (id: string) => void;
}) {
  const {was, became, changes, difference, against, groups, years, after, tried} = value, run = became.overview, id = useId(), conditions = useContext(Conditions);
  const verdict = verdictText(value), own = ownAnswer(value), {common, removed, added} = groups;
  const saved = ({created_us}: Variant) => <time dateTime={utc(created_us)}>{historyTime(created_us)}</time>;
  const link = (variant: Variant, name: string) => <RunLink id={variant.id} open={open}
    aria-label={`Відкрити запуск «${name}»: ${ruleName(variant.overview.setup, variant.plan)}, ${timeframesLabel(variant.overview)}, ${historyTime(variant.created_us)}`}>Відкрити →</RunLink>;
  return <>
    <header className="research-hero">
      <div className="research-context"><strong>{run.symbol}</strong><span className="research-chip">FX</span><span className="research-chip">{directionLabel(run.direction)}</span>
        <span>{sourceName(run)} · {run.years ? yearsText(run.years) : runPeriod(run)} (UTC)</span></div>
      <h2 ref={title} tabIndex={-1}>Порівняння двох запусків</h2>
      <table className="hypothesis-table hypothesis-changes"><caption>Що змінилося</caption>
        <thead><tr><td /><th scope="col">Було</th><th scope="col">Стало</th></tr></thead>
        <tbody>{changes.map(change => { const [name, before, now] = changeText(change, setups, was, became, conditions);
          return <tr key={`${change.field}-${change.name}`}><th scope="row">{name}</th><td>{before}</td><td>{now}</td></tr>; })}</tbody>
        <tfoot><tr><th scope="row">Збережено, UTC</th><td>{saved(was)}</td><td>{saved(became)}</td></tr>
          <tr><th scope="row">Запуск</th><td>{link(was, 'Було')}</td><td>{link(became, 'Стало')}</td></tr></tfoot></table>
    </header>
    <div className="hypothesis-result-blocks">
      <section className="research-panel" aria-labelledby={id + 'verdict'}><h3 id={id + 'verdict'}>Висновок</h3>
        <p className="hypothesis-verdict">{verdict.title}</p><p>{verdict.text}</p>
        {difference.difference_r !== null && <p className="hypothesis-difference"><span>Середній R після спреду, «Стало» мінус «Було»:</span> <strong>{inR(difference.difference_r)}</strong>
          <span> · {intervalText(value, difference)}</span></p>}
        <dl className="hypothesis-answers">
          {became.trades.net && <div><dt>Чи прибутковий сам варіант «Стало» після спреду?</dt><dd><strong>{own.answer}</strong>: {own.text}</dd></div>}
          {against.difference_r !== null && <div><dt>Як змінилася перевага над випадковими входами?</dt><dd><strong>{inR(against.difference_r)}</strong> на угоду, {intervalText(value, against)}</dd></div>}</dl>
        {against.difference_r !== null && <p className="hypothesis-hint">Перевага — «сетап мінус випадкові». Вона показує, чи зміна додала перевагу, чи лише іншу ціль і спред.</p>}
        <p className="hypothesis-hint">{tried.map(({setup, variants}) => tried.length > 1 ? `${formationName(setups, setup)}: перевірено варіантів — ${count(variants)}.` : triedVariants(variants)).join(' ')} {triedText}</p>
      </section>
      <section className="research-panel" aria-labelledby={id + 'table'}><h3 id={id + 'table'}>Було і стало</h3>
        <table className="hypothesis-table hypothesis-by-years" aria-labelledby={id + 'table'}><thead><tr><td /><th scope="col">Було</th><th scope="col">Стало</th></tr></thead>
          <tbody>{tableRows(value).map(([name, before, now]) => <tr key={name}><th scope="row">{name}</th><td>{before}</td><td>{now}</td></tr>)}</tbody></table>
        <p className="hypothesis-hint">Сума R — не рахунок: угоди рахуються кожна окремо, навіть якщо кілька відкриті водночас.{after && ' Спред — найменший за хвилину, тому справжні витрати більші.'} Своп не враховано.</p>
      </section>
      <section className="research-panel" aria-labelledby={id + 'groups'}><h3 id={id + 'groups'}>Які угоди змінилися</h3>
        <table className="hypothesis-table hypothesis-by-years" aria-labelledby={id + 'groups'}><thead><tr><th scope="col">Угоди з відомим кінцем</th><th scope="col">Угод</th>
          <th scope="col">Було, середній R</th><th scope="col">Стало, середній R</th></tr></thead>
          <tbody><tr><th scope="row">Спільні</th><td>{count(common.trades)}</td><td>{inR(common.was_mean_r)}</td><td>{inR(common.became_mean_r)}</td></tr>
            <tr><th scope="row">Прибрані</th><td>{count(removed.trades)}</td><td>{inR(removed.mean_r)}</td><td>—</td></tr>
            <tr><th scope="row">Додані</th><td>{count(added.trades)}</td><td>—</td><td>{inR(added.mean_r)}</td></tr></tbody></table>
        <p className="hypothesis-hint">Спільна угода має в обох запусках той самий момент рішення й той самий рівень стопа сетапу. Решта — прибрані або додані: сюди входять і угоди,
          які другий варіант не зміг відкрити або чий кінець у ньому невідомий. Числа {after ? 'після спреду' : 'до витрат'}. Це опис без інтервалу, а не доказ.</p>
      </section>
      {years && <section className="research-panel" aria-labelledby={id + 'years'}><h3 id={id + 'years'}>За роками</h3>
        <p className="hypothesis-years-verdict">{yearsBetter(years)}</p>
        <table className="hypothesis-table hypothesis-by-years" aria-labelledby={id + 'years'}><thead><tr><th scope="col">Рік</th><th scope="col">Угод було</th><th scope="col">Угод стало</th>
          <th scope="col">Було, середній R</th><th scope="col">Стало, середній R</th><th scope="col">Різниця</th></tr></thead>
          <tbody>{years.rows.map(row => <tr key={row.year}><th scope="row">{row.year}</th><td>{count(row.was.known)}</td><td>{count(row.became.known)}</td>
            <td>{inR(row.was.mean_r)}</td><td>{inR(row.became.mean_r)}</td><td>{inR(row.difference_r)}</td></tr>)}</tbody></table>
        <p className="hypothesis-hint">Угоди з відомим кінцем, {after ? 'після спреду' : 'до витрат'}. Різниця за всі роки — усі угоди разом, а не середнє за роками.</p>
      </section>}
      <Section title="Як пораховано">
        <p>Обидва запуски рахуємо зі збережених угод. Головна різниця — середній R усіх угод «Стало» мінус середній R усіх угод «Було», без угод із невідомим кінцем.
          Спільні угоди самі нічого не доводять: якщо зміна лише відкидає входи, вони однакові.</p>
        <p>Для інтервалу 2 000 разів вибираємо ті самі {value.unit === 'weeks' ? 'тижні' : 'дні'} для обох запусків. {value.unit === 'weeks' ? 'Тижнів' : 'Днів'} з угодами: було {count(difference.was)}, стало {count(difference.became)}.</p>
      </Section>
      <Section title="Технічні деталі"><Copy label="Запуск «Було»" value={was.id} /><Copy label="Запуск «Стало»" value={became.id} />
        {[was, became].map(({id: key, trades}) => trades.evidence_sha256 && <Copy key={key} label={`trades_sha256 «${key === was.id ? 'Було' : 'Стало'}»`} value={trades.evidence_sha256} />)}</Section>
    </div>
    <p className="hypothesis-hint">Описовий результат на історичних даних. Не прогноз і не порада.</p>
  </>;
}
