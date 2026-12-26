import { useId } from 'react';

/** What to do with the result. Another launch keeps the form to itself, so only the list can be opened then. */
export function HypothesisNext({cases, comparable, locked, toCases, repeat, another, toLaunch}: {
  cases: 'trades' | 'cases' | null; comparable: boolean; locked: boolean; toCases: (from: HTMLElement) => void; repeat: () => void; another: () => void; toLaunch: () => void;
}) {
  const id = useId(), busy = `${id}-busy`;
  const step = (name: string, text: string, label: string, act: (from: HTMLElement) => void, off = false) => <li key={name}><div><strong>{name}</strong><p>{text}</p></div>
    <button disabled={off} aria-describedby={off ? busy : undefined} onClick={event => act(event.currentTarget)}>{label}</button></li>;
  return <section className="research-panel hypothesis-next" aria-labelledby={id}><h3 id={id}>Що далі</h3>
    <ul>
      {cases === 'trades' ? step('Подивитися угоди', 'Звірте кілька з графіком MT5.', 'Відкрити угоди', toCases) :
        cases && step('Подивитися випадки', 'Звірте кілька з графіком MT5.', 'Відкрити список', toCases)}
      {comparable ? step('Змінити одне й порівняти', 'Форма відкриється з цими налаштуваннями.', 'Змінити одне', repeat, locked) :
        step('Змінити налаштування', 'Форма відкриється з цими налаштуваннями. Порівнювати можна лише запуски з ціллю.', 'Змінити одне', repeat, locked)}
      {step('Взяти інший сетап', 'Цей запуск лишиться в «Усіх запусках».', 'Інший сетап', another, locked)}
    </ul>
    {locked && <div className="hypothesis-next-busy"><p id={busy} role="status">Спершу завершіть або закрийте попередній запуск: форма зайнята ним.</p><button onClick={toLaunch}>До запуску</button></div>}
    <p className="hypothesis-hint">Кожна нова спроба збільшує шанс випадкової удачі.</p></section>;
}
