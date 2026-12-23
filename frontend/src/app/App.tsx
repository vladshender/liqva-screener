import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { Market } from '../api/v2';
import type { NativeDataset } from '../api/native';
import { Data } from '../features/import/Data';
import { Lab, type LegacyViewOptions } from '../features/markets/Lab';
import { InvalidNativeInspector, NativeInspector } from '../features/markets/NativeInspector';
import { initialNativeRange } from '../features/markets/nativeRange';
import { ResearchTabs } from '../features/research/ResearchTabs';
import { navigationSearch, readNavigation, withStudyJob, type HypothesisRoute, type Navigation, type ResearchTab } from './navigation';
import { useSession } from './session';

function Shell({ status, view, tab, navigate, selectedResult, children }: { status: string; tab?: ResearchTab; view?: Navigation['view']; navigate?: (view: Navigation['view']) => void; selectedResult?: boolean; children: ReactNode }) {
  return <><a className="skip-link" href="#workspace">Перейти до вмісту</a><div className="app-shell">
    <aside className="app-sidebar"><div className="brand"><i className="brand-mark" aria-hidden="true"><i/><i/><i/></i><div><h1 aria-label="Liqva Research">liqva</h1><span>Research Lab</span></div></div>
      {navigate && <nav aria-label="Розділи"><span className="nav-label">Робочий простір</span>
        <button aria-current={view === 'data' ? 'page' : undefined} onClick={() => navigate('data')}><span className="nav-symbol" aria-hidden="true">▤</span>Дані</button>
        <button aria-current={view === 'inspector' ? 'location' : undefined} onClick={() => navigate('inspector')}><span className="nav-symbol" aria-hidden="true">⌁</span>Графіки ринку</button>
        <button aria-current={view === 'research' ? 'page' : undefined} onClick={() => navigate('research')}><span className="nav-symbol" aria-hidden="true">◎</span>Дослідження</button></nav>}
      <p className="sidebar-note"><strong>Локальний простір</strong><br />Історичні дані</p></aside>
    <div className="app-content"><header className={selectedResult ? 'sr-only' : 'app-header'}><span className="workspace-name">{view === 'research' ? tab === 'hypothesis' ? 'Дослідження / Гіпотеза' : 'Дослідження / Створення та історія' : view === 'inspector' ? 'Графіки ринку / Графік' : view === 'data' ? 'Дані / Каталог історії' : 'Локальна сесія'}</span>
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
  const [visitedInspector, setVisitedInspector] = useState(route.view === 'inspector' && !route.native);
  const [legacyOptions, setLegacyOptions] = useState<LegacyViewOptions>({ paired: true, sync: true, kyiv: false });
  const [nativeMetadata, setNativeMetadata] = useState<NativeDataset>();
  const update = (next: Navigation, push = false, keepStudyJob = false) => {
    const search = navigationSearch(next), url = location.pathname + (keepStudyJob ? withStudyJob(search, location.search) : search);
    if (url !== location.pathname + location.search) history[push ? 'pushState' : 'replaceState'](null, '', url);
    currentRoute.current = next; setRoute(next);
    if (next.view === 'inspector') setVisitedInspector(!next.native);
  };
  useEffect(() => {
    const restore = () => { const next = readNavigation(location.search, datasets); currentRoute.current = next; setRoute(next); if (next.view === 'inspector') setVisitedInspector(!next.native); };
    addEventListener('popstate', restore); return () => removeEventListener('popstate', restore);
  }, [datasets]);
  const navigate = (view: Navigation['view']) => update({ ...route, view, native: null }, route.view !== view || !!route.native);
  // Late answers call these too, so they start from the current route, not from the rendered one.
  const chooseTab = (tab: ResearchTab) => update({ ...currentRoute.current, tab }, currentRoute.current.tab !== tab, true);
  const showHypothesis = (next: Partial<HypothesisRoute>, push = false) =>
    update({ ...currentRoute.current, hypothesis: { ...currentRoute.current.hypothesis, invalid: false, ...next } }, push, true);
  const resultOpen = route.view === 'research' && !!(route.tab === 'hypothesis' ? route.hypothesis.run : route.runId);
  const native = route.native;
  const goData = () => navigate('data'), goLegacy = () => navigate('inspector');
  const openNative = (source: NativeDataset) => {
    const { series_id, revision_id } = source.manifest, range = initialNativeRange(source);
    setNativeMetadata(source);
    update({ ...route, view: 'inspector', native: range ? { kind: 'native', ref: { series_id, revision_id }, range } : { kind: 'invalid' } }, true);
  };
  const choose = (market: Market, id: string) => {
    if (id && !datasets.some(s => s.market === market && s.series_id === id)) return;
    update({ ...route, selection: { ...route.selection, [market]: id } });
  };
  return <Shell status={status} view={route.view} tab={route.tab} navigate={navigate} selectedResult={resultOpen}>
    {route.view === 'research' && !resultOpen && <div className="page-heading"><p className="eyebrow">RESEARCH / SAVED RESULTS</p><h2>Дослідження</h2>
      <p className="muted">Налаштування нового запуску або перегляд збереженого результату.</p></div>}
    {route.view === 'research' && <ResearchTabs tab={route.tab} chooseTab={chooseTab} resultOpen={resultOpen} hypothesis={route.hypothesis} showHypothesis={showHypothesis}
      runId={route.runId} runFormat={route.runFormat} invalidRun={route.invalidRun} sessionLost={session.lock}
      select={(runId, runFormat = 'legacy') => update({ ...route, runId, runFormat, invalidRun: false },
        runId !== route.runId || runFormat !== route.runFormat || route.invalidRun)}
      href={(runId, runFormat = 'legacy') => navigationSearch({ ...route, view: 'research', runId, runFormat, invalidRun: false })} goData={() => navigate('data')} />}
    <div hidden={route.view !== 'data'}><Data visible={route.view === 'data'} sessionLost={session.lock} datasets={datasets} selection={route.selection} refreshSeries={refresh} openNative={openNative} openLab={s => update({ ...route, view: 'inspector', native: null, selection: { ...route.selection, [s.market]: s.series_id } }, route.view !== 'inspector')}
      onImported={async (_, source) => { const updated = await refresh(); const s = updated.find(s => s.market === source.market && s.feed === source.feed && s.source_profile === source.source_profile);
        if (s) { const current = currentRoute.current;
          update({ ...current, query: !datasets.length && !queryExplicit.current ? readNavigation('', updated).query : current.query, selection: { ...current.selection, [source.market]: s.series_id } }); } }} /></div>
    {visitedInspector && !native && <div hidden={route.view !== 'inspector'}><Lab datasets={datasets} selection={route.selection} choose={choose} query={route.query} options={legacyOptions} setOptions={setLegacyOptions}
      setQuery={query => { queryExplicit.current = true; update({ ...route, query }); }} refresh={async () => { await refresh(); }} goData={() => navigate('data')} /></div>}
    {native?.kind === 'invalid' && <InvalidNativeInspector goData={goData} goLegacy={goLegacy} />}
    {native?.kind === 'native' && <NativeInspector key={`${native.ref.series_id}:${native.ref.revision_id}`} reference={native.ref} range={native.range}
      expected={nativeMetadata?.manifest.series_id === native.ref.series_id && nativeMetadata.manifest.revision_id === native.ref.revision_id ? nativeMetadata : undefined}
      setRange={range => update({ ...route, native: { ...native, range } }, true)} goData={goData} goLegacy={goLegacy} />}
  </Shell>;
}

export function App({ startupToken }: { startupToken: string | null }) {
  const session = useSession(startupToken);
  if (session.access === 'ready') return <Workspace session={session} />;
  return <Shell status={session.status}>{session.access === 'loading' ? <p className="session-panel" role="status">Відкриття локальної сесії…</p> :
    <section className="session-panel"><h2>Потрібна локальна сесія</h2><p className="error" role="alert">{session.error}</p><p>Запустіть локальний застосунок та відкрийте його одноразове bootstrap-посилання. Після очищення cookie потрібен новий запуск.</p></section>}</Shell>;
}
