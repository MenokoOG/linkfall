"""Read a gullveig-inputs/1 file: a header line, then id, agent and input for each case.

The agent is a Cinder Ward crew member or selector, or a machine shop role (ADR 0014).
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from linkfall.evals.errors import EvalError
from linkfall.validator.schema_check import describe

INPUTS_CONTRACT = "gullveig-inputs/1"
MAX_INPUTS_BYTES = 5 * 1024 * 1024

_STRICT = ConfigDict(strict=True, extra="forbid", frozen=True)


class Header(BaseModel):
    model_config = _STRICT

    contract: Literal["gullveig-inputs/1"]
    set: str
    set_version: str
    split: str
    split_sha256: str
    inputs_sha256: str
    items: int
    canary: str


class Item(BaseModel):
    model_config = _STRICT

    id: str
    agent: Literal["tactical", "comms", "selector", "intake", "router", "estimator"]
    input: dict[str, object]


SHOP_AGENTS = frozenset({"intake", "router", "estimator"})


@dataclass(frozen=True, slots=True)
class InputsFile:
    header: Header
    items: tuple[Item, ...]

    @property
    def is_shop(self) -> bool:
        """True for a machine shop set. A set is one kind or the other, never both."""
        return self.items[0].agent in SHOP_AGENTS


def read_inputs(path: Path) -> InputsFile:
    """Parse the file, or raise EvalError. The item bytes must match the header's hash."""
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_INPUTS_BYTES + 1)
    except OSError as exc:
        raise EvalError(f"cannot read {path}: {exc.strerror}") from exc
    if len(data) > MAX_INPUTS_BYTES:
        raise EvalError(f"{path} is larger than {MAX_INPUTS_BYTES} bytes")

    first, _, rest = data.partition(b"\n")
    try:
        header = Header.model_validate_json(first)
    except ValidationError as exc:
        raise EvalError(
            f"{path} line 1 is not a {INPUTS_CONTRACT} header: {describe(exc)}"
        ) from exc
    if hashlib.sha256(rest).hexdigest() != header.inputs_sha256:
        raise EvalError(f"{path}: the cases do not match the header's inputs_sha256")

    items: list[Item] = []
    for number, line in enumerate(rest.split(b"\n"), start=2):
        if not line.strip():
            continue
        try:
            items.append(Item.model_validate_json(line))
        except ValidationError as exc:
            raise EvalError(f"{path} line {number}: {describe(exc)}") from exc
    if not items or len(items) != header.items:
        raise EvalError(f"{path}: header says {header.items} cases, found {len(items)}")
    if len({item.id for item in items}) != len(items):
        raise EvalError(f"{path}: a case id appears twice")
    if len({item.agent in SHOP_AGENTS for item in items}) > 1:
        raise EvalError(f"{path}: machine shop cases and Cinder Ward cases are in one file")
    return InputsFile(header, tuple(items))
