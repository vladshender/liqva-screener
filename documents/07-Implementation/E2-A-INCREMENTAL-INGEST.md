#### E2-A · інкрементальний crypto ingest · 20.12.2026

Гілка `feat/e2a-incremental-ingest` від `46f8e6b` (merge PR #51). Джерело — LQA-01
незалежного аудиту. Ризик R2: storage, conflict/dedup, admission. Implementer — Claude.

##### Що змінено (`backend/liqva/crypto_ingest.py`)

- **Кандидати на конфлікт.** Попередня partition потрапляє в глобальний
  conflict/dedup scan і повне хешування, лише якщо (а) її день є серед днів
  incoming, або (б) точні межі `source_event_id` з її Parquet footer
  перетинаються з `[min, max]` incoming. ID поза `[min, max]` partition не може
  збігтися з жодним її рядком, тож семантика global conflict незмінна. Немає
  статистики хоча б в одному row group → partition завжди кандидат (повний fallback).
- **Admission:** початкова проєкція `zip×12`; prior rows×1024 рахуються лише для
  кандидатів, після того як incoming розібрано. `admit()` більше не робить `rglob`
  по всьому root на кожен batch: root рахується один раз на імпорт, далі лише stage.
  `cap_bytes`, `free_floor` і `spill_bytes` не змінено.
- **Формат не змінено:** manifest `crypto-snapshot-v2`, partition entry, API
  `NativePartition` і клієнт без змін. Варіант із межами в manifest відкинуто, бо
  строгі `NativePartition` (`extra="forbid"`) і `frontend/src/api/native.ts`
  відкидають нові ключі: це була б зміна API (escalation PO у launch prompt).

##### Межі довіри

Межі беруться з footer незмінного файлу без повного хешування некандидатів.
Пошкодження footer, яке лишає файл читабельним, але з хибними stats, може
пропустити конфлікт. Цілісність байтів некандидатів перевіряють `verify` і
майбутній scrub (LQA-14, окремий slice). До E2-A кожен імпорт хешував усі
partitions. Footer читається O(partitions) малими читаннями з тими самими
перевірками containment/link/regular-file, що й `contained_open`.

##### Перевірки

| Перевірка | Результат |
|---|---|
| Golden (5 днів не по порядку, місяць з дублями, конфлікт; ZIP з фіксованим часом): хеш Parquet, `semantic_sha256`, rows, coverage, reasons, sources | побайтово ідентичні `HEAD` (`46f8e6b`) і змінам |
| Нові тести (3): лише кандидати хешуються; конфлікт через межі іншого дня; немає stats → повний fallback з тим самим результатом; 10×200 рядків при `spill_bytes`=1.5 MiB | GREEN; на старому коді 2 з них RED (зайві reads, `disk_capacity`) |
| ingest/sync/native metadata/pins/bars/quality/prefix/backup/SDK/streamed/FX + unit | 817 passed, 7 skipped |
| mypy strict, ruff check/format | PASS |
| Вимір 30 днів × 5000 рядків (локально, Windows) | імпорт дня 30: ~0.75 с проти ~0.95 с; разом 21.1 с проти 25.3 с |

Залишкове зростання на імпорт: один підрахунок розміру root, footer reads і
розмір manifest (`MAX_METADATA` 1 MiB) — не виміряно на багаторічній історії.
Live Binance і Windows browser smoke не запускались (UI не змінено).

##### Стан

**STOP перед push.** Потрібне незалежне R2 (Codex GPT-6.1 Sol High, clean context)
на локальному commit. Фокус: доведення «поза `[min,max]` немає колізії», fallback
без stats, admission-обіг, межі довіри footer. Далі одна push, один PR, один CI.
