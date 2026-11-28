#### PO-P09 — Backup scopes та recovery policy

Дата: **28.11.2026**. Статус: **Approved PO; implementation/restore qualification Pending evidence**.

PO погодив комбіновану схему: часті невеликі backups власної роботи плюс окрема ручна копія нормалізованої market history на ПК. Це чинне рішення замінює попередні варіанти «ніколи не резервувати market data» та «включати всі market files у кожний основний backup». Стосується backup scope, не змінює immutable pins, exactness або заборону silent latest fallback.

#### A — Основний application/research backup

Резервувати реалізовані application/research state: збережені дослідження й результати, власний код стратегій/версії/параметри, execution profiles, Journal/коментарі/вкладення, налаштування, manifests/pins/source hashes та необхідну metadata. Зберігати actual user-owned artifacts, а не лише їх hashes. Якщо певного модуля ще немає, не створювати його заради backup.

Біржові ZIP/CSV, canonical market Parquet і recomputable temporary caches до основного backup **не входять**. Нормалізований Parquet технічно оброблений, але належить до market history. Збережений output дослідження належить до application/research artifacts; тимчасовий cache свічок/індикаторів — ні. Classification задається явним versioned artifact policy, не правилом «всі .parquet виключити»: майбутній research output також може бути Parquet.

Основний backup має бути придатним до частих запусків без повного обходу/читання market bytes. Конкретна частота та retention задаються окремо; зберігати декілька попередніх версій. Автоматичний запуск не означає встановлення task або remote service без відповідного launch.

#### B — Окрема ручна копія нормалізованої market history

Opt-in snapshot обраного market-data scope разом із metadata, потрібною для відновлення exact revisions/pins/reference closure. Destination — ПК або інший явно обраний filesystem destination. Початкова копія повна для declared scope; наступні передають лише new/changed artifacts та metadata, reuse незмінених bytes. Shared files не копіюються повторно для кожного pin або snapshot; перевірка може читати existing bytes навіть без повторної передачі, тому copied/read/verified bytes розрізняються.

Початкові біржові ZIP/CSV не резервувати; user originals не видаляти. Немає automatic market backup на кожний run/pin. Період «раз на тиждень» — можливий operator workflow, не hardcoded schedule.

Ручний запуск кнопкою — цільовий UX. PR06 реалізує service/CLI та явний filesystem destination; server→PC transport, resumable remote delivery і UI button потребують окремої UI/deployment задачі. Server-side export сам по собі не є завершеною копією на ПК. Готовий incremental інструмент може бути обраний окремо; нової generic backup-платформи/CAS/Merkle tree не потрібно.

#### Restore та статуси

Bundle завжди має versioned declared scope і розділяє required application artifacts та external market references (IDs/expected hashes/profiles). Відсутній required application artifact робить application backup invalid. Відсутній явно excluded market file не робить application backup invalid, але не дає права стверджувати market integrity або exact rerun availability.

Application restore виконується в новий порожній root без market files: власні metadata/результати/журнал відновлені, data access/rerun окремо може бути unavailable. Не змінювати pins/IDs і не відкидати старі refs для обходу missing input. Не підставляти active/latest або re-download автоматично. При повторному отриманні історії required exact bytes/semantic/profile compatibility перевіряються окремо; звичайний re-ingest не гарантує збереження старих physical references/pins.

Full dataset restore із B окремо перевіряє actual market bytes, origin revision metadata/shared references та literal known facts старого/нового pin. Успішний app restore і готовність до exact rerun — різні claims. Майбутній full strategy-run rerun також потребує code/environment/spec/calendar/execution artifacts; data-only verification цього не доводить.

#### Consistency, retention та безпека даних

Зберігаються publication quiesce, actual owner/heavy/native cleanup, WAL-consistent SQLite online backup, staging/verify/atomic publication. Partial bundle або transfer не має valid success marker. Restore не overwrite-ить working store. Restored configuration/sync/tasks не активуються автоматично; owner binding потребує explicit destination policy.

Стару справну копію можна прибрати лише після завершення й перевірки нової на фактичному destination. Retention має враховувати shared references інших retained snapshots; спільні bytes не видаляються разом зі старим manifest. Source-dataset GC у PR06 — лише preview, без deletion. Backup pruning — лише explicit policy для app-owned repository; якщо safe pruning не qualified, залишити preview, а не видаляти навмання.

Admission враховує destination/staging/retention/free reserve. Заплановані PO500+GB не є measured reserve; same-disk copy не покриває втрату physical disk. Process-kill proof не дорівнює power-loss qualification. Жодних full-history copy/download, deployment, task installation або actual user-data backup у межах документаційного рішення.

#### Development boundary

PR05 independent PASS на `f759faa`; PR8 merged `31ed29f56e8636e1560760598c27a092b868dc27`. Попередній PR06 launch prompt про єдиний повний backup усього v2 root **superseded** цими scopes. PR06: A backup/restore, B manual initial/incremental filesystem snapshots, integrity/storage diagnostics та reference preview. UI/remote transport, SDK/engine/Journal implementation не додаються. Весь PIV-03 не Completed до review та qualification відповідних AC; correction/compaction/power-loss/production-volume gates окремі.
