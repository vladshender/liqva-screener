"""The report of a saved run against a plain recount of its journals, for every kind of run."""

from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import gzip
import hashlib
import json
import re
import shutil
from statistics import median, quantiles

from fastapi.testclient import TestClient
import pytest

from liqva import hypothesis_history as history, hypothesis_run
from liqva.api import ORIGIN, create_app
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_report import code, file_name, points, run_report, share, text
from liqva.hypothesis_years import compute_any
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store, StorageError
from liqva.study_worker import encoded
from tests.integration import long_market, test_calendar_setups as calendar
from tests.integration.long_market import END, FVG, SWEEP
from tests.integration.test_api import TOKEN, login
from tests.integration.test_long_life import PATIENT, SWINGS, YEARS
from tests.unit.long_life_reference import DAY, MONTH, WEEK
from tests.unit.test_fx_m1 import us

BASE = "/api/v2/research/hypotheses"
FVG1, SWEEP1 = (name.replace("-v2", "-v1") for name in (FVG, SWEEP))
ORDINARY = (us(2024, 12, 19), END)
LOOSE = {**SWINGS, "wick_denominator": 50}
RUNS = {
    "fvg-long": (3600, 300, *ORDINARY, {"setup": FVG, "parameters": PATIENT[FVG]}),
    "sweep-short": (300, 300, *ORDINARY, {"setup": SWEEP, "direction": "short"}),
    "old-fvg-short": (300, 300, us(2024, 12, 30), END, {"direction": "short", "parameters": LOOSE}),
    "old-sweep-long": (900, 300, us(2024, 12, 30), END, {"setup": SWEEP1}),
    # Neighbouring years: cases of December enter in January.
    "years-fvg": (
        3600,
        300,
        *ORDINARY,
        {"setup": FVG, "parameters": PATIENT[FVG], "direction": "short", "years": 1},
    ),
    "years-sweep": (
        3600,
        300,
        *ORDINARY,
        {"setup": SWEEP, "parameters": PATIENT[SWEEP], "years": 1},
    ),
    # An hour with no formation at all, and one whose cases do not enter.
    "nothing": (
        300,
        300,
        us(2025, 1, 14, 3),
        us(2025, 1, 14, 4),
        {"setup": SWEEP1, "parameters": {"swing_left": 32, "swing_right": 32}},
    ),
    "no-entries": (
        300,
        300,
        us(2025, 1, 14, 9),
        us(2025, 1, 14, 13),
        {"setup": SWEEP1, "parameters": {"sweep_bars": 1, "reclaim_bars": 1}},
    ),
}

MONTHS = us(2024, 11, 3, 22), us(2025, 5, 9, 21)
WINTER = us(2024, 10, 6), us(2025, 4, 11, 21)
PIERCED = {**SWINGS, "wick_denominator": 50}
# Days, weeks and months on eight synthetic months; the years are the three cut in that test.
LARGE = {
    "day-fvg": (DAY, 300, *WINTER, {"setup": FVG, "parameters": PIERCED}),
    "day-sweep-years": (
        DAY,
        300,
        *WINTER,
        {
            "setup": SWEEP,
            "direction": "short",
            "parameters": {**SWINGS, "sweep_bars": 40},
            "years": 1,
        },
    ),
    "week-fvg": (
        WEEK,
        300,
        *WINTER,
        {"setup": FVG, "direction": "short", "parameters": {**PIERCED, "target_bars": 2000}},
    ),
    "week-sweep": (
        WEEK,
        300,
        *WINTER,
        {"setup": SWEEP, "direction": "short", "parameters": SWINGS},
    ),
    # The return of this case ends in less than an entry candle of five minutes.
    "month-fvg": (
        MONTH,
        60,
        us(2025, 1, 5),
        us(2025, 2, 28, 22),
        {"setup": FVG, "parameters": PIERCED},
    ),
    "month-sweep": (MONTH, 900, *MONTHS, {"setup": SWEEP, "parameters": SWINGS}),
}


def save(store, value, journals):
    """Publish a run as the application does, from its result and the lines of its journals."""
    with store.db() as db:
        number = db.execute("SELECT count(*) FROM hypothesis_runs").fetchone()[0] + 1
    identifier = f"{number:08x}-0000-4000-8000-000000000000"
    stage = store.root / "hypotheses" / (".stage-" + identifier)
    stage.mkdir(parents=True)
    history.put(stage / "request.json", encoded(value["request"]))
    history.put(stage / "source.json", b"{}")
    for file, lines in journals.items():
        history.put(stage / file, gzip.compress(lines, mtime=0) if ".gz" in file else lines)
    history.put(stage / "result.json", encoded(value))
    sha = history.publish(stage, identifier)
    with store.db() as db:
        db.execute("INSERT INTO hypothesis_runs VALUES(?,?,?)", (identifier, sha, number))
    return identifier


def saved(store, identifier):
    """The result and the uncompressed journals of a run."""
    directory = store.root / "hypotheses" / identifier
    value = json.loads((directory / "result.json").read_bytes())
    journals = {
        path.name: gzip.decompress(path.read_bytes()) if ".gz" in path.name else path.read_bytes()
        for path in sorted(directory.glob("events*"))
    }
    return value, journals


@pytest.fixture(scope="module")
def scene(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("report")
    (tmp / "large").mkdir()
    whole = long_market.export(
        TimeRange(calendar.START, calendar.END), 3, calendar.missing(), drift=calendar.tide
    )
    parts = (calendar.START, calendar.HOLE.start_us), (calendar.HOLE.end_us, calendar.END)
    files = [calendar.part(whole.split(b"\r\n"), *edges) for edges in parts]
    markets = [
        (RUNS, YEARS, long_market.store(tmp, *long_market.two_files())),
        (LARGE, calendar.YEARS, long_market.store(tmp / "large", *files)),
    ]
    store = Store(tmp / "owner")
    jobs, runs = HypothesisJobs(store), {}
    with pytest.MonkeyPatch.context() as patch:
        described = [(*row, *market) for table, *market in markets for row in table.items()]
        for name, (zone, entry, start, end, changes), years, market in described:
            patch.setattr(hypothesis_run, "year_range", years.__getitem__)
            if "years" in changes:
                chosen = [year for year in years if years is not YEARS or year in (2024, 2025)]
                changes = {**changes, "years": chosen}
                start, end = years[chosen[0]].start_us, years[chosen[-1]].end_us
            req = long_market.request(market, zone, entry, start, end, **changes)
            out = tmp / name
            out.mkdir()
            value = json.loads(encoded(compute_any(market, req, out)))
            journals = {
                p.name: gzip.decompress(p.read_bytes()) if ".gz" in p.name else p.read_bytes()
                for p in out.glob("events*")
            }
            runs[name] = save(store, value, journals)
    for *_, market in markets:
        shutil.rmtree(market)  # From here on there are no prices to read.
    try:
        yield jobs, runs
    finally:
        jobs.close()
        store.close()


def section(markdown, title):
    [body] = re.findall(rf"^## \d+\. {title}\n(.*?)(?=^## |\Z)", markdown, re.M | re.S)
    return body


def tables(body):
    """Every table of a section as its header and rows of cells."""
    found, current = [], None
    for line in body.splitlines():
        if not line.startswith("|"):
            current = None
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        if current is None:
            current = (cells, [])
            found.append(current)
        elif set(line) != set("| -"):
            current[1].append(cells)
    for head, rows in found:
        assert all(len(row) == len(head) for row in rows)
    return found


def slice_table(markdown, title):
    body = section(markdown, "Розрізи входів")
    [part] = re.findall(rf"^### {title}\n(.*?)(?=^### |\Z)", body, re.M | re.S)
    [(head, rows)] = tables(part)
    return head, rows


def number(cell):
    return Decimal(cell.replace("−", "-").replace(",", "."))


def recount(value, journals):
    """Entries straight from the lines: no code of the application, one entry for each case."""
    long, cases = value["request"]["direction"] == "long", {}
    for lines in journals.values():
        told = {}
        for line in lines.splitlines():
            event = json.loads(line)
            told.setdefault(event["candidate"], []).append(event)
        cases.update(told)  # The later year tells the whole path of a case that crossed.
    rows = []
    for events in cases.values():
        states = [event["state"] for event in events]
        if "tracking" not in states:
            continue
        at = states.index("tracking")
        entry, close = events[at], Decimal(events[at]["inputs"][0]["prices"]["close"])
        zone = events[0]["zone"]
        stop = entry["stop"] if "stop" in entry else zone["lower" if long else "upper"]
        target, stop = Decimal(entry["target"]["price"]) - close, close - Decimal(stop)
        start = datetime.fromtimestamp(int(entry["event_time_us"]) // 10**6, timezone.utc)
        ended = states[at + 1] if at + 1 < len(states) else "censored"
        rows.append((start, target if long else -target, stop if long else -stop, ended))
    return rows


def expected_cells(rows):
    """The columns after the name of a group, for five-digit prices."""
    ends = Counter(ended for *_, ended in rows)
    stops = [stop for _, _, stop, _ in rows if stop > 0]
    ratios = [Fraction(target) / Fraction(stop) for _, target, stop, _ in rows if stop > 0]
    stop, ratio = (median(stops), median(ratios)) if stops else (None, None)
    return [
        str(len(rows)),
        str(ends["reached"]),
        share(ends["reached"], len(rows)),
        str(ends["invalidated"]),
        str(len(rows) - ends["reached"] - ends["invalidated"]),
        stop,
        None if stop is None else stop * 10_000,
        None if ratio is None else round(ratio, 4),
        "мало" if len(rows) < 30 else "",
    ]


def same(cells, expected):
    assert len(cells) == len(expected)
    for cell, wanted in zip(cells, expected, strict=True):
        if wanted is None:
            assert cell == "—"
        elif isinstance(wanted, str):
            assert cell == wanted
        else:
            assert abs(Fraction(number(cell)) - Fraction(wanted)) <= Fraction(1, 200_000), cell


GROUPS = {
    "За годиною UTC": lambda row: f"{row[0].hour:02d}",
    "За днем тижня UTC": lambda row: (
        ["понеділок", "вівторок", "середа", "четвер", "п’ятниця", "субота", "неділя"][
            row[0].weekday()
        ]
    ),
    "За місяцем календаря": lambda row: str(row[0].month),
}
RATIOS = ["менше 1", "від 1 до 2", "від 2 до 3", "від 3 до 5", "5 і більше"]


@pytest.mark.parametrize("name", [n for n in RUNS if n not in ("nothing", "no-entries")])
def test_a_plain_recount_agrees_with_the_report(scene, name):
    jobs, runs = scene
    value, journals = saved(jobs.store, runs[name])
    markdown = run_report(jobs, runs[name])["markdown"]
    rows = recount(value, journals)
    comparison = value["comparison"]
    assert len(rows) == comparison["entries"] > 20
    if "years" in value:
        # A case of December that entered in January is in both journals and is one entry.
        told = [
            {json.loads(line)["candidate"] for line in lines.splitlines() if state in line}
            for lines, state in zip(
                (journals[f"events-{y}.jsonl.gz"] for y in (2024, 2025)),
                (b'"previous":null', b'"state":"tracking"'),
                strict=True,
            )
        ]
        assert told[0] & told[1]
    agree(markdown, rows)


def agree(markdown, rows):
    """Every slice of the report against the recounted entries."""
    [head, [everything]] = slice_table(markdown, "Усі входи")
    same(everything, expected_cells(rows))
    assert head[5:7] == ["Медіана стопа, ціна", "Медіана стопа, піпси"]
    for title, key in GROUPS.items():
        _, found = slice_table(markdown, title)
        wanted = {}
        for row in rows:
            wanted.setdefault(key(row), []).append(row)
        assert {cells[0] for cells in found} == wanted.keys()
        for cells in found:
            same(cells[1:], expected_cells(wanted[cells[0]]))
    placed = [row for row in rows if row[2] > 0]
    _, found = slice_table(markdown, "За відношенням цілі до стопа")
    assert [cells[0] for cells in found] == RATIOS
    for place, cells in enumerate(found):
        low, high = [(0, 1), (1, 2), (2, 3), (3, 5), (5, 10**9)][place]
        same(cells[1:], expected_cells([r for r in placed if low * r[2] <= r[1] < high * r[2]]))
    stops, targets = ([row[k] for row in placed] for k in (2, 1))
    edges = quantiles(stops, n=4, method="inclusive")
    _, found = slice_table(markdown, "За розміром стопа, чверті")
    for place, cells in enumerate(found):
        mine = [r for r in placed if sum(r[2] > edge for edge in edges) == place]
        same(cells[1:], expected_cells(mine))
        if not mine:
            assert cells[0] == f"{place + 1}: порожня"
            continue
        low, high = (min(r[2] for r in mine), max(r[2] for r in mine))
        assert cells[0].startswith(
            f"{place + 1}: {low.normalize():f}–{high.normalize():f} ".replace(".", ",")
        )
    _, found = slice_table(markdown, "Розподіл стопа й цілі")
    for values, column in ((stops, 1), (targets, 3)):
        twentieths = quantiles(values, n=20, method="inclusive")
        for cells, place in zip(found, (1, 4, 9, 14, 17), strict=True):
            assert abs(number(cells[column]) - twentieths[place]) < Decimal("1e-9")
            assert abs(number(cells[column + 1]) - twentieths[place] * 10_000) <= Decimal("0.005")


@pytest.mark.parametrize("name", LARGE)
def test_large_candles_have_the_same_report_in_their_own_words(scene, name):
    jobs, runs = scene
    value, journals = saved(jobs.store, runs[name])
    markdown = run_report(jobs, runs[name])["markdown"]
    rows = recount(value, journals)
    assert len(rows) == value["comparison"]["entries"] >= (5 if name.startswith("day") else 1)
    agree(markdown, rows)
    if "years" in value:
        # Some cases formed in the first year and were still waiting in the third.
        found = [{json.loads(x)["candidate"] for x in j.splitlines()} for j in journals.values()]
        assert len(found) == 3 and found[0] & found[1] & found[2]
        crossings = sum(map(len, found)) - len(set().union(*found))
        assert (
            f"\nПереходів випадків через межу між вибраними роками: {crossings}. Випадок, що чекав "
            "цілий рік, переходить двічі. У загальних числах кожен такий випадок є один раз, у "
            "році, де закінчився.\n"
        ) in markdown

    one, many, of_many = {
        DAY: ("Денна", "денні", "денних"),
        WEEK: ("Тижнева", "тижневі", "тижневих"),
        MONTH: ("Місячна", "місячні", "місячних"),
    }[value["request"]["zone_tf_s"]]
    entry = {60: "1 хв", 300: "5 хв", 900: "15 хв"}[value["request"]["observation_tf_s"]]
    [(_, parameters)] = tables(section(markdown, "Правила"))
    [life, *others] = [row for row in parameters if row[1].endswith("_bars`")]
    assert life[3] == f"{many} свічки"
    assert re.fullmatch(f"Скільки {of_many} свічок (зона|рівень) чекає на .+", life[4])
    assert others and all(
        row[3] == f"свічки {entry}" and f"свічок {entry} " in row[4] for row in others
    )
    assert not re.search("свіч(ки|ок|ка) 1 (день|тиждень|місяць)", markdown)
    data = section(markdown, "Дані")
    assert SMALL_CANDLES not in data
    assert (
        f"\n{one} свічка придатна, якщо пропуски котирувань понад 5 хв забрали не більше ніж одну "
        "торгову хвилину з кожних 200, а на кожному її краю без котирувань не більше ніж 15 хв. "
        f"Непридатні {many} свічки — у колонці «З пропусками», а ті, де якусь хвилину не "
        "завантажено, — у колонці «Не завантажені». Порогу 90% придатних для "
        f"{of_many} свічок немає, він діє лише для свічок входу.\n"
    ) in data


SMALL_CANDLES = (
    "\nТиха свічка — без котирувань. Свічка з пропусками — з пропуском котирувань понад 5 хв.\n"
)


@pytest.mark.parametrize("name", RUNS)
def test_smaller_candles_keep_their_words(scene, name):
    jobs, runs = scene
    value, _ = saved(jobs.store, runs[name])
    markdown = run_report(jobs, runs[name])["markdown"]
    assert not re.search("денн|тижнев|місячн|Порогу", markdown, re.I)
    assert (SMALL_CANDLES in markdown) == (value["request"].get("setup") in (FVG, SWEEP))
    waited = (
        f"\nЧекали через межу між вибраними роками: {value.get('handed_over')}. У загальних числах "
        "кожен такий випадок є один раз, у році, де закінчився.\n"
    )
    assert (waited in markdown) == ("years" in value)


@pytest.mark.parametrize("name", ["fvg-long", "years-sweep", *LARGE])
def test_the_saved_numbers_are_shown_as_on_the_screen(scene, name):
    jobs, runs = scene
    value, _ = saved(jobs.store, runs[name])
    markdown = run_report(jobs, runs[name])["markdown"]
    comparison, summary, main = value["comparison"], value["summary"], section(markdown, "Головне")
    assert comparison["compared"] > 0
    for group, who in (("setup", "в сетапу"), ("random", "у випадкових входів")):
        part = comparison[group]["reached_share"]
        shown = share(part["numerator"], part["denominator"])
        assert f"Частка цілі {who}: {shown} ({part['numerator']} з {part['denominator']})" in main
    assert f"Різниця: {points(comparison['difference_pp'])} в. п." in main
    assert f"Днів із порівняними входами: {comparison['days']}\n" in main
    path = tables(section(markdown, "Шлях випадків"))
    steps = [int(row[1]) for row in path[0][1]]
    states = [re.search(r"`(\w+)`", row[0])[1] for row in path[0][1]]
    assert steps == [summary["reached_state"][state] for state in states]
    assert [row[3] for row in path[0][1]] == [
        *(str(a - b) for a, b in zip(steps, steps[1:])),
        "—",
    ]
    ends = {re.search(r"`(\w+)`", row[0])[1]: int(row[2]) for row in path[1][1]}
    assert ends == summary["terminal"]
    entered = {re.search(r"`(\w+)`", row[0])[1]: (int(row[1]), int(row[3])) for row in path[2][1]}
    assert entered == {
        state: (count, comparison["random"]["terminal"][state])
        for state, count in comparison["setup"]["terminal"].items()
    }
    by_year = tables(section(markdown, "За роками"))
    if "years" in value:
        [(_, rows)] = by_year
        for cells, row in zip(rows, value["years"], strict=True):
            mine = row["comparison"]
            assert cells[:3] == [str(row["year"]), str(mine["entries"]), str(mine["compared"])]
            assert cells[5] == points(mine["difference_pp"])
        assert f"межу між вибраними роками: {value['handed_over']}." in markdown
    else:
        assert not by_year
    data = tables(section(markdown, "Дані"))[0][1]
    grids = [grid for part in value.get("years", [value["source"]]) for grid in part["grids"]]
    kinds = ("session", "usable", "silent", "gap", "not_loaded")
    assert [[int(row[k]) for k in (2, 3, 5, 6, 7)] for row in data] == [
        [grid[f"{kind}_bars"] for kind in kinds] for grid in grids
    ]
    blocks = [json.loads(b) for b in re.findall(r"```json\n(.*?)\n```", markdown, re.S)]
    assert blocks == [value["request"], value["spec"]]


def changed(scene, name, change):
    """A copy of a run with a changed result, published as a run of its own."""
    jobs, runs = scene
    value, journals = saved(jobs.store, runs[name])
    journals = change(value, journals) or journals
    return save(jobs.store, value, journals)


def profile_of_twenty(value, _):
    comparison = value["comparison"]
    comparison["profile"] = "same-hour-20-paired-day-bootstrap-2000-p2.5-p97.5-min30-v1"
    comparison["random_per_entry"] = 20


def no_comparison(value, _):
    del value["comparison"]


def final(value, _):
    value["request"]["final_of"] = "10000000-0000-4000-8000-000000000000"


def unknown_words(value, _):
    value["request"]["setup"] = "no-such-setup-v7"
    value["request"]["zone_tf_s"] = value["spec"]["zone_tf_s"] = 7200


def longer_timeframes(value, _):
    value["request"]["zone_tf_s"] = value["spec"]["zone_tf_s"] = 604_800


def identity(**changes):
    def change(value, _):
        dataset = value["source"]["dataset"]
        dataset["identity_json"] = json.dumps({**json.loads(dataset["identity_json"]), **changes})

    return change


FORBIDDEN = re.compile("доведено|прибутков|перевага є", re.I)


@pytest.mark.parametrize(
    "name,change,said",
    [
        *((name, None, []) for name in (*RUNS, *LARGE)),
        ("old-fvg-short", None, ["Правила сетапу: попередні", "(silent)|не записано"]),
        ("fvg-long", None, ["Правила сетапу: чинні", "історія до початку"]),
        ("old-sweep-long", profile_of_twenty, ["менше 20 інших свічок", "їх 20 на кожен вхід"]),
        ("old-sweep-long", None, ["менше 100 інших свічок", "`merged`"]),
        ("old-fvg-short", no_comparison, ["збережено до його появи", "порівняння з випадковими в"]),
        ("nothing", None, ["Випадків: 0", "не трапився жодного разу", "Входів немає"]),
        ("no-entries", None, ["Жоден випадок не дійшов до входу", "розрізів теж немає"]),
        (
            "fvg-long",
            final,
            [r"так, №\d+ серед фінальних", "`10000000-0000-4000-8000-000000000000`"],
        ),
        ("fvg-long", unknown_words, ["немає в каталозі", "сетапу: 7200\n", "`no-such-setup-v7`"]),
        ("fvg-long", longer_timeframes, ["Таймфрейм сетапу: 1 тиждень"]),
        ("fvg-long", identity(digits=4), ["Відстані лише в ціні"]),
        ("fvg-long", identity(digits=3), ["1 піпс = 0,01"]),
        (
            "fvg-long",
            identity(server="A|B\n## 9\\| `x`"),
            [r"Сервер: A\\\|B ## 9\\\\\\\| \\`x\\`\n"],
        ),
    ],
)
def test_every_kind_of_run_has_a_report(scene, name, change, said):
    jobs, runs = scene
    run = changed(scene, name, change) if change else runs[name]
    answer = run_report(jobs, run)
    markdown = answer["markdown"]
    titles = re.findall(r"^## (\d+)\. (.+)$", markdown, re.M)
    assert [int(n) for n, _ in titles] == list(range(1, 11))
    for _, title in titles:
        tables(section(markdown, title))  # Every table keeps its columns.
    assert len(markdown.encode()) < 200_000
    assert not FORBIDDEN.search(markdown) and "None" not in markdown
    assert re.fullmatch(r"liqva-[A-Za-z0-9-]+\.md", answer["file_name"])
    for words in said:
        assert re.search(words, markdown), words
    assert ("піпси |" in markdown) == ("1 піпс = " in markdown)


def test_an_interval_with_zero_is_named_so(scene):
    edges = {("-1.0", "2.0"): "містить нуль", ("0.0", "2.0"): "містить нуль"}
    edges |= {("0.1", "2.0"): "вище нуля:", ("-2.0", "-0.1"): "нижче нуля:"}
    for (low, high), words in edges.items():

        def change(value, _, low=low, high=high):
            value["comparison"] |= {
                "difference_ci_low_pp": low,
                "difference_ci_high_pp": high,
                "difference_ci_reason": None,
            }

        run = changed(scene, "old-sweep-long", change)
        assert words in section(run_report(scene[0], run)["markdown"], "Головне")


def lost_event(value, journals):
    lines = journals["events.jsonl"].splitlines(keepends=True)
    place = next(i for i, line in enumerate(lines) if b'"state":"reached"' in line)
    del lines[place]
    value["event_count"] -= 1
    return resealed(value, {"events.jsonl": b"".join(lines)})


def other_outcome(value, journals):
    lines = journals["events.jsonl"]
    return resealed(
        value,
        {"events.jsonl": lines.replace(b'"state":"reached"', b'"state":"expired"', 1)},
    )


def resealed(value, journals):
    value["events_sha256"] = hashlib.sha256(journals["events.jsonl"]).hexdigest()
    return journals


def counts(change):
    def apply(value, _):
        change(value["comparison"])

    return apply


def one_more_entry(comparison):
    comparison["entries"] += 1


def one_reached_moved(comparison):
    comparison["setup"]["terminal"]["reached"] += 1
    comparison["setup"]["terminal"]["invalidated"] -= 1


def one_without_stop(comparison):
    comparison["excluded"]["no_stop_distance"] += 1
    comparison["excluded"]["few_random_candles"] -= 1


@pytest.mark.parametrize(
    "name,change",
    [
        ("old-sweep-long", lost_event),
        ("old-sweep-long", other_outcome),
        *(("old-sweep-long", counts(c)) for c in (one_more_entry, one_without_stop)),
        ("fvg-long", counts(one_reached_moved)),
        # The total alone, and one of the years alone.
        ("years-sweep", counts(one_more_entry)),
        ("years-sweep", lambda value, _: one_more_entry(value["years"][1]["comparison"])),
    ],
)
def test_a_journal_that_disagrees_gives_an_error_and_no_report(scene, name, change):
    run = changed(scene, name, change)
    with pytest.raises(StorageError, match="^hypothesis_report_mismatch$"):
        run_report(scene[0], run)


def contents(directory):
    return {p.relative_to(directory): p.read_bytes() for p in directory.rglob("*") if p.is_file()}


def test_a_report_over_http_changes_nothing_and_repeats_itself(scene, tmp_path):
    jobs, runs = scene
    owner = tmp_path / "owner"
    shutil.copytree(jobs.store.root / "hypotheses", owner / "hypotheses")
    with jobs.store.db() as db:
        rows = [tuple(row) for row in db.execute("SELECT * FROM hypothesis_runs")]
    app = create_app(owner, [], TOKEN)
    with TestClient(app, base_url=ORIGIN) as http:
        url = f"{BASE}/history/{runs['years-fvg']}/report"
        assert http.get(url).status_code == 401
        login(http)
        assert http.get(url).status_code == 404
        store = app.state.hypothesis_jobs.store
        with store.db() as db:
            db.executemany("INSERT INTO hypothesis_runs VALUES(?,?,?)", rows)
        before = contents(owner / "hypotheses")
        # Another calculation holds the only slot for heavy work.
        assert store.heavy.acquire(blocking=False)
        try:
            first, second = (http.get(url).json()["data"] for _ in range(2))
        finally:
            store.heavy.release()
        assert contents(owner / "hypotheses") == before
        assert first.keys() == {"file_name", "markdown"}
        assert first["file_name"] == "liqva-EURUSD-1h-5m-short-2024-2025-00000005.md"

        def stable(answer):
            lines = [
                x for x in answer["markdown"].splitlines() if not x.startswith("Звіт створено")
            ]
            return re.sub(r"## 8\..*?(?=## 9)", "", "\n".join(lines), flags=re.S)

        assert stable(first) == stable(second)
        assert str(tmp_path).lower() not in first["markdown"].lower()
        assert http.get(url + "?x=1").status_code == 422
        assert http.get(f"{BASE}/history/not-an-id/report").status_code == 422
        damaged = owner / "hypotheses" / runs["years-fvg"] / "events-2024.jsonl.gz"
        damaged.write_bytes(damaged.read_bytes()[:-1])
        answer = http.get(url)
        assert (answer.status_code, answer.json()["error"]["code"]) == (409, "study_unavailable")


def test_names_of_files_and_words_from_the_data():
    request = {"direction": "short", "zone_tf_s": 3600, "observation_tf_s": 300}
    run = "c9d68807-0000-4000-8000-000000000000"
    for years, period in (
        ([2023, 2024, 2025], "2023-2025"),
        ([2025], "2025"),
        ([2019, 2021], "2019-2021-2y"),
    ):
        name = file_name(run, {**request, "years": years}, "EURUSD")
        assert name == f"liqva-EURUSD-1h-5m-short-{period}-c9d68807.md"
    edges = {"start_us": str(us(2025, 1, 1)), "end_us": str(us(2025, 3, 1))}
    odd = file_name(run, {**request, **edges, "zone_tf_s": 2_592_000}, "../Є|X")
    assert odd == "liqva-X-1mo-5m-short-20250101-20250228-c9d68807.md"
    assert text("a|b\r\n# c`<i>\u2028d") == r"a\|b # c\`\<i\> d"
    assert (code("v2.1:x-y_z"), code("a`b|")) == ("`v2.1:x-y_z`", r"a\`b\|")
    shares = [(0, 7), (7, 7), (1, 3), (1, 2000), (1, 2001), (1999, 2000), (1, 800), (0, 0)]
    shown = ["0%", "100%", "33,3%", "0,1%", "< 0,1%", "> 99,9%", "0,1%", "—"]
    assert [share(*pair) for pair in shares] == shown
    values = ["0.000000000000", "0.049999999999", "-0.010000000000", "-1.050000000000", "12.34"]
    assert [points(v) for v in values] == ["0", "+менше 0,1", "−менше 0,1", "−1,1", "12,3"]
