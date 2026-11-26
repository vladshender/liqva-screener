#### PO authorization — Repository & Research Workspace Separation

26.11.2026 · Прямий запит PO після завершення DEV-08 авторизував повну безпечну фізичну міграцію початкового container у sibling `app` (той самий Git, код/tests/current docs) та `research` (research/history/originals/imports/backups/Work config). Це окреме погодження, передбачене попередньою тимчасовою забороною перенесення до DEV-08.

Вимоги: pre-audit і verified backup; повна Git history/refs/config без re-init/history rewrite; primary bytes збережені; одна authoritative current documentation у app; малий synthetic test input незалежний від research. Local config/path updates дозволені, global config і Windows permissions не змінюються. User request збережений у pre-migration audit provenance; повні file manifests та backup поза Git у research.

У scope немає GitHub remote/push/merge/deploy, market calls, paid operations чи зміни stack/product behavior. Import duplicates тільки позначити, не видаляти. Після migration tests/local commit/checkpoint **STOP для незалежного Technical Review та окремого UI Design у Penpot**. DEV-06/09 і наступні features не авторизовані.
