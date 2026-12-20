#### E-R4 · Research event contract (EventSource + registry)

Гілка `feat/e-r4-event-source` від `46f8e6b` (merge PR #51). Worktree
`app/tmp/worktrees/e-r4-event-source`. Implementer: Claude (Opus 5.5), за
прямим дозволом PO 20.12.2026, бо в Codex закінчився ліміт. Launch:
`research/operations/ui-implementation-plan-20261128/E-R4_EVENT_SOURCE_LAUNCH_PROMPT.md`.
Risk **R2** (identity/artifact/provenance).

##### R0 у цій гілці

Commit `2a96575` (cherry-pick `4e6ddfe`): реконструкція mojibake-блоків
`STUDY-SCALE-03A.md`, розділу API spec 03A і блоку CHECKPOINT; новий
`tests/unit/test_documents_encoding.py`. Окремого PR немає, щоб не витрачати
Actions (PO: ~100 хв до кінця року).

##### Checkpoint A · backend

- `backend/liqva/domain/event_source.py`: `Detector` (типи spec/series/result,
  вікно refs, `detected`, ітератор, розбір spec із wire), закритий `DETECTORS`
  для Swing і FVG, `detector()`/`detector_for()`. Без dynamic import чи entry points.
- `study_job_contract.py`: `StudyRule` (algorithm, request model, job/input
  version, обов'язкові source files) і `STUDY_RULES`, `study_rule()`, `request_rule()`.
- Consumers переведено на registry: `event_study` (`StudyProtocol`, `_events`),
  `study_artifact` (`_protocol`, `_refs`), `study_stream_transport` (`input_bytes`,
  `_prepared`, `execute_stream`), `NativeStreamJob.payload/parse`,
  `parse_stream_request`, `study_history` (source closure).
- **R51-02:** `_source_files_match` приймає лише поточний source closure або
  точну попередню генерацію (`SOURCE_GENERATIONS` = fvg.py, event_source.py),
  і завжди вимагає `StudyRule.source_files` конкретного run. FVG run без
  fvg.py → reject, довільна підмножина → reject.
- **R51-03:** `NATIVE_LIMIT_ERRORS` включає `study_pending_limit` для всіх
  native rules.
- Повідомлення `study_stream_fvg_requires_native` → `study_stream_rule_requires_native`
  (внутрішній ValueError; synthetic transport несе лише Swing fixture).
- Свідомо залишено: `study_worker` (legacy v1 executor) і `study_fixture`
  підтримують лише Swing; `domain/asof.py` поза scope (E3).

##### Перевірки checkpoint A (Windows host, Python venv workspace)

| Перевірка | Результат |
|---|---|
| Golden до/після (власний скрипт, scratchpad): protocol/input IDs, manifest, outcomes, staged native input, job payload для Swing + FVG bullish/bearish | **побайтово ідентичні** |
| `tests/unit` | 367 passed / 4 skipped (Windows symlink privilege) до нового файлу; `test_event_source.py` 9 passed |
| `tests/integration` research_streamed_api, streamed_study_history, study_history | 72 passed / 1 skipped |
| `tests/integration` study_stream_transport, study_jobs, event_study_example, study_ui_intent | 74 passed |
| ruff check/format, `mypy backend` strict | PASS (59 files) |

Новий `tests/unit/test_event_source.py`: golden-константи від pre-refactor
`46f8e6b`, frozen job versions, закритість і взаємна однозначність registry,
**test-only детектор «кожен N-й бар»**, що проходить `write_artifact` →
`verify_artifact` через самий лише запис у registry (без нього verification
падає), R51-02 генерації source, R51-03 межі.

##### Checkpoint B · frontend + docs

- `frontend/src/api/studyRules.ts`: закритий client mirror registry (Swing, FVG):
  розбір spec за `algorithm` (невідомий, `__proto__`, `toString` → reject),
  вікно refs, поля запиту, підпис, `formation`, примітка до цін.
- `streamedStudy.ts`: `matchesStudyRule` порівнює поля з registry; перевірка
  event rows узагальнена до вікна правила (`checkEvent` = дзеркало backend
  `_refs`). **Посилення:** Swing rows тепер теж перевіряють межі refs,
  coverage і `available_at` (раніше лише кількість refs). `RunDetails`,
  `StreamedResult` беруть підпис/примітку/Inspector-посилання з registry.
- Свідомо залишено: `StudySetup` (форма має окремі поля для кожного правила) і
  body parsers у `studyJobs.ts` (HTTP-схема запиту) знають обидві форми запиту.
- Current-блоки «Поточний стан · 20.12.2026» у `documents/README.md` і backlog;
  блок E-R4 у CHECKPOINT. Історичні блоки не переписано.

| Перевірка | Результат |
|---|---|
| `tsc --noEmit`, `vite build` | PASS (лише відомий chunk-size warning) |
| Vitest | 16 файлів, 248 passed (новий `studyRules.test.ts`, 2 тести) |
| `scripts/smoke.py --browser --grep @smoke` (Windows PR-профіль) | 11 passed + offline sync 1 passed |
| `scripts/smoke.py --browser` (повний Playwright) | 45 passed + offline sync 1 passed |
| `scripts/check.py --windows-pr` (локально, той самий профіль, що Windows CI) | PASS (`pass: true`) на `d6b4b42` |

`frontend/node_modules` у worktree встановлено `npm ci --ignore-scripts` з
незмінного lockfile; браузери — наявний `app/.cache/ms-playwright` (read-only).

##### Стан і наступна дія

**STOP перед push.** Потрібне незалежне R2 на exact local HEAD гілки
(рекомендація: Codex GPT-6.1 Sol High / Standard у clean context, бо
implementer — Claude). Фокус: byte-identity golden, `_source_files_match`
генерації, registry закритий, `checkEvent` для Swing не відкидає валідні
реальні rows. Після PASS — одна push, один PR, один required Ubuntu+Windows CI
(~27 хв Actions). Local full pytest не запускався: лише цільові backend набори вище.
