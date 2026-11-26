import { createRoot } from 'react-dom/client';
import { useEffect, useState } from 'react';
import * as api from './api/client';
import { healthLabel } from './api/status';
import { Data } from './features/import/Data';
import { Lab } from './features/markets/Lab';
import './style.css';

// Remove the one-use secret before any fetch or UI rendering.
const fragment = new URLSearchParams(location.hash.slice(1));
const startupToken = fragment.get('token');
if (location.hash) history.replaceState(null, '', location.pathname + location.search);

function App() {
  const [status, setStatus] = useState('Перевірка локального сервера…'), [access, setAccess] = useState<'loading' | 'ready' | 'locked'>('loading');
  const [error, setError] = useState(''), [tab, setTab] = useState<'data' | 'lab'>(new URLSearchParams(location.search).get('view') === 'lab' ? 'lab' : 'data'), [datasets, setDatasets] = useState<api.Series[]>([]);
  const [selection, setSelection] = useState<Record<api.Market, string>>({ spot: '', usd_m_perpetual: '' });
  const refresh = async () => {
    const data = await api.series(); setDatasets(data);
    const params = new URLSearchParams(location.search);
    setSelection(current => ({ spot: current.spot || data.find(s => s.market === 'spot' && s.series_id === params.get('spot'))?.series_id || data.find(s => s.market === 'spot' && s.feed === 'raw')?.series_id || '',
      usd_m_perpetual: current.usd_m_perpetual || data.find(s => s.market === 'usd_m_perpetual' && s.series_id === params.get('perp'))?.series_id || data.find(s => s.market === 'usd_m_perpetual' && s.feed === 'raw')?.series_id || '' }));
  };
  useEffect(() => {
    const c = new AbortController();
    fetch('/api/v1/health', { signal: c.signal }).then(r => r.json()).then(v => setStatus(healthLabel(v))).catch(() => { if (!c.signal.aborted) setStatus('Сервер недоступний'); });
    api.authorize(startupToken, c.signal).then(async () => { await refresh(); if (!c.signal.aborted) setAccess('ready'); })
      .catch(e => { if (!c.signal.aborted) { setAccess('locked'); setError(api.errorLabel(e)); } });
    return () => c.abort();
  }, []);
  return <main><header className="app-header"><div><p className="eyebrow">HISTORICAL RESEARCH · OFFLINE</p><h1>Liqva Screener</h1></div>
    <p role="status" className="server-status">{status}</p></header>
    {access === 'loading' && <p>Відкриття локальної сесії…</p>}
    {access === 'locked' && <section><h2>Потрібна локальна сесія</h2><p role="alert">{error}</p><p>Запустіть локальний застосунок та відкрийте його одноразове bootstrap-посилання. Після очищення cookie потрібен новий запуск.</p></section>}
    {access === 'ready' && <><nav aria-label="Розділи"><button aria-current={tab === 'data' ? 'page' : undefined} onClick={() => { setTab('data'); const params = new URLSearchParams(location.search); params.set('view', 'data'); history.replaceState(null, '', location.pathname + '?' + params); }}>Дані</button><button aria-current={tab === 'lab' ? 'page' : undefined} onClick={() => setTab('lab')}>Lab</button></nav>
      <div hidden={tab !== 'data'}><Data onImported={async (_, source) => { const updated = await api.series(); setDatasets(updated);
        const s = updated.find(s => s.market === source.market && s.feed === source.feed && s.source_profile === source.source_profile);
        if (s) setSelection(p => ({ ...p, [source.market]: s.series_id })); }} /></div>
      {tab === 'lab' && <Lab datasets={datasets} selection={selection} choose={(market, id) => setSelection(p => ({ ...p, [market]: id }))} refresh={refresh} />}</>}
    <footer><p>Дослідницькі історичні дані. Жодних ордерів або live-підключень.</p><p>TradingView Lightweight Charts™ · Copyright (с) 2025 TradingView, Inc. <a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">TradingView</a></p></footer>
  </main>;
}
createRoot(document.getElementById('root')!).render(<App />);
