"""The trade research measures: in at the first price, out at one stop or one target."""

from liqva.domain.backtest.orders import MARKET, Order
from liqva.domain.backtest.ways.base import Idea, Numbers, Way


def order(idea: Idea, numbers: Numbers) -> Order:
    return MARKET


WAY = Way(
    id="market-one-target-v1",
    name="Вхід за ринком, один стоп, одна ціль",
    description=(
        "Входимо за першою ціною після сигналу. Уся позиція закривається стопом або ціллю сетапу, "
        "за часом чи перед закриттям ринку. Стоп не рухається."
    ),
    order=order,
)
