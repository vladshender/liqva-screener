"""Every condition a layer of context can use. A changed rule is a new condition with its own id."""

from liqva.domain.conditions import fvg_zone, trend
from liqva.domain.conditions.base import Condition

CONDITIONS: dict[str, Condition] = {
    condition.id: condition for condition in (fvg_zone.CONDITION, trend.CONDITION)
}
