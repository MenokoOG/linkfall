"""The scenarios a visitor can pick, and the page each one lives on.

The engine's SCENARIOS holds missions only. The machine shop is not a mission (ADR 0014), so
the list a visitor sees is kept here, one level above both.
"""

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True, slots=True)
class Entry:
    name: str
    title: str
    summary: str
    page: str  # a path on this site; each page links the others in plain HTML
    kind: str  # "mission" plays through the engine; "shop" has its own routes


CATALOG: Final = (
    Entry(
        name="cinder-ward",
        title="Cinder Ward",
        summary="Pilot a mech with a lead agent and four crew. You set how much the lead may "
        "do alone.",
        page="/",
        kind="mission",
    ),
    Entry(
        name="machine-shop",
        title="Machine shop",
        summary="Sit at the owner's desk while a small shop's agents work requests for quote. "
        "You approve or reject.",
        page="/shop.html",
        kind="shop",
    ),
)
