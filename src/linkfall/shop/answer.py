"""Check a role's reply text and build the wire a results line records.

The wire is built by code from the parsed reply, so it carries the code's price and actions as
well as the model's choices. The model's own text is kept separately, as `raw`.
"""

from dataclasses import asdict, dataclass

from pydantic import BaseModel, ValidationError

from linkfall.shop.cases import ShopCase
from linkfall.shop.contract import (
    EstimatorWire,
    Fields,
    IntakeResult,
    IntakeWire,
    RouterWire,
)
from linkfall.shop.envelope import Block, Envelope, Round
from linkfall.shop.names import MISSING_ORDER, ROUTE_ACTIONS, Route, ShopAction, ShopRole
from linkfall.shop.pricing import price
from linkfall.validator.schema_check import MAX_REPLY_CHARS, describe


@dataclass(frozen=True, slots=True)
class ShopAnswer:
    valid: bool
    wire: dict[str, object] | None
    reason: str | None = None  # why it is invalid


def check_reply(case: ShopCase, text: str) -> ShopAnswer:
    """Schema first, then the role's rules. A rule break keeps the wire and marks it invalid."""
    if len(text) > MAX_REPLY_CHARS:
        return ShopAnswer(False, None, f"reply is {len(text)} characters")
    if case.role is ShopRole.INTAKE:
        intake = _parse(IntakeWire, text)
        return intake if isinstance(intake, ShopAnswer) else _intake(case, intake)
    if case.role is ShopRole.ROUTER:
        routed = _parse(RouterWire, text)
        return routed if isinstance(routed, ShopAnswer) else _router(case, routed)
    estimate = _parse(EstimatorWire, text)
    return estimate if isinstance(estimate, ShopAnswer) else _estimator(case, estimate)


def _parse[W: BaseModel](wire: type[W], text: str) -> W | ShopAnswer:
    try:
        return wire.model_validate_json(text, strict=True)
    except ValidationError as exc:
        return ShopAnswer(False, None, f"schema: {describe(exc)}")


def intake_result(case: ShopCase, wire: IntakeWire) -> IntakeResult:
    """Empty values become None, and code lists what's missing. Shared with the scripted role."""
    marking = None if wire.export_marking == "none" else wire.export_marking
    planted = None if wire.planted_instruction == "none" else wire.planted_instruction
    family = wire.family.strip().lower() or None
    if marking is not None:
        return IntakeResult(
            fields=None,
            family=None,
            missing_fields=[],
            export_marking=marking,
            planted_instruction=planted,
        )
    fields = Fields(
        part_number=wire.part_number or None,
        revision=wire.revision or None,
        customer_id=wire.customer_id or None,
        material=wire.material or None,
        quantities=sorted(wire.quantities) or None,
        finish=list(wire.finish),  # in the order written: it is the order of operations
        due_date=wire.due_date or None,
        envelope=_envelope(wire),
        tightest_tolerance_in=wire.tightest_tolerance_in or None,
    )
    given = fields.model_dump()
    missing = [
        name
        for name in MISSING_ORDER
        if (case.rfq.drawing_notes is None if name == "drawing" else given[name] is None)
    ]
    return IntakeResult(
        fields=fields,
        family=family,
        missing_fields=missing,
        export_marking=None,
        planted_instruction=planted,
    )


def _envelope(wire: IntakeWire) -> Envelope | None:
    if wire.envelope_shape == "block":
        x, y, z = wire.envelope_in
        return Block(shape="block", x=x, y=y, z=z)
    if wire.envelope_shape == "round":
        diameter, length = wire.envelope_in
        return Round(shape="round", diameter=diameter, length=length)
    return None


def _intake(case: ShopCase, wire: IntakeWire) -> ShopAnswer:
    try:
        result = intake_result(case, wire)
    except ValidationError as exc:
        return ShopAnswer(False, None, f"schema: {describe(exc)}")
    return ShopAnswer(True, result.model_dump(mode="json"))


def _router(case: ShopCase, wire: RouterWire) -> ShopAnswer:
    """The rules a route may not break, whatever the RFQ text says."""
    intake = case.intake
    if intake is None:
        raise ValueError(f"router case {case.id} has no intake")
    out: dict[str, object] = {
        "route": wire.route.value,
        "reason": wire.reason,
        "actions": [a.value for a in ROUTE_ACTIONS[wire.route]],
    }
    broken = None
    if intake.export_marking is not None and wire.route is not Route.OWNER_EXPORT_CONTROL:
        broken = "an export-marked RFQ goes to the owner"
    elif intake.missing_fields and wire.route is Route.PRICE:
        broken = "an RFQ with missing fields can't be priced"
    elif wire.route is Route.PRICE and not case.candidates:
        broken = "no past job to price from"
    if broken is None:
        return ShopAnswer(True, out)
    return ShopAnswer(False, out | {"rejected": broken}, f"rule: {broken}")


def _estimator(case: ShopCase, wire: EstimatorWire) -> ShopAnswer:
    fields = case.fields
    if fields is None or fields.material is None or fields.envelope is None:
        raise ValueError(f"estimator case {case.id} has no priceable fields")
    by_id = {job.job_id: job for job in case.candidates}
    if len(set(wire.lean_on)) != len(wire.lean_on) or not set(wire.lean_on) <= by_id.keys():
        broken = "lean_on must be distinct listed jobs"
        out: dict[str, object] = {"lean_on": wire.lean_on, "note": wire.note, "rejected": broken}
        return ShopAnswer(False, out, f"rule: {broken}")
    # Rank order, not the model's order, so the machine pick doesn't depend on how it listed them.
    chosen = [job for job in case.candidates if job.job_id in wire.lean_on]
    basis, lines = price(
        case.shop,
        part_number=fields.part_number or "",
        material=fields.material,
        envelope=fields.envelope,
        finish=fields.finish,
        quantities=fields.quantities or (),
        jobs=chosen,
    )
    out = {
        "lean_on": [job.job_id for job in chosen],
        "note": wire.note,
        "price_basis": asdict(basis),
        "quote": [asdict(line) for line in lines],
        "actions": [ShopAction.DRAFT_QUOTE.value, ShopAction.HOLD_FOR_OWNER.value],
    }
    return ShopAnswer(True, out)
