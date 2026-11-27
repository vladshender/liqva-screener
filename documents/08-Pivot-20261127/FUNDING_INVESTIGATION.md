#### NautilusTrader funding — focused investigation, 27.11.2026

**Висновок: причина знайдена; extension hook доведений; production accounting ще не qualified.** Перевірений installed `nautilus_trader==1.231.0`, Python3.13.17 Windows, шлях `nautilus_trader.backtest.engine.BacktestEngine` (Cython). Висновок не поширюється автоматично на Rust/PyO3 engine чи2.x. Продуктовий код/dependencies/DB і Git refs/index не змінені; research evidence та документацію оновлено.

#### Причина native zero funding

Installed `data/engine.pyx:2771–2778` приймає FundingRateUpdate, зберігає у cache і публікує subscribed actors. У backtest `engine.pyx:1695–1727` dispatch до exchange містить trades/quotes/bars/status/close, але не funding cash-settlement branch. `backtest/modules.pyx` має SimulationModule та FXRolloverInterestModule; вбудованого Perpetual funding module у цьому installed module немає. `BacktestEngine.add_venue` приймає custom modules, а `SimulatedExchange.adjust_account` (`engine.pyx:3288`) змінює wallet balances. Module processing виконується після venue command settling (`engine.pyx:1926–1929`). Hashes installed sources у [receipt](funding-investigation.json).

Отже, проблема не зводиться до забутої subscription або параметра `interval`: rates фактично отримані callback і cache, але цей native path не проводить payment. Попередній PoC з0 замість−0.50 правильно виявив відсутність cashflow; він сам не доводив, що Nautilus неможливо адаптувати. Pinned upstream GitHub pages під час follow-up webopen були недоступні (DisabledError), тому доказ — installed source + actual native runs, не latest website claims.

#### Фактичні експерименти

[Source](funding_investigation.py), [raw results](funding-investigation.json). Кожний scenario запускається тричі: no-rate baseline, native FundingRateUpdate, native engine + research-only custom SimulationModule. Загалом24 engine runs,8 scenarios, додатково missing-mark preflight. Дані synthetic; quantity0.010BTC, explicit settlement mark50000USDT, rate±0.001; oracle amount0.50USDT. Entry/exit quotes, fees і latency ідентичні в порівнюваних runs.

| Scenario | Очікуваний cashflow | Native difference | Extension difference |
|---|---:|---:|---:|
| Long, positive rate | −0.50 | 0 | −0.50 |
| Short, positive rate | +0.50 | 0 | +0.50 |
| Long, negative rate | +0.50 | 0 | +0.50 |
| Short, negative rate | −0.50 | 0 | −0.50 |
| Позиція закрита до settlement | 0 | 0 | 0 |
| Entry після settlement | 0 | 0 | 0 |
| Rate відомий до next_funding_ns | −0.50 лише на due time | 0 | −0.50 |
| Duplicate rate delivery | −0.50 один раз | 0 | −0.50 |

Funding callbacks/cache assertions PASS. Extension changes wallet exactly на очікувану суму; повторні process calls/duplicate delivery не списують її вдруге в межах single-event experiment. Missing mark rejects до run. Початковий harness для entry-after намагався close ще pending entry; close перенесено на наступний tick, без правок бібліотеки. Усі24 final runs завершені, без rejected orders,2fills кожний. `FundingRateUpdate` сам не є monetary settlement.

#### Важлива accounting межа

Native closed-position `realized_pnl` однаковий із extension і без нього, хоча wallet відрізняється на funding. Це не обов'язково bug: funding — окремий cashflow, і reporting повинен явно поєднати його з trading PnL. Не можна показувати native closed-position PnL як net all-cost performance і не можна вдруге віднімати fees, якщо вони вже враховані native metric.

Для production adapter потрібний funding ledger: event/source version, instrument/account/position exposure snapshot, signed quantity, actual qualified settlement mark/rate/time, amount/currency/rounding, dedup key і reporting allocation policy. Wallet→cashflows→equity→net result мають сходитися, включно з partial closes/reversals/open positions. Сам `adjust_account` не доводить, що position report, performance statistics або margin/liquidation автоматично врахують нову подію.

#### Рішення для Liqva

Nautilus лишається обґрунтованим experimental candidate: **вузьке funding extension технічно можливе без fork/patch установленої бібліотеки**. Повний власний backtesting engine через цей gap не потрібен. Але production engine version/dependency не затверджена; ADR-P04/PIV-07 gate зберігається. Там треба порівняти qualified extension цього versioned path із альтернативним native path/version, не змішувати API.

Цей module — proof, не product module: одна settlement дата, synthetic fixed mark, спрощений dedup. Він не fail-closed для всіх missing-rate ситуацій і не реалізує historical funding schedule, multiple settlements, restart/stream checkpoints, conflicting corrections, real margin/liquidation або money/reporting policy. Не переносити його в продукт без implementation/review/tests. Close exactly at settlement потребує explicit event-order policy: engine modules йдуть після command settling, і порядок same-time data може змінити exposure. Тести above охоплюють close строго before / entry строго after, не встановлюють історичну біржову ordering fidelity.

#### Наступні qualification tasks

1. Fail-closed required funding schedule, missing rate/mark, changed interval, multiple settlements, replay/dedup/conflicting event payloads.
2. Same-timestamp fill/settlement ordering, partial close/reversal та exposure attribution, до/після boundaries.
3. Cashflow ledger та native reports/equity reconciliation, fee rounding, insufficient balance і funding-driven margin/liquidation.
4. Real bounded historical auxiliary sample, streaming/restart state, actual mark availability. Latest2.x claims не зараховувати1.x path.

Це downstream PIV-07/09; нейтральні data/SDK/Event Study milestones не блокуються. Full product pipeline, Forex benchmark, інсталяції нових packages або зміни продуктового коду не виконувались.
