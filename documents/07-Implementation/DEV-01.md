#### DEV-01 — PASS, 25.11.2026

Issue → `feat/dev-01-foundation` → code → tests → self-review → local review complete. Curated base `c891f47`; implementation commit визначається `git log --oneline --grep="DEV-01"`. Remote відсутній; PR/merge/publication не виконувались.

Windows 11 x64, Python **3.13.17 / 64 bit**, Node **24.22.3**, npm **11.19.1**. Primary DuckDB **1.4.5** cp313 win_amd64; FastAPI **0.165.0**, Uvicorn **0.34.2**, React **19.3.1**, TypeScript **7.0.2**, Vite **8.3.8**, Vitest **5.1.2**, Playwright **1.65.1**, Chromium **159.0.8154.6**. Transitive versions: `requirements.lock`, `frontend/package-lock.json`; machine receipt `versions.json`.

#### Виміряні AC

- `.venv/Scripts/python scripts/check.py`: PASS усіх 8 команд, 4 pytest + 1 Vitest + 1 actual browser test. Ruff check/format, strict mypy, tsc/build, pip check, loopback health/static UI. `dev-01-checks.json` та `dev-01-fresh-checks.json` містять точні команди/stdout/exit codes.
- Fresh `.venv-fresh`: `python -m venv .venv-fresh`, `.venv-fresh/Scripts/python -m pip install --only-binary=:all: -r requirements.lock`; усі Windows wheels встановлені; повторні checks PASS. `fresh-python-install.log` зберігає первинну інсталяцію; `fresh-install.json` підтверджує native exit 0 та `npm ci`. PowerShell redirection помилково позначив stderr pip/npm notices як NativeCommandError; subprocess capture усунув цю неоднозначність.
- Exact writer→closed Parquet→new reader: DECIMAL(38,8)/(38,16)/(38,0), 38-digit max, ID=9007199254740993, signed INT64 limits, null/negative. Python Decimal equality, explicit API-ready strings. SQL overflow і checked significant over-scale rejected. DuckDB division returns DOUBLE — непридатна для authoritative ratios. Pytest temporary artifacts видаляються (`tmp_path_retention_policy=none`). Fallback не знадобився.
- Actual Playwright Chromium screenshot `dev-01.png` візуально перевірено: український status, offline label, empty-data explanation. Перевірено тільки DEV-01 UI, не charts/data workflows.
- `git add --dry-run` explicit allowlist і `git check-ignore` підтвердили виключення imports/backups/Raw/data/.env/venv; base включає лише 10 названих code-policy/docs файлів. Existing untracked research/docs збережені. LICENSE/NOTICE inventory і тексти — `license-inventory.json`, `licenses/`, root NOTICE.md.

#### Невдалі спроби та виправлення

`npm --version`: ExecutionPolicy блокує npm.ps1 → `npm.cmd`, policy незмінна. Initial frontend build: TS2882 CSS type → vite/client declaration; Vitest помилково збирав Playwright suite → explicit src include. Перший pytest був запущений до завершення pip install, отримав ModuleNotFoundError fastapi; після завершення install PASS, це не dependency incompatibility.

Playwright webServer Windows slash path помилковий; після виправлення browser cache не знаходився через змінний sandbox LOCALAPPDATA. Project-local `.cache/ms-playwright` + Python-owned smoke child усунули обидві проблеми. Старий webServer залишив child listener: перевірено PID/parent/command і зупинено лише власні PID 12180/30472. Новий smoke bounded readiness та finally terminate/wait пройшов повторно; сторонні процеси не завершувались.

#### Self-review і межі

AC, explicit strings, numeric bounds, Host/Origin, curated staging і notices перевірені. Мінімальний read-only health не має write endpoints або token/session; повна security/session модель належить DEV-07. Starlette попереджає про deprecated httpx TestClient adapter; тести проходять, зміна transport не потрібна для numeric spike. CI workflow підготовлено, але hosted/Linux CI не запускався й не позначений PASS. Dependency security audit: npm 0 vulnerabilities; повний Python vulnerability scan ще не виконано. Продукт не release-ready; жодних market calls/архівних імпортів/paid services/deployment. Наступна ready issue — DEV-02.
