import type { HypothesisAction, HypothesisProblem as Problem } from './hypothesisPresentation';

const labels: Record<HypothesisAction, string> = {
  repeat: 'Повторити той самий запит', form: 'Повернутися до форми', period: 'Змінити період', years: 'Змінити роки',
  m1: 'Спробувати хвилинні бари MT5', ticks: 'Використати тіки', catalog: 'Оновити список даних', history: 'До історії', 'refresh-history': 'Оновити історію',
  reload: 'Повторити запит', origin: 'До вихідного запуску', existing: 'Відкрити фінальну перевірку', 'first-page': 'До початку історії',
};

export function HypothesisProblem({problem: {title, text, tone, code, actions}, act, disabled}: {
  problem: Problem; act: (action: HypothesisAction) => void; disabled?: boolean;
}) {
  return <div className="hypothesis-problem">
    <div className={`hypothesis-note ${tone}`} role={tone === 'neutral' ? 'status' : 'alert'}><strong>{title}</strong><p>{text}</p></div>
    {actions.length > 0 && <div className="study-actions">{actions.map(action =>
      <button key={action} disabled={disabled} onClick={() => act(action)}>{labels[action]}</button>)}</div>}
    {code && <details className="hypothesis-details"><summary>Технічні деталі</summary><code>{code}</code></details>}
  </div>;
}
