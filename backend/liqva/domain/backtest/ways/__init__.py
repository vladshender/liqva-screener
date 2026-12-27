"""Every way to enter and to lead a trade. A changed rule is a new way with its own id."""

from liqva.domain.backtest.ways import market_one_target
from liqva.domain.backtest.ways.base import Way

WAYS: dict[str, Way] = {way.id: way for way in (market_one_target.WAY,)}
