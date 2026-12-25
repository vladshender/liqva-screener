import type { RefObject } from 'react';
import { cities } from '../../api/hypotheses';
import { Choice } from './HypothesisChoice';
import { cityNames, hoursHint, hoursProblem, hoursText, requestHours, WHOLE_DAY } from './hypothesisEntry';
import type { HoursField as Hours } from './hypothesisForm';

export const hoursInput = (field: 'start' | 'end') => `hours-${field}`;
/** The collapsed block of the form: when a trade may be entered, by the clock of a city. */
export function HoursField({hours, entry, choose, block, inputs}: {
  hours: Hours; entry: number; choose: (hours: Hours) => void;
  block: RefObject<HTMLDetailsElement | null>; inputs: RefObject<Record<string, HTMLElement | null>>;
}) {
  const problem = hoursProblem(hours, entry), asked = requestHours(hours);
  return <details ref={block} className="study-advanced hypothesis-section hypothesis-parameters hypothesis-hours"><summary><strong>Години входу</strong>
    {problem ? <span className="study-field-error">Виправте години</span> : <span>{asked ? hoursText(asked) : WHOLE_DAY}</span>}</summary>
    <Choice label="Коли входити" value={hours.city ?? 'day'} values={['day', ...cities]} name={city => city === 'day' ? WHOLE_DAY : cityNames[city]}
      choose={city => choose({...hours, city: city === 'day' ? null : city})} />
    {hours.city && <div className="hypothesis-times">
      {(['start', 'end'] as const).map(field => <label key={field}>{field === 'start' ? 'з' : 'до'}
        <input ref={node => { inputs.current[hoursInput(field)] = node; }} inputMode="numeric" maxLength={5} value={hours[field]} aria-label={field === 'start' ? 'Входити з' : 'Входити до'}
          aria-invalid={problem?.field === field} aria-describedby="hypothesis-hours-note" onChange={e => choose({...hours, [field]: e.target.value})} /></label>)}
      <p id="hypothesis-hours-note" className={problem ? 'study-field-error' : 'hypothesis-hint'}>{problem?.text ?? hoursHint(hours)}</p></div>}
  </details>;
}
