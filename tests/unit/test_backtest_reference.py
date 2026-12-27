"""The engine and the account against a literal recount of random markets, to the cent."""

from collections import Counter
from dataclasses import replace
from decimal import Decimal
from random import Random
from types import SimpleNamespace

from liqva import backtest_source, fx_m1
from liqva.backtest_request import DayChoice
from liqva.backtest_run import EXITS, day_starts
from liqva.domain.backtest.account import Account, Terms
from liqva.domain.backtest.engine import MARKS, SKIPPED, Desk, Engine, Rules, Signal
from liqva.domain.backtest.money import Costs, Lots, Pair, Sizing, Swap
from liqva.domain.trade import Minutes
from liqva.domain.v2 import TimeRange
from tests.unit.backtest_reference import HOUR, MIN, Backtest, Calendar, World
from tests.unit.backtest_ways import ANY
from tests.unit.test_fx_m1 import us

PAIRS = {name: fx_m1.Profile.mt5(name, "MetaQuotes-Demo") for name in ("EURUSD", "USDJPY")}
# Summer time in the USA and in Europe, both holidays, and usual weeks.
STARTS = (
    us(2024, 3, 6),
    us(2024, 3, 27),
    us(2024, 10, 23),
    us(2024, 10, 30),
    us(2024, 12, 20),
    us(2024, 12, 29),
    us(2025, 5, 14),
    us(2025, 7, 1),
)
CALENDAR = Calendar()
# The last ones are for what happens rarely: a dead account, a trade that could not be closed.
SEEDS = (*range(40), 42, 48, 67, 85, 107, 144, 164)


def walk(rng, world_pieces, start_price, wild):
    """Quoted minutes with short silences, long gaps, holes and jumps between sessions."""
    quotes, holes = {}, []
    for start, end in world_pieces:
        if rng.random() < 0.35:
            low = start + rng.randrange((end - start) // MIN) * MIN
            holes.append((low, low + rng.choice((3, 40, 700, 2_000)) * MIN))
        price, open_before = start_price, False
        silent_until, quiet_end = 0, rng.random() < 0.15
        for minute in range(start, end, MIN):
            if not CALENDAR.trades(minute):
                open_before = False
                continue
            if not open_before or rng.random() < 0.002:
                price += rng.randint(-12 * wild, 12 * wild)  # A gap in the price.
            open_before = True
            opening = price
            price += rng.randint(-wild, wild)
            high = max(opening, price) + rng.randrange(wild + 1)
            low = min(opening, price) - rng.randrange(wild + 1)
            if rng.random() < 0.006:
                silent_until = minute + rng.choice((1, 1, 2, 4, 5, 6, 7, 30)) * MIN
            if quiet_end and not CALENDAR.trades(minute + 7 * MIN):
                continue  # Nothing is quoted before the market closes.
            if minute < silent_until or any(a <= minute < b for a, b in holes):
                continue
            spread = rng.choice((0, 1, 2, 3, 3, 5, 9, 20))
            quotes[minute] = opening, high, low, price, spread
            price += rng.choice((0, 0, 0, 1, -1))
    return quotes, holes


def drawn(seed):
    """One random world: a market, entries of a setup, a way to lead them and an account."""
    rng = Random(seed)
    pair, long = rng.choice(tuple(PAIRS)), rng.random() < 0.5
    start, wild = rng.choice(STARTS), rng.choice((2, 6, 15))
    length = rng.choice((3, 5, 8)) * 24 * HOUR
    pieces = [(start, start + length)]
    if rng.random() < 0.25:
        later = start + rng.choice((14, 371)) * 24 * HOUR
        pieces.append((later, later + 3 * 24 * HOUR))
    at_price = 110_000 if pair == "EURUSD" else rng.choice((110_000, 155_000))
    quotes, holes = walk(rng, pieces, at_price, wild)
    minutes = sorted(quotes)
    step, signals = rng.choice((60, 300, 900, 3_600)), []
    if rng.random() < 0.25:  # Entries of the last hours before the market closes.
        minutes = [at for at in minutes if not CALENDAR.trades(at + 3 * HOUR)] or minutes
    for number in range(rng.choice((15, 40, 80))):
        known = quotes[at := rng.choice(minutes)]
        # At the end of a candle, at any minute or between two of them.
        decision = at // (step * 10**6) * step * 10**6 if rng.random() < 0.6 else at
        decision += rng.choice((0, 0, 0, MIN, 20_000_000))
        if not any(first <= decision < last for first, last in pieces):
            continue
        risk = rng.choice((3, 20, 60, 200)) + rng.randrange(20)
        reward = max(1, risk * rng.choice((5, 10, 20, 40)) // 10 + rng.randint(-5, 5))
        base = known[0] + rng.randint(-3, 3)
        levels = (base - risk, base + reward) if long else (base + risk, base - reward)
        refused = "outside_hours" if rng.random() < 0.05 else None
        signals.append((f"s{rng.randrange(10**6):06d}-{number}", decision, *levels, refused))
    way = {"order": rng.choice((0, 0, 1, 1, 2, 2)), "away": rng.choice((0, 1, 5, 20))}
    if rng.random() < 0.6:
        way["minutes"] = rng.choice((1, 5, 30, 600))
    if rng.random() < 0.5:
        way |= {"first_percent": rng.choice((10, 50, 100)), "first_tenths": rng.choice((3, 10))}
        if way["first_percent"] < 100 and rng.random() < 0.6:
            way |= {"second_percent": rng.choice((33, 50)), "second_tenths": rng.choice((11, 15))}
    if rng.random() < 0.4:
        way["even_tenths"] = rng.choice((2, 5, 10))
    if rng.random() < 0.4:
        way["behind"] = rng.choice((1, 10, 60))
    research = rng.random() < 0.2
    kind = rng.choice(("risk", "risk", "risk", "sum", "lot"))
    value = {"risk": ("0.5", "1", "3", "40"), "sum": ("20", "250"), "lot": ("0.01", "0.37", "2")}
    world = World(
        long=long,
        digits=PAIRS[pair].digits,
        usd_first=pair == "USDJPY",
        pieces=pieces,
        quotes=quotes,
        holes=holes,
        signals=signals,
        candles=rng.choice((1, 3, 12, 60)),
        step=step * 10**6,
        through_close=rng.random() < 0.35,
        way=way,
        research=research,
        slippage=0 if research else rng.choice((0, 3, 7)),
        through=rng.choice((0, 1, 1, 4)),
        buffer=rng.choice((1, 5, 10, 60)) * MIN,
        balance=Decimal(rng.choice(("150", "1000.55", "10000", "250000"))),
        sizing=(kind, Decimal(rng.choice(value[kind]))),
        places=rng.choice((1, 1, 1, 2, 4)),
        leverage=rng.choice((5, 30, 100, 100, 500)),
        commission=Decimal(rng.choice(("0", "3.5", "3.5", "7.13"))),
        swap=rng.choice(
            (None, (Decimal("-7.25"), Decimal("2.1")), (Decimal("0.4"), Decimal("-9")))
        ),
        most=Decimal(rng.choice((100, 100, 100, 1))),
    )
    if rng.random() < 0.1:  # Almost no money and a large position: an account that may die.
        lot = "lot", Decimal("0.4")
        changes = {"balance": Decimal(60), "sizing": lot, "leverage": 1000, "through_close": True}
        far = [(n, at, 3 * a - 2 * b, 3 * b - 2 * a, reason) for n, at, a, b, reason in signals]
        long_ones = {"candles": 60, "step": 900 * 10**6, "way": {"order": 0}, "slippage": 3}
        world = replace(world, research=False, signals=far, **changes, **long_ones)
    return pair, world


def breaks_of(world):
    """Where a long silence and what is not loaded begin, as a reader of the data would say."""
    found, run, before = [], [], None

    def close():
        if len(run) > 5:
            found.append((run[0], "gap"))
        run.clear()

    for start, end in world.pieces:
        for minute in range(start, end, MIN):
            kind = None
            if CALENDAR.trades(minute) and minute not in world.quotes:
                kind = "missing"
                if any(low <= minute < high for low, high in world.holes):
                    kind = "not_loaded"
            if kind != "missing":
                close()
            else:
                run.append(minute)
            if kind == "not_loaded" and before != kind:
                found.append((minute, kind))
            before = kind
        close()
        before = None
    return found


def followed(pair, world, signals=None):
    """The same world by the code of the product."""
    profile, sign = PAIRS[pair], 1 if world.long else -1
    spans = [TimeRange(*piece) for piece in world.pieces]
    hours = backtest_source.trading_hours(profile, spans)
    desk = Desk()
    if not world.research:
        terms = Terms(
            world.balance,
            Sizing(*world.sizing),
            Costs(world.commission, world.swap and Swap(*world.swap)),
            world.places,
            world.leverage,
        )
        lots = Pair(profile.symbol, profile.digits, 10, lots=Lots(most=world.most))
        days = day_starts(DayChoice(), spans)
        desk = Account(lots, terms, world.long, spans[0].start_us, days)
    mode = "research" if world.research else "account"
    rules = Rules(mode, world.slippage, world.through, world.buffer)
    evenings = backtest_source.evenings(spans)
    way = replace(ANY, through_close=world.through_close)
    engine = Engine(rules, desk, way, world.way, evenings)
    spec = SimpleNamespace(
        target_bars=world.candles,
        observation_tf_s=world.step // 10**6,
        direction="long" if world.long else "short",
    )
    breaks = breaks_of(world)
    for number, span in enumerate(spans, 1):
        inside = [(at, kind) for at, kind in breaks if span.start_us <= at < span.end_us]
        bars = [
            SimpleNamespace(time_us=at, open=o, high=h, low=low, close=c, spread=s)
            for at, (o, h, low, c, s) in sorted(world.quotes.items())
            if span.start_us <= at < span.end_us
        ]
        market = Minutes(spec, hours, span.end_us, world.through_close, bars, lambda b=inside: b)
        ours = [
            Signal(name, at, *((0, 0) if refused else (sign * stop, sign * target)), refused)
            for name, at, stop, target, refused in (signals or world.signals)
            if span.start_us <= at and (number == len(spans) or at < spans[number].start_us)
        ]
        engine.run(market, ours, number == len(spans))
    return engine, desk


def fall(found):
    return None if not found.drop else (found.peak, found.peak_us, found.low, found.low_us)


def compare(pair, world):
    """Both answers, part by part; the first difference is the one to look at."""
    engine, desk = followed(pair, world)
    truth, sign = Backtest(world, CALENDAR).run(), 1 if world.long else -1
    ours = [
        (
            t.signal.id,
            t.order,
            t.time_us,
            t.moment == "inside",
            sign * t.quote,
            sign * t.price,
            t.lots,
            t.left,
            sign * t.stop,
            t.nights,
            t.swap_nights,
            sorted(t.marks),
            [
                (e.time_us, e.kind, None if e.price is None else sign * e.price, e.lots)
                for e in t.exits
            ],
        )
        for t in engine.trades
    ]
    theirs = [
        (
            p.name,
            p.order,
            p.minute,
            p.inside,
            p.asked,
            p.paid,
            p.lots,
            p.left,
            p.stop,
            p.nights,
            p.swap_nights,
            sorted(p.marks),
            p.exits,
        )
        for p in truth.done
    ]
    for one, two in zip(ours, theirs):
        assert one == two
    assert len(ours) == len(theirs)
    reasons = {signal.id: reason for signal, reason in engine.skipped}
    assert reasons == truth.reasons
    assert len(reasons) + len(ours) == len(world.signals) == len(engine.skipped) + len(ours)
    assert (engine.failed and tuple(engine.failed)) == truth.failed
    seen = Counter(kind for trade in theirs for _, kind, *_ in trade[-1])
    seen.update(reasons.values())
    seen.update(mark for trade in theirs for mark in trade[-2])
    if world.research:
        return seen
    book = [(r.time_us, r.trade, r.kind, r.amount) for r in desk.book.rows]
    assert book == truth.book
    assert desk.book.balance == truth.balance == world.balance + sum(row[3] for row in book)
    assert desk.stopped_us == truth.stopped
    assert [desk.money[p.number].risk for p in truth.done] == [p.risk for p in truth.done]
    assert desk.curve == truth.balances
    by_balance, by_value = truth.falls(truth.balances), truth.falls(truth.values)
    assert [fall(desk.by_balance.money), fall(desk.by_balance.percent)] == by_balance
    assert [fall(desk.by_value.money), fall(desk.by_value.percent)] == by_value
    worst = desk.days.worst
    assert (None if not worst.drop else (worst.start_us, worst.start, worst.low)) == (
        truth.worst_day()
    )
    seen.update(breach=engine.failed is not None, dead=truth.stopped is not None)
    return seen


def test_random_markets_are_counted_the_same():
    """A small set for every day; thousands of others were compared once."""
    seen = Counter()
    for seed in SEEDS:
        pair, world = drawn(seed)
        try:
            seen += compare(pair, world)
        except AssertionError as error:
            raise AssertionError(f"world {seed}: {error}") from error
    # It would prove nothing if these had never happened.
    assert not {*SKIPPED, *MARKS, *EXITS, "breach", "dead"} - set(seen)
