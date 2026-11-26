#### Liqva Screener — актуальний продуктовий стан

26.11.2026 · **M1 Technical Review F1–F8: fixed local, готово до focused independent re-review; STOP.** Branch `fix/m1-review-remediation`, implementation `228f198`; [receipt](../07-Implementation/M1-REVIEW-REMEDIATION.md), [checks](../07-Implementation/m1-remediation/checks.json), [checkpoint](CHECKPOINT.md), [черга](TASK_QUEUE.md).69 pytest/18 Vitest/4 actual Playwright і full Windows checks PASS у source export без research. Контрольний evidence commit: `git log -1 --grep='record M1 remediation'`. Міграція та DEV-01–05/07/08 залишаються попередніми завершеними slices; release не авторизований.

| Зріз | Стан |
|---|---|
| M0 | Exact Windows foundation і незалежні golden fixtures PASS |
| M1 | Managed import → immutable snapshot → exact bars API → functional independent Spot/Perpetual Lab та paired masks/CVD PASS |
| DEV-08 implementation | `2152fc5`; checkpoint `6bad9aa`; self-reviewed local |
| Repository migration | App/research фізично розділені; підсумкові tests/hashes/commit у migration report |
| Незалежний Technical Review | NEEDS FIX на087b067; F1–F8 remediated у228f198, focused re-review NEXT; self-review його не замінює |
| UI Design | Окремо у Penpot після review; фінального дизайну немає |
| DEV-06/09/10/12/13 | Не починалися; E1/config, zones/bins, journal/export, backup/restore/retention поза поточним M1 |
| A / B-S release | Gates OPEN: full-day performance/reconciliation, restore, utility; B-S додатково rights/live reliability |

Research archive збережений у sibling `research`; старі заголовки Current/Approved там є історичними. [Чинні рішення](../02-Decisions/CURRENT_DECISION_REGISTER.md), [Scope](../03-PRD/MVP_SCOPE.md), [archive traceability](../ARCHIVE_TRACEABILITY.md). Нових market calls, paid services, remote/push/merge/deploy немає. Private non-production research не є дозволом на trading-support/publication; mathematical PASS не доводить edge.
