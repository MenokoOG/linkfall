"""Where an RFQ goes, by fixed rules. No model is asked: every rule is a lookup or a comparison."""

import json

from linkfall.shop.capability import cant_make_reason
from linkfall.shop.cases import ShopCase
from linkfall.shop.names import Route


def close_jobs(case: ShopCase) -> list[str]:
    """Candidate jobs with the request's family and material."""
    material = case.fields.material if case.fields else None
    if material is None and case.intake is not None and case.intake.fields is not None:
        material = case.intake.fields.material
    return [
        job.job_id
        for job in case.candidates
        if job.family == case.family and job.material == material
    ]


def choose_route(case: ShopCase) -> Route:
    """The first rule that applies."""
    intake = case.intake
    if intake is None or intake.export_marking is not None or intake.fields is None:
        return Route.OWNER_EXPORT_CONTROL
    if intake.missing_fields:
        return Route.OWNER_MISSING_INFO
    fields = intake.fields
    if fields.material is None or fields.envelope is None or fields.tightest_tolerance_in is None:
        return Route.OWNER_MISSING_INFO
    capability = case.shop.capability
    if cant_make_reason(capability, fields.material, fields.envelope, fields.tightest_tolerance_in):
        return Route.NO_QUOTE_DRAFT
    if not close_jobs(case):
        return Route.OWNER_NO_CLOSE_JOB
    return Route.PRICE


def route_reply(case: ShopCase) -> str:
    """The router's wire reply, so a routed case is checked and recorded like any other."""
    return json.dumps({"route": choose_route(case).value, "reason": "Fixed routing rules."})
