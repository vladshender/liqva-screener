#### Private GitHub setup — 26.11.2026

PO авторизував private repository, origin та перший push; public/deployment заборонені. Identity `vladshender` підтверджено GitHub connector і чинним gh поза sandbox; credentials не виводились. Створено порожній private https://github.com/vladshender/liqva-screener без README/LICENSE/gitignore, ownership/private/empty перевірено до push. Default branch main. Accepted baseline3fcf592: focused independent16 regression PASS за повідомленням PO; Windows export69 pytest/18 Vitest/4 Playwright PASS у попередньому receipt. Ручний PO smoke відкладений.

Локальний branch chore/github-setup створено від3fcf592; remote main створено explicit HEAD:refs/heads/main push. Локальний main залишився c891f479bdbe71bd9e75aca3e3802852b6f24f7c; решту локальних refs/history збережено. Force/mirror/all-refs push не використовувалися. Setup commits49f4194/0cb1b09/8bdd244/2d4ee6a/03c2009/d903911, фінальний documentation commit знаходиться через git log --grep='record private GitHub'. Origin https://github.com/vladshender/liqva-screener.git.

##### Publication preflight

Actual root app, HEAD3fcf592, working tree чисте, remotes відсутні до setup. Existing history/index hygiene PASS:265 tracked files,210 portable links,16 ignore probes, prohibited runtime/research/datasets/backups/key paths і high-confidence secrets не знайдені. Перед publication окремо прочитано обидва історичні UTF-16 blobs fresh-npm-install.log та fresh-python-install.log з e4f730d. Вміст: dependency installation/version/update notices та local toolchain path; credentials/token/password/private key не знайдені. Logs залишилися лише історією, не відновлювалися у HEAD. Висновок обмежений виконаним review/scan, не універсальна гарантія відсутності секретів. Research поза app не додавався.

##### CI та validation

Оновлено один існуючий checks.yml: Python3.13.17/Node24.22.3, locked pip/npm ci; permissions contents:read; fail-fast:false та timeout15min. Windows запускає чинний scripts/check.py повністю, included actual loopback+Playwright; pinned browser install через frontend npx --no-install. Linux --portable пропускає тільки platform launcher/browser smoke, виконує pip/Ruff/format/mypy/pytest/tsc/build/Vitest. Deterministic tiny fixtures, без research/market API/нових сервісів. Dependency locks не змінювалися.

CI знайшов Windows-only mypy guards на Linux: еквівалентний sys.platform замість os.name. Наступний run виявив cancellation race: native interrupt міг спрацювати до commit cancel_requested. Мінімальний fix2d4ee6a виконує db.commit перед interrupt під тим самим native gate; тест не виключався. Superseded runs45863695107/45864124107/45864206124 скасовано після отримання діагностики. Ця точкова зміна після прийнятого3fcf592 не має окремого independent review.

Локально Ruff/format, mypy Windows і --platform linux PASS; cancellation/native-slot2 tests PASS. Dispatch-only mock (не виконання pipeline): default8 commands, portable7, пропущено тільки smoke. Попередній full local pipeline не повторювався без причини.

Run45864512206: Linux portable PASS; Windows69pytest/18Vitest/4Playwright PASS, але whole job FAIL на cleanup writer.lock. Harness03c2009 використовує EOF/stdin shutdown Uvicorn до process wait і scratch cleanup, без нових endpoints. Локальний actual-loopback smoke/owned-child cleanup і Ruff/format PASS.

Run45865153726: Linux PASS; Windows backend/type/build/Vitest PASS, browser pan/zoom timeout, cleanup fix працює. UTF-8 decode failure у harness приховував stdout. d903911 додає явний UTF-8 CI env та завершення wheel gesture перед drag з незміненим sync assertion/tolerance.

Фінальний code CI: https://github.com/vladshender/liqva-screener/actions/runs/45865672038 наd903911. **SUCCESS, обидва jobs завершені. Windows69pytest/18Vitest/4Playwright, Linux69pytest/18Vitest; pip/Ruff/format/mypy/tsc/build PASS. Windows actual loopback і graceful child cleanup PASS.** [Windows receipt](github-setup/windows-checks.json), [Linux receipt](github-setup/ubuntu-checks.json).

##### Наступна дія та межі

Далі Penpot за окремим launch; після GitHub setup STOP. Ручний PO smoke відкладений; performance/RSS/full-day reconciliation, backup/restore, utility та A/B release gates відкриті. M1 не є завершеним релізом Historical Trade Lab. Public visibility, deployment, DEV-06/09+, redesign та market API не виконувалися. Фінальний doc-only commit використовує skip ci, оскільки executable source/locks/workflow не змінюються після перевіреного code SHA.
