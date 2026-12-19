import { useState, type ReactNode } from 'react';

const views = ['statistics', 'observations'] as const;
export function ResultTabs({count, openDetails, statistics, observations}: {
  count: number; openDetails: () => void;
  statistics: (openObservations: () => void) => ReactNode; observations: ReactNode;
}) {
  const [view, setView] = useState<(typeof views)[number]>('statistics');
  function activate(tab: (typeof views)[number]) {
    setView(tab);
    document.getElementById(`research-tab-${tab}`)?.focus();
  }
  return <>
    <div className="research-tabs">
      <div role="tablist" aria-label="Результат Event Study">
        {views.map(tab => <button type="button" key={tab} id={`research-tab-${tab}`} role="tab" aria-selected={view === tab}
          aria-controls={`research-panel-${tab}`} tabIndex={view === tab ? 0 : -1} onClick={() => setView(tab)}
          onKeyDown={e => {
            if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
            e.preventDefault();
            activate(e.key === 'Home' ? views[0] : e.key === 'End' ? views[1] : tab === views[0] ? views[1] : views[0]);
          }}>
          {tab === 'statistics' ? 'Статистика' : <>Спостереження <span>{count}</span></>}
        </button>)}
      </div>
      <button onClick={openDetails}>Дані запуску</button>
    </div>
    <div id="research-panel-statistics" role="tabpanel" aria-labelledby="research-tab-statistics" hidden={view !== 'statistics'}>
      {view === 'statistics' && statistics(() => activate('observations'))}
    </div>
    <div id="research-panel-observations" role="tabpanel" aria-labelledby="research-tab-observations" hidden={view !== 'observations'}>
      {view === 'observations' && observations}
    </div>
  </>;
}
