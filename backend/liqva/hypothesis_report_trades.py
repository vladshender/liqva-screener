"""The sections of the report that a run with a plan tells in R, instead of shares of targets."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from liqva import hypothesis_trades, hypothesis_history as history
from liqva.domain.study_statistics import MIN_EVIDENCE
from liqva.domain.trade_statistics import difference, place
from liqva.hypothesis_context import CONDITION, OUTSIDE_HOURS, divisions
from liqva.hypothesis_report_text import FEW, code, exact, share, table, text

ENDS = {
    "target": ("Ціль", "ціна торкнулася цілі"),
    "stop": ("Стоп", "ціна торкнулася стопа або відкрилася за ним"),
    "time": ("Час вийшов", "вихід за останньою ціною перед кінцем строку"),
    "market_closed": ("Ринок закрився", "вихід за останньою ціною перед закриттям"),
    "unknown": ("Невідомо", "немає даних понад 5 хв, або дані чи період закінчилися"),
}
RULES = (
    "1R — відстань від ціни входу до стопа. Приклад: купівля за 1,3000 зі стопом 1,2990 ризикує "
    "10 піпсами; вихід на 25 піпсів вище — це +2,5R, на стопі — −1R.",
    "Вхід — перша ціна не раніше за рішення сетапу й не пізніше ніж через 5 хв. Ціль і стоп після "
    "входу не рухаються.",
    "Ціль і стоп спрацьовують від дотику ціни, хвилина за хвилиною. За ціллю більше за неї не "
    "отримуємо. Якщо хвилина відкрилася вже за стопом, вихід — за ціною відкриття, тож збиток "
    "більший за 1R.",
    "Стоп і ціль в одній хвилині рахуються збитком: порядок усередині хвилини невідомий.",
    "Ціни файлу — Bid. Після спреду купівля входить за Ask, а продаж виходить за Ask, тому продаж "
    "може завершитися інакше, ніж до витрат. 1R в обох рядках однакове.",
)
LIMITS = (
    "Це описовий результат на історії, не прогноз і не порада.",
    "Спред — найменший за кожну хвилину з файлу цього сервера. Справжні витрати більші, а в іншого "
    "брокера інші.",
    "Комісію й прослизання показують лише рядки з додатковими піпсами. Своп не враховано.",
    "Кожна угода рахується окремо, навіть якщо кілька відкриті водночас. Це не рахунок: розміру "
    "позиції, грошей і просадки тут немає.",
    "Випадкові входи підібрано за годиною, не за волатильністю.",
    "Групи й чверті не є окремими висновками: їх багато, і якась виглядатиме вдалою випадково.",
    "2026 рік відкладено для фінальної перевірки, підбирати за ним не можна.",
)
YES = "Так, на цій історії"
CHANCE = "Навіть якщо сетап нічого не дає, приблизно 1 перевірка з 20 випадково покаже різницю."
NEAR_ZERO = Decimal("0.05")  # Below it a mean is told as near zero; the answer is the same.
GROUPS = {"match": "Умову виконано", "other": "Не виконано", "unknown": "Невідомо"}
CITIES = {"london": "Лондона", "new_york": "Нью-Йорка", "tokyo": "Токіо"}  # After «час».
SUMMER = "Час місцевий, перехід на літній і зимовий враховано."
SAME_CLOCK = {"tokyo": "Час місцевий, у Токіо годинник не переводять."}


def hours_text(hours: dict[str, Any]) -> str:
    """The window of a request: «08:00–11:00, час Лондона». A city is a clock, not a session."""
    over = " наступного дня" if "00:00" != hours["end"] < hours["start"] else ""
    return f"{hours['start']}–{hours['end']}{over}, час {CITIES.get(hours['city'], code(hours['city']))}"


def in_r(value: str | None) -> str:
    """R as the screen shows it, half-up: two decimals, three below 0.01, and the first digit that is
    not zero when three would show none. The sign is always there, except for an exact zero."""
    if value is None:
        return "—"
    number = Decimal(value)
    if number == 0:
        return "0R"
    size, digits = abs(number), 2 if abs(number) >= Decimal("0.01") else 3
    while (rounded := int(size.scaleb(digits) + Decimal("0.5"))) == 0:
        digits += 1
    whole, part = divmod(rounded, 10**digits)
    return f"{'−' if number < 0 else '+'}{whole},{part:0{digits}}R"


def in_pips(value: str | None) -> str:
    """Pips as the screen shows them: two decimals at most."""
    if value is None:
        return "—"
    number = Decimal(value)
    hundredths = int(abs(number) * 100 + Decimal("0.5"))
    sign = "−" if number < 0 and hundredths else ""
    return sign + exact(str(Decimal(hundredths).scaleb(-2)))


def between(found: dict[str, Any], name: str) -> str:
    low, high = (found[f"{name}_ci_{edge}_r"] for edge in ("low", "high"))
    return "немає" if low is None else f"від {in_r(low)} до {in_r(high)}"


class Plan:
    """The plan of a run in the words of the catalogue; one that left it keeps its own name."""

    def __init__(self, chosen: dict[str, Any]) -> None:
        self.chosen: dict[str, Any] = chosen
        self.known = next(
            (row for row in hypothesis_trades.catalogue() if row["id"] == chosen["id"]), None
        )

    @property
    def short(self) -> str:
        if self.known is None:
            return code(self.chosen["id"])
        return text(self.known["short"].format(**self.chosen["parameters"]))

    def rules(self) -> list[str]:
        numbers = self.chosen["parameters"]
        lines = [f"План угоди: {self.short}, версія {code(self.chosen['id'])}.", ""]
        if self.known is None:
            lines += ["Опису цього плану в каталозі застосунку немає."]
            lines += table(
                ["Параметр плану", "Значення"], [[code(k), text(v)] for k, v in numbers.items()]
            )
        else:
            lines += [text(self.known["description"])]
            if self.known["parameters"]:
                lines += table(
                    ["Параметр плану", "Назва в даних", "Значення", "Що означає"],
                    [
                        [
                            text(item["label"]),
                            code(item["name"]),
                            text(numbers[item["name"]]),
                            text(item["note"]),
                        ]
                        for item in self.known["parameters"]
                    ],
                )
        return [*lines, "", *(f"- {rule}" for rule in RULES)]

    def reason(self, name: str) -> str:
        known = {} if self.known is None else self.known["reasons"]
        known = {**known, **OUTSIDE_HOURS, **CONDITION}
        return text(known[name]) if name in known else code(name)


def _unit(trades: dict[str, Any]) -> tuple[str, str]:
    return ("тижнів", "Тижнів") if trades["interval_unit"] == "weeks" else ("днів", "Днів")


def _no_trades(trades: dict[str, Any]) -> str:
    """Why there is no trade at all, when the rules of an entry have a part in it."""
    count, asked = trades["no_trade"], {**OUTSIDE_HOURS, **CONDITION}
    refused = sum(count.get(name, 0) for name in asked)
    if not refused:
        return "Угод немає, тому результату немає."
    if refused < trades["entries"]:
        return "Угод немає: частину входів не пропустили умови, решта не стали угодами за планом."
    if "condition_not_met" not in count:
        who = "години входу не пропустили"
    elif "outside_hours" in count:
        who = "години входу й умова старшого таймфрейму не пропустили"
    else:
        who = "умова старшого таймфрейму не пропустила"
    return f"Угод немає: {who} жодного входу."


def verdicts(trades: dict[str, Any]) -> str | list[tuple[str, str, str]]:
    """Whether anything is left after the spread, and whether more than by chance: a question, its
    answer and the explanation. The screen says the same words, and both are tested on one file."""
    net, unit = trades["net"], trades["interval_unit"]
    if trades["trades"] == 0:
        return _no_trades(trades)
    if net is None:
        years = trades.get("years_without_spread")
        where = f" за роки: {', '.join(map(str, years))}" if years else ""
        return (
            f"У файлі немає спреду{where}. Результату після витрат і порівняння з випадковими "
            "входами порахувати не можна."
        )
    if net["known"] == 0:
        return "Завершення жодної угоди не відоме, тому результату немає."

    def few(many: int, what: str) -> tuple[str, str]:
        told = f"Для висновку замало {_unit(trades)[0]} з {what}: {many}, "
        return "Ще не видно", f"{told}потрібно щонайменше {MIN_EVIDENCE}."

    yes, unseen = YES, "Не видно"
    mean, wide = in_r(net["mean_r"]), between(net, "mean")
    if abs(Decimal(net["mean_r"])) < NEAR_ZERO:
        words = (
            f"Середнє біля нуля: {mean} на угоду. З урахуванням випадковості воно лежить "
            f"десь {wide}."
        )
    else:
        words = (
            f"Поки в {'мінусі' if Decimal(net['mean_r']) < 0 else 'плюсі'}: у середньому {mean} "
            "на угоду. Але за цими угодами це не відрізнити від випадковості: середнє лежить "
            f"десь {wide}."
        )
    above = (
        yes,
        f"У середньому {mean} на угоду. З урахуванням випадковості середнє вище нуля: {wide}. "
        "Комісію, своп і прослизання не враховано.",
    )
    # Runs of the first rules have no reserve and keep their words.
    if (reserve := net.get("reserve")) is not None and reserve["mean_ci_low_r"] is not None:
        more = f"ще {in_pips(reserve['pips'])} піпса витрат на кожну угоду"
        above = (
            (
                yes,
                f"У середньому {mean} на угоду. З урахуванням випадковості середнє вище нуля: "
                f"{wide}. Воно лишається вище нуля, навіть якщо додати {more}. Комісію, своп і "
                "прослизання в цих числах не враховано.",
            )
            if Decimal(reserve["mean_ci_low_r"]) > 0
            else (
                unseen,
                f"Плюс є: у середньому {mean} на угоду, з урахуванням випадковості {wide}. Але "
                f"звичайне прослизання може його забрати: якщо додати {more}, плюсу вже не видно.",
            )
        )
    own = {
        "above_zero": above,
        "below_zero": (
            "Ні, втрачає",
            f"У середньому {mean} на угоду. Навіть з урахуванням випадковості середнє нижче "
            f"нуля: {wide}.",
        ),
        "includes_zero": (unseen, words),
        "no_interval": few(net[unit], "угодами"),
    }[place(net["mean_ci_low_r"], net["mean_ci_high_r"])]
    against = net["against_random"]
    if against["pairs"] == 0:
        chance = "Невідомо", "Жодну угоду немає з чим порівняти."
    else:
        apart, wide = in_r(against["difference_r"]), between(against, "difference")
        chance = {
            "above_zero": (
                yes,
                f"У середньому на {apart} на угоду. З урахуванням випадковості різниця вище "
                f"нуля: {wide}.",
            ),
            "below_zero": (
                "Ні, гірший",
                f"Різниця {apart} на угоду, увесь діапазон нижче нуля: {wide}.",
            ),
            "includes_zero": (
                unseen,
                f"Різниця {apart} на угоду, але її може дати й випадковість: вона лежить "
                f"десь {wide}.",
            ),
            "no_interval": few(against[unit], "порівняними угодами"),
        }[place(against["difference_ci_low_r"], against["difference_ci_high_r"])]
    return [("Чи заробляє після спреду?", *own), ("Чи кращий за випадкові входи?", *chance)]


def luck(told: str | list[tuple[str, str, str]], checks: int | None) -> str | None:
    """Under a «Так»: how easily luck gives one. The checks are all those of the setup."""
    if isinstance(told, str) or not any(answer == YES for _, answer, _ in told):
        return None
    if checks is None or checks < 2:
        return CHANCE
    return (
        f"Перевірок цього сетапу вже {checks}. Навіть якщо сетап нічого не дає, приблизно 1 з 20 "
        "випадково покаже різницю."
    )


def _table(trades: dict[str, Any]) -> list[str]:
    """Before costs, after the spread and with more pips on every trade."""
    sides = [("До витрат", trades["gross"]), ("Після спреду", trades["net"])]
    rows = [
        [
            name,
            side["known"],
            in_r(side["mean_r"]),
            in_r(side["median_r"]),
            share(side["profitable"]["numerator"], side["profitable"]["denominator"]),
            in_r(side["mean_win_r"]),
            in_r(side["mean_loss_r"]),
            in_r(side["worst_r"]),
            in_r(side["without_best"]["mean_r"]),
            in_r(side["unknown_as_loss_r"]),
        ]
        for name, side in sides
        if side is not None
    ]
    if trades["net"] is not None:
        rows += [
            [
                f"Ще +{exact(row['pips'])} {'піпс' if Decimal(row['pips']) == 1 else 'піпса'}",
                trades["net"]["known"],
                in_r(row["mean_r"]),
            ]
            + [""] * 7
            for row in trades["net"]["extra_costs"][1:]
        ]
    best = trades["net" if trades["net"] is not None else "gross"]["without_best"]["removed"]
    return [
        *table(
            ["Рядок", "Угод із результатом", "Середній R", "Серединний R", "Прибуткових"]
            + ["Середня прибуткова", "Середня збиткова", "Найгірша", "Середній без 1% найкращих"]
            + ["Середній, якби «невідомо» були −1R"],
            rows,
        ),
        "- Додаткові піпси — на всю угоду, вхід і вихід разом: комісія й прослизання.",
        f"- Без 1% найкращих: відкинуто угод — {best}.",
    ]


def _reserve(trades: dict[str, Any]) -> list[str]:
    net = trades["net"]
    # A mean without a range says nothing yet, so its reserve does not either.
    if net is None or net["break_even_pips"] is None or net["mean_ci_low_r"] is None:
        return []
    if Decimal(net["break_even_pips"]) <= 0:
        return ["- Запасу на комісію немає: після спреду сетап уже не в плюсі."]
    return [
        f"- Понад спред сетап витримує ще {in_pips(net['break_even_pips'])} піпса витрат на угоду, "
        "далі середній результат стає нульовим."
    ]


def _way(trades: dict[str, Any]) -> list[str]:
    """What the hours and the required larger timeframe left of the entries, step by step."""
    count, asked = trades["no_trade"], {**OUTSIDE_HOURS, **CONDITION}
    if not any(name in count for name in asked):
        return []
    steps = [f"входів {trades['entries']}"]
    if "outside_hours" in count:
        steps += [f"поза годинами {count['outside_hours']}"]
    if "condition_not_met" in count:
        steps += [
            f"умову не виконано {count['condition_not_met']}",
            f"умова невідома {count['condition_unknown']}",
        ]
    rest = sum(number for name, number in count.items() if name not in asked)
    steps += [f"немає угоди за планом {rest}", f"угод {trades['trades']}"]
    return [f"- Шлях: {' → '.join(steps)}"]


def _same_hour(request: dict[str, Any] | None) -> tuple[str, str]:
    """The hour of random entries, and what else they obey."""
    hours = None if request is None else request.get("hours")
    hour = "години UTC"
    if hours is not None:
        hour = f"години за часом {CITIES.get(hours['city'], code(hours['city']))}"
    more = [
        *(["момент входу в тих самих годинах"] if hours is not None else []),
        *(
            ["та сама умова старшого таймфрейму"]
            if request and "context_required" in request
            else []
        ),
    ]
    return hour, "".join(f", {what}" for what in more)


def main(
    trades: dict[str, Any],
    plan: Plan,
    request: dict[str, Any] | None = None,
    checks: int | None = None,
) -> list[str]:
    net, (unit, _) = trades["net"], _unit(trades)
    told = verdicts(trades)
    lines = (
        [f"- **{told}**"]
        if isinstance(told, str)
        else [f"- **{question} {answer}.** {words}" for question, answer, words in told]
    )
    if (said := luck(told, checks)) is not None:
        lines += [f"- {said}"]
    lines += [f"- Входів: {trades['entries']}, із них угод: {trades['trades']}"]
    lines += [
        f"- Угоди немає, {plan.reason(name)[:1].lower()}{plan.reason(name)[1:]}: {count}"
        for name, count in trades["no_trade"].items()
        if count
    ]
    lines += _way(trades)
    if trades["trades"] == 0:
        return lines
    lines += _table(trades)
    lines += _reserve(trades)
    if net is not None:
        most = trades["random_per_trade"]
        # Runs of the first rules have one number for both.
        least = trades.get("random_at_least", most)
        against, (hour, more) = net["against_random"], _same_hour(request)
        lines += [
            f"- 95% інтервал середнього R після спреду: {between(net, 'mean')}; "
            f"{unit} — {net[trades['interval_unit']]}",
            f"- Середній R випадкових входів після спреду: {in_r(against['random_mean_r'])}",
            f"- Сетап мінус випадкові, після спреду: {in_r(against['difference_r'])}; 95% інтервал: "
            f"{between(against, 'difference')}; {unit} — {against[trades['interval_unit']]}; "
            f"порівняно угод — {against['pairs']}",
            f"- Менше {least} можливих випадкових входів тієї самої години, "
            f"не порівняно: {trades['few_random_candles']}",
            f"- Випадковий вхід — інша свічка тієї самої {hour}, той самий бік, план і відстані "
            f"до стопа й цілі, спред її власної хвилини{more}; їх {'до ' if least < most else ''}{most} на "
            "угоду.",
        ]
    nights = trades["nights"]
    return lines + [
        f"- Медіана стопа: {in_pips(trades['median_stop_pips'])} піпса",
        f"- Ночей разом: {nights['nights']}, в угодах: {nights['trades']}. Своп не враховано.",
        f"- Профіль порівняння: {code(trades['profile'])}; правила угоди: {code(trades['rules'])}",
    ]


def ends(trades: dict[str, Any]) -> list[str]:
    """How the trades ended, both ways of counting next to random entries."""
    if trades["trades"] == 0:
        return ["Угод немає, тому немає й того, чим вони завершилися."]
    gross, net, whole = trades["gross"], trades["net"], trades["trades"]
    head = ["Завершення", "Що сталося", "До витрат", "Частка"]
    rows: list[list[object]] = [
        [f"{name} ({code(key)})", what, gross["ends"][key], share(gross["ends"][key], whole)]
        for key, (name, what) in ENDS.items()
    ]
    if net is not None:
        random = net["against_random"]["random_ends"]
        head += ["Після спреду", "Частка", "Випадкові, після спреду", "Частка"]
        for row, key in zip(rows, ENDS, strict=True):
            row += [net["ends"][key], share(net["ends"][key], whole)]
            row += [random[key], share(random[key], sum(random.values()))]
    doubtful = f"{gross['doubtful']} до витрат"
    if net is not None:
        doubtful += f", {net['doubtful']} після спреду"
    return [
        "Чим завершилися угоди:",
        *table(head, rows),
        f"Стоп і ціль в одній хвилині, пораховано збитком: {doubtful}.",
    ]


def quarters(trades: dict[str, Any]) -> list[str]:
    """What the size of a stop does to the result."""
    gross, net = trades["gross"], trades["net"]
    if not gross["quarters"]:
        return ["Угод немає, поділу немає."]
    head = ["Чверть", "Стоп, піпси", "Угод", "Середній R до витрат"]
    head += [] if net is None else ["Середній R після спреду"]
    after = [None] * 4 if net is None else [row["mean_r"] for row in net["quarters"]]
    rows = [
        [
            row["quarter"],
            f"{in_pips(row['smallest_pips'])}–{in_pips(row['largest_pips'])}",
            row["trades"],
            in_r(row["mean_r"]),
            *([] if net is None else [in_r(told)]),
            "мало" if row["trades"] < FEW else "",
        ]
        for row, told in zip(gross["quarters"], after)
    ]
    return [
        "Угоди поділено за розміром стопа. Однакові стопи завжди в одній чверті, тому чверті можуть "
        f"бути нерівні. «мало» — менш ніж {FEW} угод.",
        *table([*head, "Позначка"], rows),
        "Це лише опис. Найменший стоп після перегляду цих чисел — підгонка; її перевіряють новим "
        "запуском на іншому періоді.",
    ]


def years(value: dict[str, Any]) -> list[str]:
    if "years" not in value:
        return ["Запуск на одному періоді, поділу за роками немає."]
    found = [(row["year"], row["trades"]) for row in value["years"]]
    unit, title = _unit(value["trades"])
    rows = []
    for year, trades in found:
        net = trades["net"]
        row = [year, trades["entries"], trades["trades"], in_r(trades["gross"]["mean_r"])]
        if net is None:
            row += ["немає спреду", *["—"] * 5]
        else:
            against = net["against_random"]
            row += [in_r(net["mean_r"]), between(net, "mean"), in_r(against["difference_r"])]
            row += [between(against, "difference"), net[trades["interval_unit"]]]
            row += [net["ends"]["unknown"]]
        rows.append([*row, in_pips(trades["median_stop_pips"])])
    means = [t["net"]["mean_r"] for _, t in found if t["net"] is not None]
    apart = [difference(t)["difference_r"] for _, t in found]

    def positive(values: list[str | None]) -> int:
        return sum(value is not None and Decimal(value) > 0 for value in values)

    return [
        *table(
            ["Рік", "Входів", "Угод", "Середній R до витрат", "Середній R після спреду"]
            + ["95% інтервал", "Сетап мінус випадкові", "95% інтервал", title, "Невідомо"]
            + ["Медіана стопа, піпси"],
            rows,
        ),
        f"Після спреду в плюсі {positive(means)} з {len(found)} років, кращий за випадкові — у "
        f"{positive(apart)}. Загальний результат — усі угоди разом, а не середнє за роками. "
        f"Інтервал рахується за цілими {'тижнями' if unit == 'тижнів' else 'днями'}.",
    ]


def _helps(found: dict[str, Any], unit: str) -> str:
    return {
        "no_interval": f"Замало {unit} для висновку: в обох групах, «Умову виконано» й «Не "
        f"виконано», потрібно щонайменше по {MIN_EVIDENCE} {unit} із порівняними угодами.",
        "includes_zero": "Різниці не видно: інтервал містить нуль.",
        "above_zero": "На цих даних старший таймфрейм допомагає: з виконаною умовою різниця з "
        "випадковими входами більша, ніж без неї. Один збіг можливий випадково.",
        "below_zero": "На цих даних старший таймфрейм заважає: з виконаною умовою різниця з "
        "випадковими входами менша, ніж без неї.",
    }[place(found["difference_ci_low_r"], found["difference_ci_high_r"])]


def context(value: dict[str, Any], name: Callable[[dict[str, Any]], str]) -> list[str]:
    """The same numbers for every group of entries; `name` tells a layer."""
    told, whole = value["context"], value["trades"]
    if whole["net"] is None:
        return ["У файлі немає спреду, тому групи порівняти не можна.", ""]
    unit, title = _unit(whole)
    head = ["Група", "Входів", "Угод", "Середній R", "Сетап мінус випадкові", "95% інтервал"]
    head += [title, "Медіана стопа, піпси"]

    def cells(group: dict[str, Any]) -> list[object]:
        against = group["net"]["against_random"]
        return [
            group["entries"],
            group["trades"],
            in_r(group["net"]["mean_r"]),
            in_r(against["difference_r"]),
            between(against, "difference"),
            against[whole["interval_unit"]],
            in_pips(group["median_stop_pips"]),
        ]

    lines = ["Усі числа груп — після спреду.", ""]
    for number, (layers, groups) in enumerate(divisions(told)):
        apart = _divided(told, number)["match_minus_other"]
        lines += [f"### {name(layers[0])}" if len(layers) == 1 else "### Обидва разом", ""]
        if len(layers) > 1:
            lines += [
                "«Умову виконано» — виконано обидві умови. «Не виконано» — обидві відповіді відомі, "
                "але виконано не обидві.",
            ]
        rows = [["Усі входи", *cells(whole)]]
        rows += [[GROUPS[state], *cells(group)] for state, group in groups.items()]
        lines += table(head, rows)
        lines += [
            "- Різниця з випадковими у «Умову виконано» мінус та сама різниця у «Не виконано»: "
            f"{in_r(apart['difference_r'])}; 95% інтервал: {between(apart, 'difference')}",
            f"- **{_helps(apart, unit)}**",
            "",
        ]
        if "years" in value:
            rows = []
            for row in value["years"]:
                part = _divided(row["context"], number)
                shown: list[object] = [row["year"]]
                for state in ("match", "other"):
                    group = part["groups"][state]
                    net = group["net"]
                    shown += [
                        group["trades"],
                        "—" if net is None else in_r(net["against_random"]["difference_r"]),
                    ]
                apart = part["match_minus_other"]
                shown += [part["groups"]["unknown"]["trades"], in_r(apart["difference_r"])]
                rows.append([*shown, between(apart, "difference")])
            lines += table(
                ["Рік", "Виконано: угод", "Виконано: різниця", "Не виконано: угод"]
                + ["Не виконано: різниця", "Невідомо: угод", "Різниця груп", "95% інтервал"],
                rows,
            )
    return lines


def _divided(told: dict[str, Any], number: int) -> dict[str, Any]:
    """One division of the entries: each layer in its order, then both together."""
    layers: list[dict[str, Any]] = told["layers"]
    both: dict[str, Any] = told.get("both", {})
    return layers[number] if number < len(layers) else both


def evidence(trades: dict[str, Any]) -> str:
    return (
        "Кожна угода з ціною входу, спредом, стопом, ціллю й виходом у пунктах — у файлі "
        f"{code(history.TRADES_FILE)} запуску, рядків: {trades['entries']}."
    )
