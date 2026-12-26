import { createContext, useContext } from 'react';
import type { HypothesisAction, HypothesisProblem as Problem } from './hypothesisPresentation';

const labels: Record<Exclude<HypothesisAction, 'history'>, string> = {
  repeat: 'Повторити той самий запит', form: 'Повернутися до форми', period: 'Змінити період', years: 'Змінити роки',
  m1: 'Спробувати хвилинні бари MT5', ticks: 'Використати тіки', catalog: 'Оновити список даних', 'refresh-history': 'Оновити останні перевірки',
  reload: 'Повторити запит', origin: 'До вихідного запуску', existing: 'Відкрити фінальну перевірку', 'first-page': 'До початку списку',
};

/** Where «Назад» of a result leads: to the place the result was opened from. */
export const BackTo = createContext('До нової перевірки');

export function HypothesisProblem({problem: {title, text, tone, code, actions}, act, disabled}: {
  problem: Problem; act: (action: HypothesisAction) => void; disabled?: boolean;
}) {
  const back = useContext(BackTo);
  return <div className="hypothesis-problem">
    <div className={`hypothesis-note ${tone}`} role={tone === 'neutral' ? 'status' : 'alert'}><strong>{title}</strong><p>{text}</p></div>
    {actions.length > 0 && <div className="study-actions">{actions.map(action =>
      <button key={action} disabled={disabled} onClick={() => act(action)}>{action === 'history' ? back : labels[action]}</button>)}</div>}
    {code && <details className="hypothesis-details"><summary>Технічні деталі</summary><code>{code}</code></details>}
  </div>;
}
