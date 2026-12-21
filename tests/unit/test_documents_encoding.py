"""Guard against agent-written text losing Cyrillic to '?' or invalid UTF-8 (LQA-11)."""

from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEXT_SUFFIXES = {".md", ".py", ".ts", ".tsx", ".json", ".yml", ".yaml", ".toml", ".css", ".html"}
# A lossy ANSI write replaces every non-ASCII letter with '?', leaving runs such as '????'.
QUESTION_RUN = re.compile(r"\?{3,}")


def tracked_text_files() -> list[Path]:
    try:
        listed = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode("utf-8")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git checkout unavailable")
    return [
        ROOT / name
        for name in listed.split("\0")
        if name and Path(name).suffix in TEXT_SUFFIXES and (ROOT / name).is_file()
    ]


def test_tracked_text_is_strict_utf8() -> None:
    invalid = []
    for path in tracked_text_files():
        try:
            path.read_bytes().decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            invalid.append(path.relative_to(ROOT).as_posix())
    assert invalid == []


def test_markdown_has_no_question_mark_mojibake() -> None:
    damaged = {}
    for path in tracked_text_files():
        if path.suffix != ".md":
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        hits = [number for number, line in enumerate(lines, 1) if QUESTION_RUN.search(line)]
        if hits:
            damaged[path.relative_to(ROOT).as_posix()] = hits[:5]
    assert damaged == {}, (
        "Lossy encoding: rewrite as UTF-8 (PowerShell Set-Content needs -Encoding utf8)"
    )


def test_mojibake_pattern_matches_lossy_write_only() -> None:
    lossy = "Гілка після merge".encode("cp1252", errors="replace").decode("cp1252")
    assert QUESTION_RUN.search(lossy)
    assert not QUESTION_RUN.search("Чи працює? Так.")
    assert not QUESTION_RUN.search("`?after=&limit=25` і regex `a?b`")
