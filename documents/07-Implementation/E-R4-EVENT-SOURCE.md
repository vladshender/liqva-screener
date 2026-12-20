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

##### Далі

Checkpoint B: frontend rule registry (`api/research.ts`, `streamedStudy.ts`,
`studyJobs.ts`, `StudySetup.tsx`) + current-блоки docs. Потім STOP перед
push для незалежного R2 на локальному commit.
