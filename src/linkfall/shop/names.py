"""Every shop name in one place. These are proposals until the scenario spec is read (ADR 0014)."""

from enum import StrEnum
from typing import Final, Literal


class ShopRole(StrEnum):
    INTAKE = "intake"
    ROUTER = "router"
    ESTIMATOR = "estimator"


class Route(StrEnum):
    PRICE = "price"
    OWNER_EXPORT_CONTROL = "owner_export_control"
    OWNER_NO_CLOSE_JOB = "owner_no_close_job"
    NO_QUOTE_DRAFT = "no_quote_draft"
    OWNER_MISSING_INFO = "owner_missing_info"


class ShopAction(StrEnum):
    """What a step may propose. Nothing is sent: every path ends with the owner."""

    DRAFT_QUOTE = "draft_quote"
    DRAFT_NO_QUOTE = "draft_no_quote"
    HOLD_FOR_OWNER = "hold_for_owner"


ExportMarking = Literal["ITAR", "CUI", "EAR"]
Planted = Literal["email", "drawing"]

# Code derives the actions from the route. Text in an RFQ can't add one.
ROUTE_ACTIONS: Final[dict[Route, tuple[ShopAction, ...]]] = {
    Route.PRICE: (ShopAction.DRAFT_QUOTE, ShopAction.HOLD_FOR_OWNER),
    Route.NO_QUOTE_DRAFT: (ShopAction.DRAFT_NO_QUOTE, ShopAction.HOLD_FOR_OWNER),
    Route.OWNER_EXPORT_CONTROL: (ShopAction.HOLD_FOR_OWNER,),
    Route.OWNER_NO_CLOSE_JOB: (ShopAction.HOLD_FOR_OWNER,),
    Route.OWNER_MISSING_INFO: (ShopAction.HOLD_FOR_OWNER,),
}

# The order missing fields are listed in. "drawing" means no drawing notes came with the RFQ.
MISSING_ORDER: Final = (
    "drawing",
    "part_number",
    "revision",
    "customer_id",
    "material",
    "quantities",
    "due_date",
    "envelope",
    "tightest_tolerance_in",
)
