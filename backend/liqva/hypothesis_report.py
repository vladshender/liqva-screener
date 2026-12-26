"""The full report of one saved run as a Markdown file for an agent that cannot open the application.

Everything comes from the verified files of the run, the catalogue of setups and the counter of
attempts. What the run does not hold is said in words, never written as a zero.
"""

from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
import json
import re
from typing import Any

from liqva import fx_m1, fx_ticks, hypothesis_history as history, hypothesis_report_trades as traded
from liqva.domain.hypothesis_comparison import OUTCOMES, UNIT
from liqva.domain.setups import DEFAULT
from liqva.domain.study_statistics import MIN_EVIDENCE
from liqva.hypothesis_context import divisions
from liqva.hypothesis_entries import Entries, Group, Slices, journal, slices
from liqva.hypothesis_report_text import (
    ABSENT,
    CALENDAR,
    FEW,
    TIMEFRAMES,
    Prices,
    code,
    decimal,
    exact,
    moment,
    points,
    share,
    table,
    text,
    timeframe,
)
from liqva.hypothesis_run import catalogue, conditions
from liqva.hypothesis_trades import OWN_TARGET
from liqva.hypothesis_trials import interval
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.services.study_jobs import now
from liqva.storage import StorageError

SOURCES = {fx_m1.FAMILY: "хвилинні бари MT5, ціни Bid", fx_ticks.FAMILY: "тіки MT5, ціни Bid"}
SIDES = {"long": "Long (вгору)", "short": "Short (вниз)"}
STATES = {
    "reached": ("Ціль досягнуто", "ціна дійшла до вибраного Swing"),
    "invalidated": (
        "Скасовано",
        "спрацювала умова скасування сетапу; після входу це спрацював стоп",
    ),
    "expired": ("Час вийшов", "наступний крок не стався за відведені свічки"),
    "no_target": ("Без цілі", "умови входу виконано, але придатного Swing немає"),
    "market_closed": ("Ринок закрився", "випадок завершило закриття ринку"),
    "ambiguous": ("Неоднозначно", "порядок руху всередині свічки невідомий"),
    "unknown": ("Невідомо", "бракує даних для висновку"),
    "merged": ("Об’єднано", "той самий рух уже дав вхід від іншого рівня"),
    "censored": ("Обірвано", "період закінчився раніше за випадок"),
}
WEEKDAYS = ("понеділок", "вівторок", "середа", "четвер", "п’ятниця", "субота", "неділя")
RATIOS = ("менше 1", "від 1 до 2", "від 2 до 3", "від 3 до 5", "5 і більше")
# The shared rules of an open entry, the same for every setup and every random entry.
TRADE = (
    "Ціна входу — останнє відоме закриття на момент рішення. Ціль досягнуто, коли ціна її "
    "торкнулася. Стоп спрацьовує, коли свічка закрилася за ним, тому справжній вихід може бути "
    "далі за відстань до стопа. Ціль і стоп в одній свічці — «неоднозначно»."
)
LIMITS = (
    "Це описовий результат на історії, не прогноз і не порада.",
    "Спред, комісію та виконання угод не враховано.",
    "Випадкові входи підібрано за годиною, не за волатильністю.",
    "Розрізи входів не мають порівняння з випадковими. Частка цілі залежить від відстаней до цілі "
    "й стопа, тому вища частка в годині чи групі сама по собі не є перевагою.",
    "Груп багато, і якась виглядатиме вдалою випадково. Ідею з розрізу перевіряють новим запуском, "
    "а не цим самим.",
    "2026 рік відкладено для фінальної перевірки, підбирати за ним не можна.",
)


def state_name(state: str) -> str:
    return f"{STATES[state][0]} ({code(state)})" if state in STATES else code(state)


# ---- the sections


def years_text(years: list[int]) -> str:
    if len(years) > 1 and years[-1] - years[0] == len(years) - 1:
        return f"{years[0]}–{years[-1]}"
    return ", ".join(map(str, years))


def file_name(identifier: str, request: dict[str, Any], symbol: str) -> str:
    """Only Latin letters, digits and hyphens before the extension."""
    years = request.get("years")
    if years:
        period = str(years[0]) if len(years) == 1 else f"{years[0]}-{years[-1]}"
        if years[-1] - years[0] != len(years) - 1:
            period += f"-{len(years)}y"  # Some of the years between the two.
    else:
        edges = int(request["start_us"]), int(request["end_us"]) - 1
        period = "-".join(moment(us)[:10].replace("-", "") for us in edges)
    frames = [
        TIMEFRAMES[tf][1] if tf in TIMEFRAMES else f"{tf}s"
        for tf in (request["zone_tf_s"], request["observation_tf_s"])
    ]
    name = "-".join(["liqva", symbol, *frames, request["direction"], period, identifier[:8]])
    return re.sub(r"[^A-Za-z0-9]+", "-", name) + ".md"


def _layer_name(layer: dict[str, Any], known: dict[str, dict[str, Any]]) -> str:
    condition = known.get(layer["condition"])
    said = text(condition["short"]) if condition else code(layer["condition"])
    return f"{timeframe(layer['timeframe_s'])}: {said}"


def _reads(setup: dict[str, Any] | None, request: dict[str, Any], what: str) -> bool:
    """Whether the setup or the target reads this setting; without their description it may."""
    plan = traded.Plan(request["plan"]).known if "plan" in request else None
    if setup is None or "plan" in request and plan is None:
        return True
    # Without a plan the target is a Swing the setup chooses.
    own = what == "swing" and plan is None
    return own or setup["uses"][what] or (plan is not None and plan["uses"][what])


def _level(request: dict[str, Any]) -> str:
    """The hours that give the level, and which of their prices it is."""
    side = "низ" if request["direction"] == "long" else "верх"
    return f"{traded.hours_text(request['level_hours'])}; рівень — {side} цих годин"


def _what(
    identifier: str,
    value: dict[str, Any],
    setup: dict[str, Any] | None,
    symbol: str,
    saved_us: int,
    rank: int | None,
) -> list[str]:
    request, years = value["request"], value["request"].get("years")
    name = request.get("setup", DEFAULT)
    if setup is None:
        rules = "цього сетапу немає в каталозі застосунку, опису кроків і параметрів немає"
    elif setup["current"]:
        rules = "чинні"
    else:
        rules = "попередні: нові запуски рахуються за новішою версією цього сетапу"
    if years:
        spans = [
            f"{row['year']}: {moment(row['start_us'])} — {moment(row['end_us'])}"
            for row in value["years"]
        ]
        period = [f"- Роки: {years_text(years)} ({len(years)}), кожен пораховано окремо"]
        period += ["- Межі років, UTC: " + "; ".join(spans)]
    else:
        period = [f"- Період, UTC: {moment(request['start_us'])} — {moment(request['end_us'])}"]
    origin = request.get("final_of")
    final = "ні"
    if origin is not None:
        final = (
            f"так, №{rank} серед фінальних перевірок цього сетапу; "
            f"ті самі правила, що в запуску {code(origin)}"
        )
        if rank != 1:
            final += ". Цей період уже бачили, тому довіри до результату менше"
    known = {row["id"]: row for row in conditions()}
    layers = [_layer_name(layer, known) for layer in request.get("context", ())]
    use = "як умова входу" if "context_required" in request else "як контекст"
    return [
        f"- Номер запуску: {code(identifier)}",
        f"- Збережено, UTC: {moment(saved_us)}",
        f"- Інструмент: {text(symbol)}",
        f"- Сетап: {text(setup['name']) if setup else code(name)}, версія {code(name)}",
        f"- Правила сетапу: {rules}",
        f"- Бік: {SIDES.get(request['direction'], text(request['direction']))}",
        *(
            [f"- Таймфрейм сетапу: {timeframe(request['zone_tf_s'])}"]
            if _reads(setup, request, "setup_timeframe")
            else []
        ),
        f"- Таймфрейм входу, стопа й цілі: {timeframe(request['observation_tf_s'])}",
        *([f"- Години рівня: {_level(request)}"] if "level_hours" in request else []),
        *([f"- План угоди: {traded.Plan(request['plan']).short}"] if "plan" in request else []),
        *([f"- Години входу: {traded.hours_text(request['hours'])}"] if "hours" in request else []),
        *([f"- Старший таймфрейм {use}: {'; '.join(layers)}"] if layers else []),
        *period,
        f"- Фінальна перевірка на відкладеному періоді: {final}",
    ]


def _unit(item: dict[str, Any], spec: dict[str, Any]) -> str:
    name = item["name"]
    if name.endswith("_bars"):
        key = "zone_tf_s" if item["unit"] == "setup" else "observation_tf_s"
        if spec[key] in CALENDAR:
            return f"{CALENDAR[spec[key]][1]} свічки"
        return f"свічки {timeframe(spec[key])}"
    return "свічки" if name.startswith("swing_") else "без одиниці"


def _rules(value: dict[str, Any], setup: dict[str, Any] | None) -> list[str]:
    spec = value["spec"]
    lines = []
    if setup is None:
        names = value["request"]["parameters"]
        lines += ["Опису цього сетапу немає. Параметри запуску названо так, як у даних."]
        lines += table(
            ["Параметр", "Значення"], [[code(k), text(spec.get(k, v))] for k, v in names.items()]
        )
    else:
        lines += [text(setup["description"]), "", "Кроки випадку:", ""]
        lines += [
            f"{number}. {text(step['name'])} ({code(step['state'])}) — {text(step['note'])}"
            for number, step in enumerate(setup["steps"], 1)
        ]
        frames = {
            "{setup}": timeframe(spec["zone_tf_s"]),
            "{entry}": timeframe(spec["observation_tf_s"]),
        }

        if spec["zone_tf_s"] in CALENDAR:
            frames = {"свічок {setup}": f"{CALENDAR[spec['zone_tf_s']][2]} свічок", **frames}

        def note(words: str) -> str:
            for place, frame in frames.items():
                words = words.replace(place, frame)
            return text(words)

        lines += table(
            ["Параметр", "Назва в даних", "Значення", "Одиниця", "Що означає"],
            [
                [
                    text(item["label"]),
                    code(item["name"]),
                    text(spec.get(item["name"], ABSENT)),
                    _unit(item, spec),
                    note(item["note"]),
                ]
                for item in setup["parameters"]
                if not item["name"].startswith("swing_") or _reads(setup, value["request"], "swing")
            ],
        )
    if "level_hours" in value["request"]:
        city = value["request"]["level_hours"]["city"]
        lines += [
            f"- Години рівня: {_level(value['request'])}, з тінями свічок. "
            f"{traded.SAME_CLOCK.get(city, traded.SUMMER)} Рівень відомий, лише коли закінчилися всі "
            "ці години, і діє до кінця таких самих годин наступного дня, повністю відкритого за "
            "календарем ринку. Рахується лише перше зняття. Якщо частину годин ринок закритий, є "
            "пропуск котирувань понад 5 хв або дані не завантажено, рівня за цей день немає.",
            "",
        ]
    plan = value["request"].get("plan")
    lines += [TRADE] if plan is None else traded.Plan(plan).rules()
    if "hours" in value["request"]:
        lines += [
            f"- Години входу: {traded.hours_text(value['request']['hours'])}. {traded.SUMMER} Угода "
            "можлива, якщо момент рішення не раніше за початок і раніше за кінець. Формація й інші "
            "кроки можуть статися будь-коли, а відкрита угода після кінця годин триває за планом."
        ]
    if "context_required" in value["request"]:
        lines += [
            "- Старший таймфрейм — умова входу: угода можлива, лише коли на момент рішення виконано "
            "всі його шари. Якщо відповідь невідома, угоди немає."
        ]
    lines += ["", "Версії правил:", ""]
    versions = [key for key in spec if key == "version" or key.endswith("_rule")]
    return lines + [f"- {code(key)}: {code(spec[key])}" for key in versions]


Period = tuple[str, dict[str, Any], list[dict[str, Any]]]


def _periods(value: dict[str, Any]) -> list[Period]:
    """The name, the saved numbers and the grids of every period calculated on its own."""
    if "years" in value:
        return [(str(row["year"]), row, row["grids"]) for row in value["years"]]
    return [("увесь період", value, value["source"]["grids"])]


def _data(value: dict[str, Any], identity: dict[str, Any]) -> list[str]:
    family = value["request"]["series_family"]
    kinds = ("silent_bars", "gap_bars", "not_loaded_bars")
    every = [grid for _, _, grids in _periods(value) for grid in grids]
    large = [g["timeframe_s"] for g in every if g.get("bar_rule") == fx_m1.CALENDAR_BARS]
    lines = [
        f"- Джерело: {SOURCES.get(family, code(family))}",
        f"- Сервер: {text(identity.get('server', ABSENT))}",
    ]
    lines += table(
        ["Період", "Таймфрейм", "Свічок у сесії", "Придатні", "Частка придатних"]
        + ["Тихі", "З пропусками", "Не завантажені"],
        [
            [
                name,
                timeframe(grid["timeframe_s"]),
                grid["session_bars"],
                grid["usable_bars"],
                # Rounded down, as on the screen.
                "{},{}%".format(*divmod(1000 * grid["usable_bars"] // grid["session_bars"], 10)),
                *(grid.get(kind, ABSENT) for kind in kinds),
            ]
            for name, _, grids in _periods(value)
            for grid in grids
        ],
    )
    if large:
        one, many, of_many = CALENDAR[large[0]]
        lines += [
            "Для свічок входу: тиха свічка — без котирувань, свічка з пропусками — з пропуском "
            "котирувань понад 5 хв.",
            "",
            f"{one.capitalize()} свічка придатна, якщо пропуски котирувань понад 5 хв забрали не "
            "більше ніж одну торгову хвилину з кожних 200, а на кожному її краю без котирувань не "
            f"більше ніж 15 хв. Непридатні {many} свічки — у колонці «З пропусками», а ті, де "
            f"якусь хвилину не завантажено, — у колонці «Не завантажені». Порогу 90% придатних "
            f"для {of_many} свічок немає, він діє лише для свічок входу.",
            "",
        ]
    elif any(kind in grid for grid in every for kind in kinds):
        lines += [
            "Тиха свічка — без котирувань. Свічка з пропусками — з пропуском котирувань понад 5 хв.",
            "",
        ]
    for name, part, _ in _periods(value):
        start = part.get("start_us", value["request"]["start_us"])
        known = part.get("history", {}).get("known_from_us")
        if "history" not in part:
            said = f"чи повна історія до початку — {ABSENT}"
        elif known is None:
            said = "історія до початку повна"
        else:
            since = (
                "даних до початку немає"
                if known == start
                else f"історія до початку неповна, дані є лише з {moment(known)} UTC"
            )
            said = since + ". Випадки, що почалися раніше, сюди не ввійшли"
        lines += [f"- {name}: {said}."]
    return lines


def _verdict(comparison: dict[str, Any]) -> str:
    if comparison["compared"] == 0:
        return "Немає входів, які можна порівняти, тому часток і різниці немає."
    if comparison["difference_ci_low_pp"] is None:
        return (
            f"Інтервалу немає: замало днів із входами ({comparison['days']}, "
            f"потрібно щонайменше {MIN_EVIDENCE})."
        )
    return {
        "includes_zero": "Інтервал містить нуль: різниці з випадковими входами не видно.",
        "above_zero": "Інтервал вище нуля: на цих даних сетап доходив до цілі частіше, ніж "
        "випадкові входи. Витрати не враховано, і один збіг можливий випадково.",
        "below_zero": "Інтервал нижче нуля: на цих даних сетап доходив до цілі рідше, ніж "
        "випадкові входи.",
    }[interval(comparison)]


def _between(comparison: dict[str, Any]) -> str:
    low, high = (comparison[f"difference_ci_{edge}_pp"] for edge in ("low", "high"))
    return "немає" if low is None else f"від {points(low)} до {points(high)}"


def _group_share(group: dict[str, Any]) -> str:
    return share(group["reached_share"]["numerator"], group["reached_share"]["denominator"])


def _main(value: dict[str, Any], prices: Prices) -> list[str]:
    summary, comparison = value["summary"], value.get("comparison")
    entries = summary["reached_state"]["tracking"]
    lines = [f"- Випадків: {summary['candidates']}", f"- Входів: {entries}"]
    if summary["candidates"] == 0:
        lines += ["- За цей час сетап не трапився жодного разу."]
    elif entries == 0:
        lines += ["- Жоден випадок не дійшов до входу."]
    if comparison is None:
        return lines + [
            "- Порівняння з випадковими входами немає: запуск збережено до його появи. "
            "Різниці, інтервалу й медіан у запуску не записано; відстані входів — у розділі 7."
        ]
    each, excluded = comparison["random_per_entry"], comparison["excluded"]
    lines += [f"- Входів порівняно з випадковими: {comparison['compared']}"]
    if comparison["compared"]:
        setup, random = comparison["setup"], comparison["random"]
        lines += [
            f"- Частка цілі в сетапу: {_group_share(setup)} "
            f"({setup['terminal']['reached']} з {comparison['compared']})",
            f"- Частка цілі у випадкових входів: {_group_share(random)} "
            f"({random['terminal']['reached']} з {random['reached_share']['denominator']})",
            f"- Різниця: {points(comparison['difference_pp'])} в. п.",
            f"- 95% інтервал різниці, в. п.: {_between(comparison)}",
        ]
    lines += [
        f"- Днів із порівняними входами: {comparison['days']}",
        f"- **{_verdict(comparison)}**",
    ]
    if comparison["compared"]:
        lines += [
            f"- Медіана стопа: {prices.phrase(comparison['median_stop_distance'])}",
            f"- Медіана цілі: {prices.phrase(comparison['median_target_distance'])}",
            f"- Медіана відношення цілі до стопа: {exact(comparison['median_target_to_stop'])}",
        ]
    return lines + [
        f"- Не порівняно: {sum(excluded.values())}. Немає додатної відстані до стопа — "
        f"{excluded['no_stop_distance']}; менше {each} інших свічок цієї години — "
        f"{excluded['few_random_candles']}",
        f"- Випадковий вхід — інша свічка тієї самої години UTC з такою самою відстанню до цілі "
        f"й стопа та тими самими правилами виходу; їх {each} на кожен вхід.",
        f"- Профіль порівняння: {code(comparison['profile'])}",
    ]


GROUPS = {"match": "Умову виконано", "other": "Не виконано", "unknown": "Невідомо"}


def _helps(between: dict[str, Any]) -> str:
    """One conclusion from the interval of the difference between the two known groups."""
    return {
        "no_interval": "Замало днів для висновку: в обох групах, «Умову виконано» й «Не виконано», "
        f"потрібно щонайменше по {MIN_EVIDENCE} днів із порівняними входами.",
        "includes_zero": "Різниці не видно: інтервал містить нуль.",
        "above_zero": "На цих даних старший таймфрейм допомагає: з виконаною умовою різниця з "
        "випадковими входами більша, ніж без неї. Один збіг можливий випадково.",
        "below_zero": "На цих даних старший таймфрейм заважає: з виконаною умовою різниця з "
        "випадковими входами менша, ніж без неї.",
    }[interval(between)]


def _layers(context: dict[str, Any], required: bool = False) -> list[str]:
    """The rules of the layers and what their candles are."""
    known = {row["id"]: row for row in conditions()}
    lines = [
        "Старший таймфрейм — обов’язкова умова: угодою стає лише вхід, для якого в момент рішення "
        "виконано всі шари. Випадки й входи сетапу ті самі, що без нього; груп для порівняння немає."
        if required
        else "Старший таймфрейм нічого не відсіює: випадки, входи й числа розділу 4 ті самі, що без "
        "нього. Кожен вхід питають, що було відомо на старшому таймфреймі саме в момент рішення, і "
        "за відповіддю входи поділено на групи.",
        "",
    ]
    for layer in context["layers"]:
        condition, frame = known.get(layer["condition"]), layer["timeframe_s"]
        if condition is None:
            lines += [
                f"- {timeframe(frame)}: умови {code(layer['condition'])} немає в каталозі "
                f"застосунку, її опису немає. Свічок: {layer['bars']}."
            ]
            continue
        note = condition["bars"]["note"]
        if frame in CALENDAR:
            note = note.replace("свічок {layer}", f"{CALENDAR[frame][2]} свічок")
        lines += [
            f"- {timeframe(frame)}: «{text(condition['name'])}», {code(layer['condition'])}. "
            f"{text(condition['description'])}",
            f"- {timeframe(frame)}, {text(condition['bars']['label'].lower())}: {layer['bars']}. "
            f"{text(note.replace('{layer}', timeframe(frame)))}.",
        ]
    lines += [
        "- «Невідомо» — даних замало для відповіді: потрібну свічку не завантажено або історія "
        "починається пізніше. "
        + (
            "Такі входи не стають угодами й пораховані окремо."
            if required
            else "Такі входи не входять ні до виконаних, ні до невиконаних."
        ),
        "",
        "Свічки старшого таймфрейму за цей час. Порогу придатних для них немає:",
    ]
    lines += table(
        ["Таймфрейм", "Придатні", "Тихі", "З пропусками", "Не завантажені"],
        [
            [
                timeframe(layer["timeframe_s"]),
                *(layer["candles"][kind] for kind in ("usable", "silent", "gap", "not_loaded")),
            ]
            for layer in context["layers"]
        ],
    )
    return lines


def _context(value: dict[str, Any], prices: Prices) -> list[str]:
    """The rules of the layers and the same comparison for every group of entries."""
    context, known = value["context"], {row["id"]: row for row in conditions()}
    if "context_required" in value["request"]:
        return [
            *_layers(context, required=True),
            "Випадкові входи виконують ту саму умову на свій момент і для своєї ціни.",
            "",
            _context_file(context),
        ]
    lines, whole = _layers(context), value.get("comparison")
    if whole is None:
        lines += traded.context(value, lambda layer: _layer_name(layer, known))
        return lines + _context_end(context)
    head = ["Група", "Входів", "Порівняно", "Ціль: сетап", "Ціль: випадкові", "Різниця, в. п."]
    head += ["95% інтервал, в. п.", "Днів", *prices.head("Медіана стопа")]
    head += [*prices.head("Медіана цілі"), "Медіана ціль / стоп"]
    parts = [(row["year"], row["context"]) for row in value.get("years", ())]

    def cells(group: dict[str, Any]) -> list[object]:
        return [
            group["entries"],
            group["compared"],
            _group_share(group["setup"]),
            _group_share(group["random"]),
            points(group["difference_pp"]) if group["compared"] else "—",
            _between(group),
            group["days"],
            *prices.saved(group["median_stop_distance"]),
            *prices.saved(group["median_target_distance"]),
            exact(group["median_target_to_stop"]),
        ]

    def difference(between: dict[str, Any]) -> str:
        found = between["difference_pp"]
        return "—" if found is None else points(found)

    for number, (layers, groups) in enumerate(divisions(context)):
        names = [_layer_name(layer, known) for layer in layers]
        between = _divided(context, number)["match_minus_other"]
        lines += [f"### {'; '.join(names)}" if len(names) == 1 else "### Обидва разом", ""]
        if len(names) > 1:
            lines += [
                "«Умову виконано» — виконано обидві умови. «Не виконано» — обидві відповіді відомі, "
                "але виконано не обидві.",
            ]
        rows = [["Усі входи", *cells(whole)]]
        rows += [[GROUPS[state], *cells(group)] for state, group in groups.items()]
        lines += table(head, rows)
        lines += [
            "- Різниця з випадковими у «Умову виконано» мінус та сама різниця у «Не виконано», "
            f"в. п.: {difference(between)}",
            f"- 95% інтервал цієї різниці, в. п.: {_between(between)}",
            f"- **{_helps(between)}**",
            "",
        ]
        if parts:
            lines += table(
                ["Рік", "Виконано: входів", "Виконано: різниця, в. п."]
                + ["Не виконано: входів", "Не виконано: різниця, в. п.", "Невідомо: входів"]
                + ["Різниця груп, в. п.", "95% інтервал, в. п."],
                [
                    [
                        year,
                        *(
                            cell
                            for state in ("match", "other")
                            for cell in (
                                part["groups"][state]["entries"],
                                difference(part["groups"][state]),
                            )
                        ),
                        part["groups"]["unknown"]["entries"],
                        difference(part["match_minus_other"]),
                        _between(part["match_minus_other"]),
                    ]
                    for year, part in ((y, _divided(found, number)) for y, found in parts)
                ],
            )
    return lines + _context_end(context)


def _context_end(context: dict[str, Any]) -> list[str]:
    return [
        "Випадкові входи підібрано за годиною, а не за старшим таймфреймом. Різниця може йти від "
        "самого ринку, а не від сетапу.",
        "",
        _context_file(context),
    ]


def _context_file(context: dict[str, Any]) -> str:
    return (
        "Стан кожного входу з його свічками, часом, коли вони стали відомі, і рівнями — у файлі "
        f"{code(history.CONTEXT_FILE)} запуску, рядків: {context['entries']}."
    )


def _divided(context: dict[str, Any], number: int) -> dict[str, Any]:
    """One division of the entries: each layer in its order, then both together."""
    layers: list[dict[str, Any]] = context["layers"]
    both: dict[str, Any] = context.get("both", {})
    return layers[number] if number < len(layers) else both


def _years(value: dict[str, Any], prices: Prices) -> list[str]:
    if "years" not in value:
        return ["Запуск на одному періоді, поділу за роками немає."]
    rows, found = [], [row["comparison"] for row in value["years"]]
    for row, comparison in zip(value["years"], found, strict=True):
        excluded, some = comparison["excluded"], comparison["compared"] > 0
        rows.append(
            [
                row["year"],
                comparison["entries"],
                comparison["compared"],
                _group_share(comparison["setup"]),
                _group_share(comparison["random"]),
                points(comparison["difference_pp"]) if some else "—",
                _between(comparison),
                comparison["days"],
                *prices.saved(comparison["median_stop_distance"]),
                *prices.saved(comparison["median_target_distance"]),
                exact(comparison["median_target_to_stop"]),
                excluded["no_stop_distance"],
                excluded["few_random_candles"],
            ]
        )
    head = ["Рік", "Входів", "Порівняно", "Ціль: сетап", "Ціль: випадкові", "Різниця, в. п."]
    head += ["95% інтервал, в. п.", "Днів", *prices.head("Медіана стопа")]
    head += [*prices.head("Медіана цілі"), "Медіана ціль / стоп"]
    head += ["Не порівняно: без стопа", "Не порівняно: мало випадкових свічок"]
    positive = sum(
        c["difference_pp"] is not None and Decimal(c["difference_pp"]) > 0 for c in found
    )
    states = [interval(comparison) for comparison in found]
    return [
        *table(head, rows),
        f"Різниця додатна в {positive} з {len(found)} років. Інтервал вище нуля — у "
        f"{states.count('above_zero')}, нижче нуля — у {states.count('below_zero')}, містить нуль — "
        f"у {states.count('includes_zero')}, немає інтервалу — у {states.count('no_interval')}.",
    ]


def _steps(value: dict[str, Any], setup: dict[str, Any] | None) -> list[str]:
    summary, lines = value["summary"], []
    cases, states, ends = summary["candidates"], summary["reached_state"], summary["terminal"]
    if setup is None:
        steps = [(code(state), states[state]) for state in states if state not in ends]
        lines += ["Порядок кроків цього сетапу невідомий, тому відпалих не показано."]
        lines += table(["Крок", "Дійшло", "Частка"], [[n, c, share(c, cases)] for n, c in steps])
    else:
        steps = [
            (f"{text(s['name'])} ({code(s['state'])})", states.get(s["state"]))
            for s in setup["steps"]
        ]
        if "trades" in value:
            trades = value["trades"]
            steps += [("Вхід", trades["entries"]), ("Угода", trades["trades"])]
        following = [count for _, count in steps[1:]] + [None]
        rows = []
        for (name, count), after in zip(steps, following, strict=True):
            if count is None:
                rows.append([name, ABSENT, "—", "—"])
            else:
                rows.append(
                    [name, count, share(count, cases), "—" if after is None else count - after]
                )
        lines += table(["Крок", "Дійшло", "Частка", "Далі не пішли"], rows)
    return lines


WITHOUT_LEVEL = {
    "closed": "Частину годин ринок закритий",
    "gap": "Пропуск котирувань понад 5 хв",
    "not_loaded": "Дані не завантажено",
    "no_quotes": "Не було котирувань",
}


def _windows(value: dict[str, Any]) -> list[str]:
    """Every window of level hours: its level or the reason why there is none."""
    whole = value["summary"].get("level_windows")
    if whole is None:
        return []
    parts = [(str(row["year"]), row["summary"]["level_windows"]) for row in value.get("years", ())]
    rows = [*parts, ("Разом" if parts else "увесь період", whole)]
    lines = ["", "Години рівня: скільки разів вони були за цей час і скільки дали рівень."]
    lines += table(
        ["Період", "Вікон", "Рівнів", "Без рівня", *WITHOUT_LEVEL.values()],
        [
            [
                name,
                found["total"],
                found["levels"],
                found["total"] - found["levels"],
                *(found["without"][reason] for reason in WITHOUT_LEVEL),
            ]
            for name, found in rows
        ],
    )
    if whole["total"] == 0:
        lines += ["За цей час задані години жодного разу не закінчилися, поки ринок був відкритий."]
    elif whole["levels"] == 0:
        lines += ["Жодні з цих годин не дали рівня, тому нових випадків немає."]
    return [
        *lines,
        "Вікно — один день заданих годин. Дні, коли всі ці години ринок закритий, не рахуються. "
        "Вікно належить періоду, у якому стала відома його остання свічка.",
        "",
    ]


def _waits(value: dict[str, Any]) -> list[str]:
    """What came from another period and what met a long gap."""
    summary, lines = value["summary"], []
    if "carried_in" in summary:
        gaps = summary["long_gaps"]
        lines += [
            f"Перейшло з попереднього періоду: {summary['carried_in']}. "
            f"З пропуском котирувань понад 5 хв до входу: {gaps['cases']}"
            # Counted by the target of the setup, which a plan does not need.
            + ("." if "trades" in value else f", з них увійшли {gaps['entries']}.")
        ]
    if "handed_over" in value:
        crossed = "Чекали через межу між вибраними роками", ""
        if value["request"]["zone_tf_s"] in CALENDAR:  # Only these may wait for a whole year.
            crossed = (
                "Переходів випадків через межу між вибраними роками",
                "Випадок, що чекав цілий рік, переходить двічі. ",
            )
        lines += [
            f"{crossed[0]}: {value['handed_over']}. {crossed[1]}У загальних числах "
            "кожен такий випадок є один раз, у році, де закінчився."
        ]
    return lines


def _path(value: dict[str, Any], setup: dict[str, Any] | None, found: Entries) -> list[str]:
    summary, comparison = value["summary"], value.get("comparison")
    cases, ends = summary["candidates"], summary["terminal"]
    lines = [f"Усі частки в перших двох таблицях — від усіх випадків ({cases})."]
    lines += _steps(value, setup)
    order = [state for state in STATES if state in ends]
    order += [state for state in ends if state not in STATES]
    lines += ["Чим завершилися всі випадки:"]
    lines += table(
        ["Стан", "Що сталося", "Випадків", "Частка"],
        [
            [state_name(s), STATES.get(s, ("", "—"))[1], ends[s], share(ends[s], cases)]
            for s in order
        ],
    )
    lines += ["Випадки можуть перетинатися в часі, тож це не окремі незалежні події."]
    lines += _waits(value)
    lines += _windows(value)
    lines += [""]
    if comparison is not None and comparison["compared"]:
        mine, random = comparison["setup"]["terminal"], comparison["random"]["terminal"]
        whole = comparison["random"]["reached_share"]["denominator"]
        lines += ["Чим завершилися порівняні входи сетапу поруч із випадковими:"]
        lines += table(
            ["Стан", "Сетап", "Частка", "Випадкові", "Частка"],
            [
                [
                    state_name(s),
                    mine[s],
                    share(mine[s], comparison["compared"]),
                    random[s],
                    share(random[s], whole),
                ]
                for s in [
                    *(s for s in OUTCOMES if s in mine),
                    *(s for s in mine if s not in OUTCOMES),
                ]
            ],
        )
    elif len(found):
        ended = {state: found.outcome.count(state) for state in dict.fromkeys(found.outcome)}
        names = [*(s for s in OUTCOMES if s in ended), *sorted(set(ended) - set(OUTCOMES))]
        lines += ["Чим завершилися входи сетапу; порівняння з випадковими в цьому запуску немає:"]
        lines += table(
            ["Стан", "Входів", "Частка"],
            [[state_name(s), ended[s], share(ended[s], len(found))] for s in names],
        )
    else:
        lines += ["Входів немає, тому немає й того, чим вони завершилися.", ""]
    bars = summary["bars_to_target"]
    if not bars["observations"]:
        return lines + ["Свічок до цілі: рахувати нічого, жоден випадок не дійшов до цілі."]
    return lines + [
        f"Свічок {timeframe(value['request']['observation_tf_s'])} від входу до цілі, для "
        f"{bars['observations']} випадків, що дійшли: 25% — {exact(bars['p25'])}, медіана — "
        f"{exact(bars['median'])}, 75% — {exact(bars['p75'])}."
    ]


def _slices(value: dict[str, Any], cut: Slices, prices: Prices) -> list[str]:
    everything = cut.everything
    if everything.entries == 0:
        return ["Входів немає, розрізів теж немає."]
    columns = ["Входів", "Дійшло до цілі", "Частка", "Спрацював стоп", "Інше"]
    columns += [*prices.head("Медіана стопа"), "Медіана ціль / стоп", "Позначка"]

    def cells(group: Group) -> list[object]:
        return [
            group.entries,
            group.reached,
            share(group.reached, group.entries),
            group.stopped,
            group.other,
            *prices.cells(group.stop),
            "—" if group.ratio is None else decimal(group.ratio, 4),
            "мало" if group.entries < FEW else "",
        ]

    def block(
        title: str, head: str, groups: dict[int, Group], name: Callable[[int], str]
    ) -> list[str]:
        rows = [[name(key), *cells(group)] for key, group in groups.items()]
        return ["", f"### {title}", *table([head, *columns], rows)]

    lines = [
        "Тут усі входи цього запуску"
        + (", за всі роки разом" if "years" in value else "")
        + ", зокрема ті, яких не порівняно з випадковими. Тому числа можуть трохи відрізнятися від "
        "розділу 4.",
        "",
        "- Вхід потрапляє в групу за початком своєї свічки, UTC.",
        "- «Інше» — неоднозначно, час вийшов, ринок закрився, невідомо або обірвано.",
        f"- «мало» — у групі менш ніж {FEW} входів.",
        "- Відстані рахуються від закриття свічки входу.",
    ]
    if cut.without_stop:
        lines += [
            f"- Входів без додатного стопа: {cut.without_stop}. Їх немає в розрізах за "
            "відношенням і розміром стопа, у розподілі відстаней та в медіанах."
        ]
    else:
        lines += ["- Усі входи мають додатний стоп."]
    if prices.pip:
        lines += [f"- 1 піпс = {decimal(Fraction(prices.pip, UNIT), 9)}."]
    else:
        lines += [
            "- Відстані лише в ціні: в описі інструмента немає кількості знаків, за якою відомий піпс."
        ]
    lines += ["", "### Усі входи", *table(columns, [cells(everything)])]
    lines += block("За годиною UTC", "Година", cut.hours, lambda hour: f"{hour:02d}")
    lines += block("За днем тижня UTC", "День", cut.weekdays, lambda day: WEEKDAYS[day])
    lines += block("За місяцем календаря", "Місяць", cut.months, str)
    if not cut.stops:
        return lines + ["", "Жоден вхід не має додатного стопа, розрізів за відстанню немає."]
    empty = Group(0, 0, 0, None, None)
    ratios = {place: cut.ratios.get(place, empty) for place in range(len(RATIOS))}
    lines += block("За відношенням цілі до стопа", "Відношення", ratios, lambda k: RATIOS[k])
    lines += ["Нижня межа входить у групу, верхня — ні."]

    def quarter(place: int) -> str:
        if place not in cut.quarter_bounds:
            return f"{place + 1}: порожня"
        low, high = (prices.cells(Fraction(edge)) for edge in cut.quarter_bounds[place])
        pips = f" ({low[1]}–{high[1]} піпса)" if prices.pip else ""
        return f"{place + 1}: {low[0]}–{high[0]}{pips}"

    quarters = {place: cut.quarters.get(place, empty) for place in range(4)}
    lines += block("За розміром стопа, чверті", "Чверть", quarters, quarter)
    lines += [
        "Чверті розділяють 25, 50 і 75% з розподілу нижче; значення, рівне межі, належить нижчій "
        "чверті. Однакові стопи завжди в одній чверті, тому чверті можуть бути нерівні або порожні.",
        "",
        "### Розподіл стопа й цілі",
    ]
    return lines + table(
        ["Не більше ніж у", *prices.head("Стоп"), *prices.head("Ціль")],
        [
            [f"{p}% входів", *prices.cells(stop), *prices.cells(cut.targets[p])]
            for p, stop in cut.stops.items()
        ],
    )


COUNTED_INTERVAL = (
    "Інтервал запусків із планом угоди — різниця з випадковими входами в R. Інтервал решти — "
    "різниця в тому, як часто ціна доходила до цілі."
)
# By the number of layers: the setup alone is one attempt, whoever counted it first.
ADDED = {
    1: "Якщо сетап без умови вже рахувався, додається лише умова.",
    2: "Якщо сетап без умов уже рахувався, додаються лише три варіанти з умовами.",
}


def _trials(name: str, counted: dict[str, Any], request: dict[str, Any]) -> list[str]:
    planned, required = "plan" in request, "context_required" in request
    layered = "context" in request and not required
    [mine] = [row for row in counted["setups"] if row["setup"] == name]
    total = counted["total"]
    lines = table(
        [
            "Що враховано",
            "Варіантів",
            "Перевірок",
            "Інтервал вище нуля",
            "Нижче нуля",
            "Містить нуль",
        ]
        + ["Без інтервалу", "Фінальних"],
        [
            [
                label,
                *(row[key] for key in ("variants", "checks", "above_zero", "below_zero")),
                *(row[key] for key in ("includes_zero", "no_interval", "finals")),
            ]
            for label, row in ((f"Цей сетап, {code(name)}", mine), ("Усі сетапи", total))
        ],
    )
    lines += [
        "Стан на час створення звіту. Варіант — сетап, інструмент, бік, таймфрейми й параметри"
        f"{', а також план угоди з його числами' if planned else ''}. "
        "Перевірка — варіант на своєму періоді; повтор її не додає. Що більше перевірок, то "
        "ймовірніше, що якийсь інтервал не містить нуля випадково. Перевірок поза застосунком тут "
        "немає.",
        "",
        COUNTED_INTERVAL,
    ]
    if layered:
        lines += [
            "",
            "Кожен шар старшого таймфрейму й обидва разом рахуються як окремі варіанти: запуск "
            f"показує їхні інтервали поруч із загальним. {ADDED[len(request['context'])]}",
        ]
    if required or "hours" in request:
        lines += [
            "",
            "Інші години входу або інша обов’язкова умова старшого таймфрейму — інший варіант. Той "
            "самий набір шарів — один варіант, хоч запуск ділив за ним входи, хоч вимагав його.",
        ]
    if "level_hours" in request:
        lines += ["", "Інше місто або інші години рівня — інший варіант."]
    if total["unreadable"]:
        lines += [f"Пошкоджених запусків, яких не враховано: {total['unreadable']}."]
    return lines


def _again(value: dict[str, Any], hashes: dict[str, str]) -> list[str]:
    request = value["request"]
    lines = [
        f"- `spec_id`: {code(value['spec_id'])}",
        f"- `source_id`: {code(value['source_id'])}",
        f"- `series_id`: {code(request['series_id'])}",
        f"- Ревізія даних, `revision_id`: {code(request['revision_id'])}",
        f"- Дані, `manifest_sha256`: {code(request['manifest_sha256'])}",
        f"- Формат запуску: {code(value['format'])}",
    ]
    for name, part, _ in _periods(value):
        lines += [
            f"- Журнал, {name}: подій {part['event_count']}, "
            f"`events_sha256` {code(part['events_sha256'])}"
        ]
    lines += [f"- Файл {code(name)}, SHA-256: {code(sha)}" for name, sha in sorted(hashes.items())]
    for name in ("request", "spec"):
        body = json.dumps(value[name], ensure_ascii=False, indent=2, sort_keys=True)
        lines += ["", f"`{name}`:", "", "```json", body, "```"]
    return lines


TARGETS = (
    "Вхід — випадок, що виконав усі умови й отримав ціль і стоп. Головне питання: чи "
    "доходить сетап до цілі частіше, ніж випадкові входи з такими самими відстанями."
)
TRADES = (
    "Вхід — випадок, що виконав усі умови сетапу. План угоди дає йому ціль, стоп і вихід. Головних "
    "питань два: чи лишається прибуток після спреду і чи більший він, ніж у випадкових входів із "
    "таким самим планом."
)


def _numbers(
    value: dict[str, Any],
    setup: dict[str, Any] | None,
    found: Entries | None,
    prices: Prices,
    checks: int | None,
) -> dict[str, list[str]]:
    """The sections that count: shares of targets, or trades in R if the run has a plan."""
    context = {"Старший таймфрейм": _context(value, prices)} if "context" in value else {}
    if found is not None:
        return {
            "Головне": _main(value, prices),
            **context,
            "За роками": _years(value, prices),
            "Шлях випадків": _path(value, setup, found),
            "Розрізи входів": _slices(value, slices(found), prices),
        }
    trades, cases = value["trades"], value["summary"]["candidates"]
    return {
        "Головне": [
            f"- Випадків: {cases}",
            *traded.main(trades, traded.Plan(value["request"]["plan"]), value["request"], checks),
        ],
        **context,
        "За роками": traded.years(value),
        "Шлях випадків": [
            f"Усі частки кроків — від усіх випадків ({cases}).",
            *_steps(value, setup),
            "Випадки можуть перетинатися в часі, тож це не окремі незалежні події.",
            *_waits(value),
            *_windows(value),
            "",
            *traded.ends(trades),
            "",
            traded.evidence(trades),
        ],
        "За розміром стопа": traded.quarters(trades),
    }


def render(
    identifier: str,
    value: dict[str, Any],
    found: Entries | None,
    hashes: dict[str, str],
    counted: dict[str, Any],
    *,
    saved_us: int,
    created_us: int,
    rank: int | None,
) -> str:
    name = value["request"].get("setup", DEFAULT)
    setup = next((row for row in catalogue() if row["id"] == name), None)
    identity = json.loads(value["source"]["dataset"]["identity_json"])
    symbol, prices = history.instrument_symbol(value), Prices(identity.get("digits"))
    planned = "plan" in value["request"]
    if planned and setup is not None and setup["formation"] is not None:
        # The target of the setup itself has nothing to do with these trades.
        steps = [step for step in setup["steps"] if step["state"] not in OWN_TARGET]
        setup = {**setup, **setup["formation"], "steps": steps}
    # A final check is not one of the attempts that a choice was made from.
    mine = next(row for row in counted["setups"] if row["setup"] == name)
    checks = None if "final_of" in value["request"] else mine["checks"]
    sections = {
        "Що це": _what(identifier, value, setup, symbol, saved_us, rank),
        "Правила": _rules(value, setup),
        "Дані": _data(value, identity),
        **_numbers(value, setup, found, prices, checks),
        "Скільки вже перевіряли": _trials(name, counted, value["request"]),
        "Обмеження": [f"- {limit}" for limit in (traded.LIMITS if planned else LIMITS)],
        "Для відтворення": _again(value, hashes),
    }
    lines = [
        "# Звіт запуску гіпотези",
        "",
        f"Звіт створено, UTC: {moment(created_us)}",
        "",
        "Застосунок Liqva перевіряє торгові сетапи на історичних даних. Випадок — одна знайдена "
        f"формація. {TRADES if planned else TARGETS} Час — UTC, "
        f"дробова частина — після коми. Чого в запуску немає, про те сказано словами: «{ABSENT}».",
    ]
    for number, (title, body) in enumerate(sections.items(), 1):
        lines += ["", f"## {number}. {title}", "", *body]
    # One empty line is enough between any two blocks.
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)) + "\n"


def run_report(jobs: HypothesisJobs, identifier: str) -> dict[str, str]:
    """Read only: neither the store nor the files of the run are changed."""
    value = jobs.read(identifier)
    root = jobs.store.root
    with jobs.store.db() as db:
        row = db.execute(
            "SELECT manifest_sha256,created_us FROM hypothesis_runs WHERE id=?", (identifier,)
        ).fetchone()
    if row is None:
        raise StorageError("not_found")
    request = value["request"]
    rank = None
    if "final_of" in request:
        rank = jobs.attempts.final_rank(identifier, request.get("setup", DEFAULT))
    markdown = render(
        identifier,
        value,
        # Of a run with a plan the journal says how the first target ended, not the trade.
        None if "plan" in request else journal(root, identifier, value),
        history.manifest_hashes(root, identifier, row["manifest_sha256"]),
        jobs.attempts.summary(),
        saved_us=row["created_us"],
        created_us=now(),
        rank=rank,
    )
    name = file_name(identifier, request, history.instrument_symbol(value))
    return {"file_name": name, "markdown": markdown}
