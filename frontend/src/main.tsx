import { createRoot } from 'react-dom/client';
import { useEffect, useState } from 'react';
import { healthLabel } from './api/status';
import './style.css';

function App() {
  const [status, setStatus] = useState('Перевірка локального сервера…');
  useEffect(() => {
    const controller = new AbortController();
    fetch('/api/v1/health', { signal: controller.signal })
      .then(async response => { if (!response.ok) throw Error(); return response.json() as Promise<unknown>; })
      .then(value => setStatus(healthLabel(value)))
      .catch(error => { if (error.name !== 'AbortError') setStatus('Сервер недоступний'); });
    return () => controller.abort();
  }, []);
  return <main><p>HISTORICAL RESEARCH · OFFLINE</p><h1>Liqva Screener</h1>
    <p role="status">{status}</p><p>DEV-01: перевірка локального середовища. Дані ще не імпортовано.</p></main>;
}

createRoot(document.getElementById('root')!).render(<App />);
