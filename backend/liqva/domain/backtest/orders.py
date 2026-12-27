"""Orders and the one minute they are met in.

Everything is turned towards the target, as in `liqva.domain.trade`: for a short trade prices change
their sign, so a stop is always below and a target always above. A trade enters by one side of the
spread and leaves by the other. Turned so, the side it enters by is always the higher one: Ask for a
long trade, Bid for a short one.
"""

from typing import Literal, NamedTuple

OrderKind = Literal["market", "limit", "stop"]


class Quote(NamedTuple):
    """One minute by the side a trade leaves by; the side it enters by is a spread above."""

    place: int
    time_us: int
    open: int
    high: int
    low: int
    close: int
    spread: int


class Order(NamedTuple):
    """How a trade is entered. A level is a price of the side it enters by."""

    kind: OrderKind = "market"
    level: int = 0
    # The order never outlives the deadline of its trade, whatever is written here.
    expires_us: int | None = None

    def at_open(self, quote: Quote, through: int) -> int | None:
        """The price if the minute has opened where the order is filled already."""
        opening = quote.open + quote.spread
        if self.kind == "market":
            return opening
        met = opening <= self.level - through if self.kind == "limit" else opening >= self.level
        return opening if met else None

    def inside(self, quote: Quote, through: int) -> int | None:
        """The price if the minute reached the order after its opening."""
        if self.kind == "limit":
            met = quote.low + quote.spread <= self.level - through
        else:
            met = self.kind == "stop" and quote.high + quote.spread >= self.level
        return self.level if met else None


MARKET = Order()
