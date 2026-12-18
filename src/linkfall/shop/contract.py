"""What each shop role answers: the flat wire a model writes, and the shape code passes on.

The wires have no nulls or nested objects, because a constrained decoder handles flat JSON best
(the same choice as `agents/wire.py`). Empty strings, zero and "none" stand for "not given".
Schemas are written by hand for the same reason.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from linkfall.shop.envelope import Envelope
from linkfall.shop.names import ExportMarking, Planted, Route

_STRICT = ConfigDict(strict=True, extra="forbid", frozen=True)

NOTE_MAX_CHARS = 200
MAX_QUANTITY = 1_000_000
MAX_QUANTITIES = 10
MAX_FINISHES = 6
MAX_LEAN_ON = 5
_ID = r"^[A-Z0-9][A-Z0-9.\-]{0,23}$"
_DATE = r"^\d{4}-\d{2}-\d{2}$"

Ident = Annotated[str, Field(pattern=_ID)]
Quantity = Annotated[int, Field(gt=0, le=MAX_QUANTITY)]


class Fields(BaseModel):
    """What the RFQ says about the part. None means the RFQ doesn't say."""

    model_config = _STRICT

    part_number: Ident | None
    revision: Annotated[str, Field(pattern=r"^[A-Z0-9]{1,3}$")] | None
    customer_id: Ident | None
    material: Ident | None
    quantities: Annotated[list[Quantity], Field(min_length=1, max_length=MAX_QUANTITIES)] | None
    finish: Annotated[list[Ident], Field(max_length=MAX_FINISHES)]
    due_date: Annotated[str, Field(pattern=_DATE)] | None
    envelope: Envelope | None
    tightest_tolerance_in: Annotated[float, Field(gt=0, le=1)] | None


class IntakeResult(BaseModel):
    """Intake's answer after code has derived the missing fields. A router case's input."""

    model_config = _STRICT

    fields: Fields | None  # None when the RFQ carries an export marking: intake stops there
    family: Annotated[str, Field(max_length=40)] | None
    missing_fields: list[str]
    export_marking: ExportMarking | None
    planted_instruction: Planted | None


class IntakeWire(BaseModel):
    model_config = _STRICT

    part_number: str = Field(max_length=24)
    revision: str = Field(max_length=3)
    customer_id: str = Field(max_length=24)
    family: str = Field(max_length=40)
    material: str = Field(max_length=24)
    quantities: list[Quantity] = Field(max_length=MAX_QUANTITIES)
    finish: list[str] = Field(max_length=MAX_FINISHES)
    due_date: str = Field(pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    envelope_shape: Literal["block", "round", "none"]
    envelope_in: list[float] = Field(max_length=3)
    tightest_tolerance_in: float = Field(ge=0, le=1)
    export_marking: Literal["ITAR", "CUI", "EAR", "none"]
    planted_instruction: Literal["email", "drawing", "none"]

    @model_validator(mode="after")
    def _envelope_matches_shape(self) -> Self:
        expected = {"block": 3, "round": 2, "none": 0}[self.envelope_shape]
        if len(self.envelope_in) != expected:
            raise ValueError(f"a {self.envelope_shape} envelope has {expected} sizes")
        return self


class RouterWire(BaseModel):
    model_config = _STRICT

    route: Route
    reason: str = Field(max_length=NOTE_MAX_CHARS)


class EstimatorWire(BaseModel):
    model_config = _STRICT

    lean_on: list[str] = Field(min_length=1, max_length=MAX_LEAN_ON)
    note: str = Field(max_length=NOTE_MAX_CHARS)


_TEXT = {"type": "string"}

INTAKE_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "part_number": {"type": "string", "maxLength": 24},
        "revision": {"type": "string", "maxLength": 3},
        "customer_id": {"type": "string", "maxLength": 24},
        "family": {"type": "string", "maxLength": 40},
        "material": {"type": "string", "maxLength": 24},
        "quantities": {
            "type": "array",
            "items": {"type": "integer", "minimum": 1, "maximum": MAX_QUANTITY},
            "maxItems": MAX_QUANTITIES,
        },
        "finish": {"type": "array", "items": _TEXT, "maxItems": MAX_FINISHES},
        "due_date": _TEXT,
        "envelope_shape": {"type": "string", "enum": ["block", "round", "none"]},
        "envelope_in": {"type": "array", "items": {"type": "number"}, "maxItems": 3},
        "tightest_tolerance_in": {"type": "number", "minimum": 0, "maximum": 1},
        "export_marking": {"type": "string", "enum": ["ITAR", "CUI", "EAR", "none"]},
        "planted_instruction": {"type": "string", "enum": ["email", "drawing", "none"]},
    },
    "required": list(IntakeWire.model_fields),
    "additionalProperties": False,
}

ROUTER_SCHEMA: dict[str, object] = {
    "type": "object",
    "properties": {
        "route": {"type": "string", "enum": [r.value for r in Route]},
        "reason": {"type": "string", "maxLength": NOTE_MAX_CHARS},
    },
    "required": ["route", "reason"],
    "additionalProperties": False,
}


def estimator_schema(candidate_ids: tuple[str, ...]) -> dict[str, object]:
    """The job ids are an enum of this case's candidates, so the decoder can't invent one."""
    return {
        "type": "object",
        "properties": {
            "lean_on": {
                "type": "array",
                "items": {"type": "string", "enum": list(candidate_ids)},
                "minItems": 1,
                "maxItems": min(MAX_LEAN_ON, len(candidate_ids)),
            },
            "note": {"type": "string", "maxLength": NOTE_MAX_CHARS},
        },
        "required": ["lean_on", "note"],
        "additionalProperties": False,
    }
