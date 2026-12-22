"""Every setup the application can run. A changed rule is a new version with its own id."""

from liqva.domain.setups import fvg_retest, swing_sweep
from liqva.domain.setups.base import Setup

DEFAULT = fvg_retest.SETUP.id
SETUPS: dict[str, Setup] = {setup.id: setup for setup in (fvg_retest.SETUP, swing_sweep.SETUP)}
