"""Entrypoint of the fixed FX worker. Only the parent publishes results."""

from pathlib import Path
import sys

from liqva.study_lifetime import arm_worker


def main() -> None:
    arm_worker(sys.argv[2:])
    from liqva import fx_study
    from liqva.hypothesis_run import LIMITS, HypothesisRequest
    from liqva.hypothesis_years import compute_any
    from liqva.study_worker import encoded

    directory = Path(sys.argv[1])
    req = HypothesisRequest.model_validate_json((directory / "request.json").read_bytes())
    try:
        compute_any(directory.parents[1] / "fx-m1", req, directory)
    except ValueError as exc:
        reason = str(exc)
        message = exc.message if isinstance(exc, fx_study.CoverageError) else LIMITS.get(reason)
        if message is not None:
            (directory / "error.json").write_bytes(encoded({"reason": reason, "message": message}))
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(1)
