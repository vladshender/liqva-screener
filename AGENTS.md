#### Liqva — правила агентної роботи

Українська комунікація/docs, H4/H5. Product: **Personal Trading Research Laboratory**, historical-only, local Windows, single user. CryptoBTC/ETH/SOLSpot+USD-M і Forex; Python Event Study/Backtest, immutable research history, real Journal. Live/Screener/Replay/SessionCompanion/realorders/SaaS/no-code/autooptimizer поза scope. Package/repo назва liqva-screener поки збережена.

#### Старт

Gitroot=`app`, current docs=`documents`, archive/research=`../research` не build dependency. Читай `documents/README.md`, `documents/DEVELOPMENT_HANDOFF.md`, `documents/00-Project/CHECKPOINT.md`, потім AC конкретногоPIVissue в `documents/05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md`. СтаріDEVreceipts/90-History/frozenresearch не є активною чергою. NewPOdecision → PRD/Scope → ADR/specializedcontract → roadmap. Не вгадуй відсутні результати, не reread все дослідження без claim.

Затверджені PO рішення й плани (FX-M1 A→B, публічний repo тощо): `../research/operations/PO_APPROVED_DECISIONS.md` — прочитай перед launch/PR, нове рішення PO допиши туди.

Current pivot task Work дозволяє docs/AGENTS/research/isolatedPoC, **не productcode/commit/push/merge**. Нова реалізація тільки VSCode після independent Final Audit і directlaunch; firstPIV-01. Перед будь-якими змінами перевірGit/CWD/concurrentchanges. Зберегти documentation diff, originals і rollback data; не переписувати чужу незавершену роботу.

#### Invariants

- **Repo публічний (PO21.12.2026).** Усю історію, PR і CI logs бачить будь-хто. Не комітити секрети/токени/`.env`, ринкові дані будь-якого джерела (MT5/Dukascopy/HistData/Binance; `.csv` поза `tests/`, `.bi5`, `.parquet`, `.zip`, `.sqlite`, `.duckdb`, `.hst`, `.hcc`), персональні дані (email, особисті шляхи, акаунти брокера). Fixtures лише маленькі синтетичні в `tests/`. Перед commit — `git diff --cached --stat`; сумнів → спитати PO. `scripts/repository_hygiene.py` це перевіряє.
- One writer/shared heavy slot; release лише після actual worker exit/native close. File stage/validate/fsync/rename + oneSQLiteactivepointer/jobsucceededtransaction; old або new snapshot. Immutable files/sharedreferences/pins; facts regression/conflicts не silentlyoverwrite, інші дати збережені.
- Instrument/venue/market/eventkind/feed/profile/spec identities окремі. Rawcount≠aggcount; FX bid/askquotes≠executed volume/Delta/CVD/Footprint. ScopedBTClegacy mask не переносити наETH/SOL/newprofiles.
- ExactDecimalcontext100/checkedscales, int64UTCus/originalprecision; JSONexactstrings. SQLdecimaldivision/JSNumber не authoritative math. Profilestimebasesexplicit; missing/excluded≠zero; nofuturejoin; completedbars/confirmationlag/available_at.
- Run reproducibility = pinned data+code+environment+execution/cost/spec/calendar assumptions + available artifacts, не hashes alone. No full historycopyperrun, noGCofpinnedbytes. Funding/mark/fees/marginmissing блокують strictrequirements; assumedmodels видимі. Perpetual full Long/Shorttarget, engine dependency PendingPIV-07.
- Loopback exactHost/Origin/session+CSRF, noarbitrarypath/URL/SQL, containedsources/ZIPcaps, tokens/notes/data outofGit/logs. TrustedPythonworkerprocess не sandbox; no untrustedcode execution or realexchangeorders. Screenshot/export boundaries peroperations.

#### Delivery

Для model/effort, bounded tasks, risk-based review та required CI застосовуй [development operating policy](documents/00-Project/DEVELOPMENT_OPERATING_POLICY.md). PO02.12.2026: один applicable Windows/Linux CI; pending → checkpoint/handoff без polling; artifacts/hashes лише за конкретної потреби; один короткий receipt і relevant remediation delta review, R2 independent pre-merge gate збережений. Прямий launch визначає scope і gate; historical blanket review wording нижче застосовуй разом із risk policy.

Quantitative-reporting extension: qualified float64 statistical/volatility/CI profiles дозволені за Testing contract; exact prices/qty/execution/accounting лишаються Decimal/integer. Research child пише staging; parent owns SQLite/publication і heavy slot до actual child exit. Не копіювати process-local lock як shared lock між processes.

Issue→small branch→code+tests+selfreview→PR→independentreview→authorizedmerge. Одинverticalslice, KISS/DRY/YAGNI; nofuture skeletons. Product dependencies exactpins/locks/notices після Windowsqualification, не переносити researchenv уapp. Git publication/paidcalls/full historydownload/deploy потребують відповідногоexplicitPOscope; не вимагай повторного дозволу для вже авторизованого кроку. Force/reset/historyrewrite не виконувати.

Relevant independentgolden/precision/gap/prefix/atomic/repro/security tests; Windows full/Linux portableCI з tinyofflinefixtures. Research/productionvolume/performance/rights/utility різні gates. Не повторюй full pipeline без code change/failure reason; no fakePASS. Workingtests тільки isolatedroots без PO runtimeDB. Frameworkdocs не localtest proof.

Record issue/branch/SHA, actualcommands/results, evidencepaths, limitations/nextstep у existingstatus/checkpoint. Sourceoftruth спеціалізованихcontracts уindex; не створюй паралельнийPRD/Architecture. Forecast130 GB≠actualdatabase, newbenchmark≠productruntimequalification. НовіForex/R4inputs інтегруй у correspondingOD/qualification, не весьauditзаново.
