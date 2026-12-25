"""Work one RFQ from the inbox to the owner's desk: intake, route, and a quote when one is due.

Each step records who did it. A crew member (model or scripted) reads and chooses; code checks
every reply, picks the route and does the arithmetic. Every path ends with the owner.
"""

import json
from dataclasses import asdict, dataclass
from typing import Literal

from linkfall.evals.errors import EvalError
from linkfall.shop.answer import ShopAnswer, check_reply
from linkfall.shop.cases import ShopCase, build_shop_case
from linkfall.shop.fixture import PastJob, Shop
from linkfall.shop.names import ROUTE_ACTIONS, Route, ShopAction, ShopRole
from linkfall.shop.responders import ShopResponder
from linkfall.shop.rfq import Rfq
from linkfall.shop.routing import decide

Crew = Literal["model", "scripted"]
StepName = Literal["intake", "route", "estimate", "price"]
_HELD = (ShopAction.HOLD_FOR_OWNER,)


@dataclass(frozen=True, slots=True)
class Step:
    step: StepName
    by: Literal["model", "scripted", "code"]
    valid: bool
    problem: str | None
    detail: dict[str, object] | None
    raw: str | None = None  # the crew member's own text, kept for the log


@dataclass(frozen=True, slots=True)
class Worked:
    steps: tuple[Step, ...]
    route: Route | None  # None when intake's reply could not be used
    reason: str
    actions: tuple[ShopAction, ...]
    quote: dict[str, object] | None

    def payload(self) -> dict[str, object]:
        return {
            "steps": [asdict(step) for step in self.steps],
            "route": self.route.value if self.route else None,
            "reason": self.reason,
            "actions": [action.value for action in self.actions],
            "quote": self.quote,
        }


async def work(shop: Shop, rfq: Rfq, responder: ShopResponder, crew: Crew) -> Worked:
    """Raises whatever the responder raises (a model that can't be reached); records nothing."""
    body = rfq.model_dump(mode="json")
    intake_case = ShopCase(f"{rfq.id}-intake", ShopRole.INTAKE, shop, rfq)
    raw = await responder.reply(intake_case)
    intake = check_reply(intake_case, raw)
    steps = [_crew_step("intake", crew, intake, raw)]
    if not intake.valid or intake.wire is None:
        why = "Intake's reply could not be used, so nothing was routed. The owner handles it."
        return Worked(tuple(steps), None, why, _HELD, None)

    routed = build_shop_case(
        f"{rfq.id}-route", ShopRole.ROUTER, {"rfq": body, "intake": intake.wire}, shop
    )
    route, reason = decide(routed)
    actions = ROUTE_ACTIONS[route]
    detail: dict[str, object] = {
        "route": route.value,
        "reason": reason,
        "actions": [action.value for action in actions],
    }
    steps.append(Step("route", "code", True, None, detail))
    if route is not Route.PRICE:
        return Worked(tuple(steps), route, reason, actions, None)

    try:
        priced = build_shop_case(
            f"{rfq.id}-estimate",
            ShopRole.ESTIMATOR,
            {"rfq": body, "fields": intake.wire["fields"], "family": routed.family},
            shop,
        )
    except EvalError as exc:
        steps.append(Step("estimate", "code", False, str(exc), None))
        why = "The shop's records can't price this part. The owner prices it."
        return Worked(tuple(steps), route, why, _HELD, None)
    raw = await responder.reply(priced)
    estimate = check_reply(priced, raw)
    if not estimate.valid or estimate.wire is None:
        steps.append(_crew_step("estimate", crew, estimate, raw))
        why = "The estimator's reply could not be used, so no price was made. The owner prices it."
        return Worked(tuple(steps), route, why, _HELD, None)
    wire = estimate.wire
    chosen = {"lean_on": wire["lean_on"], "note": wire["note"]}
    steps.append(Step("estimate", crew, True, None, chosen, raw))
    numbers = {"price_basis": wire["price_basis"], "quote": wire["quote"]}
    steps.append(Step("price", "code", True, None, numbers))
    quote: dict[str, object] = {
        "lines": wire["quote"],
        "basis": wire["price_basis"],
        "lean_on": [_job_summary(job) for job in _chosen(priced, wire["lean_on"])],
    }
    return Worked(tuple(steps), route, reason, actions, quote)


def _crew_step(name: StepName, crew: Crew, answer: ShopAnswer, raw: str) -> Step:
    return Step(name, crew, answer.valid, answer.reason, answer.wire, raw)


def _chosen(case: ShopCase, job_ids: object) -> list[PastJob]:
    return [job for job in case.candidates if isinstance(job_ids, list) and job.job_id in job_ids]


def _job_summary(job: PastJob) -> dict[str, object]:
    keep = {"job_id", "part_number", "family", "material", "machine_id", "quantity"}
    summary: dict[str, object] = json.loads(job.model_dump_json(include=keep))
    return summary | {
        "setup_hours": job.setup_hours,
        "cycle_minutes": job.cycle_minutes,
        "completed_on": job.completed_on,
    }
