import { useState } from 'react';
import type { HypothesisRoute } from '../../app/navigation';
import { useHypothesisLaunch } from './hypothesisLaunch';
import { HypothesisSetup } from './HypothesisSetup';

export function HypothesisTab({visible, route, show, sessionLost}: {
  visible: boolean; route: HypothesisRoute; show: (next: Partial<HypothesisRoute>, push?: boolean) => void; sessionLost: (error: unknown) => void;
}) {
  // The form appears with the first visit; a running launch is followed from the start.
  const [visited, setVisited] = useState(visible);
  if (visible && !visited) setVisited(true);
  const launch = useHypothesisLaunch({linkedJob: route.job, linkJob: job => show({job}), sessionLost, succeeded: () => undefined});
  return <section className="research hypothesis" aria-label="Гіпотеза FVG">
    {route.invalid && <p className="error research-message" role="alert">Посилання на гіпотезу некоректне. Виберіть запис з історії.</p>}
    {visited && <div className="research-workbench"><HypothesisSetup launch={launch} sessionLost={sessionLost} /></div>}
  </section>;
}
