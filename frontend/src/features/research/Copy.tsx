import { useState } from 'react';

export function Copy({label, value}: {label: string; value: string}) {
  const [notice, setNotice] = useState('');
  return <div className="research-copy"><span>{label}</span><code>{value}</code><button aria-label={`Копіювати ${label}`} onClick={async () => {
    try { await navigator.clipboard.writeText(value); setNotice('Скопійовано'); } catch { setNotice('Копіювання недоступне; виділіть точний текст.'); }
  }}>Копіювати</button><span role="status">{notice}</span></div>;
}
