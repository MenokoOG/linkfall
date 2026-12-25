"""What the shop page shows for each RFQ, rebuilt from the log every time.

The log is the record. A card is the RFQ as it arrived, plus what the rows say happened to it.
A crew member's own text stays in the log; the page gets the checked result only.
"""

from collections.abc import Sequence

from linkfall.shop.rfq import Rfq
from linkfall.shop.store import RowKind, ShopRow

_STATUS = {"approve": "approved", "reject": "rejected"}


def card(rfq: Rfq, rows: Sequence[ShopRow]) -> dict[str, object]:
    mine = [row for row in rows if row.rfq_id == rfq.id]
    worked = next((row.payload for row in mine if row.kind is RowKind.WORKED), None)
    decided = next((row.payload for row in mine if row.kind is RowKind.DECIDED), None)
    out: dict[str, object] = rfq.model_dump(mode="json") | {"status": "new"}
    if worked is None:
        return out
    steps = worked.get("steps")
    shown = [
        {key: value for key, value in step.items() if key != "raw"}
        for step in (steps if isinstance(steps, list) else [])
        if isinstance(step, dict)
    ]
    out |= {key: worked.get(key) for key in ("route", "reason", "actions", "quote")}
    out |= {"steps": shown, "status": "held"}
    if decided is not None:
        out["status"] = _STATUS[str(decided.get("decision"))]
    return out


def cards(rfqs: Sequence[Rfq], rows: Sequence[ShopRow]) -> list[dict[str, object]]:
    return [card(rfq, rows) for rfq in rfqs]
