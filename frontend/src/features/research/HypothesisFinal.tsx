import { useContext, useEffect, useId, useRef, type MouseEvent, type ReactNode } from 'react';
import { hypothesisDetail, hypothesisFinalCheck, hypothesisTrials, type FinalCheck as Check, type HypothesisBody, type HypothesisDetail,
  type Setup } from '../../api/hypotheses';
import { HypothesisComparison } from './HypothesisComparison';
import { parameterFields, planOf, resolvedParameters, sameRules } from './hypothesisForm';
import { hypothesisHref } from './HypothesisHistory';
import type { HypothesisIntent } from './hypothesisIntent';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { rulesFacts, rulesText, sameTrades } from './hypothesisEntry';
import { Conditions } from './hypothesisLayers';
import { HypothesisContext } from './HypothesisContext';
import { HypothesisTrades } from './HypothesisTrades';
import { directionLabel, FINAL_MARK, finalReason, parameterText, rankText, resultProblem, runPeriod, runTitle, setupName, timeframesLabel, triedVariants, versionName,
  type HypothesisAction, type HypothesisProblem as Problem } from './hypothesisPresentation';
import { HypothesisProblem } from './HypothesisProblem';
import { requestFailure } from './LoadFailure';
import { count } from './presentation';
import { Meaning } from './HypothesisAnswers';
import { dividedText } from './hypothesisResultText';
import { triedText } from './hypothesisVariantsText';
import { useRead } from './read';

/** A link to a saved run that opens in place; with a modifier key it stays an ordinary link. */
export function RunLink({id, open, children, ...rest}: {id: string; open: (id: string) => void; children: ReactNode; 'aria-label'?: string}) {
  return <a {...rest} className="research-action-link" href={hypothesisHref(id)} onClick={e => {
    if (!e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey && e.button === 0) { e.preventDefault(); open(id); }
  }}>{children}</a>;
}

/** How much was tried with the setup, and the same rules on the reserved year. `layers` divide the entries of this run. */
export function FinalCheck({id, value, layers, launch, open, toLaunch, sessionLost}: {
  id: string; value: HypothesisDetail; layers: number; launch: HypothesisLaunch; open: (id: string) => void; toLaunch: () => void; sessionLost: (error: unknown) => void;
}) {
  const check = useRead(async signal => {
    const answer = await hypothesisFinalCheck(id, signal);
    // The rules are the ones on this page, or there is nothing to confirm.
    if (answer.request && !sameRules(answer.request, value)) throw Error('invalid_response');
    return answer;
  }, id, sessionLost);
  const variants = useRead(hypothesisTrials, 'trials', sessionLost).data?.setups.find(s => s.setup === value.setup.id)?.variants;
  const dialog = useRef<HTMLDialogElement>(null), title = useId(), note = useId();
  const {reason, request, run_id} = check.data ?? {reason: null, request: null, run_id: null} satisfies Partial<Check>;
  const confirm = (body: HypothesisBody) => (e: MouseEvent) => {
    // The second click of a double click that opened the confirmation is not an answer to it.
    if (e.detail > 1) return;
    if (launch.start(body, value.source.profile.symbol)) toLaunch();
  };
  const waiting = reason === 'final_data_incomplete';
  return <section className="research-panel hypothesis-final" aria-labelledby={title}>
    <h3 id={title}>Скільки разів уже пробували</h3>
    <p>{variants !== undefined && <strong>{triedVariants(variants)} </strong>}{triedText}</p>
    {layers > 0 && <p>{dividedText(layers)}</p>}
    <h4>{request || run_id ? 'Фінальна перевірка на 2026 році' : '2026 рік відкладено'}</h4>
    {request && <p>Ті самі правила на 2026 році, який не брав участі в підборі.</p>}
    <p id={note} role="status">{check.error ? `Не вдалося дізнатися, чи доступна перевірка. ${requestFailure(check.error).message}` :
      !check.data ? 'Дізнаємося, чи доступна перевірка…' : waiting ? 'Жодна перевірка його не бачить. Він для однієї фінальної перевірки, коли будуть дані за весь рік.' :
        reason !== null ? finalReason(reason) : launch.locked ? 'Спершу завершіть або закрийте попередній запуск.' : ''}</p>
    {(request || run_id || !!check.error) && <div className="study-actions">
      {request && <button disabled={launch.locked} aria-describedby={note} onClick={() => { if (!dialog.current?.open) dialog.current?.showModal(); }}>
        Фінальна перевірка на 2026 році</button>}
      {run_id && <RunLink id={run_id} open={open}>Відкрити фінальну перевірку →</RunLink>}
      {request && launch.locked && <button onClick={toLaunch}>До запуску</button>}
      {!!check.error && <button onClick={check.retry}>Повторити запит</button>}</div>}
    {request && <dialog ref={dialog} className="research-dialog hypothesis-confirm" aria-labelledby={title + '-confirm'}>
      <h3 id={title + '-confirm'}>Запустити фінальну перевірку?</h3>
      <Rules request={request} setup={value.setup} symbol={value.source.profile.symbol} />
      <p><strong>Після перегляду результату цей період уже не буде новим. Правила змінити не можна.</strong></p>
      {launch.storageError && <p role="alert" className="error">{launch.storageError}</p>}
      <div className="study-actions"><button className="primary" onClick={confirm(request)}>Запустити перевірку</button>
        <button autoFocus onClick={() => dialog.current?.close()}>Скасувати</button></div>
    </dialog>}
  </section>;
}

/** Exactly what the request holds, with the values the server chooses filled in. */
function Rules({request, setup, symbol}: {request: HypothesisBody; setup: Setup; symbol: string}) {
  const values = resolvedParameters(setup, request), conditions = useContext(Conditions);
  const facts = [['Сетап', versionName(setup, request.plan)], ['Інструмент', symbol], ['Напрям', directionLabel(request.direction)], ['Таймфрейм', timeframesLabel(request)],
    ['Період', runPeriod(request)], ...parameterFields(setup).map(field => [field.label, parameterText(field, values, request)]),
    ...planFacts(setup, request.plan),
    ...rulesFacts(request, conditions)];
  return <dl className="hypothesis-facts">{facts.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>;
}

/** Every number of the plan, as the form names it. */
export const planFacts = (setup: Setup, plan: HypothesisBody['plan']): [string, string][] =>
  Object.entries(plan?.parameters ?? {}).map(([name, value]) => [planOf(setup, plan!.id)?.parameters.find(p => p.name === name)?.label ?? name, count(value)]);

/** Under the title of a final result: its place among the final checks of the setup and the run it came from. */
export const FinalOrigin = ({final, open}: {final: NonNullable<HypothesisDetail['final']>; open: (id: string) => void}) =>
  <div className="hypothesis-rank"><p>{rankText(final.rank)}</p><RunLink id={final.origin} open={open}>Вихідний запуск →</RunLink></div>;

/** The selection and the final check side by side. The final numbers stay even when the first run cannot be read. */
export function FinalComparisons({setups, value, origin, back, sessionLost}: {
  setups: Setup[]; value: HypothesisDetail; origin: string; back: () => void; sessionLost: (error: unknown) => void;
}) {
  const first = useRead(async signal => {
    const run = await hypothesisDetail(setups, origin, signal);
    if (run.final || run.spec_id !== value.spec_id || run.source.dataset.series_id !== value.source.dataset.series_id) throw Error('invalid_response');
    if (!sameTrades(run.request, value.request)) throw Error('invalid_response');
    return run;
  }, origin, sessionLost);
  const side = ({setup, request, comparison, trades}: HypothesisDetail, title: string) => trades && request.plan ?
    <HypothesisTrades value={trades} setup={setup} plan={request.plan} rules={request} title={title} /> : <HypothesisComparison value={comparison} title={title} />;
  return <>{value.trades && <Meaning range={!!value.trades.net} />}
    <div className="hypothesis-pair">
    {first.data ? side(first.data, `Підбір · ${runPeriod(first.data.request)}`) :
      <section className="research-panel" aria-label="Підбір"><h3>Підбір</h3>
        {first.error ? <HypothesisProblem problem={resultProblem(first.error)} act={action => action === 'history' ? back() : first.retry()} /> :
          <p role="status">Завантажуємо вихідний запуск…</p>}</section>}
    {side(value, FINAL_MARK)}
  </div>
    {value.context && value.comparison && <HypothesisContext value={value.context} whole={value.comparison} />}</>;
}

/** A final check has no form to return to: until the server names the run, its state is shown here. */
export function FinalLaunch({setups, intent, problem, act, storageError}: {
  setups: Setup[]; intent: HypothesisIntent; problem: Problem | null; act: (action: HypothesisAction) => void; storageError: string;
}) {
  const heading = useRef<HTMLHeadingElement>(null), rules = rulesText(intent.body, useContext(Conditions));
  useEffect(() => heading.current?.focus(), []);
  return <section className="research-panel hypothesis-progress" aria-label="Запуск фінальної перевірки">
    <h3 ref={heading} tabIndex={-1}>{FINAL_MARK}</h3>
    <p className="hypothesis-about">{[setupName(setups, intent.body.setup, intent.body.plan), runTitle(intent.symbol, intent.body), ...(rules ? [rules] : []), runPeriod(intent.body)].join(' · ')}</p>
    {problem ? <HypothesisProblem problem={problem} act={act} /> : <><p role="status">Готуємо запуск…</p>
      <p className="hypothesis-hint">Сервер читає дані, це кілька секунд. Повторне натискання не створить другий запуск.</p></>}
    {storageError && <p role="alert" className="error">{storageError}</p>}
  </section>;
}
