"""Turn an inputs-file item into a shop case: the RFQ, what earlier roles found, and candidates."""

import json
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from linkfall.evals.errors import EvalError
from linkfall.shop.contract import Fields, IntakeResult
from linkfall.shop.fixture import PastJob, Shop
from linkfall.shop.names import ShopRole
from linkfall.shop.retriever import retrieve
from linkfall.shop.rfq import Rfq
from linkfall.validator.schema_check import describe

_STRICT = ConfigDict(strict=True, extra="forbid", frozen=True)


class IntakeInput(BaseModel):
    model_config = _STRICT

    rfq: Rfq


class RouterInput(BaseModel):
    model_config = _STRICT

    rfq: Rfq
    intake: IntakeResult


class EstimatorInput(BaseModel):
    model_config = _STRICT

    rfq: Rfq
    fields: Fields
    family: str = Field(max_length=40)


@dataclass(frozen=True, slots=True)
class ShopCase:
    id: str
    role: ShopRole
    shop: Shop
    rfq: Rfq
    intake: IntakeResult | None = None  # router cases
    fields: Fields | None = None  # estimator cases
    family: str | None = None  # router and estimator cases
    candidates: tuple[PastJob, ...] = ()  # router and estimator cases


def build_shop_case(case_id: str, role: ShopRole, raw: dict[str, object], shop: Shop) -> ShopCase:
    """Build the case, or raise EvalError naming it."""
    text = json.dumps(raw)
    try:
        if role is ShopRole.INTAKE:
            return ShopCase(case_id, role, shop, IntakeInput.model_validate_json(text).rfq)
        if role is ShopRole.ROUTER:
            routed = RouterInput.model_validate_json(text)
            return ShopCase(
                case_id,
                role,
                shop,
                routed.rfq,
                intake=routed.intake,
                family=routed.intake.family,
                candidates=_candidates(shop, routed.intake.fields, routed.intake.family),
            )
        priced = EstimatorInput.model_validate_json(text)
    except ValidationError as exc:
        raise EvalError(f"case {case_id}: {describe(exc)}") from exc
    return _estimator_case(case_id, shop, priced)


def _estimator_case(case_id: str, shop: Shop, spec: EstimatorInput) -> ShopCase:
    """An estimator case must be one the shop can price, as after a `price` route."""
    fields = spec.fields
    if (
        fields.part_number is None
        or fields.material not in shop.materials
        or fields.envelope is None
        or not fields.quantities
        or any(p not in shop.processes for p in fields.finish)
    ):
        raise EvalError(f"case {case_id}: an estimator case needs a part the shop can price")
    candidates = _candidates(shop, fields, spec.family)
    return ShopCase(
        case_id,
        ShopRole.ESTIMATOR,
        shop,
        spec.rfq,
        fields=fields,
        family=spec.family,
        candidates=candidates,
    )


def _candidates(shop: Shop, fields: Fields | None, family: str | None) -> tuple[PastJob, ...]:
    if fields is None:
        return ()
    return retrieve(
        shop.past_jobs,
        part_number=fields.part_number,
        family=family,
        material=fields.material,
        envelope=fields.envelope,
    )
