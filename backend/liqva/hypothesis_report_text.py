"""Numbers and words of the report of a run, the same in every section."""

from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import re

from liqva.domain.hypothesis_comparison import UNIT

ABSENT = "не записано"
FEW = 30  # A group with fewer entries is marked.
# Every timeframe the application may ever name; any other code is shown as it is.
TIMEFRAMES = {
    60: ("1 хв", "1m"),
    300: ("5 хв", "5m"),
    900: ("15 хв", "15m"),
    3_600: ("1 год", "1h"),
    14_400: ("4 год", "4h"),
    28_800: ("8 год", "8h"),
    86_400: ("1 день", "1d"),
    604_800: ("1 тиждень", "1w"),
    2_592_000: ("1 місяць", "1mo"),
}
# Candles of the calendar: «денна», «денні», «денних».
CALENDAR = {
    86_400: ("денна", "денні", "денних"),
    604_800: ("тижнева", "тижневі", "тижневих"),
    2_592_000: ("місячна", "місячні", "місячних"),
}
# Ten smallest price steps, in units, by the digits of the price.
PIPS = {5: UNIT // 10**4, 3: UNIT // 10**2}


def text(value: object) -> str:
    """Words from the data: they stay in one line and cannot become markup."""
    line = " ".join(re.sub(r"[\x00-\x1f\x7f\u0085\u2028\u2029]", " ", str(value)).split())
    return re.sub(r"([\\`*_|<>\[\]~])", r"\\\1", line)


def code(value: object) -> str:
    """An identifier as it is; anything unusual is shown as words."""
    plain = str(value)
    return f"`{plain}`" if re.fullmatch(r"[A-Za-z0-9_.:-]+", plain) else text(plain)


def table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> list[str]:
    lines = [head, ["---"] * len(head), *rows]
    return ["", *("| " + " | ".join(map(str, line)) + " |" for line in lines), ""]


def share(part: int, whole: int) -> str:
    """The share as the screen shows it: one decimal, half-up, 0% and 100% only when exact."""
    if whole == 0:
        return "—"
    if part in (0, whole):
        return "0%" if part == 0 else "100%"
    tenths = (2000 * part + whole) // (2 * whole)
    if tenths == 0:
        return "< 0,1%"
    return "> 99,9%" if tenths >= 1000 else f"{tenths // 10},{tenths % 10}%"


def points(value: str) -> str:
    """Percentage points as the screen shows them; one that would round to zero is told by its
    first digit that is not, with its sign."""
    exact_value = Decimal(value)
    if exact_value == 0:
        return "0"
    sign = "−" if exact_value < 0 else ""
    size, digits = abs(exact_value), 1
    while (rounded := int(size.scaleb(digits) + Decimal("0.5"))) == 0:
        digits += 1
    whole, part = divmod(rounded, 10**digits)
    return f"{'+' if digits > 1 and not sign else sign}{whole},{part:0{digits}}"


def exact(value: str | None) -> str:
    if value is None:
        return "—"
    short = value.rstrip("0").rstrip(".") if "." in value else value
    return short.replace(".", ",") or "0"


def decimal(value: Fraction, digits: int) -> str:
    return exact(format(Decimal(round(value * 10**digits)).scaleb(-digits), "f"))


def moment(us: int | str) -> str:
    stamp = datetime.fromtimestamp(int(us) // 1_000_000, timezone.utc)
    return f"{stamp:%Y-%m-%d %H:%M}" + (f":{stamp:%S}" if stamp.second else "")


def timeframe(seconds: object) -> str:
    known = TIMEFRAMES.get(seconds) if isinstance(seconds, int) else None
    return known[0] if known else text(seconds)


class Prices:
    """Distances in price and, when the instrument says how it is quoted, in pips."""

    def __init__(self, digits: object) -> None:
        self.pip = PIPS.get(digits) if type(digits) is int else None

    def head(self, name: str) -> list[str]:
        return [f"{name}, ціна", *([f"{name}, піпси"] if self.pip else [])]

    def cells(self, units: Fraction | None) -> list[str]:
        if units is None:
            return ["—"] * (2 if self.pip else 1)
        return [
            decimal(units / UNIT, 9),
            *([decimal(units / self.pip, 2)] if self.pip else []),
        ]

    def saved(self, value: str | None) -> list[str]:
        return self.cells(None if value is None else Fraction(value) * UNIT)

    def phrase(self, value: str | None) -> str:
        price, *pips = self.saved(value)
        return price + (f" ({pips[0]} піпса)" if pips and value is not None else "")
