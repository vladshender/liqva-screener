"""What closed trades have brought, in numbers that do not pretend to know more.

A value that cannot be counted is empty and has a reason. There is no yearly return and no Sharpe
ratio: one history of one set of entries says nothing about them.
"""

from collections.abc import Iterable, Sequence
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from typing import Any, NamedTuple

EMPTY = {
    "no_trades": "Закритих угод немає",
    "no_wins": "Прибуткових угод немає",
    "no_losses": "Збиткових угод немає",
    "no_risk": "Ризик угод менший за цент",
}


class Row(NamedTuple):
    """One closed trade."""

    closed_us: int
    net: Fraction
    r: Fraction | None  # In its own risk; nothing if the risk is less than a cent.


def told(value: Fraction | Decimal | int, places: int = 2) -> str:
    """Exactly rounded, half to even, the same on every machine."""
    exact = Fraction(value) * 10**places
    whole = round(exact)  # Of a fraction: half to even, without a binary number in between.
    sign, digits = "-" if whole < 0 else "", f"{abs(whole):0{places + 1}d}"
    return f"{sign}{digits[:-places]}.{digits[-places:]}" if places else f"{sign}{digits}"


def losing_streak(rows: Iterable[Row]) -> int:
    longest = now = 0
    for row in rows:
        now = now + 1 if row.net < 0 else 0
        longest = max(longest, now)
    return longest


def _sum(rows: Sequence[Row]) -> dict[str, Any]:
    known = [row.r for row in rows if row.r is not None]
    return {
        "trades": len(rows),
        "wins": sum(row.net > 0 for row in rows),
        "losses": sum(row.net < 0 for row in rows),
        "net": told(sum((row.net for row in rows), Fraction())),
        "r": told(sum(known, Fraction()), 4),
    }


def _by(rows: Sequence[Row], form: str) -> list[dict[str, Any]]:
    """By the time a trade was closed, in UTC as the years of research are."""
    groups: dict[str, list[Row]] = {}
    for row in rows:
        moment = datetime.fromtimestamp(row.closed_us // 1_000_000, timezone.utc)
        groups.setdefault(moment.strftime(form), []).append(row)
    return [{"period": key, **_sum(groups[key])} for key in sorted(groups)]


def figures(rows: Sequence[Row]) -> dict[str, Any]:
    """Of closed trades in the order they were closed."""
    wins, losses = ([r.net for r in rows if s * r.net > 0] for s in (1, -1))
    known = [row.r for row in rows if row.r is not None]
    values: dict[str, tuple[Fraction | None, int, str]] = {
        "wins_percent": (Fraction(100 * len(wins), len(rows)) if rows else None, 2, "no_trades"),
        "profit_factor": (sum(wins, Fraction()) / -sum(losses) if losses else None, 4, "no_losses"),
        "average_net": (
            sum((r.net for r in rows), Fraction()) / len(rows) if rows else None,
            2,
            "",
        ),
        "average_win": (sum(wins, Fraction()) / len(wins) if wins else None, 2, "no_wins"),
        "average_loss": (sum(losses, Fraction()) / len(losses) if losses else None, 2, "no_losses"),
        "average_r": (sum(known, Fraction()) / len(known) if known else None, 4, "no_risk"),
    }
    return {
        **_sum(rows),
        **{key: None if v is None else told(v, places) for key, (v, places, _) in values.items()},
        "losing_streak": losing_streak(rows),
        "empty": {
            key: "no_trades" if not rows else why
            for key, (value, _, why) in values.items()
            if value is None
        },
        "years": _by(rows, "%Y"),
        "months": _by(rows, "%Y-%m"),
    }
