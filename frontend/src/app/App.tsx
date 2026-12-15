import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { Market } from '../api/v2';
import { Data } from '../features/import/Data';
import { Lab } from '../features/markets/Lab';
import { Research } from '../features/research/Research';
import { navigationSearch, readNavigation, type Navigation } from './navigation';
import { useSession } from './session';

function Shell({ status, view, navigate, children }: { status: string; view?: Navigation['view']; navigate?: (view: Navigation['view']) => void; children: ReactNode }) {
  return <><a className="skip-link" href="#workspace">Перейти до вмісту</a><div className="app-shell">
    <aside className="app-sidebar"><div className="brand"><h1 aria-label="Liqva Research">liqva</h1><span>RESEARCH LAB</span></div>
      {navigate && <nav aria-label="Розділи"><span className="nav-label">Локальний простір</span>
        <button aria-current={view !== 'research' ? 'page' : undefined} onClick={() => navigate('data')}><span className="nav-number" aria-hidden="true">01</span>Дані</button>
        <button className="context-route" aria-current={view === 'inspector' ? 'location' : undefined} onClick={() => navigate('inspector')}>Market Inspector</button>
        <button aria-current={view === 'research' ? 'page' : undefined} onClick={() => navigate('research')}><span className="nav-number" aria-hidden="true">02</span>Дослідження</button></nav>}
      <p className="sidebar-note">Історичні дані<br /><span className="mono">Локальний простір</span></p></aside>
    <div className="app-content"><header className="app-header"><span className="workspace-name">{view === 'research' ? 'Research / збережені результати' : view ? `Дані / ${view === 'inspector' ? 'Market Inspector' : 'Джерела та datasets'}` : 'Research / локальна сесія'}</span>
      <p role="status" className="server-status" data-ok={status === 'Локальний сервер працює'} title={status}>Локальний research · <span className="sr-only">{status}</span><span aria-hidden="true" className="server-dot">●</span></p></header>
      <main id="workspace" tabIndex={-1}>{children}</main>
      <footer><span>Liqva / Personal Trading Research Laboratory</span><span>TradingView Lightweight Charts™ · Copyright (с) 2025 TradingView, Inc. <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView</a></span></footer>
    </div></div></>;
}

function Workspace({ session }: { session: ReturnType<typeof useSession> }) {
  const { datasets, refresh, status } = session;
  const [route, setRoute] = useState(() => readNavigation(location.search, datasets));
  const currentRoute = useRef(route);
  const queryExplicit = useRef(new URLSearchParams(location.search).has('from_us'));
  const [visitedInspector, setVisitedInspector] = useState(route.view === 'inspector');
  const update = (next: Navigation, push = false) => {
    const url = location.pathname + navigationSearch(next);
    if (url !== location.pathname + location.search) history[push ? 'pushState' : 'replaceState'](null, '', url);
    currentRoute.current = next; setRoute(next);
    if (next.view === 'inspector') setVisitedInspector(true);
  };
  useEffect(() => {
    const restore = () => { const next = readNavigation(location.search, datasets); currentRoute.current = next; setRoute(next); if (next.view === 'inspector') setVisitedInspector(true); };
    addEventListener('popstate', restore); return () => removeEventListener('popstate', restore);
  }, [datasets]);
  const navigate = (view: Navigation['view']) => update({ ...route, view }, route.view !== view);
  const choose = (market: Market, id: string) => {
    if (id && !datasets.some(s => s.market === market && s.series_id === id)) return;
    update({ ...route, selection: { ...route.selection, [market]: id } });
  };
  return <Shell status={status} view={route.view} navigate={navigate}>
    {(route.view !== 'research' || !route.runId) && <div className="page-heading"><p className="eyebrow">{route.view === 'research' ? 'RESEARCH / SAVED RESULTS' : `DATA HUB / ${route.view === 'inspector' ? 'INSPECTOR' : 'SOURCES'}`}</p><h2>{route.view === 'research' ? 'Дослідження' : route.view === 'inspector' ? 'Market Inspector' : 'Дані'}</h2>
      <p className="muted">{route.view === 'research' ? 'Збережені Event Study · протокол, результати та походження.' : route.view === 'inspector' ? 'Історичний перегляд · незалежні Spot / Perpetual серії.' : 'Імпорт, якість та незмінні історичні datasets.'}</p></div>}
    {route.view === 'research' && <Research runId={route.runId} invalidRun={route.invalidRun} sessionLost={session.lock}
      select={runId => update({ ...route, runId, invalidRun: false }, runId !== route.runId || route.invalidRun)}
      href={runId => navigationSearch({ ...route, view: 'research', runId, invalidRun: false })} goData={() => navigate('data')} />}
    <div hidden={route.view !== 'data'}><Data visible={route.view === 'data'} datasets={datasets} selection={route.selection} openLab={s => update({ ...route, view: 'inspector', selection: { ...route.selection, [s.market]: s.series_id } }, route.view !== 'inspector')}
      onImported={async (_, source) => { const updated = await refresh(); const s = updated.find(s => s.market === source.market && s.feed === source.feed && s.source_profile === source.source_profile);
        if (s) { const current = currentRoute.current;
          update({ ...current, query: !datasets.length && !queryExplicit.current ? readNavigation('', updated).query : current.query, selection: { ...current.selection, [source.market]: s.series_id } }); } }} /></div>
    {visitedInspector && <div hidden={route.view !== 'inspector'}><Lab datasets={datasets} selection={route.selection} choose={choose} query={route.query}
      setQuery={query => { queryExplicit.current = true; update({ ...route, query }); }} refresh={async () => { await refresh(); }} goData={() => navigate('data')} /></div>}
  </Shell>;
}

export function App({ startupToken }: { startupToken: string | null }) {
  const session = useSession(startupToken);
  if (session.access === 'ready') return <Workspace session={session} />;
  return <Shell status={session.status}>{session.access === 'loading' ? <p className="session-panel" role="status">Відкриття локальної сесії…</p> :
    <section className="session-panel"><h2>Потрібна локальна сесія</h2><p className="error" role="alert">{session.error}</p><p>Запустіть локальний застосунок та відкрийте його одноразове bootstrap-посилання. Після очищення cookie потрібен новий запуск.</p></section>}</Shell>;
}
