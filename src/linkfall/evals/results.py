"""Write the results file: one header line of pins, then one line per case.

Cinder Ward runs write gullveig-results/1. Machine shop runs write gullveig-results/2, which adds
shop_sha256, the hash of the fixture the run read (ADR 0014).
"""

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
SHOP_RESULTS_CONTRACT = "gullveig-results/2"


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
    shop_sha256: str | None = None  # machine shop runs only


def render_results(
    inputs: Header,
    pins: RunPins,
    rows: Sequence[CaseResult],
    started_at: str,
    finished_at: str,
) -> str:
    pinned = asdict(pins)
    shop = pinned.pop("shop_sha256")
    header: dict[str, object] = {
        "contract": RESULTS_CONTRACT if shop is None else SHOP_RESULTS_CONTRACT,
        "set": inputs.set,
        "set_version": inputs.set_version,
        "split": inputs.split,
        "inputs_sha256": inputs.inputs_sha256,
        "canary": inputs.canary,
        **pinned,
        "started_at": started_at,
        "finished_at": finished_at,
    }
    if shop is not None:
        header["shop_sha256"] = shop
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
