"""The words of the catalogue are not a part of any rule: what was saved keeps its name and its count.

A changed digest means that every saved run became another variant, not that this file is old.
"""

import hashlib
import json

from liqva import hypothesis_trials as trials
from liqva.domain.plans import PLANS
from liqva.domain.setups import SETUPS
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store
from tests.integration.saved_hypotheses import interval, planned_value, save, saved_value

ABOVE, AROUND = interval("0.1", "2.0"), interval("-1.0", "1.0")
LONDON = {"city": "london", "start": "08:00", "end": "17:00"}
TREND = (14_400, "trend", 20, ABOVE)
# Recorded from main at 6af02f1.
SPECS = "8cded1c17911ea81d435005353491511ba1dd3695d1eddc08c469eda50e2df98"
VARIANTS = "f02c88b8aa1fa5f00f67667539f2ce28b9692172456a6edc59a1b9849ee12c2b"
COUNTED = {
    "variants": 40,
    "checks": 40,
    "above_zero": 22,
    "below_zero": 0,
    "includes_zero": 18,
    "no_interval": 0,
    "finals": 0,
    "unreadable": 0,
}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def saved_runs():
    """Every setup alone and with every plan it may have, then with hours and a larger timeframe."""
    for name, setup in SETUPS.items():
        for side in ("long", "short"):
            request = {"setup": name, "direction": side, "observation_tf_s": 300}
            if setup.level_hours is not None:
                request["level_hours"] = {**LONDON, "start": "00:00", "end": "08:00"}
            yield saved_value(ABOVE, **request)
            for number, plan in enumerate(setup.plans):
                usual = {item.name: item.usual for item in PLANS[plan].parameters}
                asked = {**request, "plan": {"id": plan, "parameters": usual}}
                yield planned_value(AROUND, **asked)
                if number == 0:
                    yield planned_value(ABOVE, hours=LONDON, **asked)
                    yield planned_value(AROUND, layers=[TREND], **asked)


def test_names_of_rules_variants_and_the_counter_stay(tmp_path):
    values = list(saved_runs())
    assert digest([value["spec_id"] for value in values]) == SPECS
    variants = [attempt.variant for value in values for attempt in trials.Attempt.of(value)]
    assert digest(variants) == VARIANTS
    store = Store(tmp_path / "owner")
    try:
        HypothesisJobs(store).close()  # Creates the tables.
        for number, value in enumerate(values, 1):
            if "level_hours" in value["request"]:
                value["summary"]["level_windows"] = {"total": 0, "levels": 0, "without": {}}
            save(store, value, number, identifier=number)
        assert trials.Attempts(store).summary()["total"] == COUNTED
    finally:
        store.close()
