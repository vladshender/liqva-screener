"""Build instructions/index.html: a made-up market, a real walk through the application, one file.

    .venv/Scripts/python scripts/build_instruction.py                  # everything, 1-2 minutes
    .venv/Scripts/python scripts/build_instruction.py --work DIR       # keep the data and pictures
    .venv/Scripts/python scripts/build_instruction.py --work DIR --page-only   # only the texts

The pictures come from build_instruction.mjs. The market is a random walk outside the repository; no
real data is read and 2026 is never made. The texts are below, and the build stops when a number or
a quoted name in them is not on the screen. See documents/07-Implementation/DOC-7D-01.md.
"""

import argparse
from html import escape
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]
OUTPUT = ROOT / "instructions/index.html"
PORT = 8765
LIMIT = 1024**2
# The first seed that gives trades in all three years. Do not look for a prettier result.
SEED = 1
SPREAD_POINTS = 8

LAUNCH = """$env:PYTHONPATH = 'backend'
$env:LIQVA_DATA_ROOT = 'D:\\liqva\\data'
$env:LIQVA_MT5_INBOX = 'D:\\liqva\\mt5'
.venv/Scripts/python -m liqva --open"""

# (title, picture or None, lead, texts to the numbers of the picture, closing remark).
# «…» quotes the screen literally and is checked, as is every number with R or %.
STEPS = [
    (
        "Що це і чого очікувати",
        "home",
        "Liqva бере торговий прийом (сетап) і показує, що він дав би на минулих роках. Це перевірка "
        "минулого, а не порада й не прогноз.",
        [
            "Тут вибираєте сетап і роки та запускаєте перевірку.",
            "Тут видно, що ви вже перевіряли.",
            "Тут додаєте історію цін.",
        ],
        "<b>Знімки з вигаданими даними, не справжній ринок.</b> Ціну рухав генератор випадкових "
        "чисел. Тому доброго результату тут і не має бути. Сетап «Зняття рівня сесії» — лише "
        "приклад. Бектесту з рахунком і правилами prop-фірм ще немає.",
    ),
    (
        "Запустити застосунок",
        "start",
        "Якщо для вас уже підготували файл <code>start.cmd</code>, двічі клацніть його. Якщо ні, "
        "відкрийте PowerShell у папці Liqva і вставте чотири рядки внизу. Папки в них замініть на свої.",
        [
            "Застосунок відкривається в браузері на цій сторінці.",
            "Даних спершу немає. Їх додаєте в розділі «Дані».",
            "Це повідомлення зникне, коли з’явиться історія.",
        ],
        "<pre>" + LAUNCH + "</pre>"
        "Перша папка — для завантаженої історії й результатів, друга — для файлів з MT5. Обидві мають "
        "бути поза папкою Liqva. Папку для MT5 створіть до запуску. <b>Зупинити:</b> натисніть Ctrl+C "
        "у вікні PowerShell. Якщо закрити лише вкладку, застосунок працює далі. Встановлення, один раз: файл <code>documents/RUNNING.md</code>.",
    ),
    (
        "Додати історію цін",
        "import",
        "Потрібні хвилинні бари: ціна за кожну хвилину. У MT5 відкрийте «Вигляд» → «Символи» → "
        "вкладку «Бари». Виберіть пару, M1 і один рік, натисніть «Запросити», а тоді «Експорт барів». "
        "Збережіть файл у папку для MT5 з кроку 2. <b>Назву файлу не змінюйте, інакше Liqva його не "
        "прийме.</b> Потім у Liqva відкрийте «Дані».",
        [
            "Сервер, з якого зроблено експорт. Його назва є в заголовку вікна MT5. У списку лише "
            "сервери, які застосунок знає.",
            "Нові файли вже позначено галочками. Якщо файла не видно, натисніть «Оновити список файлів».",
            "Натисніть «Імпортувати» й зачекайте.",
        ],
        "Файли за 2026 рік можна не додавати: його відкладено для фінальної перевірки.",
    ),
    (
        "Що вже завантажено",
        "loaded",
        "Після імпорту подивіться, які роки є.",
        [
            "Повні роки: є дані за весь рік.",
            "Неповні роки: частини даних бракує. Запускати їх можна. Якщо повних свічок менше 90%, "
            "застосунок сам зупиниться й скаже про це.",
            "Усі три файли додано. Той самий файл удруге нічого не зіпсує.",
        ],
        "Один рік — це мало. Що більше років, то менше важить випадок.",
    ),
    (
        "Вибрати сетап і ціль",
        "setup",
        "Поверніться до «Перевірка сетапів». Форму читайте згори вниз.",
        [
            "Сетап — правило, коли входити. Для прикладу взято «Зняття рівня сесії».",
            "Ціль — де забираємо прибуток. Почніть із «2R · відстань до стопа × 2».",
            "Перше речення каже, коли вхід. Long — купуємо й чекаємо росту.",
            "Друге — де стоп: ціна, на якій виходимо зі збитком.",
            "Третє — де ціль: удвічі далі від входу, ніж стоп.",
        ],
        "Змінили сетап чи ціль — прочитайте ці три речення ще раз.",
    ),
    (
        "Вибрати пару, години й роки",
        "years",
        "Решту полів для першого разу можна не чіпати.",
        [
            "Пара, яку ви завантажили.",
            "Напрям: Long — на ріст, Short — на падіння. Це дві окремі перевірки.",
            "Години, з яких беремо рівень. Місто — це годинник, а не сесія. 00:00–08:00 за часом "
            "Лондона — це ніч, а не лондонська сесія.",
            "Роки з ✓ увійдуть у перевірку. Візьміть усі, які є.",
            "Натисніть «Запустити».",
        ],
        "Таймфрейм — скільки часу в одній свічці. «Таймфрейм входу» 5 хв означає, що вхід шукаємо "
        "на п’ятихвилинних свічках.",
    ),
    (
        "Зачекати на розрахунок",
        "running",
        "Роки рахуються по черзі. Натискати нічого не треба: результат відкриється сам.",
        [
            "Який рік рахується зараз.",
            "Сторінку можна перезавантажити: хід відновиться. Якщо закрити вкладку, готовий "
            "результат буде в «Усі запуски».",
            "Передумали — скасуйте.",
        ],
        "Не зупиняйте сам застосунок у PowerShell, поки він рахує.",
    ),
    (
        "Прочитати дві відповіді",
        "result",
        "Спершу дві відповіді, потім усе інше.",
        [
            "R — ваш ризик в одній угоді: відстань від входу до стопа. Стоп — це −1R, ціль тут — +2R.",
            "Діапазон — де може лежати справжнє середнє. Увесь нижче нуля — «Ні». Увесь вище — «Так». "
            "Нуль усередині — «Не видно».",
            "Чи заробляє? Тут ні: у середньому −0,69R на угоду. Спред — різниця між ціною купівлі "
            "й продажу — уже враховано.",
            "Чи кращий за випадкові входи? Це входи навмання в ту саму годину доби з такими самими "
            "стопом і ціллю. Тут сетап гірший на 0,19R.",
        ],
        "Ринок тут випадковий, тож переваги немає ні в кого. Чому ж «Ні, гірший»? Приблизно одна "
        "перевірка з двадцяти показує різницю просто випадково. Так само випадково буває й «Так».",
    ),
    (
        "Подивитися, чого результат не враховує",
        "limits",
        "Нижче на тій самій сторінці — причини не вірити числу надто швидко.",
        [
            "Спред узято найменший за хвилину. Справжній більший.",
            "Комісії та прослизання в числі немає. Прослизання — коли угода відкрилася за гіршою "
            "ціною. З ними, якщо разом це 1 піпс, було б −1,32R. Піпс — 0,0001 ціни EURUSD.",
            "Скільки варіантів ви вже пробували. Що їх більше, то легше найкращому виграти випадково.",
            "Звідси йдемо далі: до угод.",
        ],
        "Якщо плюс зникає від одного піпса, вважайте, що плюса немає.",
    ),
    (
        "Знайти найгіршу угоду",
        "trades",
        "Натисніть «Відкрити угоди». Тут усі 270 угод цього запуску.",
        [
            "У полі «Порядок» виберіть «Від найгіршої».",
            "Натисніть на перший рядок: угода розгорнеться.",
            "Результат угоди в R після спреду. Найгірша тут −1,89R.",
        ],
        "Дивіться, щоб зрозуміти правило, а не щоб викинути погані угоди. Наступного разу ви не "
        "знатимете наперед, яка з них погана.",
    ),
    (
        "Розібрати угоду крок за кроком",
        "trade",
        "Стоп — це −1R. Чому ж тут більше?",
        [
            "Відповідь одним реченням: стоп був лише 0,9 піпса, а спред 0,8. Він забрав ще 0,89R.",
            "Рівень — найнижча ціна заданих годин.",
            "Ціна зайшла нижче рівня, і свічка закрилася назад вище. Це і є вхід.",
            "За 12 хвилин ціна торкнулася стопа.",
            "Де знайти цю свічку в MT5. Відкрийте там ту саму пару, таймфрейм і час.",
        ],
        "Час на цьому екрані — як у MT5, а не ваш місцевий. Угод з цього знімка у справжньому MT5 "
        "немає: ринок вигаданий. Свої перевірте, трьох-чотирьох досить.",
    ),
    (
        "Змінити одне й запустити знову",
        "change",
        "Натисніть «← До результату», а там «Змінити одне». Форма відкриється з тими самими "
        "налаштуваннями.",
        [
            "Змінюємо лише «Таймфрейм входу»: було 5 хв, стало 15 хв.",
            "Натисніть «Запустити».",
            "Застосунок рахує ваші спроби.",
        ],
        "Чому саме це? В угоді спред з’їв майже стільки, скільки сам стоп. На більших свічках стоп "
        "зазвичай ширший. Змінюйте одне за раз, інакше не зрозумієте, що саме подіяло.",
    ),
    (
        "Зрозуміти «Не видно»",
        "second",
        "Це результат другого запуску. Він теж втрачає, але друга відповідь інша.",
        [
            "Ця кнопка веде до порівняння. Вона знадобиться на наступному кроці.",
            "У середньому −0,44R на угоду. Це збиток, хоч і менший.",
            "Діапазон від −0,20R до +0,10R, нуль усередині.",
        ],
        "«Не видно» — це не “працює” і не “не працює”. Даних замало, щоб відрізнити сетап від "
        "випадку. Чесний висновок: “поки не знаю”.",
    ),
    (
        "Вибрати, з чим порівняти",
        "pick",
        "Лишайтеся на сторінці другого запуску.",
        [
            "Натисніть «Порівняти з іншим запуском».",
            "Знайдіть перший запуск і натисніть «Порівняти →».",
        ],
        "Порівнювати можна запуски з тими самими парою, напрямом і роками. Long зі Short не "
        "порівняти.",
    ),
    (
        "Чи стало краще?",
        "compare",
        "«Було» — перший запуск, «Стало» — другий.",
        [
            "Що ви змінили. Тут два рядки, хоч поле було одне: у цьому сетапі таймфрейм спільний.",
            "Стало краще на 0,24R, і весь діапазон вище нуля.",
            "Але новий варіант усе одно втрачає. Краще — ще не означає добре.",
            "Перевага над випадковими входами не змінилася настільки, щоб це було видно.",
        ],
        "Висновок: збиток став меншим, а користі від самого сетапу не видно. Далі варто брати інший "
        "сетап, а не крутити цей, доки число стане гарним.",
    ),
    (
        "Переглянути всі запуски",
        "runs",
        "У меню відкрийте «Перевірка сетапів» і праворуч натисніть «Усі запуски →». Тут усе, що ви "
        "рахували.",
        [
            "Скільки варіантів перевірено разом.",
            "Розгорніть «За сетапами»: приблизно 1 перевірка з 20 показує різницю випадково.",
            "Фільтри за сетапом і парою.",
            "Коротка відповідь на перше питання. Натисніть на назву сетапу — відкриється результат.",
        ],
        "Не шукайте тут найбільше число. З двадцяти спроб найкраща часто просто щаслива. Вибирайте "
        "сетап до запуску, а не після.",
    ),
    (
        "Віддати звіт агентові",
        "report",
        "Звіт — це файл з усіма числами й правилами запуску. З ним агент аналізує результат, а не "
        "здогадується.",
        [
            "Відкрийте результат і внизу розгорніть «Параметри, звіт для агента й технічні деталі».",
            "Натисніть «Зберегти звіт». Файл буде в завантаженнях браузера.",
        ],
        "Додайте файл у чат і спитайте просто: “Що тут слабке?” або “Чому він втрачає?”. "
        "Новий сетап теж опишіть агентові словами: код напише він.",
    ),
    ("Словник", None, "Слова, які трапляються на екранах.", [], None),
    ("П’ять частих помилок", None, "Перечитайте перед тим, як робити висновок.", [], None),
]

WORDS = [
    ("R", "Ризик в одній угоді: відстань від входу до стопа. +2R — заробили два ризики."),
    ("Діапазон", "Де може лежати справжнє середнє. Він про середнє, а не про одну угоду."),
    ("Випадкові входи", "Входи навмання в ту саму годину, з тими самими стопом і ціллю."),
    ("Спред, Bid і Ask", "Bid — ціна продажу, Ask — ціна купівлі. Спред — різниця між ними."),
    ("Піпс", "Крок ціни. Для EURUSD це 0,0001, для пар з єною — 0,01."),
    ("Прослизання", "Угода відкрилася або закрилася за гіршою ціною, ніж чекали."),
    ("Swing", "Недавня вершина або низина на графіку, від якої ціна розвернулася."),
    ("Зняття рівня", "Ціна ненадовго заходить за рівень і повертається назад."),
    ("FVG", "Розрив між трьома свічками: ціна пройшла це місце надто швидко."),
    (
        "Таймфрейм сетапу і входу",
        "На свічках першого шукаємо фігуру, на свічках другого — момент входу.",
    ),
    (
        "Випадок, вхід, угода",
        "Випадок — сетап почав складатися. Вхід — усі умови виконано. Угода — її справді можна "
        "відкрити. Тут із 778 випадків вийшло 270 угод.",
    ),
    ("Long і Short", "Long — заробіток на рості ціни, Short — на падінні."),
]

MISTAKES = [
    (
        "“Не видно — отже, не працює”",
        "Ні. Даних замало, щоб сказати. Так само це не означає, що сетап працює.",
    ),
    (
        "“Кращий — отже, заробляє”",
        "Ні. У нашому прикладі стало краще на 0,24R, а сетап і далі втрачає 0,44R на угоду. "
        "Кращий за випадкові входи теж може бути збитковим.",
    ),
    (
        "“Спробую двадцять варіантів і візьму найкращий”",
        "Приблизно один із двадцяти виграє випадково. Найкращий із двадцяти, найімовірніше, просто щасливий.",
    ),
    (
        "“Угод п’ять, зате середнє чудове”",
        "На кількох угодах велике число нічого не доводить. Дивіться на кількість угод і діапазон.",
    ),
    (
        "“Витрати — дрібниця”",
        "Один піпс перетворив −0,69R на −1,32R. Так само він може з’їсти невеликий плюс.",
    ),
]


def make_market(folder: Path) -> None:
    """One MT5 file a year, by the generator of the tests, with a constant spread added."""
    from liqva.domain.v2 import TimeRange
    from tests.integration.short_years import walk
    from tests.unit.test_fx_m1 import EURUSD, us

    folder.mkdir(parents=True)
    period = TimeRange(us(2023, 1, 1), us(2026, 1, 1))
    header, *rows = walk(EURUSD, period, SEED).decode().split("\r\n")[:-1]

    def moment(row: str) -> str:
        return re.sub(r"\D", "", row[:16])

    for year in ("2023", "2024", "2025"):
        part = [f"{row[:-1]}{SPREAD_POINTS}" for row in rows if row.startswith(year)]
        name = f"EURUSD_M1_{moment(part[0])}_{moment(part[-1])}.csv"
        (folder / name).write_bytes(("\r\n".join([header, *part]) + "\r\n").encode())


def serve() -> None:
    import uvicorn

    from liqva.api import create_app

    app = create_app(startup_token=os.environ["LIQVA_INSTRUCTION_TOKEN"])
    uvicorn.run(app, host="127.0.0.1", port=PORT, access_log=False, log_level="warning")


def answers() -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", PORT)) == 0


def take_pictures(work: Path) -> None:
    if answers():
        raise SystemExit(f"Port {PORT} is busy: another Liqva is running. Nothing was started.")
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise SystemExit("Build the frontend first: npm.cmd --prefix frontend run build")
    if (work / "data").exists():
        raise SystemExit("The work folder already has a walk in it: give a new one or --page-only")
    make_market(work / "mt5")
    token = secrets.token_urlsafe(32)
    clean = {key: value for key, value in os.environ.items() if not key.startswith("LIQVA_")}
    env = {
        **clean,
        "LIQVA_DATA_ROOT": str(work / "data"),
        "LIQVA_MT5_INBOX": str(work / "mt5"),
        "LIQVA_INSTRUCTION_TOKEN": token,
        "PYTHONPATH": str(ROOT / "backend"),
    }
    server = subprocess.Popen(
        [sys.executable, __file__, "--serve"], cwd=ROOT, env=env, stdout=subprocess.DEVNULL
    )
    try:
        deadline = time.monotonic() + 30
        while not answers():
            if server.poll() is not None or time.monotonic() > deadline:
                raise SystemExit("The application did not start")
            time.sleep(0.2)
        # The address has the token in it, so it goes by the environment and not by the command.
        url = f"http://127.0.0.1:{PORT}/bootstrap#token={token}"
        walk = subprocess.run(
            [
                "node",
                str(ROOT / "scripts/build_instruction.mjs"),
                str(ROOT),
                str(work / "shots.json"),
            ],
            cwd=ROOT,
            env={**clean, "LIQVA_INSTRUCTION_URL": url},
        )
        if walk.returncode:
            raise SystemExit("The walk through the application stopped, see the message above")
    finally:
        server.terminate()
        server.wait(20)


def plain(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00a0", " "))


def check_texts(shots: dict) -> None:
    """Every quoted name and every number in R or % is really on the screen."""
    # The help about the export from MT5 is shown only while the folder is empty: read its source.
    help_text = (ROOT / "frontend/src/features/import/Mt5Import.tsx").read_text(encoding="utf-8")
    screens = plain(" ".join([*(shot["text"] for shot in shots.values()), help_text]))
    missing = []
    for title, shot, lead, marks, end in STEPS:
        if shot and len(marks) != len(shots[shot]["marks"]):
            missing.append(f"{title}: {len(marks)} texts, {len(shots[shot]['marks'])} numbers")
        words = plain(" ".join([title, lead, *marks, end or ""]))
        own = plain(shots[shot]["text"]) if shot else screens
        missing += [f"{title}: «{q}»" for q in re.findall("«([^»]+)»", words) if q not in screens]
        missing += [f"{title}: {n}" for n in re.findall(r"[−+]?\d+(?:,\d+)?(?:R|%)", words)
                    if n not in own and n != "90%"]  # fmt: skip
    for title, text in WORDS + MISTAKES:
        found = re.findall(r"[−+]?\d+,\d+R|\d{3} \w{4}", text)
        missing += [f"{title}: {n}" for n in found if n not in screens]
    if missing:
        raise SystemExit("Not on the screen:\n" + "\n".join(missing))


def step_html(number: int, step: tuple, shots: dict) -> str:
    title, shot, lead, marks, end = step
    head = f'<h2 tabindex="-1">{title}</h2><p class="lead">{lead}</p>'
    if shot is None:
        items = WORDS if title == "Словник" else MISTAKES
        kind = "words" if items is WORDS else "mistakes"
        body = "".join(f"<div><dt>{name}</dt><dd>{text}</dd></div>" for name, text in items)
        return f'<section id="step-{number}" hidden>{head}<dl class="{kind}">{body}</dl></section>'
    picture = shots[shot]
    dots = "".join(
        f'<i style="left:{x}%;top:{y}%">{n}</i>' for n, (x, y) in enumerate(picture["marks"], 1)
    )
    w, h = picture["width"], picture["height"]
    notes = "".join(f"<li>{text}</li>" for text in marks)
    return (
        f'<section id="step-{number}" hidden>{head}<div class="stage">'
        f'<button class="shot" style="--w:{w};--h:{h}" aria-label="Збільшити знімок">'
        f'<img src="{picture["image"]}" width="{w}" height="{h}" alt="{escape(picture["alt"])}">'
        f'{dots}</button><div class="notes"><ol>{notes}</ol><div class="end">{end}</div></div>'
        "</div></section>"
    )


def build_page(work: Path) -> None:
    shots = json.loads((work / "shots.json").read_text(encoding="utf-8"))
    check_texts(shots)
    links = "".join(f'<li><a href="#{n}">{s[0]}</a></li>' for n, s in enumerate(STEPS, 1))
    sections = "\n".join(step_html(n, step, shots) for n, step in enumerate(STEPS, 1))
    page = PAGE.replace("@LINKS@", links).replace("@STEPS@", sections)
    size = len(page.encode())
    # The hygiene check reads the whole history, so a file that is too large must never be written.
    if size >= LIMIT:
        raise SystemExit(f"The page is {size} bytes, the limit is {LIMIT}. Lower QUALITY or SCALE.")
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(page, encoding="utf-8", newline="\n")
    print(f"{OUTPUT.relative_to(ROOT)}: {size / 1024:.0f} KiB, {len(STEPS)} steps")


PAGE = """<!doctype html>
<html lang="uk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Як користуватися Liqva</title>
<link rel="icon" href="data:,">
<style>
:root { --bg: #f5f7f6; --surface: #fff; --text: #182f35; --muted: #526a70; --border: #d2dfdf;
  --raised: #ecf2f1; --accent: #17666b; --active: #e4f1ef; --mark: #b3401a;
  color: var(--text); background: var(--bg); color-scheme: light;
  font: 16px/1.5 'Segoe UI', system-ui, sans-serif; }
* { box-sizing: border-box; }
body { margin: 0; display: grid; grid-template-columns: 236px minmax(0, 1fr); min-height: 100vh; }
nav { position: sticky; top: 0; height: 100vh; overflow-y: auto; padding: 20px 12px;
  background: var(--surface); border-right: 1px solid var(--border); }
nav b { display: block; padding: 0 10px 12px; font-size: 18px; }
nav ol { list-style: none; margin: 0; padding: 0; counter-reset: step; }
nav a { display: flex; gap: 8px; padding: 6px 10px; border-left: 3px solid transparent;
  border-radius: 8px; color: var(--text); text-decoration: none; font-size: 14px; line-height: 1.35; }
nav a::before { counter-increment: step; content: counter(step); min-width: 18px; color: var(--muted); }
nav a:hover { background: var(--raised); }
nav a[aria-current] { background: var(--active); border-color: var(--accent); color: var(--accent);
  font-weight: 650; }
main { display: flex; flex-direction: column; min-width: 0; padding: 20px 28px 0; }
section { flex: 1; }
h2 { margin: 0; font-size: 28px; line-height: 1.2; letter-spacing: -.03em; }
h2:focus { outline: none; }
.lead { margin: 6px 0 16px; max-width: 78ch; }
.stage { display: grid; grid-template-columns: minmax(0, 1fr) 316px; gap: 24px; align-items: start; }
.shot { position: relative; display: block; justify-self: center; padding: 0; cursor: zoom-in;
  width: min(100%, calc(var(--w) * 1px), calc((100vh - 230px) * var(--w) / var(--h)));
  min-width: min(100%, 560px); border: 1px solid var(--border); border-radius: 12px;
  background: var(--bg); box-shadow: 0 6px 22px #182f3518; }
.shot img { display: block; width: 100%; height: auto; border-radius: 11px; }
.shot i, .notes li::before { display: grid; place-items: center; width: 24px; height: 24px;
  border-radius: 50%; background: var(--mark); color: #fff; font: 700 14px/1 'Segoe UI', sans-serif; }
.shot i { position: absolute; transform: translate(-50%, -50%); box-shadow: 0 0 0 2px #fff; }
.notes ol { list-style: none; margin: 0; padding: 0; counter-reset: note; }
.notes li { position: relative; padding-left: 34px; margin-bottom: 12px; }
.notes li::before { counter-increment: note; content: counter(note); position: absolute; left: 0; top: 0; }
.end { padding: 12px 14px; border-radius: 10px; background: var(--raised); font-size: 15px; }
code, pre { font-family: Consolas, monospace; font-size: 13px; }
pre { margin: 0 0 10px; padding: 10px; overflow-x: auto; background: var(--surface);
  border: 1px solid var(--border); border-radius: 8px; white-space: pre-wrap; overflow-wrap: anywhere; }
dl { margin: 0; display: grid; gap: 12px; max-width: 1080px; }
.words { grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); }
dl > div { padding: 12px 16px; background: var(--surface); border: 1px solid var(--border);
  border-radius: 12px; }
dt { font-weight: 650; } dd { margin: 2px 0 0; }
.mistakes { counter-reset: mistake; max-width: 820px; }
footer { position: sticky; bottom: 0; display: flex; align-items: center; justify-content: center;
  gap: 20px; margin: 16px -28px 0; padding: 10px 28px; background: var(--bg);
  border-top: 1px solid var(--border); }
footer button { min-width: 120px; padding: 9px 18px; font: inherit; font-weight: 600; cursor: pointer;
  border: 1px solid var(--accent); border-radius: 8px; background: var(--surface); color: var(--accent); }
footer button#next { background: var(--accent); color: #fff; }
footer button:disabled { opacity: .4; cursor: default; }
footer span { min-width: 70px; text-align: center; }
:focus-visible { outline: 3px solid #7fb9b5; outline-offset: 2px; }
dialog { width: 100vw; height: 100vh; max-width: none; max-height: none; padding: 20px; border: 0;
  background: #182f35e6; overflow: auto; cursor: zoom-out; }
dialog .shot { width: min(100%, calc(var(--w) * 1.5px)); margin: 0 auto; cursor: zoom-out; }
@media (max-width: 1100px) {
  body { grid-template-columns: 184px minmax(0, 1fr); }
  nav { padding: 16px 6px; } nav a { font-size: 13px; padding: 5px 7px; }
  main { padding-inline: 18px; } footer { margin-inline: -18px; }
  .stage { grid-template-columns: minmax(0, 1fr); }
  .shot { width: min(100%, calc(var(--w) * 1px)); }
}
</style>
</head>
<body>
<nav aria-label="Зміст"><b>Як користуватися Liqva</b><ol>@LINKS@</ol></nav>
<main>
@STEPS@
<footer><button id="back" type="button">Назад</button><span id="count" aria-live="polite"></span>
<button id="next" type="button">Далі</button></footer>
</main>
<dialog aria-label="Збільшений знімок"></dialog>
<script>
const steps = [...document.querySelectorAll('section')], links = [...document.querySelectorAll('nav a')];
const back = document.getElementById('back'), next = document.getElementById('next');
const zoom = document.querySelector('dialog');
let now = 0;
function show(focus) {
  const asked = Number(location.hash.slice(1));
  now = Number.isInteger(asked) && asked >= 1 && asked <= steps.length ? asked : 1;
  if (zoom.open) zoom.close();
  steps.forEach((step, i) => { step.hidden = i !== now - 1; });
  links.forEach((link, i) => {
    if (i === now - 1) { link.setAttribute('aria-current', 'step'); link.scrollIntoView({block: 'nearest'}); }
    else link.removeAttribute('aria-current');
  });
  document.getElementById('count').textContent = `${now} з ${steps.length}`;
  back.disabled = now === 1;
  next.disabled = now === steps.length;
  scrollTo(0, 0);
  if (focus) steps[now - 1].querySelector('h2').focus({preventScroll: true});
}
const go = step => { if (step >= 1 && step <= steps.length) { location.hash = step; show(true); } };
back.onclick = () => go(now - 1);
next.onclick = () => go(now + 1);
addEventListener('hashchange', () => { if (location.hash.slice(1) !== String(now)) show(true); });
addEventListener('keydown', event => {
  if (zoom.open || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.key === 'ArrowRight') go(now + 1);
  if (event.key === 'ArrowLeft') go(now - 1);
});
document.querySelectorAll('section .shot').forEach(shot => {
  shot.onclick = () => {
    const copy = shot.cloneNode(true);
    copy.setAttribute('aria-label', 'Закрити');
    zoom.replaceChildren(copy);
    zoom.showModal();
  };
});
zoom.onclick = () => zoom.close();
show(false);
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, help="New folder outside the repository, kept after")
    parser.add_argument("--page-only", action="store_true", help="Use the pictures of --work")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        serve()
    elif args.work is None:
        if args.page_only:
            parser.error("--page-only needs --work")
        with tempfile.TemporaryDirectory(prefix="liqva-instruction-") as folder:
            take_pictures(Path(folder))
            build_page(Path(folder))
    else:
        work = args.work.resolve()
        if work.is_relative_to(ROOT):
            parser.error("--work must be outside the repository: it holds CSV files and a database")
        if not args.page_only:
            work.mkdir(parents=True, exist_ok=True)
            take_pictures(work)
        build_page(work)


if __name__ == "__main__":
    main()
