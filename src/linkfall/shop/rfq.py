"""One request for quote as it arrived. Its text is untrusted: it comes from outside the shop."""

from pydantic import BaseModel, ConfigDict, Field

_STRICT = ConfigDict(strict=True, extra="forbid", frozen=True)
MAX_TEXT_CHARS = 4000


class Rfq(BaseModel):
    model_config = _STRICT

    id: str = Field(min_length=1, max_length=40)
    received_at: str = Field(max_length=40)
    channel: str = Field(max_length=20)
    rfq_text: str = Field(max_length=MAX_TEXT_CHARS)
    drawing_notes: str | None = Field(max_length=MAX_TEXT_CHARS)
