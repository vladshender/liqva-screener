"""Review actual Git index/history, portable Markdown links and fixture/license manifests."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "tmp/repository-hygiene.json"
FORBIDDEN_ROOTS = (
    "backups/",
    "imports/",
    "import/",
    "data/",
    "research/",
    "datasets/",
    ".codex/",
    ".agents/",
    ".aws/",
    ".venv/",
    ".venv-fresh/",
    ".cache/",
    "documents/01-research/",
    "documents/06-data-evidence/",
)
SECRET = re.compile(
    rb"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_-]{32,}|AKIA[A-Z0-9]{16}|-{5}BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-{5})"
)


def git(*args: str, input: str | None = None) -> str:
    # Windows text-mode stdin would append CR to --stdin path names.
    return (
        subprocess.check_output(
            ["git", *args], cwd=ROOT, input=input.encode("utf-8") if input is not None else None
        )
        .decode("utf-8")
        .replace("\r\n", "\n")
    )


def prohibited(path: str) -> bool:
    normalized = path.lower()
    parts = Path(normalized).parts
    return (
        normalized.startswith(FORBIDDEN_ROOTS)
        or any(
            part
            in (
                "node_modules",
                "__pycache__",
                "dist",
                "raw",
                "original-report-packages",
                ".mypy_cache",
                ".pytest_cache",
                ".ruff_cache",
                ".vscode",
                ".idea",
            )
            or part.startswith(".venv")
            for part in parts
        )
        or any(
            part == ".env" or part.startswith(".env.") or part.endswith(".local") for part in parts
        )
        or Path(normalized).suffix
        in (
            ".parquet",
            ".zip",
            ".sqlite",
            ".sqlite3",
            ".db",
            ".key",
            ".pem",
            # Public repository (21.12.2026): market data exports never enter Git.
            ".bi5",
            ".duckdb",
            ".hst",
            ".hcc",
        )
        or (Path(normalized).suffix in (".csv", ".tsv") and not normalized.startswith("tests/"))
    )


def main() -> None:
    tracked = set(git("ls-files").splitlines())
    indexed = {
        path: subprocess.check_output(["git", "show", f":{path}"], cwd=ROOT) for path in tracked
    }
    violations = sorted(path for path in tracked if prohibited(path) or path.endswith(".log"))
    large = sorted(path for path in tracked if (ROOT / path).stat().st_size > 1024**2)
    secret_paths = sorted(
        path
        for path in tracked
        if any(
            SECRET.search(content.replace(b"\x00", b""))
            for content in (indexed[path], (ROOT / path).read_bytes())
        )
    )
    objects = git("rev-list", "--objects", "--all").splitlines()
    historical_paths = {line.split(" ", 1)[1] for line in objects if " " in line}
    historical_prohibited = sorted(path for path in historical_paths if prohibited(path))
    object_ids = [line.split(" ", 1)[0] for line in objects]
    blobs = git(
        "cat-file",
        "--batch-check=%(objectname) %(objecttype) %(objectsize)",
        input="\n".join(object_ids) + "\n",
    ).splitlines()
    historical_large = [
        line for line in blobs if line.split()[1] == "blob" and int(line.split()[2]) > 1024**2
    ]
    historical_secrets = []
    for line in blobs:
        oid, kind, _ = line.split()
        if kind == "blob":
            content = subprocess.check_output(["git", "cat-file", "blob", oid], cwd=ROOT)
            if SECRET.search(content.replace(b"\x00", b"")):
                historical_secrets.append(oid)  # never expose matched values
    links = []
    broken = []
    archive_links = []
    archive_root = (ROOT.parent / "research").resolve()
    for path in sorted(tracked):
        if not path.endswith(".md"):
            continue
        for target in re.findall(
            r"\[[^\]]*\]\(([^)]+)\)", (ROOT / path).read_text(encoding="utf-8")
        ):
            target = target.strip("<>")
            parsed = urlsplit(target)
            if parsed.scheme or target.startswith("#"):
                continue
            destination = ((ROOT / path).parent / unquote(parsed.path)).resolve()
            if destination.is_relative_to(archive_root):
                available = destination.is_file()
                archive_links.append(
                    {
                        "source": path,
                        "target": target,
                        "available": available,
                        "required_for_build": False,
                    }
                )
                if archive_root.is_dir() and not available:
                    broken.append(
                        {
                            "source": path,
                            "target": target,
                            "portable": False,
                            "reason": "declared archive exists but target is missing",
                        }
                    )
                continue
            valid = destination.is_relative_to(ROOT) and destination.is_file()
            relative = (
                destination.relative_to(ROOT).as_posix()
                if destination.is_relative_to(ROOT)
                else target
            )
            valid = valid and relative in tracked
            entry = {"source": path, "target": target, "portable": valid}
            links.append(entry)
            if not valid:
                broken.append(entry)
    manifest_errors = []
    golden = ROOT / "tests/golden/v1"
    manifest = json.loads((golden / "manifest.json").read_text())
    for name, sha in manifest["files"].items():
        file = golden / name
        relative = file.relative_to(ROOT).as_posix()
        if (
            relative not in tracked
            or hashlib.sha256(file.read_bytes()).hexdigest() != sha
            or hashlib.sha256(indexed.get(relative, b"")).hexdigest() != sha
        ):
            manifest_errors.append(str(file.relative_to(ROOT)))
    for package in json.loads(
        (ROOT / "documents/07-Implementation/license-inventory.json").read_text()
    ):
        for name in package["files"]:
            file = ROOT / "documents/07-Implementation/licenses" / name
            if not file.is_file() or file.relative_to(ROOT).as_posix() not in tracked:
                manifest_errors.append(str(file.relative_to(ROOT)))
    lock = (ROOT / "requirements.lock").read_text().splitlines()
    if not all(re.fullmatch(r"[A-Za-z0-9_.-]+==[^ ;]+", line) for line in lock):
        manifest_errors.append("requirements.lock: unpinned dependency")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    normalized_lock = {line.lower().replace("_", "-") for line in lock}
    for dependency in [
        *project["project"]["dependencies"],
        *(ROOT / "requirements.in").read_text().splitlines(),
    ]:
        if dependency.lower().replace("_", "-") not in normalized_lock:
            manifest_errors.append(f"Python direct pin missing from lock: {dependency}")
    package = json.loads((ROOT / "frontend/package.json").read_text())
    npm_lock = json.loads((ROOT / "frontend/package-lock.json").read_text())
    for section in ("dependencies", "devDependencies"):
        if package.get(section) != npm_lock["packages"][""].get(section):
            manifest_errors.append(f"npm root {section} mismatch")
        for name, version in package.get(section, {}).items():
            if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
                manifest_errors.append(f"npm direct dependency is not exact: {name}")
            if npm_lock["packages"][f"node_modules/{name}"]["version"] != version:
                manifest_errors.append(f"npm installed pin mismatch: {name}")
    probes = [
        "backups/example.zip",
        "imports/example.zip",
        "import/example.csv",
        ".codex/config.toml",
        "documents/01-Research/example.md",
        "documents/06-Data-Evidence/Processed/example.json",
        "documents/06-Data-Evidence/Raw/example.csv",
        "data/state.sqlite",
        ".env",
        ".env.local",
        ".venv/pyvenv.cfg",
        ".venv-fresh/pyvenv.cfg",
        ".cache/ms-playwright/example.exe",
        "frontend/node_modules/example/index.js",
        "frontend/dist/index.html",
        "settings.local",
        "EURUSD_M1_202501020000_202501312359.csv",
        "exports/GBPUSD.tsv",
        "fx/EURUSD/00h_ticks.bi5",
        "research.duckdb",
        "history/EURUSD.hcc",
    ]
    ignored = set(git("check-ignore", "--stdin", input="\n".join(probes) + "\n").splitlines())
    ignore_failures = sorted(set(probes) - ignored)
    passed = not any(
        (
            violations,
            large,
            secret_paths,
            historical_prohibited,
            historical_large,
            historical_secrets,
            broken,
            manifest_errors,
            ignore_failures,
        )
    )
    report = {
        "pass": passed,
        "branch": git("branch", "--show-current").strip(),
        "head_before_review_commit": git("rev-parse", "HEAD").strip(),
        "tracked_files": len(tracked),
        "tracked_bytes": sum((ROOT / p).stat().st_size for p in tracked),
        "history_commits": git("rev-list", "--count", "--all").strip(),
        "tracked_prohibited": violations,
        "tracked_over_1MiB": large,
        "secret_paths": secret_paths,
        "historical_prohibited": historical_prohibited,
        "historical_large_blobs": historical_large,
        "historical_secret_blobs": historical_secrets,
        "historical_installer_logs": sorted(p for p in historical_paths if p.endswith(".log")),
        "portable_links_checked": len(links),
        "optional_archive_links": archive_links,
        "broken_links": broken,
        "manifest_errors": manifest_errors,
        "ignore_probes": len(probes),
        "ignore_failures": ignore_failures,
        "remote_names": git("remote").splitlines(),
        "root_directories": sorted(path.name for path in ROOT.iterdir() if path.is_dir()),
        "structure": {
            path: sorted(
                item.name
                for item in (ROOT / path).iterdir()
                if item.is_dir() and item.name != "__pycache__"
            )
            for path in ("backend/liqva", "frontend", "frontend/src", "tests", "documents")
        },
        "limits": "High-confidence secret patterns only; no universal secret-detection claim. Historical receipts preserve original commands. Workspace-only research references are plain paths, not portable links.",
    }
    if "--check" not in sys.argv:
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
