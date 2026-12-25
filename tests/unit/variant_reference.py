"""A slow, literal comparison of two lists of trades. No production imports.

A trade is a dict: `at` (the entry candle), `key` (the decision and the stop of the setup), `r`
(None if its end is not known) and `more` (r minus the mean of its random entries, or None).
"""

from fractions import Fraction

from tests.unit.test_hypothesis_pooled import below
from tests.unit.trade_reference import MIN, mean


def span(at, weeks):
    day = at // (1440 * MIN)
    return (day + 4) // 7 if weeks else day


def apart(was, became, name, seed, label, weeks):
    """The difference of two means, its interval and how many days or weeks each run has."""
    first, second = (
        [(span(trade["at"], weeks), trade[name]) for trade in trades if trade[name] is not None]
        for trades in (was, became)
    )
    days = [{day for day, _ in values} for values in (first, second)]
    means = [mean([value for _, value in values]) for values in (first, second)]
    whole = None if None in means else means[1] - means[0]
    if min(map(len, days)) < 30:
        return whole, None, None, *map(len, days)
    rows = []
    for day in sorted(days[0] | days[1]):
        a, b = ([value for at, value in values if at == day] for values in (first, second))
        rows.append((sum(a), len(a), sum(b), len(b)))
    draw, differences = below(len(rows), seed, label, "0"), []
    for _ in range(2000):
        picked = [rows[next(draw)] for _ in rows]
        a, n, b, m = (sum(row[i] for row in picked) for i in range(4))
        differences.append(Fraction(b) / m - Fraction(a) / n)
    differences.sort()
    edges = []
    for place in (Fraction(1999, 40), Fraction(1999 * 39, 40)):
        low = int(place)
        edges.append(differences[low] + (differences[low + 1] - differences[low]) * (place - low))
    return whole, *edges, *map(len, days)


def groups(was, became):
    """Each later trade takes the first equal earlier one that nobody has taken yet."""
    left = [trade for trade in was if trade["r"] is not None]
    common, added = [], []
    for trade in became:
        if trade["r"] is None:
            continue
        for place, other in enumerate(left):
            if other["key"] == trade["key"]:
                common.append((left.pop(place)["r"], trade["r"]))
                break
        else:
            added.append(trade["r"])
    return {
        "common": (len(common), mean([a for a, _ in common]), mean([b for _, b in common])),
        "removed": (len(left), mean([trade["r"] for trade in left])),
        "added": (len(added), mean(added)),
    }
