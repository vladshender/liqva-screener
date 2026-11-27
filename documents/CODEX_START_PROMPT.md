#### Codex launch template — PIV-01 PR01

Це template для окремого запуску PO **після independent Final Audit і documentation delivery**; наявність файла не авторизує реалізацію.

```text
Працюємо в D:\projects\liqva screener\app. Прочитай AGENTS.md,
documents/README.md, DEVELOPMENT_HANDOFF і CHECKPOINT.
Перевір фактичні CWD, branch, HEAD, working tree і merged baseline.
Не губи незбережений документаційний pivot diff. Не reset/stash чужі зміни.

Виконай лише PIV-01 PR01 з DEVELOPMENT_BACKLOG.md: instrument-aware
identity, explicit time/source precision, v2 schema/migration mapping.
Використовуй canonical DATA_MODEL/API/SDK; legacy BTCv1 лишається readable.
Доведи незалежність BTC/ETH/SOL/Spot/Perp IDs, FXquote capability boundary,
2024ms/2025us transition і BTC-only scope legacy mask.
Міграція dry-run/new root, без зміни наявних originals/попередніх revisions.

Tiny independent fixtures, relevant regressions і code review before next slice.
Не підключай backtesting engine, не запускай full-history/paid downloads,
не реалізуй live/DEV-06/09 і не будуй всі future modules.
Зафіксуй code/evidence/limitations у existing status/checkpoint.
Git publication/merge — лише в межах окремої авторизації PO для цього launch.
Поверни diff, фактичні тести, mapping/rollback evidence. STOP для review.
```
