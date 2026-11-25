#### DEV-02 — PASS, 25.11.2026

Branch `feat/dev-02-canonical-golden`, parent DEV-01 `e4f730d`. Code → tests → self-review → local review; remote/PR/merge відсутні. Implementation SHA: `git log --grep=DEV-02`.

Canonical frozen identity/trade/span types не імпортують HTTP/storage. Market/feed/profile окремі; bool side strict, Decimal context100/checked scales і quote product, nonnegative IDs <10^38, explicit ms/us, supported UTC range й half-open spans. Float/unknown side/exponent grammar/overflow rejected. Same ID наступної дати має інший semantic payload; фактичний dedup власність DEV-04.

`tests/golden/v1/manifest.json` pin-ує SHA256 ручних input/expected файлів. Spot raw, Perp raw/agg — окремі oracle; metadata явно assumed synthetic grid. Перша хвилина Spot вручну: Buy=.1+.4=.5, Sell=.2, V=.7, Delta=.3, Quote=10+20.2+40.8=71; independent Fraction перевірка точних inputs/expected. Same-time numeric IDs визначають open/close. Unknown хвилина з прийнятою trade не стає complete; covered empty і CVD gap/reset задані окремо. Perp raw Delta=-.2, agg Delta=.5 — не parity claim.

Future-engine expectations reviewed: cluster upper boundary й conservation; E1 N2 volumes1,3,4,8 → medians2,3.5 → thresholds4,7, equality accepted; gap і zero baseline unavailable. Pair zero=false/missing=null, accepted Perp mask не змінює standalone Spot. Prospective zone [100,101], activation00:03 → first touch00:04 ID9007199254740998; backdated known_at не causal. VP/automatic swing expectations не реалізовувались.

Перевірки: pytest **18 PASS**, strict mypy **PASS**, Ruff/format і full harness — `dev-02-checks.json`. Fixture expected числам не надано статусу перевіреного engine output: engine з'являється в DEV-05/06/10. Exact tests не доводять edge. Наступна ready issue DEV-03.
