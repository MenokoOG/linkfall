"""What produced the answers: the commit, the prompt file and the model file."""

import hashlib
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from linkfall.agents import prompts
from linkfall.evals.errors import EvalError
from linkfall.shop import prompts as shop_prompts

PROMPT_KEY = "agents/prompts.py"
SHOP_PROMPT_KEY = "shop/prompts.py"
_GIT_TIMEOUT_S = 30.0

Git = Callable[[Path, tuple[str, ...]], str]


def run_git(root: Path, args: tuple[str, ...]) -> str:
    git = shutil.which("git")
    if git is None:
        raise EvalError("git is not installed, so the commit can't be pinned")
    try:
        done = subprocess.run(  # noqa: S603 - fixed program, fixed arguments, no shell
            [git, "-C", str(root), *args],
            capture_output=True,
            text=True,
            check=True,
            timeout=_GIT_TIMEOUT_S,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise EvalError(f"git failed, so the commit can't be pinned: {type(exc).__name__}") from exc
    return done.stdout


def git_commit(root: Path, git: Git = run_git) -> str:
    """HEAD of a clean checkout. Uncommitted work would make the pin false."""
    if git(root, ("status", "--porcelain")).strip():
        raise EvalError(f"{root} has uncommitted changes; commit them before an eval run")
    return git(root, ("rev-parse", "HEAD")).strip()


def file_sha256(path: Path) -> str:
    try:
        with path.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    except OSError as exc:
        raise EvalError(f"cannot read {path}: {exc.strerror}") from exc


def prompt_hashes(*, shop: bool = False) -> dict[str, str]:
    """The prompt file the run's agents use: the crew's, or the shop roles'."""
    if shop:
        return {SHOP_PROMPT_KEY: file_sha256(Path(shop_prompts.__file__))}
    return {PROMPT_KEY: file_sha256(Path(prompts.__file__))}
