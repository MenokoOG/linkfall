"""A part's stock envelope in inches: a block is x by y by z, a round is diameter by length."""

import math
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

_STRICT = ConfigDict(strict=True, extra="forbid", frozen=True)
MAX_INCHES = 240.0

Inches = Annotated[float, Field(gt=0, le=MAX_INCHES)]


class Block(BaseModel):
    model_config = _STRICT

    shape: Literal["block"]
    x: Inches
    y: Inches
    z: Inches

    @property
    def dims(self) -> tuple[float, ...]:
        return (self.x, self.y, self.z)

    @property
    def volume_in3(self) -> float:
        return self.x * self.y * self.z


class Round(BaseModel):
    model_config = _STRICT

    shape: Literal["round"]
    diameter: Inches
    length: Inches

    @property
    def dims(self) -> tuple[float, ...]:
        return (self.diameter, self.length)

    @property
    def volume_in3(self) -> float:
        return math.pi * (self.diameter / 2) ** 2 * self.length


Envelope = Annotated[Block | Round, Field(discriminator="shape")]
