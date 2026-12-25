"""Every plan of a trade a setup may offer. A changed rule is a new plan with its own id."""

from liqva.domain.plans import risk_multiple, setup_swing, setup_target
from liqva.domain.plans.base import Plan

PLANS: dict[str, Plan] = {
    plan.id: plan for plan in (setup_target.PLAN, risk_multiple.PLAN, setup_swing.PLAN)
}
