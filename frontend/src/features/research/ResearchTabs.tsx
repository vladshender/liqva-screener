import type { ComponentProps } from 'react';
import type { HypothesisRoute, ResearchTab } from '../../app/navigation';
import { HypothesisTab } from './HypothesisTab';
import { Research } from './Research';

const tabs: ResearchTab[] = ['events', 'hypothesis'];

/** Both sections stay mounted, so a run started in one of them survives work in the other. */
export function ResearchTabs({tab, chooseTab, resultOpen, hypothesis, showHypothesis, ...study}: {
  tab: ResearchTab; chooseTab: (tab: ResearchTab) => void; resultOpen: boolean;
  hypothesis: HypothesisRoute; showHypothesis: (next: Partial<HypothesisRoute>, push?: boolean) => void;
} & Omit<ComponentProps<typeof Research>, 'visible'>) {
  const activate = (next: ResearchTab) => { chooseTab(next); document.getElementById(`research-section-${next}`)?.focus(); };
  return <>
    <div className="research-tabs research-sections" hidden={resultOpen}><div role="tablist" aria-label="Вид дослідження">
      {tabs.map(item => <button type="button" key={item} role="tab" id={`research-section-${item}`} aria-selected={tab === item}
        aria-controls={`research-section-${item}-panel`} tabIndex={tab === item ? 0 : -1} onClick={() => chooseTab(item)}
        onKeyDown={e => {
          if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
          e.preventDefault();
          activate(e.key === 'Home' ? 'events' : e.key === 'End' ? 'hypothesis' : item === 'events' ? 'hypothesis' : 'events');
        }}>{item === 'events' ? 'Події' : 'Гіпотеза'}</button>)}
    </div></div>
    <div id="research-section-events-panel" role="tabpanel" aria-labelledby="research-section-events" hidden={tab !== 'events'}>
      <Research {...study} visible={tab === 'events'} />
    </div>
    <div id="research-section-hypothesis-panel" role="tabpanel" aria-labelledby="research-section-hypothesis" hidden={tab !== 'hypothesis'}>
      <HypothesisTab visible={tab === 'hypothesis'} route={hypothesis} show={showHypothesis} sessionLost={study.sessionLost} />
    </div>
  </>;
}
