/** One of a few values, all of them in sight. */
export function Choice<T extends string | number>({label, value, values, name, choose}: {
  label: string; value: T; values: readonly T[]; name: (value: T) => string; choose: (value: T) => void;
}) {
  return <div className="hypothesis-field"><span aria-hidden="true">{label}</span><div className="observation-filters" role="group" aria-label={label}>
    {values.map(item => <button type="button" key={item} aria-pressed={value === item} onClick={() => { if (item !== value) choose(item); }}>{name(item)}</button>)}
  </div></div>;
}
