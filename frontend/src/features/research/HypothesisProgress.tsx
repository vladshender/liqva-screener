import { useContext, useEffect, useRef } from 'react';
import { finished, type HypothesisJob, type HypothesisStage, type Setup, type Timeframes, type YearPlace } from '../../api/hypotheses';
import { timeframeLabel } from './hypothesisForm';
import { rulesText } from './hypothesisEntry';
import { Conditions } from './hypothesisLayers';
import { HypothesisProblem } from './HypothesisProblem';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { endedFinal, endedRun, FINAL_MARK, runPeriod, runTitle, setupName, setupOf, type HypothesisAction } from './hypothesisPresentation';
import { fxDate } from './fxPresentation';
import { requestFailure } from './LoadFailure';
import { count, plural } from './presentation';

const stages: {stage: HypothesisStage; label: string}[] = [
  {stage: 'reading', label: 'Читаємо дані'}, {stage: 'evaluating', label: 'Перевіряємо випадки'}, {stage: 'writing', label: 'Зберігаємо результат'},
];

const stageLabel = (stage: HypothesisStage) => stages.find(s => s.stage === stage)!.label;
const yearPlace = ({number, total}: YearPlace) => `Рік ${number} із ${total}`;
const yearSteps = [{step: 'checking', label: 'Перевіряємо дані всіх років'}, {step: 'computing', label: 'Рахуємо роки по черзі'},
  {step: 'combining', label: 'Рахуємо загальний підсумок'}] as const;
/** Announced once for a year, not for each stage of it. */
const yearStatus = (place: YearPlace | null) => !place ? yearSteps[0].label : place.step === 'combining' ? yearSteps[2].label :
  `${place.step === 'checking' ? 'Перевіряємо дані. ' : ''}${yearPlace(place)}: ${place.year}`;

/** The launch after the server has named it: its stages, its end and its recovery after a reload. */
export function HypothesisProgress({setups, launch, m1, act, open}: {
  setups: Setup[]; launch: HypothesisLaunch; m1: boolean; act: (action: HypothesisAction) => void; open: (id: string) => void;
}) {
  const {id, job, intent, missing, pollError, cancelling} = launch;
  const final = !!intent?.body.final_of, rules = rulesText(intent?.body ?? {}, useContext(Conditions));
  const about = intent && [...(final ? [FINAL_MARK] : []), setupName(setups, intent.body.setup, intent.body.plan), runTitle(intent.symbol, setupOf(setups, intent.body.setup), intent.body), ...(rules ? [rules] : []), runPeriod(intent.body)].join(' · ');
  const section = useRef<HTMLElement>(null), heading = useRef<HTMLHeadingElement>(null);
  // The button that was pressed is gone, often far below; a launch found after a reload takes no focus.
  useEffect(() => {
    if (!launch.takePress()) return;
    (heading.current ?? section.current)?.focus({preventScroll: true});
    section.current?.scrollIntoView({block: 'start'});
  }, []);
  const running = !missing && job !== null && !finished(job);
  const stopping = running && (cancelling || job.state === 'cancel_requested');
  const current = running && !stopping ? job.progress?.stage ?? 'reading' : null;
  const place = job?.progress?.year ?? null, several = !!place || !!intent?.body.years;
  const ended = !missing && job && finished(job) && job.state !== 'succeeded' ?
    final ? endedFinal(job.error_code, job.message, intent.body) :
      endedRun(job.error_code, job.message, m1, several, intent?.body) : null;
  // The numbers of the years are told while they are computed, and only when there is more than one.
  const counted = place?.step === 'computing' && place.total > 1 ? place : null;
  const title = missing ? 'Запуск не знайдено' : !job ? 'Відновлюємо стан запуску…' : ended ? null :
    job.state === 'succeeded' ? 'Результат збережено' : stopping ? 'Скасовуємо запуск…' : counted ? `Рахуємо: рік ${counted.number} із ${counted.total}` : 'Рахуємо';
  return <section ref={section} tabIndex={title ? undefined : -1} className="research-panel hypothesis-progress" aria-label="Стан запуску">
    {/* Only a change of the stage is announced, not every poll. */}
    <p className="sr-only" role="status">{current && several ? yearStatus(place) : current ? stageLabel(current) : title ?? ''}</p>
    {title && <h3 ref={heading} tabIndex={-1}>{title}</h3>}
    {about && <p className="hypothesis-about">{about}</p>}
    {missing && <><p>Сервер не знає цього запуску. Збережені результати — в «Усіх запусках».</p>
      <div className="study-actions"><button onClick={() => act('form')}>Нова перевірка</button></div></>}
    {!missing && !job && <div className="study-actions"><button onClick={launch.refresh}>Оновити стан</button></div>}
    {!missing && job?.state === 'succeeded' && <div className="study-actions">
      <button className="primary" onClick={() => open(job.run_id!)}>Відкрити результат</button>
      <button onClick={() => act('form')}>Нова перевірка</button></div>}
    {ended && <HypothesisProblem problem={{...ended, code: null}} act={act} />}
    {running && <>
      {current && several ? <YearStages place={place} stage={current} /> : current ? <Stages job={job} current={current} pair={intent?.body} planned={!!intent?.body.plan} end={intent?.body.end_us} /> :
        <p className="hypothesis-stopping">Чекаємо, поки сервер зупинить розрахунок. Якщо він уже завершився, результат збережеться.</p>}
      <p className="hypothesis-hint">{current && 'Коли розрахунок закінчиться, результат відкриється сам. '}Сторінку можна перезавантажити: хід відновиться. Якщо закрити вкладку, готовий результат буде в «Усіх запусках».</p>
      <div className="study-actions"><button disabled={stopping} onClick={launch.cancel}>{stopping ? 'Скасовуємо…' : 'Скасувати запуск'}</button></div>
    </>}
    {pollError !== null && !missing && <div className="hypothesis-note warning" role="alert"><strong>Стан не оновлено</strong>
      <p>{requestFailure(pollError).message} Запуск на сервері не зупинено, стан оновиться автоматично.</p>
      <button onClick={launch.refresh}>Повторити запит</button></div>}
    <details className="hypothesis-details"><summary>Технічні деталі</summary>
      <p>Номер запуску <code>{id}</code></p>
      {job && <p>Стан <code>{job.state}</code> · етап <code>{job.stage}</code>{job.error_code && <> · код <code>{job.error_code}</code></>}</p>}
    </details>
  </section>;
}

function YearStages({place, stage}: {place: YearPlace | null; stage: HypothesisStage}) {
  const at = place ? yearSteps.findIndex(s => s.step === place.step) : 0;
  const note = !place || place.step === 'combining' ? '' : place.step === 'checking' ? `${yearPlace(place)} · ${place.year}` : `${place.year} · ${stageLabel(stage)}`;
  // A year is done when the next one starts, so the line never says more than what is finished.
  const done = !place || place.step === 'checking' ? 0 : place.step === 'computing' ? place.number - 1 : place.total;
  return <>
    {place && <span className="hypothesis-bar hypothesis-years-done" aria-hidden="true"><i style={{width: `${100 * done / place.total}%`}} /></span>}
    {place?.step === 'computing' && place.total > 1 && <p className="hypothesis-hint">Готово {count(done)} {plural(done, 'рік', 'роки', 'років')} із {count(place.total)}</p>}
    <StageList items={yearSteps.map(({label}, i) => ({label, note: i === at ? note : ''}))} at={at} /></>;
}
const StageList = ({items, at}: {items: {label: string; note: string}[]; at: number}) =>
  <ol className="hypothesis-stages">{items.map(({label, note}, i) => <li key={label} aria-current={i === at ? 'step' : undefined}>
    <span aria-hidden="true">{i < at ? '✓' : i === at ? '●' : '○'}</span><strong>{label}</strong><span>{note}</span>
    <em>{i < at ? 'Готово' : i === at ? 'Зараз' : 'Далі'}</em></li>)}</ol>;

function Stages({job, current, pair, planned, end}: {job: HypothesisJob; current: HypothesisStage; pair: Timeframes | undefined; planned: boolean; end: string | undefined}) {
  const at = stages.findIndex(s => s.stage === current);
  const reading = job.progress?.stage === 'reading' ? job.progress : null;
  // `through_us` is the first minute not read yet, so the last one read may belong to the previous day.
  const through = reading ? reading.through_us : at > 0 ? end : undefined;
  const notes: Record<HypothesisStage, string> = {
    reading: !through || through === '0' ? '' : `Прочитано до ${fxDate(BigInt(through) - 1n)}` +
      (reading && pair?.zone_tf_s !== pair?.observation_tf_s ? ` · свічки ${timeframeLabel(reading.timeframe_s)}` : ''),
    evaluating: `Кроки сетапу${planned ? '' : ' й ціль'} на свічках ${pair ? timeframeLabel(pair.observation_tf_s) : 'входу'}${planned ? ', угоди — хвилина за хвилиною' : ''}`, writing: '',
  };
  return <StageList items={stages.map(({stage, label}) => ({label, note: notes[stage]}))} at={at} />;
}
