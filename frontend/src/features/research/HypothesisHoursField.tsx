import type { RefObject } from 'react';
import { cities, levelCities, type Direction, type LevelHours } from '../../api/hypotheses';
import { Choice } from './HypothesisChoice';
import { cityNames, hoursHint, hoursProblem, hoursText, levelHint, levelProblem, requestHours, WHOLE_DAY } from './hypothesisEntry';
import { LEVEL_HOURS } from './hypothesisPresentation';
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
    {hours.city && <Times hours={hours} labels={['Входити з', 'Входити до']} input={hoursInput} wrong={problem} hint={hoursHint(hours)} inputs={inputs} choose={times => choose({...hours, ...times})} />}
  </details>;
}

export const levelInput = (field: 'start' | 'end') => `level-${field}`;
/** Always in sight: these hours are the level itself, not a limit on entries. */
export function LevelHoursField({hours, direction, entry, choose, inputs}: {
  hours: LevelHours; direction: Direction; entry: number; choose: (hours: LevelHours) => void; inputs: RefObject<Record<string, HTMLElement | null>>;
}) {
  return <div className="hypothesis-level" role="group" aria-label={LEVEL_HOURS}>
    <Choice label={LEVEL_HOURS} name={city => cityNames[city]} value={hours.city} values={levelCities} choose={city => choose({...hours, city})} />
    <Times hours={hours} labels={['Рівень з', 'Рівень до']} input={levelInput} wrong={levelProblem(hours, entry)} hint={levelHint(hours, direction)} inputs={inputs}
      choose={times => choose({...hours, ...times})} /></div>;
}

type Clock = {start: string; end: string};
function Times({hours, labels, input, wrong, hint, inputs, choose}: {
  hours: Clock; labels: [string, string]; input: (field: 'start' | 'end') => string; wrong: {field: string; text: string} | null; hint: string;
  inputs: RefObject<Record<string, HTMLElement | null>>; choose: (times: Partial<Clock>) => void;
}) {
  const note = `hypothesis-${input('start')}-note`;
  return <div className="hypothesis-times">
    {(['start', 'end'] as const).map((field, i) => <label key={field}>{field === 'start' ? 'з' : 'до'}
      <input ref={node => { inputs.current[input(field)] = node; }} inputMode="numeric" maxLength={5} value={hours[field]} aria-label={labels[i]}
        aria-invalid={wrong?.field === field} aria-describedby={note} onChange={e => choose({[field]: e.target.value})} /></label>)}
    <p id={note} className={wrong ? 'study-field-error' : 'hypothesis-hint'}>{wrong?.text ?? hint}</p></div>;
}
