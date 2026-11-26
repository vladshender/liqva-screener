#### Testing & Validation Strategy

26.11.2026 · Фактичні M1 результати:53 pytest,16 Vitest,4 Playwright у перенесеному app і standalone source export без research, strict type/build/lint PASS — [migration report](../REPOSITORY_MIGRATION_REPORT.md). Research references нижче є archived evidence, не dependency standard CI. Generated output за замовчуванням у ignored `tmp/` та `frontend/test-results`; historical DEV receipts не переписуються. Окремий frontend ESLint не налаштований; виконуються existing strict tsc та додаткові noUnused checks без нових залежностей.

25.11.2026 · Technical design baseline. Перевірки поза завершеним M1 зберігають відкриті gates. Наявні reference experiments з `../../../research/documents/06-Data-Evidence/Processed` залишаються дослідницькими доказами, не новим продуктовим тестом.

#### Рівні та незалежність oracle

| ID | Рівень | Що перевіряти | Oracle / evidence |
|---|---|---|---|
| T-01 | Golden arithmetic | Aggressor side; Buy/Sell/V/Delta/Delta%; quote volume; empty vs missing | Малий ручний JSON/CSV із Decimal очікуваннями, незалежний від production aggregation |
| T-02 | Precision/time | Spot μs, Perp ms → canonical μs; UTC `[start,end)`; tick/qty scale; large numeric ID | Ручні boundary rows, exact strings; ніякого JS Number для IDs/μs/authoritative sums |
| T-03 | Identity/dedup | Market/feed isolation, повторний payload, конфликт same key, immutable provenance | Два namespace з однаковим ID; інший p/q/m/T → quarantine, а не overwrite |
| T-04 | Quality/gaps | Confirmed zero vs unknown; exclusion mask; missing child invalidates parent; CVD segment reset | Ручна часовá шкала з пропуском; очікувані quality axes та null reasons |
| T-05 | E1/causality | Previous N contiguous completed bars; median; ≥ threshold; zero baseline; versioned config | Frozen expected event indices + prefix replay для кожного cutoff; поточний/майбутній бар не впливає на минуле |
| T-06 | Cluster/profile | Exact bin membership, conservation, sparse rows, POC tie, VA neighbor tie, α limits | Ручний price ladder із boundary trades; Σ bins = interval totals; α=1 та empty cases |
| T-07 | Import/storage integration | ZIP schemas/header variants, malformed rows, atomic artifact publication, restart, cancellation | Tiny synthetic ZIP + read-only bounded real fixture; crash/failure injection до/після commit |
| T-08 | API/security | Contract schema, decimal/time serialization, range/cursor/caps, invalid origin/token/Host/path | FastAPI test client; requests with hostile origins/paths, expired cursor/version; bounded response assertions |
| T-09 | Cross-market | Shared UTC/mask, zero signs, missing counterpart, same-scale metrics | Independent join fixture; no forward fill, no sum CVD, no execution/agg count substitution |
| T-10 | Snapshot/reproducibility | Journal immutable evidence, dataset/config/algorithm version; repeat import/run; backup/restore | Content hashes і semantic equality після restore; JSON key order не визначає semantic result |
| T-11 | UI/E2E | Import → market panels → interval → E1 explanation → journal/export; quality states | Playwright на localhost, screenshots/reference text assertions, keyboard navigation; без публічних endpoint у CI |
| T-12 | Performance | Bounded import memory; range latency; oversized cluster limits; cancellation; cache isolation | Reproducible benchmark manifest із machine/runtime/input hash/rows/cold-warm/repeats/RSS; не один довільний замір |
| T-13 | Live reliability B-S | Reconnect, transport abort, overlap, paginated gap recovery, retries/429, restart, late revisions | Контрольний simultaneous capture у спільному інтервалі + fault injection; public sources only після rights gate |
| T-14 | Manual utility | Додаткова інформація/час/помилки порівняно з TradingView | PO mixed-case protocol; не можна згенерувати «задоволення користувача» тестом |
| T-15 | Causal zones/swings | zone known_at, retrospective labeling, pivot confirmation lag/segment isolation | Prefix replay і штучні matched cases; automatic divergence поза початковим A scope |
| T-16 | Operations | Disk full, interrupted backup, immutable artifact loss, restore, retention reference protection | Ізольований test data root, inject failures; existing research documents ніколи не test target |

Тести не повинні буквально дублювати production формулу як єдиний oracle. Golden fixtures зберігати як незалежні входи й очікувані числа, а fixture generator — окремо. Ручні очікування review іншою перевіркою, conservation та metamorphic properties доповнюють, а не замінюють oracle.

#### Мінімальний golden dataset

У `tests/golden/v1/` створити: `source_spot_raw.csv`, `source_perp_raw.csv`, `source_perp_agg.csv`, `instrument_metadata.json`, `expected_bars.json`, `expected_clusters.json`, `expected_e1.json`, `expected_quality.json`, `manifest.json`. Ці файли ще не створені; DEV-02 відповідає за них. VP-specific fixture, включно з sparse/empty/alpha=1, створює DEV-11.

Обов'язкові cases: m=false Buy, m=true Sell; 0/unknown separate; timestamp exactly on right edge; two trades in same μs ordered by numeric ID; source ID понад 2^53; duplicate and conflict; price/qty exceeds supported scale → reject; excluded 16.11 interval plus unaffected separate Spot; parent 5m/15m touching exclusion; baseline N=60 with one missing bar; exactly V=k×median; median=0; negative/zero p/q malformed; quote_qty provenance vs Σp×q; exact ratio display edge and parent OHLC with empty children; cross-date ID and qualified coverage; historical agg boundary sign flip example. Не використовувати downloaded full-day data у звичайних unit tests.

Реальна bounded fixture для parser integration відбирається детерміновано з наявного архіву з source hash, original row range та units. Не комітити повні raw archives у Git. Тести з raw reference та agg reference мають різні expected series; parity перевіряється лише там, де це сформульовано, а не як глобальний invariant.

#### Correctness, look-ahead і revisions

- Prefix-invariance для finalized результатів за однакових inputs/version: replay до cutoff не читає пізніші records. Для CVD compare лише той самий segment/anchor.
- Для journal snapshot або versioned historical revision попередній snapshot не змінюється. Після late data нова revision має явний статус; test порівнює окремі revisions, а не вимагає незмінності помилкових старих inputs.
- History theoretical availability=bar end, actual observed_at окремо. B detection не раніше finalization/arrived inputs; corrections не успадковують старий availability timestamp. Backfill не створює нібито новий live event.
- Пропуски не стискають час. Reset через gap не продовжує CVD; недоступний baseline не повертає false.
- For quote volume та ratio обирати declarative precision/rounding із DATA_MODEL; acceptance перевіряє, що display rounding не вплинув на E1/POC або sign.

#### Performance acceptance

Targets нижче — вимоги до майбутньої реалізації, не результати benchmark. Вхідне навантаження: один інструмент, два ринки, одна import job, 1/5/15m view; денна historical sample з наявних 15–17.11 без збільшення дат. Базовий reference ПК записати у benchmark manifest; вимір в CI small runner не прирівнювати до target ПК.

| Сценарій | Target / межа | Метод |
|---|---|---|
| Import 1 daily archive | Peak RSS ≤2 GiB, bounded chunking; жодного full CSV dataframe | 1 warmup + 3 runs; rows/s, elapsed, RSS, artifact bytes; input hashes |
| One-day 1m views, two markets | p95 API+UI ≤2s, already aggregated, no active heavy import | 20 cold + 20 warm trials, end-to-end from selection to rendered ready/TTI, separate reports; busy path 429 tested separately |
| E1 / settings recalculation | Bounded on-demand query, loading якщо pending, target ≤2s for one-day settings refresh and interruption/error safe; no mutation of committed outputs | Small+day fixture, early cancellation and restart |
| Price bins / Footprint | Response/view budget із API; oversized request rejected або explicit coarsening, без silent precision change | Max accepted dimensions, one over-limit, rendering FPS/frame duration recorded |
| B-S receive→UI | p95 ≤1s target, separate from network clock uncertainty | Local monotonic timings; no claim exchange-to-screen latency |
| Storage / cap | Warning then visible refusal before reserve breach; no corruption | Inject disk-full/low-free-space без filling physical user disk |

Якщо measured performance не проходить, спочатку profile/streaming/preaggregation; зміна runtime/database лише після конкретного bottleneck і ADR. Не вводити Redis/Kafka/Kubernetes заради synthetic scale.

#### E-Utility protocol

DEV-18A до перегляду результатів фіксує 15–20 кейсів, включно з normal, E1 і ≥3 unknown/excluded cases. Записати baseline TradingView only та matched/alternate order, час, market/side/source/coverage interpretation і конкретне додане evidence. PASS: всі контрольні semantic questions правильні; понад половину eligible cases мають задокументовану додану інформацію або менший час без втрати обґрунтованості. Рахувати unknown окремо; недостатня вибірка → gate open. DEV-18B окремо застосовує lawful live workflow і stale/recovery cases. Жодного PnL criterion у usability.

#### CI, acceptance і release gates

Кожен PR: Python lint/type/unit+integration, frontend lint/type/unit/build, local API contract tests. E2E на tiny fixture для vertical slice; dependency/license audit із lockfiles; secret scan. Network tests із public exchange — opt-in manual/scheduled тільки за дозволеної мережі, не блокують deterministic PR CI через недоступність exchange. Artifact hashes, snapshots і outputs мають бути завантажені як CI artifacts без raw secrets/повних datasets.

A release: T-01…12, T-15 для manual-zone semantics, T-16 у відповідному scope, manual smoke і T-14 historical utility перед A release; без користувацьких даних gate відкритий. B-S додатково T-13: controlled ≥2h, forced silent transport failure, outage більше однієї REST page, process restart, 429/backoff без навантажувальної атаки, duplicate/conflict, late finalization і unmatched reconciliation. Rotation boundary test окремий; 2h сам по собі не доводить 24h rotation. 24/7 readiness не входить у B-S.

Наявний synthetic recovery JSON roundtrip не є crash durability, actual REST pagination або live proof. Відсутність gaps за ID не доводить повноту; брати reference та явний unreconciled status. Дані rights gate перед real-trading use лишається окремим від технічних тестів.

#### Before-component та release gates

| Gate перед переходом | Власник перевірки | Мінімальний доказ |
|---|---|---|
| DEV-02 / native storage work | DEV-01 | Windows lock/build, roundtrip declared DECIMAL/INT64, no rounding, license inventory |
| DEV-03/05 / correctness | DEV-02 | Independent golden input and reviewed manual expectations; do not use product logic to produce oracle |
| DEV-05 / publication | DEV-03/04 | CSV/coverage/ZIP guards, restart/cancel, cross-date dedup, old snapshot survives crash; query slot held until stopped |
| DEV-08 / API & chart | DEV-05/07 | Bar/quality/precision fixture, OpenAPI subset confirmed, session Host/Origin/CSRF/no debug leaks |
| A release | DEV-12/13/17A/18A/19A | A01–A08, full tiny E2E, restore, target PC performance, real PO E-Utility, research-only labels |
| B-S release | DEV-14…19B | Endpoint rights plus independent real capture and T-13/16 causal revision/recovery, actual short-outage vs ≥2h lifecycle and rotation separately |

#### Traceability до задач

| Вимога | Перевірки | Development Issues |
|---|---|---|
| FR-01 provenance | T-02/03/08/10 | DEV-02/03/04/07/12 |
| FR-02 metrics | T-01/02/04/07 | DEV-02/05/06 |
| FR-03 zone | T-11/15 | DEV-10/12 |
| FR-04 E1 | T-05/11 | DEV-06/09 |
| FR-05 quality | T-03/04/07/13 | DEV-03/04/05/14/15 |
| FR-06 price details | T-06/11/12 | DEV-10/11 |
| FR-07 journal | T-10/11/16 | DEV-12/13 |
| FR-08 cross-market | T-08/09/11 | DEV-08 |
| FR-09 live recovery | T-03/04/13 | DEV-14/15/16 |
| NFR-01 correctness | T-01…07/09 | DEV-02…06/08/10/11 |
| NFR-02 freshness | T-11/13 | DEV-16/17 |
| NFR-03 performance | T-12 | DEV-04/07/10/17 |
| NFR-04 resilience | T-13/16 | DEV-13…17 |
| NFR-05 reproducibility | T-05/07/10/15 | DEV-02/04/06/12/13 |
| NFR-06 safety | T-08/11/16 | DEV-01/07/12/13 |
| NFR-07 storage | T-07/10/16 | DEV-04/13/17 |

A01→FR01/05, A02–03→FR02, A04→FR04, A05→FR03/06, A06→FR08, A07→FR07, A08→NFR06/07. Release trace records result, artifact/hash or concrete open gate per row. DEV-01 bootstrap/T-08 smoke and DEV-18/19 utility/release receipts are independent of code coverage. Fixture suites include simultaneous config/pair/revision pagination, gap overlay and high-DPR text; T-08 includes recoverable tokens, actual running query cancellation, allowlist and quote-safe exports. Definition of Done, exact Issue criteria та milestone dependencies: `../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md`. Data/API contracts: DATA_MODEL.md і API_SPECIFICATION.md у цій папці. Жоден software PASS не є статистичною валідацією торгової гіпотези; predictive claims потребують окремих baseline/OOS/fees/slippage досліджень.
