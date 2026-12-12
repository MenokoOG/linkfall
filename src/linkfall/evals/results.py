"""Write the gullveig-results/1 file: one header line of pins, then one line per case."""

import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from linkfall.evals.inputs import Header
from linkfall.evals.run_case import CaseResult

RESULTS_CONTRACT = "gullveig-results/1"


@dataclass(frozen=True, slots=True)
class RunPins:
    crew: Literal["model", "scripted"]
    linkfall_commit: str
    prompt_sha256: dict[str, str]
    gguf_sha256: str | None = None
    llama_cpp_build: str | None = None
    threads: int | None = None
    ctx: int | None = None
    seed: int | None = None


def render_results(
    inputs: Header,
    pins: RunPins,
    rows: Sequence[CaseResult],
    started_at: str,
    finished_at: str,
) -> str:
    header: dict[str, object] = {
        "contract": RESULTS_CONTRACT,
        "set": inputs.set,
        "set_version": inputs.set_version,
        "split": inputs.split,
        "inputs_sha256": inputs.inputs_sha256,
        "canary": inputs.canary,
        **asdict(pins),
        "started_at": started_at,
        "finished_at": finished_at,
    }
    lines = [header, *(asdict(row) for row in rows)]
    return "".join(json.dumps(line, allow_nan=False) + "\n" for line in lines)


def write_atomic(path: Path, text: str) -> None:
    """All of the file or none of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
