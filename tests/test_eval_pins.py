import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from linkfall.evals import pins
from linkfall.evals.errors import EvalError
from linkfall.evals.inputs import Header
from linkfall.evals.paths import refusal_for
from linkfall.evals.results import RunPins, render_results, write_atomic


def fake_git(status: str) -> pins.Git:
    return lambda _root, args: status if args[0] == "status" else "f" * 40 + "\n"


def test_commit_needs_a_clean_checkout() -> None:
    assert pins.git_commit(Path("."), fake_git("")) == "f" * 40
    with pytest.raises(EvalError, match="uncommitted"):
        pins.git_commit(Path("."), fake_git(" M x.py\n"))


def test_run_git_reports_why_it_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: Any, **__: Any) -> None:
        raise subprocess.CalledProcessError(128, "git")

    monkeypatch.setattr(shutil, "which", lambda _: "/usr/bin/git")
    monkeypatch.setattr(subprocess, "run", broken)
    with pytest.raises(EvalError, match="CalledProcessError"):
        pins.run_git(Path("."), ("status",))
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(EvalError, match="not installed"):
        pins.run_git(Path("."), ("status",))


def test_hashes(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.write_bytes(b"")
    assert pins.file_sha256(empty).startswith("e3b0c442")
    assert list(pins.prompt_hashes()) == ["agents/prompts.py"]
    with pytest.raises(EvalError, match="cannot read"):
        pins.file_sha256(tmp_path / "none")


def test_checkouts_are_refused(tmp_path: Path) -> None:
    for number, marker in enumerate(("src/linkfall", "runner/gullveig")):
        checkout = tmp_path / str(number)
        (checkout / marker).mkdir(parents=True)
        (checkout / marker / "__init__.py").write_text("")
        assert refusal_for(checkout / "out.jsonl") is not None
    assert refusal_for(tmp_path / "out.jsonl") is None


def test_results_header_and_atomic_write(tmp_path: Path) -> None:
    header = Header(
        contract="gullveig-inputs/1",
        set="made-up",
        set_version="0.1.0",
        split="dev",
        split_sha256="a" * 64,
        inputs_sha256="b" * 64,
        items=0,
        canary="FIXTURE ONLY",
    )
    text = render_results(header, RunPins("scripted", "f" * 40, {"p": "c" * 64}), [], "s", "e")
    head = json.loads(text)
    assert head["contract"] == "gullveig-results/1"
    assert "shop_sha256" not in head
    assert (head["crew"], head["canary"], head["seed"]) == ("scripted", "FIXTURE ONLY", None)
    shop_pins = RunPins("scripted", "f" * 40, {"p": "c" * 64}, shop_sha256="d" * 64)
    shop_head = json.loads(render_results(header, shop_pins, [], "s", "e"))
    assert (shop_head["contract"], shop_head["shop_sha256"]) == ("gullveig-results/2", "d" * 64)
    out = tmp_path / "deep" / "out.jsonl"
    write_atomic(out, text)
    assert out.read_text(encoding="utf-8") == text
    assert [p.name for p in out.parent.iterdir()] == ["out.jsonl"]
