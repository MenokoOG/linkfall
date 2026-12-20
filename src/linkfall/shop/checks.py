"""Comparisons code makes for the roles: can the shop make the part, and which jobs are close."""

from linkfall.shop.capability import cant_make_reason
from linkfall.shop.cases import ShopCase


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


def router_checks(case: ShopCase) -> dict[str, object] | None:
    """What the router is told. None when intake is missing anything: an earlier rule decides."""
    fields = case.intake.fields if case.intake else None
    if (
        fields is None
        or (case.intake is not None and case.intake.missing_fields)
        or fields.material is None
        or fields.envelope is None
        or fields.tightest_tolerance_in is None
    ):
        return None
    why_not = cant_make_reason(
        case.shop.capability, fields.material, fields.envelope, fields.tightest_tolerance_in
    )
    return {
        "can_make": why_not is None,
        "why_not": why_not,
        "has_close_job": bool(close_jobs(case)),
    }
