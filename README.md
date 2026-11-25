#### Liqva Screener — локальна розробка

Windows x64: Python 3.13 і Node 24 LTS. Лише offline historical research; не live, не trading advice. Runtime і research originals не входять у Git.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install --only-binary=:all: -r requirements.lock
npm.cmd ci --prefix frontend
Set-Location frontend
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD/../.cache/ms-playwright"
npx.cmd playwright install chromium
Set-Location ..
.venv/Scripts/python scripts/check.py
```

Для локального перегляду після build: `.venv/Scripts/python -m uvicorn liqva.api:app --app-dir backend --host 127.0.0.1 --port 8765 --no-access-log`, відкрити `http://127.0.0.1:8765`. Зупинка Ctrl+C. Host і Origin прив'язані до цієї адреси. Порт має бути вільний. Health означає працездатність процесу, не кваліфікацію даних. Backend не має market network adapters.

Lockfiles: `requirements.lock` (всі Python transitive versions), `frontend/package-lock.json` (npm versions/integrity). `requirements.in` та `pyproject.toml` фіксують прямі залежності. `scripts/check.py` пише receipt команд/stdout; `scripts/notices.py` збирає встановлені notices. Див. [NOTICE](NOTICE.md).
