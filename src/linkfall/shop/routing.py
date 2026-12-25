"""Where an RFQ goes, by fixed rules. No model is asked: every rule is a lookup or a comparison."""

import json
from typing import Final

from linkfall.shop.capability import cant_make_reason, fits
from linkfall.shop.cases import ShopCase
from linkfall.shop.envelope import Envelope
from linkfall.shop.fixture import Capability
from linkfall.shop.names import Route

_FIELD_WORDS: Final = {
    "drawing": "a drawing",
    "part_number": "the part number",
    "revision": "the revision",
    "customer_id": "the customer",
    "material": "the material",
    "quantities": "the quantities",
    "due_date": "the date it is needed by",
    "envelope": "the stock size",
    "tightest_tolerance_in": "a tolerance on a named feature",
}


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


def decide(case: ShopCase) -> tuple[Route, str]:
    """The first rule that applies, and a sentence naming it and the values it compared."""
    intake = case.intake
    if intake is None or intake.fields is None or intake.export_marking is not None:
        marking = intake.export_marking if intake is not None else None
        why = f"The RFQ carries an {marking} marking." if marking else "Intake found no facts."
        return Route.OWNER_EXPORT_CONTROL, f"{why} The owner handles it; nothing is priced."
    fields = intake.fields
    missing = list(intake.missing_fields)
    if fields.material is None or fields.envelope is None or fields.tightest_tolerance_in is None:
        gaps = ("material", "envelope", "tightest_tolerance_in")
        missing = missing or [name for name in gaps if getattr(fields, name) is None]
    if missing or fields.material is None or fields.envelope is None:
        words = _listed([_FIELD_WORDS.get(name, name) for name in missing])
        return Route.OWNER_MISSING_INFO, f"The RFQ doesn't give {words}. The owner asks for it."
    tolerance = fields.tightest_tolerance_in or 0.0
    capability = case.shop.capability
    cant = cant_make_reason(capability, fields.material, fields.envelope, tolerance)
    if cant is not None:
        why = _cant_words(cant, capability, fields.material, fields.envelope, tolerance)
        return Route.NO_QUOTE_DRAFT, f"{why} A no-quote is drafted for the owner."
    close = close_jobs(case)
    kind = f"{case.family or 'part of this kind'} in {fields.material}"
    if not close:
        return Route.OWNER_NO_CLOSE_JOB, f"The shop has never run a {kind}. The owner prices it."
    jobs = "1 past job" if len(close) == 1 else f"{len(close)} past jobs"
    return Route.PRICE, f"The shop can make it and has {jobs} for a {kind}. A quote is drafted."


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " or " + words[-1]


def choose_route(case: ShopCase) -> Route:
    return decide(case)[0]


def _cant_words(
    cant: str, capability: Capability, material: str, envelope: Envelope, tolerance: float
) -> str:
    if cant == "material_not_capable":
        return f"The shop doesn't run {material}."
    if cant == "envelope_exceeds_travel":
        return "No machine in the shop is big enough for the stock."
    held = min(m.tightest_tolerance_in for m in capability.machines if fits(m, envelope))
    return f"The part needs +/-{tolerance:g} in and the shop holds +/-{held:g} in at best."


def route_reply(case: ShopCase) -> str:
    """The router's wire reply, so a routed case is checked and recorded like any other."""
    return json.dumps({"route": choose_route(case).value, "reason": "Fixed routing rules."})
