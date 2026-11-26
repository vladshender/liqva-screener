#### Liqva Screener — актуальний продуктовий стан

26.11.2026 · **DEV-01/02/03/04/05/07/08 PASS local. Repository/Research Workspace Separation PASS local.** Product Git root — `app`; його documentation є єдиним джерелом чинних вимог. [Migration report](../REPOSITORY_MIGRATION_REPORT.md), [checkpoint](CHECKPOINT.md), [черга](TASK_QUEUE.md). Далі STOP для незалежного Technical Review та окремого Penpot UI Design.

| Зріз | Стан |
|---|---|
| M0 | Exact Windows foundation і незалежні golden fixtures PASS |
| M1 | Managed import → immutable snapshot → exact bars API → functional independent Spot/Perpetual Lab та paired masks/CVD PASS |
| DEV-08 implementation | `2152fc5`; checkpoint `6bad9aa`; self-reviewed local |
| Repository migration | App/research фізично розділені; підсумкові tests/hashes/commit у migration report |
| Незалежний Technical Review | NEXT; self-review його не замінює |
| UI Design | Окремо у Penpot після review; фінального дизайну немає |
| DEV-06/09/10/12/13 | Не починалися; E1/config, zones/bins, journal/export, backup/restore/retention поза поточним M1 |
| A / B-S release | Gates OPEN: full-day performance/reconciliation, restore, utility; B-S додатково rights/live reliability |

Research archive збережений у sibling `research`; старі заголовки Current/Approved там є історичними. [Чинні рішення](../02-Decisions/CURRENT_DECISION_REGISTER.md), [Scope](../03-PRD/MVP_SCOPE.md), [archive traceability](../ARCHIVE_TRACEABILITY.md). Нових market calls, paid services, remote/push/merge/deploy немає. Private non-production research не є дозволом на trading-support/publication; mathematical PASS не доводить edge.
