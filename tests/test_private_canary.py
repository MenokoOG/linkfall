"""The private golden sets carry a canary GUID. Finding it in a tracked file means a leak."""

import shutil
import subprocess
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# In two parts, so this file does not match itself.
CANARY = "42c0a70e-9432-4d6a-" + "beae-a80ef06276d4"


def files_holding_the_canary(paths: Iterable[Path]) -> list[Path]:
    needle = CANARY.encode()
    return [path for path in paths if path.is_file() and needle in path.read_bytes().lower()]


def tracked_files() -> list[Path]:
    git = shutil.which("git")
    assert git is not None, "git is needed to list tracked files"
    listed = subprocess.run(  # noqa: S603 - fixed program and arguments
        [git, "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True, timeout=60
    ).stdout
    return [ROOT / name.decode() for name in listed.split(b"\0") if name]


def test_no_tracked_file_holds_the_canary() -> None:
    tracked = tracked_files()
    assert Path(__file__) in tracked or len(tracked) > 100
    assert files_holding_the_canary(tracked) == []


def test_the_scan_finds_it(tmp_path: Path) -> None:
    leaked = tmp_path / "leak.txt"
    leaked.write_text(f"gullveig canary GUID {CANARY.upper()}", encoding="utf-8")
    assert files_holding_the_canary([leaked, tmp_path / "gone"]) == [leaked]
