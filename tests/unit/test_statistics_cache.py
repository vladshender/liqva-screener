"""Read-time Study statistics cache: keyed by verified content and summaries, bounded."""

from decimal import Decimal

from liqva.domain.study_statistics import ReturnObservation, summarize_returns
from liqva.services import statistics_cache as cache

H = 60_000_000


def summary(cohort, horizon, eligible, mean=None):
    return {
        "cohort": cohort,
        "horizon_us": str(horizon),
        "anchors": eligible,
        "eligible": eligible,
        "censored": 0,
        "excluded": 0,
        "unknown": 0,
        "overlap_rejected": 0,
        "mean_return": mean,
    }


def sample(count=40):
    rows = {
        (cohort, H): [
            ReturnObservation(
                (cohort, i * 3 * H, 0), i * 3 * H, i * 3 * H + H, Decimal(i % 7 - 3) / 1000
            )
            for i in range(count)
        ]
        for cohort in ("event", "control")
    }
    means = {
        cohort: format(
            (sum(r.ratio for r in rows[cohort, H]) / count).quantize(Decimal("1e-12")), "f"
        )
        for cohort in ("event", "control")
    }
    return [summary(c, H, count, means[c]) for c in ("event", "control")], rows


def test_cached_value_equals_direct_computation_and_is_an_independent_copy(monkeypatch):
    cache.clear()
    calls = []
    real = cache.summarize_returns
    monkeypatch.setattr(cache, "summarize_returns", lambda *a: calls.append(1) or real(*a))
    summaries, rows = sample()
    direct = summarize_returns(summaries, rows, "a" * 64)
    first = cache.summarize(summaries, rows, "a" * 64)
    first[0][0]["mean_return"] = "tampered"
    second = cache.summarize(summaries, rows, "a" * 64)
    assert len(calls) == 1
    assert first[1] == second[1] == direct[1] and second[0] == direct[0]


def test_same_content_hash_with_other_summaries_is_a_different_entry():
    # An empty artifact has the same content SHA-256 whatever its protocol horizons.
    cache.clear()
    empty = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    one = cache.summarize([summary("event", H, 0), summary("control", H, 0)], {}, empty)
    two = cache.summarize(
        [summary(c, h, 0) for c in ("event", "control") for h in (H, 2 * H)], {}, empty
    )
    assert len(one[0]) == 2 and len(two[0]) == 4


def test_cache_is_bounded_and_evicts_least_recently_used(monkeypatch):
    cache.clear()
    monkeypatch.setattr(cache, "SIZE", 2)
    computed = []

    def value(name):
        return cache.cached((name, "s", "p"), lambda: computed.append(name) or ([], []))

    value("a"), value("b"), value("a"), value("c")  # b is least recently used
    value("a")
    value("b")
    assert computed == ["a", "b", "c", "b"]
