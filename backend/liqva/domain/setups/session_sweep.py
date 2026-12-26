"""The high or low of some hours is taken, the price closes back: the rules of a taken Swing."""

from dataclasses import dataclass
from typing import ClassVar

from liqva.domain.setups.base import Formation, Setup, Step, Uses
from liqva.domain.setups.long_life import BY_SOURCE, HoursLevel
from liqva.domain.setups.sweep import (
    LONG_RECLAIM,
    RETURN,
    RETURNED,
    TAKEN,
    LongSweepRules,
)


@dataclass(frozen=True)
class SessionSweepSpec(HoursLevel, LongSweepRules):
    reclaim_bars: int = LONG_RECLAIM
    version: str = "session-sweep-reclaim-v1"

    phases: ClassVar = {"await_sweep": BY_SOURCE, "await_reclaim": "reclaim_bars"}


SETUP = Setup(
    spec=SessionSweepSpec,
    name="Зняття рівня сесії",
    description=(
        "Рівень — низ заданих годин для Long або їхній верх для Short. Ціна проходить за нього й "
        "закривається назад. Рівень діє до кінця таких самих годин наступного торгового дня, "
        "рахується лише перше зняття. Ціль — найближчий свіжий Swing з протилежного боку. "
        "Скасування — закриття за найдальшою ціною зняття."
    ),
    steps=(
        Step("await_sweep", "Рівень сесії", "Задані години закінчилися, рівень ще не знято"),
        TAKEN,
        RETURNED,
    ),
    parameters=(RETURN,),
    uses=Uses(setup_timeframe=False, swing=False),
    plans=("nearest-swing-v1", "risk-multiple-v1", "setup-swing-v1"),
    formation=Formation(
        "Зняття рівня сесії",
        "Рівень — низ заданих годин для Long або їхній верх для Short. Ціна проходить за нього й "
        "закривається назад. Рівень діє до кінця таких самих годин наступного торгового дня, "
        "рахується лише перше зняття. Стоп — найдальша ціна зняття.",
        "Рівень — низ вибраних годин. Ціна заходить нижче й закривається назад вище: тоді входимо "
        "в Long.",
        "Рівень — верх вибраних годин. Ціна заходить вище й закривається назад нижче: тоді входимо "
        "в Short.",
        "найдальша ціна, до якої дійшло зняття.",
    ),
)
