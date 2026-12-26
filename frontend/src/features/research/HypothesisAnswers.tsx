import { R_MEANING, RANGE_MEANING } from './hypothesisResultText';
import { inR, type Answer } from './hypothesisTradesText';

/** What the numbers below mean, before the first of them. */
export const Meaning = ({range}: {range: boolean}) => <div className="hypothesis-meaning">
  <p><strong>R</strong> — {R_MEANING}</p>{range && <p><strong>Діапазон</strong> {RANGE_MEANING}</p>}</div>;

export const Answers = ({told}: {told: Answer[] | string}) => typeof told === 'string' ? <p className="hypothesis-verdict">{told}</p> :
  <dl className="hypothesis-answers">{told.map(({question, answer, text, tone, range}) => <div key={question}><dt>{question}</dt>
    <dd><strong data-tone={tone}>{answer}</strong><p>{text}</p>{range && <Ruler {...range} />}</dd></div>)}</dl>;

/** The range, its mean and zero on one line. The sentence above says the same, so a screen reader skips it. */
function Ruler({low, mean, high}: {low: string; mean: string; high: string}) {
  const [from, at, to] = [low, mean, high].map(Number), least = Math.min(from, at, 0), width = Math.max(to, at, 0) - least || 1;
  const place = (value: number) => 100 * (value - least) / width;
  // With zero outside the range there may be no room between them, so the edges are named above.
  return <div className="hypothesis-ruler" data-apart={from > 0 || to < 0} aria-hidden="true"><div>
    <span className="hypothesis-ruler-range" style={{left: `${place(from)}%`, width: `${place(to) - place(from)}%`}}>
      <span className="hypothesis-ruler-edges"><span>{inR(low)}</span><span>{inR(high)}</span></span></span>
    <i className="hypothesis-ruler-mean" style={{left: `${place(at)}%`}} />
    <i className="hypothesis-ruler-zero" style={{left: `${place(0)}%`}}><span>0</span></i></div></div>;
}
