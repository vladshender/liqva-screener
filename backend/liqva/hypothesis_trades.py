"""Trades of a hypothesis: every confirmed entry followed by its plan, next to random entries.

Nothing here changes a case: the same cases enter whatever the plan is. A run may allow entries only
in some hours or with a larger timeframe that agrees; random entries then obey the same. The plans
are declared in `liqva.domain.plans`; this mechanism knows neither their names nor those of the
setups.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from decimal import Decimal
from typing import Any, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, create_model

from liqva import fx_m1
from liqva.domain.conditions.base import State
from liqva.domain.entry_hours import EntryHours
from liqva.domain.hypothesis_comparison import (
    HOUR,
    LongLifeMarket,
    period_identity,
    random_order_of,
    random_places,
)
from liqva.domain.hypothesis_types import Transition, _wire
from liqva.domain.long_life import LongLifeResult
from liqva.domain.plans import PLANS
from liqva.domain.plans.base import Opening, Plan
from liqva.domain.setups.base import SetupSpec
from liqva.domain.setups.long_life import Candle
from liqva.domain.trade import ENDS, REASONS, RULES, Break, Limit, Minutes, Result, Tips
from liqva.domain.trade_statistics import (
    RANDOM_LEAST,
    InR,
    Random,
    Row,
    Side,
    TradeSample,
    needs_weeks,
)
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_context import CONDITION, OUTSIDE_HOURS, Context, refusal
from liqva.hypothesis_life import Known, Place, Quotes, Reading
from liqva.study_worker import encoded

OWN_TARGET = ("tracking", "reached")  # Steps of a setup that has a target of its own.
CONFIRMED = ("tracking", "no_target")  # Whoever entered, with a Swing for a target or without.


def parameters(plan: Plan) -> type[BaseModel]:
    """The numbers of a plan as a request holds them: every one is written with its usual value."""
    fields: dict[str, Any] = {
        item.name: (int, Field(default=item.usual, ge=item.minimum, le=item.maximum))
        for item in plan.parameters
    }
    return create_model("PlanRules", __config__=ConfigDict(extra="forbid", strict=True), **fields)


def catalogue() -> list[dict[str, Any]]:
    """The plans of a trade, and why an entry may not become one."""
    return [
        {
            "id": key,
            "name": plan.name,
            "short": plan.short,
            "choice": plan.choice,
            "description": plan.description,
            "target_long": plan.target_long,
            "target_short": plan.target_short,
            "through_close": plan.through_close,
            "uses": asdict(plan.uses),
            "parameters": [
                {
                    "name": item.name,
                    "label": item.label,
                    "note": item.note,
                    "default": item.usual,
                    "minimum": item.minimum,
                    "maximum": item.maximum,
                    "words": list(item.words),
                }
                for item in plan.parameters
            ],
            "reasons": reasons(plan),
        }
        for key, plan in PLANS.items()
    ]


def reasons(plan: Plan) -> dict[str, str]:
    return {**plan.reasons, **REASONS}


@dataclass(frozen=True)
class Chosen:
    """A plan with its numbers, as a request names them."""

    plan: Plan
    numbers: Mapping[str, int]
    # What an entry needs besides its setup.
    hours: EntryHours | None = None
    required: bool = False

    @property
    def reasons(self) -> tuple[str, ...]:
        """Why an entry of this run may not be a trade, in their order."""
        return (
            *(OUTSIDE_HOURS if self.hours is not None else ()),
            *(CONDITION if self.required else ()),
            *reasons(self.plan),
        )

    def measure(self, spec: SetupSpec, profile: fx_m1.Profile) -> InR:
        long = needs_weeks(spec.target_bars * spec.observation_tf_s)
        return InR(
            profile.pip_points,
            long or self.plan.through_close,
            reasons=self.reasons,
        )


def described(value: TradeSample, measure: InR, identity: str) -> dict[str, Any]:
    return {"rules": RULES, **measure.describe(value, identity)}


class _Past:
    """What a plan may know: the reading grows back in time only when a plan asks for more."""

    def __init__(
        self,
        read: Callable[[int, int], Reading],
        quotes: Quotes,
        place: Place,
        period: TimeRange,
        sign: int,
    ) -> None:
        self.read, self.quotes, self.place, self.period = read, quotes, place, period
        self.sign, self.decision = sign, period.start_us
        self.known: dict[int, Known] = {}
        self.tips: tuple[int, Tips] | None = None  # Since when, and the prices.

    def candles(self, timeframe_s: int, count: int) -> Sequence[Candle]:
        known = self.known.get(timeframe_s)
        if known is None:
            known = Known(timeframe_s, self.read, self.place, self.period)
            self.known[timeframe_s] = known
        if known.count < count:
            known.load(count)
        rows = known.at(self.decision)
        # Back from the candle that is still open at the decision.
        oldest = self.place.hours.reach(self.decision + 1, count, timeframe_s)
        return rows[bisect_left(rows, oldest, key=lambda row: row.end_us) :]

    def farthest(self, since_us: int) -> int | None:
        if self.tips is None or since_us < self.tips[0]:
            first = min([since_us, *(known.first for known in self.known.values())])
            bars = self.quotes.minutes(TimeRange(first, self.period.end_us))
            self.tips = first, Tips(self.sign, bars)
        found = self.tips[1].between(since_us, self.decision)
        return None if found is None else self.sign * found


class _Pool(NamedTuple):
    """Random candles of one hour: where each would enter, and how many could stand a spread."""

    candles: Mapping[int, int]  # Only those that an entry of this run is allowed on.
    places: Mapping[int, int]  # From a candle to its first minute; without a quote it is absent.
    spreads: Sequence[int]  # In order.
    drawn: Sequence[int]  # The candle at every place of the calendar.


class Trades:
    """One period: its minutes are read once, then every entry is followed on them."""

    def __init__(
        self,
        result: LongLifeResult,
        chosen: Chosen,
        quotes: Quotes,
        read: Callable[[int, int], Reading],
        place: Place,
        period: TimeRange,
        candles: Sequence[Candle],
        chunk_us: int,
    ) -> None:
        self.result, self.chosen, self.period = result, chosen, period
        self.spec, self.profile = result.spec, place.hours.profile
        breaks: list[tuple[int, Break]] = []

        def bars() -> Iterator[fx_m1.M1Bar]:
            for left in range(period.start_us, period.end_us, chunk_us):
                found, broken = quotes.followed(
                    TimeRange(left, min(left + chunk_us, period.end_us))
                )
                breaks.extend(broken)
                yield from found

        self.minutes = Minutes(
            self.spec, place.hours, period.end_us, chosen.plan.through_close, bars(), lambda: breaks
        )
        self.sign = self.minutes.sign
        self.past = _Past(read, quotes, place, period, self.sign)
        self.market = LongLifeMarket(result, candles, place.hours, period)
        self.pools = self._by_hour(self.market.pools(period))
        self.hours: dict[int, _Pool] = {}
        self.context: Context | None = None  # Only of a run that requires its layers.
        self.limits: dict[int, Limit] = {}
        self.evenings = fx_m1.day_starts(period.start_us, period.end_us)
        self.identity = period_identity(result, period)
        self.measure = replace(
            chosen.measure(self.spec, self.profile), spread=self.minutes.has_spread
        )
        self.lines: list[bytes] = []

    def _points(self, price: Decimal) -> int:
        points = price.scaleb(self.profile.digits)
        if points != int(points):
            raise ValueError("plan_price_between_points")
        return int(points)

    def follow(self, context: Context | None = None) -> TradeSample:
        """Every entry in the order of decisions; it is also counted in every group of its own."""
        value = TradeSample()
        if self.chosen.required:
            assert context is not None
            self.context = context
        zones: dict[str, Transition] = {}
        for event in self.result.events:
            if event.zone is not None:
                zones[event.candidate] = event
            if event.state not in CONFIRMED:
                continue
            row, line = self._entry(event, self._stop(event, zones))
            for part in (value, *(() if context is None else context.groups[event.candidate])):
                part.entries += 1
                if isinstance(row, Row):
                    part.rows.append(row)
                else:
                    part.no_trade[row] += 1
            names = {"candidate": event.candidate, "decision_us": event.decision_us}
            self.lines.append(encoded(_wire({**names, **line})) + b"\n")
        return value

    def _stop(self, event: Transition, zones: Mapping[str, Transition]) -> int:
        """The level of the setup; a zone names it by its far edge."""
        if event.stop is not None:
            return self._points(event.stop)
        zone = zones[event.candidate].zone
        assert zone is not None
        return self._points(zone.lower if self.sign > 0 else zone.upper)

    def _entry(self, event: Transition, stop: int) -> tuple[Row | str, dict[str, Any]]:
        """A trade, or the reason why there is none, with its line of evidence."""
        states = () if self.context is None else self.context.states[event.candidate]
        refused = refusal(self.chosen.hours, event.decision_us, states)
        if refused is not None:
            return refused, {"reason": refused}
        minutes, sign = self.minutes, self.sign
        at = minutes.entry(event.decision_us)
        if at is None:
            return "no_quote", {"reason": "no_quote"}
        price, spread = minutes.bid.opens[at], minutes.spreads[at]
        line = {"entry_us": minutes.times[at], "price": sign * price, "spread": spread}
        candle = event.inputs[0].prices
        assert candle is not None
        self.past.decision = event.decision_us
        opening = Opening(
            self.spec,
            sign * price,
            self._points(candle.close),
            stop,
            None if event.target is None else self._points(event.target.price),
            self._points,
            self.past,
        )
        plan = self.chosen.plan
        levels = plan.levels(opening, self.chosen.numbers)
        if isinstance(levels, str):
            if levels not in plan.reasons:
                raise ValueError("unknown_plan_reason")
            return levels, {**line, "reason": levels}
        line |= {"stop": levels.stop, "target": levels.target}
        below, above = sign * levels.stop, sign * levels.target
        reason = None
        if below >= price:
            reason = "past_stop"
        elif above <= price:
            reason = "past_target"
        elif price - below <= spread:
            reason = "spread"
        if reason is not None:
            return reason, {**line, "reason": reason}
        limit = minutes.limit(event.decision_us, at)
        gross = minutes.gross(at, limit, below, above)
        net = minutes.net(at, limit, below, above)
        random = self._random(event.event_time_us, price - below, above - price)
        entered, left = minutes.times[at], minutes.times[net.minute]
        nights = bisect_right(self.evenings, left) - bisect_right(self.evenings, entered)
        row = Row(
            event.event_time_us, price - below, nights, self._side(gross), self._side(net), random
        )
        return row, {
            **line,
            "reason": None,
            "gross": self._told(gross),
            "net": self._told(net) if minutes.has_spread else None,
            "nights": nights,
            "random": None
            if random is None
            else {"ends": dict(zip(ENDS, random.ends)), "points": random.points},
        }

    def _side(self, result: Result) -> Side:
        return Side(result.end, result.points, result.doubtful)

    def _told(self, result: Result) -> dict[str, Any]:
        return {
            "end": result.end,
            "minute_us": self.minutes.times[result.minute],
            "price": None if result.price is None else self.sign * result.price,
            "points": result.points,
            "doubtful": result.doubtful,
            **({} if result.cause is None else {"cause": result.cause}),
        }

    def _hour(self, bar_us: int) -> int:
        """The hour of a candle: that of the city whose hours a run has, otherwise of UTC."""
        hours = self.chosen.hours
        return bar_us // HOUR % 24 if hours is None else hours.hour(bar_us)

    def _by_hour(self, pools: dict[int, dict[int, int]]) -> dict[int, dict[int, int]]:
        if self.chosen.hours is None:
            return pools
        found: dict[int, dict[int, int]] = {}
        for pool in pools.values():
            for start, index in pool.items():
                found.setdefault(self._hour(start), {})[start] = index
        return found

    def _states(self, index: int) -> Iterator[State]:
        """What the required layers say about a random candle, one after another."""
        candle, seen = self.market.candles[index], () if self.context is None else self.context.seen
        for layer in seen:
            assert candle.prices is not None
            yield layer.answer(
                candle.available_at_us, candle.prices.close, self.spec.direction
            ).state

    def _allowed(self, candles: Mapping[int, int]) -> Mapping[int, int]:
        """Those that an entry of the setup would be allowed on, by the same rule."""
        if self.chosen.hours is None and self.context is None:
            return candles
        for layer in () if self.context is None else self.context.seen:
            layer.candles.rewind()
        # The larger timeframe is known only forward in time.
        return {
            start: index
            for start, index in sorted(candles.items())
            if refusal(self.chosen.hours, self.market.bars[index][2], self._states(index)) is None
        }

    def _pool(self, hour: int) -> _Pool:
        if hour not in self.hours:
            candles, places = self._allowed(self.pools.get(hour, {})), {}
            for index in candles.values():
                at = self.minutes.entry(self.market.bars[index][2])
                if at is not None:
                    places[index] = at
            spreads = sorted(self.minutes.spreads[at] for at in places.values())
            hours = self.chosen.hours
            falls_on = (hour,) if hours is None else hours.utc_hours(hour, self.period)
            step = self.spec.observation_tf_s * 1_000_000
            drawn = random_places(candles, self.period, step, falls_on)
            self.hours[hour] = _Pool(candles, places, spreads, drawn)
        return self.hours[hour]

    def _random(self, bar_us: int, risk: int, reward: int) -> Random | None:
        """The first possible trades of the same candles in the same order as without a plan.

        All of them, when there are no more than a trade may have: then no order is needed.
        """
        pool, minutes = self._pool(self._hour(bar_us)), self.minutes
        possible = bisect_left(pool.spreads, risk)
        own = pool.candles.get(bar_us, -1)
        if (at := pool.places.get(own)) is not None and minutes.spreads[at] < risk:
            possible -= 1
        if possible < RANDOM_LEAST:
            return None  # Known without drawing them all.
        ends, points, left = dict.fromkeys(ENDS, 0), 0, self.measure.rules.random_most
        order: Iterable[int]
        if possible <= left:
            order = (index for index in pool.candles.values() if index != own)
        else:
            order = random_order_of(self.identity, bar_us, pool.drawn, own)
        for index in order:
            at = pool.places.get(index)
            if at is None or minutes.spreads[at] >= risk:
                continue
            limit = self.limits.get(index)
            if limit is None:
                limit = self.limits[index] = minutes.limit(self.market.bars[index][2], at)
            price = minutes.bid.opens[at]
            result = minutes.net(at, limit, price - risk, price + reward)
            ends[result.end] += 1
            points += result.points or 0
            left -= 1
            if not left:
                break
        return Random(points, tuple(ends.values()))
