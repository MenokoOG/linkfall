import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from eval_support import FakeServer, write_inputs

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("gullveig_eval", ROOT / "scripts/gullveig_eval.py")
assert spec is not None
assert spec.loader is not None
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

SERVER_FLAGS = ["--llama-build", "b1", "--threads", "6", "--ctx", "4096", "--seed", "1"]


def main(args: list[str], server: FakeServer | None = None) -> int:
    fake = server or FakeServer()

    def connect(_url: str, _timeout: float) -> FakeServer:
        return fake

    return int(script.main(args, connect=connect, commit=lambda _: "f" * 40))


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def files(tmp_path: Path) -> list[str]:
    write_inputs(tmp_path / "in.jsonl")
    return ["--inputs", str(tmp_path / "in.jsonl"), "--out", str(tmp_path / "out.jsonl")]


def model_args(tmp_path: Path, url: str = "http://127.0.0.1:8090") -> list[str]:
    gguf = tmp_path / "m.gguf"
    gguf.write_bytes(b"x")
    return [*files(tmp_path), "--model-url", url, "--gguf", str(gguf), *SERVER_FLAGS]


def test_scripted_run(tmp_path: Path) -> None:
    assert main([*files(tmp_path), "--scripted"]) == 0
    head, *lines = rows(tmp_path / "out.jsonl")
    assert (head["crew"], head["gguf_sha256"], head["linkfall_commit"]) == (
        "scripted",
        None,
        "f" * 40,
    )
    assert [line["id"] for line in lines] == ["t-1", "c-1", "s-1"]


def test_model_run_pins_the_server(tmp_path: Path) -> None:
    assert main(model_args(tmp_path)) == 0
    head = rows(tmp_path / "out.jsonl")[0]
    assert (head["crew"], head["llama_cpp_build"], head["threads"], head["seed"]) == (
        "model",
        "b1",
        6,
        1,
    )
    assert len(head["gguf_sha256"]) == 64


def test_case_errors_exit_3_and_are_written(tmp_path: Path) -> None:
    assert main(model_args(tmp_path), FakeServer(failure="boom")) == 3
    assert all(line["error"] for line in rows(tmp_path / "out.jsonl")[1:])


def test_unhealthy_server_exits_2_and_writes_nothing(tmp_path: Path) -> None:
    assert main(model_args(tmp_path), FakeServer(healthy=False)) == 2
    assert not (tmp_path / "out.jsonl").exists()


@pytest.mark.parametrize(
    "url", ["http://192.168.1.2:8090", "http://model.example:8090", "http://0.0.0.0:8090"]
)
def test_only_loopback(tmp_path: Path, url: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(model_args(tmp_path, url)) == 1
    assert "loopback" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        (["--scripted", "--threads", "6"], "takes none of"),
        (["--model-url", "http://localhost:1"], "needs all of"),
        (["--scripted", "--timeout", "0"], "above 0"),
    ],
)
def test_flag_rules(
    tmp_path: Path, extra: list[str], expected: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([*files(tmp_path), *extra]) == 1
    assert expected in capsys.readouterr().err


def test_refuses_paths_in_the_checkout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = files(tmp_path)
    args[-1] = str(ROOT / "never.jsonl")
    assert main([*args, "--scripted"]) == 1
    assert "inside a code checkout" in capsys.readouterr().err
    assert not (ROOT / "never.jsonl").exists()


def test_bad_inputs_and_unwritable_out(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = files(tmp_path)
    (tmp_path / "file").write_text("x")
    args[-1] = str(tmp_path / "file" / "out.jsonl")
    assert main([*args, "--scripted"]) == 1
    assert "cannot write" in capsys.readouterr().err
    (tmp_path / "in.jsonl").write_text("{}\n")
    assert main([*args, "--scripted"]) == 1
    assert "header" in capsys.readouterr().err
