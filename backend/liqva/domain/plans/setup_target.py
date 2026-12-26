"""The target the setup itself has chosen when it entered."""

from collections.abc import Mapping

from liqva.domain.plans.base import NO_TARGET, Levels, Opening, Plan
from liqva.domain.setups.base import Uses


def levels(opening: Opening, _: Mapping[str, int]) -> Levels | str:
    return NO_TARGET if opening.target is None else Levels(opening.stop, opening.target)


PLAN = Plan(
    id="nearest-swing-v1",
    name="Найближчий Swing",
    short="ціль — найближчий Swing",
    choice="Найближчий Swing",
    description=(
        "Ціль — найближчий свіжий Swing таймфрейму входу, який вибрав сетап; старший за 24 год "
        "ціллю не буває. "
        "Стоп задає сетап. Перед закриттям ринку угоду закриваємо."
    ),
    target_long="найближча недавня вершина, якої ціна ще не пробила.",
    target_short="найближче недавнє дно, якого ціна ще не пробила.",
    levels=levels,
    uses=Uses(setup_timeframe=False, swing=True),
    reasons={NO_TARGET: "Немає свіжого Swing для цілі"},
)
