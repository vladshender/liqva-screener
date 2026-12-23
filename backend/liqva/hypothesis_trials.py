"""The reserved year, the only way into it, and what the saved runs have already tried."""

from dataclasses import dataclass
from typing import Any

from liqva import fx_m1
from liqva import hypothesis_history as history
from liqva.domain.setups import DEFAULT
from liqva.domain.v2 import TimeRange
from liqva.storage import Store

# One period for every FX pair, because the pairs move together. Not a setting: another
# period is another version, decided by the product owner.
HOLDOUT = "fx-holdout-2026-v1"
RESERVED = TimeRange(1_767_225_600_000_000, 1_798_761_600_000_000)  # 2026-01-01 .. 2027-01-01
# The market and a yearly MT5 file end at 17:00 New York; the last two hours stay reserved.
FINAL = TimeRange(RESERVED.start_us, RESERVED.end_us - 2 * fx_m1.HOUR_US)


def covers(profile: fx_m1.Profile, loaded: list[TimeRange], period: TimeRange) -> bool:
    """Every trading session of the period is loaded, up to edge minutes that had no ticks."""
    spans = [fx_m1.coverage(profile, span.start_us, span.end_us) for span in loaded]
    return all(
        any(first <= session.start_us and session.end_us <= end for first, end in spans)
        for session in fx_m1.sessions(profile, period)
    )


@dataclass(frozen=True)
class Attempt:
    """What one saved run tried."""

    setup: str
    final_of: str | None
    # The instrument and the setup with its side, timeframe and resolved parameters.
    # The source, its revision and the period do not make another variant.
    variant: tuple[str, str]

    @classmethod
    def of(cls, value: dict[str, Any]) -> "Attempt":
        request = value["request"]
        return cls(
            request.get("setup", DEFAULT),
            request.get("final_of"),
            (history.instrument_symbol(value), value["spec_id"]),
        )


class Attempts:
    """Every saved run, read once: a verified file never changes."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self.known: dict[tuple[str, str], Attempt] = {}

    def saved(self) -> list[tuple[str, Attempt | None]]:
        """Oldest first; None is a damaged result."""
        with self.store.db() as db:
            rows = db.execute(
                "SELECT id,manifest_sha256 FROM hypothesis_runs ORDER BY created_us,id"
            ).fetchall()
        return [(row[0], self._read(row[0], row[1])) for row in rows]

    def _read(self, identifier: str, sha: str) -> Attempt | None:
        key = identifier, sha
        if key not in self.known:
            try:
                self.known[key] = Attempt.of(history.saved_result(self.store.root, identifier, sha))
            except (KeyError, OSError, TypeError, ValueError):
                return None
        return self.known[key]

    def final_run(self, variant: tuple[str, str]) -> str | None:
        for identifier, attempt in self.saved():
            if attempt and attempt.final_of is not None and attempt.variant == variant:
                return identifier
        return None
