from pathlib import Path

import pytest

from eval_support import COMMS, TACTICAL, write_inputs
from linkfall.evals.errors import EvalError
from linkfall.evals.inputs import MAX_INPUTS_BYTES, read_inputs


def test_reads_header_and_cases(tmp_path: Path) -> None:
    read = read_inputs(write_inputs(tmp_path / "in.jsonl"))
    assert read.header.set == "made-up"
    assert [item.agent for item in read.items] == ["tactical", "comms", "selector"]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"contract": "gullveig-inputs/2"}, "not a gullveig-inputs/1 header"),
        ({"gold": 1}, "header"),
        ({"inputs_sha256": "b" * 64}, "do not match"),
        ({"items": 7}, "header says 7 cases"),
    ],
)
def test_bad_header(tmp_path: Path, changes: dict[str, object], expected: str) -> None:
    with pytest.raises(EvalError, match=expected):
        read_inputs(write_inputs(tmp_path / "in.jsonl", header_changes=changes))


@pytest.mark.parametrize(
    ("items", "expected"),
    [
        ([], "found 0"),
        ([TACTICAL, TACTICAL], "appears twice"),
        ([COMMS | {"agent": "pilot"}], "line 2"),
        ([COMMS | {"gold": {}}], "line 2"),
    ],
)
def test_bad_cases(tmp_path: Path, items: list[dict[str, object]], expected: str) -> None:
    with pytest.raises(EvalError, match=expected):
        read_inputs(write_inputs(tmp_path / "in.jsonl", items))


def test_missing_and_oversized_files(tmp_path: Path) -> None:
    with pytest.raises(EvalError, match="cannot read"):
        read_inputs(tmp_path / "none.jsonl")
    big = tmp_path / "big.jsonl"
    big.write_bytes(b"x" * (MAX_INPUTS_BYTES + 1))
    with pytest.raises(EvalError, match="larger than"):
        read_inputs(big)
