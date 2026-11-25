#### PO рішення — автономний Technical Design

Статус: **Approved**, джерело — прямий запит PO «Autonomous Technical Design & Development Readiness», 25.11.2026. Цей запис має пріоритет над несумісними approval-pending твердженнями попереднього MVP package та Working Decisions.

| ID | Рішення | Статус |
|---|---|---|
| PO-TD-01 | A Historical Trade Lab → B-S Session Companion | Approved |
| PO-TD-02 | Binance BTCUSDT Spot та USD-M Perpetual — початкові джерела проєктування; ринки рівноправні; Delta/CVD ізольовані | Approved; це не ліцензія third-party |
| PO-TD-03 | Конфігуровані стартові defaults; E1 1m/N60/k2/floor0 — experimental; окремі CVD/reset | Approved |
| PO-TD-04 | Локальне початкове розгортання, без нових платних сервісів; майбутня інфраструктура орієнтовно ≤$20/місяць | Approved |
| PO-TD-05 | Вибір стеку, архітектури, UX/UI, ADR та оборотних технічних рішень делеговано AI без проміжних approvals | Approved delegation |
| PO-TD-06 | Work створює документацію/research benchmark/PoC; продуктовий код окремо Codex VS Code | Approved boundary |
| PO-TD-07 | Не повторювати імпорт/preflight/завершений research; незакриті live/utility gates не блокують offline A design | Approved |

Виключення 16.11 `[14:50,15:13)` UTC та похідні quality/reset правила залишаються чинними. Заборона платних дій, приватних ключів, ордерів, обходу permissions і звернень Binance зберігається. Не використовувати цей документ як дозвіл публічного hosting/redistribution або як підтвердження trading edge.

Істотні зміни цілей, зовнішні доступи, платні операції або критичний blocker потребують PO. Звичайні technical choices — делеговані, не залишати їх безпідставно Pending PO. Фініш — Development Readiness & Codex Handoff Package, без реалізації продукту у Work.
