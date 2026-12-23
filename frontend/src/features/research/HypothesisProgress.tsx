import { finished, type HypothesisJob, type HypothesisStage, type Setup } from '../../api/hypotheses';
import { HypothesisProblem } from './HypothesisProblem';
import type { HypothesisLaunch } from './hypothesisLaunch';
import { endedFinal, endedRun, FINAL_MARK, runPeriod, runTitle, setupName, zoneLabel, type HypothesisAction } from './hypothesisPresentation';
import { fxDate } from './fxPresentation';
import { requestFailure } from './LoadFailure';

const stages: {stage: HypothesisStage; label: string}[] = [
  {stage: 'reading', label: 'Читаємо дані'}, {stage: 'evaluating', label: 'Перевіряємо випадки'}, {stage: 'writing', label: 'Зберігаємо результат'},
];

/** The launch after the server has named it: its stages, its end and its recovery after a reload. */
export function HypothesisProgress({setups, launch, m1, act, open}: {
  setups: Setup[]; launch: HypothesisLaunch; m1: boolean; act: (action: HypothesisAction) => void; open: (id: string) => void;
}) {
  const {id, job, intent, missing, pollError, cancelling} = launch;
  const final = !!intent?.body.final_of;
  const about = intent && [...(final ? [FINAL_MARK] : []), setupName(setups, intent.body.setup), runTitle(intent.symbol, intent.body), runPeriod(intent.body)].join(' · ');
  const running = !missing && job !== null && !finished(job);
  const stopping = running && (cancelling || job.state === 'cancel_requested');
  const current = running && !stopping ? job.progress?.stage ?? 'reading' : null;
  const ended = !missing && job && finished(job) && job.state !== 'succeeded' ?
    final ? endedFinal(job.error_code, job.message) : endedRun(job.error_code, job.message, m1) : null;
  const title = missing ? 'Запуск не знайдено' : !job ? 'Відновлюємо стан запуску…' : ended ? null :
    job.state === 'succeeded' ? 'Результат збережено' : stopping ? 'Скасовуємо запуск…' : 'Гіпотеза рахується';
  return <section className="research-panel hypothesis-progress" aria-label="Стан запуску гіпотези">
    {/* Only a change of the stage is announced, not every poll. */}
    <p className="sr-only" role="status">{current ? stages.find(s => s.stage === current)!.label : title ?? ''}</p>
    {title && <h3>{title}</h3>}
    {about && <p className="hypothesis-about">{about}</p>}
    {missing && <><p>Сервер не знає цього запуску. Збережені результати є в історії.</p>
      <div className="study-actions"><button onClick={() => act('form')}>Нова гіпотеза</button></div></>}
    {!missing && !job && <div className="study-actions"><button onClick={launch.refresh}>Оновити стан</button></div>}
    {!missing && job?.state === 'succeeded' && <div className="study-actions">
      <button className="primary" onClick={() => open(job.run_id!)}>Відкрити результат</button>
      <button onClick={() => act('form')}>Нова гіпотеза</button></div>}
    {ended && <HypothesisProblem problem={{...ended, code: null}} act={act} />}
    {running && <>
      {current ? <Stages job={job} current={current} hour={intent?.body.zone_tf_s === 3600} end={intent?.body.end_us} /> :
        <p className="hypothesis-stopping">Чекаємо, поки сервер зупинить розрахунок. Якщо він уже завершився, результат збережеться.</p>}
      <p className="hypothesis-hint">Сторінку можна перезавантажити: стан запуску відновиться. Якщо закрити вкладку, готовий результат буде в історії.</p>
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

function Stages({job, current, hour, end}: {job: HypothesisJob; current: HypothesisStage; hour: boolean; end: string | undefined}) {
  const at = stages.findIndex(s => s.stage === current);
  const reading = job.progress?.stage === 'reading' ? job.progress : null;
  // `through_us` is the first minute not read yet, so the last one read may belong to the previous day.
  const through = reading ? reading.through_us : at > 0 ? end : undefined;
  const notes: Record<HypothesisStage, string> = {
    reading: !through || through === '0' ? '' : `Прочитано до ${fxDate(BigInt(through) - 1n)}` +
      (reading && (hour || reading.timeframe_s === 3600) ? ` · свічки ${zoneLabel(reading.timeframe_s)}` : ''),
    evaluating: 'Кроки сетапу й ціль на свічках 5 хв', writing: '',
  };
  return <ol className="hypothesis-stages">{stages.map(({stage, label}, i) => <li key={stage} aria-current={i === at ? 'step' : undefined}>
    <span aria-hidden="true">{i < at ? '✓' : i === at ? '●' : '○'}</span><strong>{label}</strong><span>{notes[stage]}</span>
    <em>{i < at ? 'Готово' : i === at ? 'Зараз' : 'Далі'}</em></li>)}</ol>;
}
