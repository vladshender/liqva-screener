import type { ComponentProps } from 'react';
import type { HypothesisRoute, ResearchTab } from '../../app/navigation';
import { HypothesisTab } from './HypothesisTab';
import { Research } from './Research';

/** Both sections stay mounted, so a run started in one of them survives work in the other. */
export function ResearchSections({tab, hypothesis, showHypothesis, ...study}: {
  tab: ResearchTab; hypothesis: HypothesisRoute; showHypothesis: (next: Partial<HypothesisRoute>, push?: boolean) => void;
} & Omit<ComponentProps<typeof Research>, 'visible'>) {
  return <>
    <div id="research-section-events" hidden={tab !== 'events'}><Research {...study} visible={tab === 'events'} /></div>
    <div id="research-section-hypothesis" hidden={tab !== 'hypothesis'}>
      <HypothesisTab visible={tab === 'hypothesis'} route={hypothesis} show={showHypothesis} sessionLost={study.sessionLost} />
    </div>
  </>;
}
