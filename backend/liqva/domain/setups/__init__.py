"""Every setup the application can run. A changed rule is a new version with its own id."""

from liqva.domain.setups import fvg_retest, session_sweep, swing_sweep
from liqva.domain.setups.base import Setup

# A request without a setup means this one, whatever version is current.
DEFAULT = fvg_retest.SETUP.id
SETUPS: dict[str, Setup] = {
    setup.id: setup
    for setup in (
        fvg_retest.SETUP,
        swing_sweep.SETUP,
        fvg_retest.LONG_SETUP,
        swing_sweep.LONG_SETUP,
        session_sweep.SETUP,
    )
}
