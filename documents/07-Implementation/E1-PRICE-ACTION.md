#### E1 — Price Action Research

##### E1-A · Доменний детектор · 20.12.2026

База `origin/main` після PR #50 — `374a7a4c278909eb9bae19af551df4eeb01c28a8`.
Гілка `feat/e1-price-action-research`, worktree `tmp/worktrees/e1-price-action-research`
відносно основного checkout. Перевірений код і тести — `73270a9d514b3058a45d4599489ad547eae67434`.
Launch — `E1_PRICE_ACTION_MASTER_PROMPT.md`, розділ E1-A.

`strict-three-candle-fvg-v1` має окремі spec, series і config ID для bullish
та bearish. Точна зона утворюється за тінями трьох суміжних придатних свічок.
Маркер — початок C2, підтвердження — кінець C3 плюс lag. `False` описує
перевірене вікно без формації. Недоступне вікно дає `None` із причиною,
непідтверджений хвіст також має `available_at = None`. Робоче вікно має три
свічки. [Канонічні правила](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#e1-a--формування-fvg-за-трьома-свічками-v1).

##### Локальна перевірка

- Windows, Python 3.13.17, `python -m pytest -q -rs` із окремим `--basetemp`
  `tmp/e1-a-pytest-700d13b9`. Набори `tests/unit/test_{fvg,features,completed_bars,event_study,event_study_stream,study_artifact,study_statistics}.py`
  і `tests/integration/test_{sdk_features,event_study_example,streamed_study_history}.py`
  передано явним списком. **254 пройшли, 9 пропущено** за 69,73 с, зокрема
  **54 нові FVG-кейси пройшли**. Пропуски стосуються фізичних symlink,
  hardlink і junction без потрібних дозволів Windows. В одному попередньому
  прогоні pytest не зміг створити `--basetemp` без батьківського каталогу.
  Фінальний прогін використав створений каталог і новий ізольований шлях.
  Ручні оракули охоплюють обидва напрями, дотик, перекриття, один тик,
  пропуски, cutoffs біля close і close+lag, розбиття на пакети, порядок,
  скасування та чужі ідентичності. Фіксовані Swing config, protocol,
  input і result ID взято з базового коміту.
- `python -m ruff check backend scripts tests`, `python -m ruff format --check backend scripts tests`
  (128 файлів), `python -m mypy backend` (58 модулів) пройшли.
- `git diff --check` і `python scripts/repository_hygiene.py` перевірили
  підготовлені зміни. Дані тестів синтетичні й ізольовані від робочого сховища.

##### STOP · наступний launch E1-B

`StudyProtocol` і `_events` ще приймають тільки Swing. `sdk_features.py`,
job contract і worker також очікують `SwingSpec`, а artifact codec перевіряє
посилання через `left/right` і не має полів зони. У E1-B потрібні явна
диспетчеризація за типом правила, прив’язка FVG spec/direction до протоколу
й окрема перевірка сумісності legacy Swing. Для точної зони в історії
потрібне доступне pinned джерело або окреме рішення щодо формату артефакту.
Кандидат E1-A має локальні докази. Незалежний R2 review і native
end-to-end проходять у відповідних наступних етапах. PIV-04/05 In Progress.
Подальша робота лише за прямим launch, у цій самій гілці й worktree.
