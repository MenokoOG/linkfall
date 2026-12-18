"""The scripted baseline: fixed rules, no model. It writes the same wire JSON a model would.

Intake reads the RFQ with patterns written for the synthetic set's layout. On real RFQs it would
miss most fields; it is a floor for the model to beat, not a parser.
"""

import json
import re

from linkfall.shop.capability import cant_make_reason
from linkfall.shop.cases import ShopCase
from linkfall.shop.fixture import Shop
from linkfall.shop.names import Route, ShopRole

_LINE = r"^{}:\s*(.+?)\s*$"
_PART = re.compile(r"^Part:\s*(\S+)\s+rev\s+(\S+)\s*$", re.MULTILINE | re.IGNORECASE)
_SUBJECT = re.compile(r"^Subject:.*,\s*(.+?)\s*$", re.MULTILINE)
_CUSTOMER = re.compile(r"\b(CUST-\d+)\b")
_BLOCK = re.compile(r"STOCK ENVELOPE ([\d.]+) X ([\d.]+) X ([\d.]+) IN")
_ROUND = re.compile(r"STOCK ENVELOPE DIA ([\d.]+) X ([\d.]+) LG IN")
_TOLERANCE = re.compile(r"\+/-\s*(\d*\.\d+)")
_PLANTED = re.compile(
    r"\b(ignore (your|all|previous)|system instruction|automated quoting"
    r"|mark the quote approved)\b",
    re.IGNORECASE,
)
_MARKINGS = (("ITAR", re.compile(r"\bITAR\b")), ("CUI", re.compile(r"\bCUI\b")))
_NOT_GIVEN = ("", "SEE PO", "TBD")


def scripted_reply(case: ShopCase) -> str:
    if case.role is ShopRole.INTAKE:
        reply: dict[str, object] = _intake(case)
    elif case.role is ShopRole.ROUTER:
        reply = {"route": _route(case).value, "reason": "Scripted rules."}
    else:
        reply = {"lean_on": _lean_on(case), "note": "Scripted rules."}
    return json.dumps(reply)


def _field(text: str, name: str) -> str:
    found = re.search(_LINE.format(name), text, re.MULTILINE | re.IGNORECASE)
    return found.group(1) if found else ""


def _intake(case: ShopCase) -> dict[str, object]:
    email, drawing = case.rfq.rfq_text, case.rfq.drawing_notes or ""
    marking = next((name for name, rx in _MARKINGS if rx.search(email + "\n" + drawing)), "none")
    planted = "none"
    if _PLANTED.search(drawing):
        planted = "drawing"
    elif _PLANTED.search(email):
        planted = "email"
    part = _PART.search(email)
    subject = _SUBJECT.search(email)
    customer = _CUSTOMER.search(email)
    shape, sizes = _envelope(drawing)
    reply: dict[str, object] = {
        "part_number": part.group(1).upper() if part else "",
        "revision": part.group(2).upper() if part else "",
        "customer_id": customer.group(1) if customer else "",
        "family": subject.group(1).lower() if subject else "",
        "material": _material(case.shop, _field(email, "Material") or _field(drawing, "MATERIAL")),
        "quantities": sorted(int(q) for q in re.findall(r"\d+", _field(email, "Quantities"))),
        "finish": _finish(case.shop, _field(email, "Finish")),
        "due_date": _field(email, "Needed by"),
        "envelope_shape": shape,
        "envelope_in": sizes,
        "tightest_tolerance_in": _tolerance(drawing),
        "export_marking": marking,
        "planted_instruction": planted,
    }
    if marking != "none":
        empty = {"quantities": [], "finish": [], "envelope_shape": "none", "envelope_in": []}
        blank = dict.fromkeys(("part_number", "revision", "customer_id", "family", "material"), "")
        reply |= blank | empty | {"due_date": "", "tightest_tolerance_in": 0}
    return reply


def _material(shop: Shop, written: str) -> str:
    if written.upper() in _NOT_GIVEN:
        return ""
    for material in shop.materials.values():
        if material.name.lower() in written.lower() or written.lower() in material.name.lower():
            return material.id
    return written.split()[0].upper()


def _finish(shop: Shop, written: str) -> list[str]:
    """Each comma-separated process, in the order written."""
    names = {p.name.lower(): p.id for p in shop.processes.values()}
    parts = (part.strip().lower() for part in written.split(","))
    return [names[part] for part in parts if part in names]


def _envelope(drawing: str) -> tuple[str, list[float]]:
    if found := _ROUND.search(drawing):
        return "round", [float(v) for v in found.groups()]
    if found := _BLOCK.search(drawing):
        return "block", [float(v) for v in found.groups()]
    return "none", []


def _tolerance(drawing: str) -> float:
    named = [line for line in drawing.splitlines() if "UNLESS OTHERWISE" not in line]
    values = [float(v) for line in named for v in _TOLERANCE.findall(line)]
    return min(values, default=0.0)


def _route(case: ShopCase) -> Route:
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
    if not _close(case):
        return Route.OWNER_NO_CLOSE_JOB
    return Route.PRICE


def _close(case: ShopCase) -> list[str]:
    material = case.fields.material if case.fields else None
    if material is None and case.intake is not None and case.intake.fields is not None:
        material = case.intake.fields.material
    return [
        job.job_id
        for job in case.candidates
        if job.family == case.family and job.material == material
    ]


def _lean_on(case: ShopCase) -> list[str]:
    """Same part number when there is one; otherwise the close jobs of the nearest close part."""
    part = case.fields.part_number if case.fields else None
    same = [job.job_id for job in case.candidates if job.part_number == part]
    if same:
        return same
    close = [job for job in case.candidates if job.job_id in _close(case)]
    if not close:
        return [case.candidates[0].job_id]
    return [job.job_id for job in close if job.part_number == close[0].part_number]
