import { useEffect, useRef, useState } from 'react';
import type { HypothesisRoute } from '../../app/navigation';
import { HypothesisHistory } from './HypothesisHistory';
import { HypothesisResult } from './HypothesisResult';
import { useHypothesisLaunch } from './hypothesisLaunch';
import { HypothesisSetup } from './HypothesisSetup';

export function HypothesisTab({visible, route, show, sessionLost}: {
  visible: boolean; route: HypothesisRoute; show: (next: Partial<HypothesisRoute>, push?: boolean) => void; sessionLost: (error: unknown) => void;
}) {
  // The form and the history appear with the first visit; a running launch is followed from the start.
  const [visited, setVisited] = useState(visible);
  if (visible && !visited) setVisited(true);
  const [savedRuns, countSaved] = useState(0);
  const [returnTo, setReturnTo] = useState<string | null>(null);
  const current = useRef({visible, run: route.run});
  current.current = {visible, run: route.run};
  const launch = useHypothesisLaunch({linkedJob: route.job, linkJob: job => show({job}), sessionLost,
    succeeded: (id, awaited) => {
      countSaved(n => n + 1);
      if (awaited && current.current.visible && !current.current.run) finish.current = id;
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
    show({run: id}, true);
  };
  const back = () => { setReturnTo(route.run); show({run: null}, true); };

  return <section className="research hypothesis" aria-label="Гіпотеза FVG">
    {route.invalid && <p className="error research-message" role="alert">Посилання на гіпотезу некоректне. Виберіть запис з історії.</p>}
    {route.run && <HypothesisResult key={route.run} id={route.run} visible={visible} back={back} sessionLost={sessionLost} />}
    {visited && <div className="research-workbench" hidden={!!route.run}>
      <HypothesisSetup launch={launch} open={open} refreshHistory={() => countSaved(n => n + 1)} sessionLost={sessionLost}
        history={<HypothesisHistory visible={visible && !route.run} version={savedRuns} open={open} returnTo={returnTo} sessionLost={sessionLost} />} />
    </div>}
  </section>;
}
