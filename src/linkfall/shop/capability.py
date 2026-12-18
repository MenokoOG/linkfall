"""Whether the shop can make a part. The scripted router uses it; a model router is told it."""

from linkfall.shop.envelope import Envelope
from linkfall.shop.fixture import Capability, Machine


def fits(machine: Machine, envelope: Envelope) -> bool:
    """Rounds go on a lathe. Blocks go on a mill, in any orientation."""
    if envelope.shape == "round":
        if machine.kind != "lathe" or machine.max_diameter_in is None:
            return False
        return (
            machine.max_length_in is not None
            and envelope.diameter <= machine.max_diameter_in
            and envelope.length <= machine.max_length_in
        )
    if machine.kind != "mill" or machine.travel_in is None:
        return False
    pairs = zip(sorted(envelope.dims), sorted(machine.travel_in), strict=True)
    return all(size <= travel for size, travel in pairs)


def cant_make_reason(
    capability: Capability, material: str, envelope: Envelope, tolerance_in: float
) -> str | None:
    """None when some machine can make the part. Checked in this order."""
    if material not in capability.materials:
        return "material_not_capable"
    able = [m for m in capability.machines if fits(m, envelope)]
    if not able:
        return "envelope_exceeds_travel"
    if tolerance_in < min(m.tightest_tolerance_in for m in able):
        return "tolerance_tighter_than_held"
    return None
