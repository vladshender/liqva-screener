import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { Market } from '../api/v2';
import type { NativeDataset } from '../api/native';
import { Data } from '../features/import/Data';
import { Lab, type LegacyViewOptions } from '../features/markets/Lab';
import { InvalidNativeInspector, NativeInspector } from '../features/markets/NativeInspector';
import { initialNativeRange } from '../features/markets/nativeRange';
import { ResearchSections } from '../features/research/ResearchSections';
import { navigationSearch, readNavigation, withStudyJob, type HypothesisRoute, type Navigation } from './navigation';
import { useSession } from './session';

/** What the menu opens. Setups and events are two sections of one view, so a run started in one of them goes on in the other. */
type Section = 'setups' | 'data' | 'events' | 'charts';
const sectionOf = ({ view, tab }: Pick<Navigation, 'view' | 'tab'>): Section => view === 'data' ? 'data' : view === 'inspector' ? 'charts' : tab === 'hypothesis' ? 'setups' : 'events';
const sectionNames: Record<Section, string> = { setups: 'Перевірка сетапів', data: 'Дані', events: 'Події', charts: 'Графіки ринку' };
const symbols: Record<Section, string> = { setups: '◎', data: '▤', events: '◇', charts: '⌁' };

function Menu({ section, navigate }: { section: Section; navigate: (section: Section) => void }) {
  const inside = section === 'events' || section === 'charts';
  // The group opens by itself for a section that is in it, however the section was reached.
  const [open, setOpen] = useState(inside), [was, setWas] = useState(inside);
  if (inside !== was) { setWas(inside); setOpen(inside); }
  const item = (name: Section) => <button aria-current={section === name ? 'page' : undefined} onClick={() => navigate(name)}><span className="nav-symbol" aria-hidden="true">{symbols[name]}</span>{sectionNames[name]}</button>;
  return <nav aria-label="Розділи">{item('setups')}{item('data')}
    <button className="nav-more" aria-expanded={open} aria-controls="nav-more" onClick={() => setOpen(!open)}><span className="nav-symbol" aria-hidden="true">{open ? '▾' : '▸'}</span>Інше</button>
    <div id="nav-more" className="nav-group" role="group" aria-label="Інше" hidden={!open}>{item('events')}{item('charts')}</div></nav>;
}

function Shell({ status, section, place, navigate, selectedResult, children }: { status: string; section?: Section; place?: string; navigate?: (section: Section) => void; selectedResult?: boolean; children: ReactNode }) {
  return <><a className="skip-link" href="#workspace">Перейти до вмісту</a><div className="app-shell">
    <aside className="app-sidebar"><div className="brand"><i className="brand-mark" aria-hidden="true"><i/><i/><i/></i><div><h1 aria-label="Liqva Research">liqva</h1><span>Research Lab</span></div></div>
      {navigate && section && <Menu section={section} navigate={navigate} />}
      <p className="sidebar-note"><strong>Локальний простір</strong><br />Історичні дані</p></aside>
    <div className="app-content"><header className={selectedResult ? 'sr-only' : 'app-header'}><span className="workspace-name">{!section ? 'Локальна сесія' : place ? `${sectionNames[section]} / ${place}` : sectionNames[section]}</span>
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
  const section = sectionOf(route);
  // «Назад» of a result leads to the list it was opened from; after a reload that is the form.
  const fromRuns = useRef(false);
  if (section === 'setups' && !route.hypothesis.run) fromRuns.current = route.hypothesis.runs;
  // Where the current section was opened from; the page of data shows what that section needs.
  const [came, setCame] = useState<{ to: Section; from: Section | null }>({ to: section, from: null });
  if (came.to !== section) setCame({ to: section, from: came.to });
  const choose = (next: Section) => {
    const view = next === 'data' ? 'data' : next === 'charts' ? 'inspector' : 'research';
    // The sections of one view stay mounted, so the address keeps the job of the other one too.
    if (view === 'research') update({ ...route, view, tab: next === 'setups' ? 'hypothesis' : 'events', native: null,
      // The item of the open section leads from its other pages to the form.
      hypothesis: next === 'setups' && section === next ? { ...route.hypothesis, run: null, compare: null, cases: false, runs: false } : route.hypothesis }, true, route.view === view);
    else navigate(view);
  };
  // Late answers call this too, so it starts from the current route, not from the rendered one.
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
  const chooseSeries = (market: Market, id: string) => {
    if (id && !datasets.some(s => s.market === market && s.series_id === id)) return;
    update({ ...route, selection: { ...route.selection, [market]: id } });
  };
  return <Shell status={status} section={section} place={section !== 'setups' ? undefined : route.hypothesis.runs ? 'Усі запуски' : route.hypothesis.job ? 'Розрахунок' : undefined} navigate={choose} selectedResult={resultOpen}>
    {section === 'setups' && !resultOpen && <div className="page-heading">{route.hypothesis.runs ? <h2>Усі запуски</h2> : <><h2>Перевірка сетапів</h2>
      <p className="muted">Виберіть сетап, запустіть його на роках історії й подивіться, чи він кращий за випадкові входи.</p></>}</div>}
    {section === 'events' && !resultOpen && <div className="page-heading"><h2>Події</h2><p className="muted">Що буває з ціною після події, без угод.</p></div>}
    {route.view === 'research' && <ResearchSections tab={route.tab} hypothesis={route.hypothesis} fromRuns={fromRuns.current} showHypothesis={showHypothesis}
      runId={route.runId} runFormat={route.runFormat} invalidRun={route.invalidRun} sessionLost={session.lock}
      select={(runId, runFormat = 'legacy') => update({ ...route, runId, runFormat, invalidRun: false },
        runId !== route.runId || runFormat !== route.runFormat || route.invalidRun)}
      href={(runId, runFormat = 'legacy') => navigationSearch({ ...route, view: 'research', runId, runFormat, invalidRun: false })} goData={() => navigate('data')} />}
    <div hidden={route.view !== 'data'}><Data visible={route.view === 'data'} forCharts={came.to === 'data' && (came.from === 'events' || came.from === 'charts')} sessionLost={session.lock} datasets={datasets} selection={route.selection} refreshSeries={refresh} openNative={openNative} openLab={s => update({ ...route, view: 'inspector', native: null, selection: { ...route.selection, [s.market]: s.series_id } }, route.view !== 'inspector')}
      onImported={async (_, source) => { const updated = await refresh(); const s = updated.find(s => s.market === source.market && s.feed === source.feed && s.source_profile === source.source_profile);
        if (s) { const current = currentRoute.current;
          update({ ...current, query: !datasets.length && !queryExplicit.current ? readNavigation('', updated).query : current.query, selection: { ...current.selection, [source.market]: s.series_id } }); } }} /></div>
    {visitedInspector && !native && <div hidden={route.view !== 'inspector'}><Lab datasets={datasets} selection={route.selection} choose={chooseSeries} query={route.query} options={legacyOptions} setOptions={setLegacyOptions}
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
