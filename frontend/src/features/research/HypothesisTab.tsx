import { useEffect, useRef, useState } from 'react';
import type { HypothesisRoute } from '../../app/navigation';
import { hypothesisSetups } from '../../api/hypotheses';
import { HypothesisHistory } from './HypothesisHistory';
import { HypothesisLatest } from './HypothesisLatest';
import { HypothesisResult } from './HypothesisResult';
import { useHypothesisLaunch } from './hypothesisLaunch';
import { Conditions } from './hypothesisLayers';
import { BackTo, HypothesisProblem } from './HypothesisProblem';
import { setupsProblem } from './hypothesisPresentation';
import { savedBody } from './hypothesisForm';
import { HypothesisSetup, type Asked } from './HypothesisSetup';
import { HypothesisVariants } from './HypothesisVariants';
import { useRead } from './read';

export function HypothesisTab({visible, route, fromRuns, show, sessionLost}: {
  visible: boolean; route: HypothesisRoute;
  /** Whether the open result was reached from the page of all runs: «Назад» leads there. */
  fromRuns: boolean; show: (next: Partial<HypothesisRoute>, push?: boolean) => void; sessionLost: (error: unknown) => void;
}) {
  const onForm = visible && !route.run && !route.runs, onRuns = visible && !route.run && route.runs;
  // The form and the lists appear with the first visit; a running launch is followed from the start.
  const [visited, setVisited] = useState(visible);
  if (visible && !visited) setVisited(true);
  // Names, steps and parameters of every setup: without them neither the form nor the numbers can be shown.
  const catalogue = useRead(hypothesisSetups, visited ? 'setups' : null, sessionLost), setups = catalogue.data?.setups;
  const [savedRuns, countSaved] = useState(0);
  const [returnTo, setReturnTo] = useState<string | null>(null);
  const current = useRef(onForm);
  current.current = onForm;
  const launch = useHypothesisLaunch({linkedJob: route.job, linkJob: job => show({job}), sessionLost,
    succeeded: (id, awaited) => {
      countSaved(n => n + 1);
      // The result opens by itself only where its progress is in sight, which is what the progress promises.
      if (awaited && current.current) finish.current = id;
    }});
  // Opening waits for the render that knows the finished job, so the launch can be let go together with it.
  const finish = useRef<string | null>(null);
  useEffect(() => {
    const id = finish.current;
    if (id === null || launch.job?.run_id !== id) return;
    finish.current = null;
    open(id);
  }, [launch.job]);
  const open = (id: string) => {
    if (launch.job?.run_id === id) launch.leave();
    setReturnTo(id);
    show({run: id, compare: null, cases: false, runs: false}, true);
  };
  // The form takes it once the result is gone from the screen, and moves the focus.
  const [asked, setAsked] = useState<Asked | null>(null);
  const toForm = (next: Asked) => { setReturnTo(null); setAsked(next); show({run: null, compare: null, cases: false, runs: false}, true); };
  const back = () => { setReturnTo(route.run); show({run: null, compare: null, cases: false, runs: fromRuns}, true); };
  const toRuns = () => { setReturnTo(null); show({runs: true}, true); };
  // No run has this name, so the focus goes to the link that led to the page.
  const fromList = () => { setReturnTo('runs'); show({runs: false}, true); };

  return <Conditions value={catalogue.data?.conditions ?? []}><BackTo value={fromRuns ? 'До всіх запусків' : 'До нової перевірки'}><section className="research hypothesis" aria-label="Перевірка сетапів">
    {route.invalid && <p className="error research-message" role="alert">Посилання на запуск некоректне. Виберіть його в «Усіх запусках».</p>}
    {onRuns && !setups && <div className="page-heading"><h2>Усі запуски</h2></div>}
    {visited && !setups && <section className="research-panel">{catalogue.error ? <HypothesisProblem problem={setupsProblem(catalogue.error)} act={catalogue.retry} /> :
      <p role="status">Завантажуємо сетапи…</p>}</section>}
    {setups && route.run && (route.compare ? <HypothesisVariants key={route.run + route.compare} setups={setups} id={route.run} other={route.compare} visible={visible}
      back={() => show({compare: null}, true)} history={back} open={open} sessionLost={sessionLost} /> :
      <HypothesisResult key={route.run} setups={setups} id={route.run} visible={visible} back={back} sessionLost={sessionLost}
        launch={launch} open={open} cases={route.cases} showCases={cases => show({cases}, true)} compare={id => show({compare: id, cases: false}, true)} toLaunch={() => show({run: null, cases: false, runs: false}, true)}
        repeat={run => toForm({body: savedBody(run), symbol: run.source.profile.symbol})} another={() => toForm({body: null})} />)}
    {setups && <div hidden={!onRuns}><HypothesisHistory setups={setups} visible={onRuns} version={savedRuns} open={open} toForm={fromList} returnTo={returnTo} sessionLost={sessionLost} /></div>}
    {setups && <div className="research-workbench" hidden={!!route.run || route.runs}>
      <HypothesisSetup setups={setups} launch={launch} asked={route.run || route.runs ? null : asked} taken={() => setAsked(null)} visible={onForm} version={savedRuns} open={open} refreshHistory={() => countSaved(n => n + 1)} sessionLost={sessionLost}
        latest={<HypothesisLatest setups={setups} visible={onForm} version={savedRuns} open={open} toRuns={toRuns} returnTo={returnTo} sessionLost={sessionLost} />} />
    </div>}
  </section></BackTo></Conditions>;
}
