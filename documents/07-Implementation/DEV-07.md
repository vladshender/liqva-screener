#### DEV-07 — Versioned API/security, 26.11.2026

Branch `feat/dev-07-versioned-api`, parent DEV-05 `098048a` + checkpoint correction `281fbce`. Implementation SHA: `git log --grep='complete DEV-07'`. Локальний self-review, без remote/PR/merge.

M1 routes лише health, bootstrap/session/logout, source-files/imports/jobs/cancel, series/bars, diagnostics. Strict request DTO, exact string decimals/counts/us; typed sanitized errors. Import reservation Idempotency-Key/body, one daily source/job, metadata responsive при heavy import. Bars query validates calendar/alignment/TF/range31d/limit5000, pinned immutable revision, signed process-local endpoint/filter/limit/config/mask cursors. Pagination не reset CVD. E1 not_enabled; configs і майбутні write routes відсутні.

Exact Host/Origin, mandatory mutation Origin/JSON, one-use bootstrap5min, HttpOnly SameSite Strict cookie12h, CSRF, logout/restart invalidation; no wildcard CORS. Request body bounded1MiB включно chunked, unknown fields/query rejected. CSP/frame-ancestors, no-referrer/no-store/nosniff. Diagnostic output без paths/raw errors/tokens. Thread query adapter monitors disconnect; QueryControl interrupt і deadline30s, heavy slot/connection утримуються до native close. Мінімальний interactive `python -m liqva` entry point не пише token у файли/logs; production launcher/restore залишається DEV-13.

#### Докази й self-review

`.venv\Scripts\python scripts/check.py --receipt documents/07-Implementation/dev-07-checks.json` — **48 pytest PASS**, Ruff lint/format, strict mypy, pip check, tsc/Vite build, Vitest та browser foundation smoke. [Commands/stdout](dev-07-checks.json), [actual OpenAPI](dev-07-openapi.json), [actual exact JSON](dev-07-sample-bars.json). API tests охоплюють hostile origins/Host, token missing/reuse/expiry, CSRF missing/logout, no debug routes, unknown body/query/path/SQL/URL, oversized/chunked body, pagination, bad TF/time/limit, tampered/mismatched/restarted cursor, unavailable revision410, busy429/Retry-After, responsive metadata, running native cancellation із delayed worker cleanup.

Self-review: AC/security/numeric semantics/source containment/revision pinning; request errors не повертають raw Pydantic inputs. DATA/API уточнення записане в чинному контракті. Виправлено UTF-8 checkpoint і реальні SHA DEV-04/05 окремим documentation commit.

Обмеження: trusted local single-user/single-process research, не remote authentication. Starlette показує deprecation warning щодо testclient/httpx; installed lock збережено, checks PASS. Full-day performance й release gates відкриті. Наступна дія DEV-08 і зупинка для незалежного Technical Review.
