import { useEffect, useRef, useState } from 'react';
import { ApiError } from '../../api/client';
import { hypothesisReport, type HypothesisReport as Report } from '../../api/hypothesisReport';
import { HypothesisProblem } from './HypothesisProblem';
import type { HypothesisProblem as Problem } from './hypothesisPresentation';
import { requestFailure } from './LoadFailure';
import { settleRead } from './read';

const texts: Record<string, string> = {
  hypothesis_report_mismatch: 'Числа журналу подій і підсумку цього запуску не сходяться, тому звіту немає.',
  study_unavailable: 'Файли цього запуску відсутні або пошкоджені, тому звіту немає.',
  not_found: 'Збережений запуск не знайдено.',
};
export function reportProblem(error: unknown): Problem {
  const {code, message} = requestFailure(error);
  return {title:'Звіт не збережено', text:(code && texts[code]) || message, tone:'error', code:code ?? null, actions:['reload']};
}

/** The browser puts the file among its usual downloads. */
function save({fileName, markdown}: Report) {
  const url = URL.createObjectURL(new Blob([markdown], {type:'text/markdown;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url; link.download = fileName;
  document.body.append(link); link.click(); link.remove();
  // The download takes the address after the click returns.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function HypothesisReport({id, sessionLost}: {id: string; sessionLost: (error: unknown) => void}) {
  const [busy, setBusy] = useState(false), [error, setError] = useState<unknown>(null);
  const reading = useRef<AbortController | null>(null);
  useEffect(() => () => { reading.current?.abort(); reading.current = null; }, []);
  const load = () => {
    if (reading.current) return;
    const controller = reading.current = new AbortController();
    const end = () => { reading.current = null; setBusy(false); };
    setBusy(true); setError(null);
    void settleRead(signal => hypothesisReport(id, signal).then(save), controller.signal, end, failure => {
      end();
      if (failure instanceof ApiError && failure.status === 401) sessionLost(failure); else setError(failure);
    });
  };
  return <div className="hypothesis-report">
    <div className="study-actions"><button disabled={busy} aria-describedby="hypothesis-report-hint" onClick={load}>{busy ? 'Готуємо звіт…' : 'Зберегти звіт'}</button>
      <span className="hypothesis-hint" id="hypothesis-report-hint">Файл Markdown для аналізу агентом</span></div>
    {error !== null && <HypothesisProblem problem={reportProblem(error)} act={load} />}
  </div>;
}
