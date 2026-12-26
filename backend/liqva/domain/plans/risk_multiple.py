"""The target lies a whole number of risks away from the entry price."""

from collections.abc import Mapping

from liqva.domain.plans.base import Levels, Opening, Plan, PlanParameter
from liqva.domain.setups.base import Uses


def levels(opening: Opening, numbers: Mapping[str, int]) -> Levels | str:
    risk = opening.price - opening.stop
    return Levels(opening.stop, opening.price + numbers["multiple"] * risk)


TIMES = ("удвічі", "утричі", "учетверо", "уп'ятеро", "ушестеро", "усемеро", "увосьмеро")
WORDS = (
    "на такій самій відстані від входу, як стоп",
    *(f"{times} далі від входу, ніж стоп" for times in (*TIMES, "удев'ятеро", "удесятеро")),
)
PLAN = Plan(
    id="risk-multiple-v1",
    name="Кратна ризику",
    short="ціль {multiple}R",
    choice="{multiple}R · відстань до стопа × {multiple}",
    description=(
        "Ціль — задана кількість ризиків від ціни входу. Стоп задає сетап. "
        "Перед закриттям ринку угоду закриваємо."
    ),
    target_long="{multiple}.",
    target_short="{multiple}.",
    levels=levels,
    uses=Uses(setup_timeframe=False, swing=False),
    parameters=(
        PlanParameter(
            "multiple",
            "Ціль у ризиках, R",
            "У скільки разів ціль далі від входу, ніж стоп",
            2,
            1,
            10,
            WORDS,
        ),
    ),
)
