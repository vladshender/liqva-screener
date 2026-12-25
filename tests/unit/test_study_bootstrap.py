"""Independent exact oracle for B1 and byte-level PRNG vectors."""

from decimal import Decimal
from fractions import Fraction
import hashlib
from itertools import count, islice

import pytest

from liqva.domain import study_statistics
from liqva.domain.study_statistics import (
    _draws,
    ReturnObservation,
    _indices,
    _interval,
    _seed,
    _words,
    summarize_returns,
)

HORIZON = 60_000_000


@pytest.mark.parametrize("sample", [Fraction(-2, 5), Fraction(-1, 2)])
def test_interval_formats_rounded_zero_without_a_sign(sample):
    assert _interval([sample] * 2000) == ("0.000000000000", "0.000000000000")


def oracle(values, checksum, label):
    # Use a graph traversal to find the connected components of the overlap graph.
    unvisited = set(range(len(values)))
    groups = []
    while unvisited:
        pending = [unvisited.pop()]
        group = []
        while pending:
            left = values[pending.pop()]
            group.append(left)
            neighbors = {
                i
                for i in unvisited
                if max(left.start, values[i].start) < min(left.end, values[i].end)
            }
            unvisited -= neighbors
            pending.extend(neighbors)
        groups.append(sorted(group, key=lambda row: (row.start, row.end, row.key)))
    groups.sort(key=lambda group: (group[0].start, group[0].end, group[0].key))

    def random_words():
        text = "|".join(("liqva-bootstrap-v1", checksum, label, str(HORIZON)))
        prefix = bytes.fromhex(hashlib.sha256(text.encode("ascii")).hexdigest())
        for i in count():
            raw = hashlib.sha256(prefix + bytes.fromhex(f"{i:016x}")).hexdigest()
            for offset in (0, 16, 32, 48):
                yield int(raw[offset : offset + 16], 16)

    size = len(groups)
    words = random_words()
    replicas = []
    for _ in range(2000):
        sample = []
        for _ in groups:
            while (word := next(words)) >= (2**64 // size) * size:
                pass
            sample.extend(groups[word - (word // size) * size])
        if label == "event-minus-control":
            event = [Fraction(x.ratio) for x in sample if x.key[0] == "event"]
            control = [Fraction(x.ratio) for x in sample if x.key[0] == "control"]
            result = sum(event) / len(event) - sum(control) / len(control)
        else:
            result = sum(Fraction(x.ratio) for x in sample) / len(sample)
        replicas.append(result)
    replicas.sort()

    def endpoint(p):
        index = p * 1999
        lower = index.numerator // index.denominator
        q = index - lower
        exact = replicas[lower] * (1 - q) + replicas[lower + 1] * q
        units = round(exact * 10**12)
        return f"{'-' if exact < 0 else ''}{abs(units) // 10**12}.{abs(units) % 10**12:012d}"

    return size, (endpoint(Fraction(1, 40)), endpoint(Fraction(39, 40)))


def observations(cohort, windows):
    return [
        ReturnObservation((cohort, a, i), a, b, Decimal(value))
        for i, (a, b, value) in enumerate(windows)
    ]


def statistics(events, controls, checksum):
    summaries = [
        dict(
            cohort=cohort,
            horizon_us=str(HORIZON),
            anchors=len(rows),
            eligible=len(rows),
            censored=0,
            excluded=0,
            overlap_rejected=0,
            mean_return="0.000000000000" if rows else None,
        )
        for cohort, rows in (("event", events), ("control", controls))
    ]
    return summarize_returns(
        summaries, {("event", HORIZON): events, ("control", HORIZON): controls}, checksum
    )


@pytest.mark.parametrize("checksum", ["0123456789abcdef" * 4, "0" * 64, "f" * 64, "4e" * 32])
def test_exact_intervals_against_independent_oracle(checksum):
    # Transitive overlaps, unequal cluster sizes, shared endpoints and both signs.
    event = observations(
        "event",
        [
            (1, 4, "1.000000000001"),
            (3, 6, "-0.333333333333"),
            (5, 7, "-0.000000000001"),
            (7, 12, "-0.500000000001"),
            (20, 23, "0.040000000000"),
        ],
    )
    control = observations(
        "control",
        [
            (2, 5, "0.050000000000"),
            (8, 11, "0.090000000000"),
            (21, 22, "-0.070000000001"),
        ],
    )
    cells, (comparison,) = statistics(event[::-1], control[::-1], checksum)
    for cell, rows, label in zip(cells, (event, control), ("event", "control"), strict=True):
        size, interval = oracle(rows, checksum, label)
        assert cell["independent_clusters"] == size == 3
        assert (cell["mean_ci_low"], cell["mean_ci_high"]) == interval
        assert cell["insufficient_evidence"] is True
    _, interval = oracle(event + control, checksum, "event-minus-control")
    assert (comparison["difference_ci_low"], comparison["difference_ci_high"]) == interval
    assert comparison["difference_ci_reason"] is None
    assert comparison["mean_difference"] == "0.000000000000"


@pytest.mark.parametrize("size,width", [(0, 1), (1, 1), (29, 1), (30, 1), (35, 2)])
def test_evidence_boundary_and_absent_interval(size, width):
    rows = observations("event", [(i, i + width, "0.000000000001") for i in range(size)])
    (cell, _), comparisons = statistics(rows, [], "0" * 64)
    clusters = size if width == 1 else 1
    assert comparisons == []
    assert cell["independent_clusters"] == clusters
    assert cell["insufficient_evidence"] is (clusters < 30)
    assert (
        cell["mean_ci_low"] == cell["mean_ci_high"] == ("0.000000000001" if clusters >= 2 else None)
    )


@pytest.mark.parametrize(
    "start,reason", [(1, "insufficient_clusters"), (2, "resample_missing_cohort")]
)
def test_joint_interval_absent_has_explicit_reason(start, reason):
    event = observations("event", [(0, 2, "0.03")])
    control = observations("control", [(start, start + 2, "0.02")])
    _, (comparison,) = statistics(event, control, "0" * 64)
    assert comparison["difference_ci_reason"] == reason
    assert comparison["difference_ci_low"] is comparison["difference_ci_high"] is None
    assert comparison["insufficient_evidence"] is True


def test_prng_byte_contract_and_rejection_sampling():
    seed = _seed("0123456789abcdef" * 4, "event", HORIZON)
    assert seed.hex() == "caebbe70f6238e8cbbf86b9d3ae549e670ef4b4d069dce18529164d83752ae8b"
    stream = _words(seed)
    assert next(stream) == 0x55AD77B03F56A84C
    assert [next(stream) for _ in range(4)][-1] == 0xFE41EA01BB1E7668
    assert list(_indices(iter((2**64 - 1, 2**64 - 2)), 3)) == [2]


@pytest.mark.parametrize("size", [2, 3, 30, 5000, 20_000])
def test_draws_read_by_blocks_are_the_same_indices(size, monkeypatch):
    seed = _seed("s", "event", size)
    single = _indices(_words(seed), size)
    for draw in islice(_draws(seed, size), 4):
        assert draw == list(islice(single, size))
    # A refused word is refused in a block too, and the next one takes its place.
    given = [2**64 - 1, 7, *range(100, 100 + 2 * size)]
    monkeypatch.setattr(study_statistics, "_block", lambda *_: given)
    plain = _indices(iter(given * 3), size)
    for draw in islice(_draws(seed, size), 3):
        assert draw == list(islice(plain, size))
