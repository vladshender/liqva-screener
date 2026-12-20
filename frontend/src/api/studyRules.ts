import { object } from './client';
import { FVG_RULE, parseFvgSpec, parseSwingSpec } from './research';

// Closed client mirror of backend domain/event_source DETECTORS (E-R4). Consumers ask the
// rule of a parsed spec instead of comparing algorithm strings in each view.
type SwingSpec = ReturnType<typeof parseSwingSpec>;
type FvgSpec = ReturnType<typeof parseFvgSpec>;
export type StreamedSpec = SwingSpec | FvgSpec;

type RuleDef<S extends StreamedSpec> = {
  parse: (v: unknown) => S;
  /** Bars before and after the event bar spanned by every event's input refs. */
  window: (spec: S) => readonly [number, number];
  /** Native request fields that select this rule, rebuilt from a stored spec. */
  body: (spec: S) => Record<string, string>;
  /** Value shown by `studyRule` labels. */
  choice: (spec: S) => 'high' | 'low' | 'bullish' | 'bearish';
  describe: (spec: S) => string;
  /** Events carry a contiguous candle formation worth opening in the Inspector. */
  formation: boolean;
  priceNote: string;
};

const SWING: RuleDef<SwingSpec> = {
  parse: parseSwingSpec,
  window: spec => [Number(spec.left), Number(spec.right)],
  body: spec => ({left: spec.left, right: spec.right, side: spec.side}),
  choice: spec => spec.side,
  describe: spec => `${spec.side} · вікно ${spec.left} / ${spec.right}`,
  formation: false,
  priceNote: 'Зміна між цінами закриття.',
};
const FVG: RuleDef<FvgSpec> = {
  parse: parseFvgSpec,
  window: () => [1, 1],
  body: spec => ({rule: FVG_RULE, direction: spec.direction}),
  choice: spec => spec.direction,
  describe: spec => `${spec.direction} · 3 свічки`,
  formation: true,
  priceNote: 'Для подій початкова ціна закриття береться з моменту підтвердження FVG або пізніше.',
};
const RULES: Record<string, RuleDef<StreamedSpec>> = {
  // Each entry only ever receives specs it parsed itself.
  'strict-window-swing-v1': SWING as unknown as RuleDef<StreamedSpec>,
  [FVG_RULE]: FVG as unknown as RuleDef<StreamedSpec>,
};

export function specRule(spec: StreamedSpec): RuleDef<StreamedSpec> {
  const rule = Object.hasOwn(RULES, spec.algorithm) ? RULES[spec.algorithm] : undefined;
  if (!rule) throw Error('invalid_response');
  return rule;
}

export const parseStreamedSpec = (v: unknown): StreamedSpec => {
  const algorithm = object(v).algorithm;
  if (typeof algorithm !== 'string' || !Object.hasOwn(RULES, algorithm)) throw Error('invalid_response');
  return RULES[algorithm].parse(v);
};
