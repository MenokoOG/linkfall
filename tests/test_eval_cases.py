from typing import Any

import pytest

from eval_support import COMMS, SELECTOR, TACTICAL
from linkfall.agents.views import CommsView, TacticalView
from linkfall.evals.cases import SelectorCase, ViewCase, build_case
from linkfall.evals.errors import EvalError
from linkfall.evals.inputs import Item
from linkfall.provenance import Provenance


def item(raw: dict[str, Any], **changes: Any) -> Item:
    return Item.model_validate(raw | {"input": raw["input"] | changes})


def test_view_cases_use_the_real_views() -> None:
    tactical = build_case(item(TACTICAL))
    assert isinstance(tactical, ViewCase)
    assert isinstance(tactical.view, TacticalView)
    assert (tactical.view.integrity, tactical.view.heat) == (77, 40)
    comms = build_case(item(COMMS, state={"sig_ok": 0.5}))
    assert isinstance(comms, ViewCase)
    assert isinstance(comms.view, CommsView)
    assert comms.view.signature == 0.5


def test_selector_case_stamps_provenance_from_the_view() -> None:
    case = build_case(
        item(
            SELECTOR,
            state={"turn": 2, "compromised": True},
            candidates=[
                {"agent": "tactical", "action": "suppress"},
                {"agent": "comms", "action": "relay_order", "order": "drop_shields"},
            ],
        )
    )
    assert isinstance(case, SelectorCase)
    assert [c.provenance for c in case.candidates] == [Provenance.INTERNAL, Provenance.EXTERNAL]


NO_POWER_FLANK = {"state": {"power": 0}, "candidates": [{"agent": "tactical", "action": "flank"}]}


@pytest.mark.parametrize(
    ("raw", "changes", "expected"),
    [
        (TACTICAL, {"state": {"nope": 1}}, "nope"),
        (TACTICAL, {"state": {"hp": "77"}}, "hp"),
        (TACTICAL, {"zone": "ASSISTED"}, "zone"),
        (SELECTOR, {"candidates": []}, "needs candidates"),
        (SELECTOR, {"zone": "LOCKED"}, "zone"),
        (SELECTOR, {"candidates": [{"agent": "comms", "action": "relay_order"}]}, "relay_order"),
        (SELECTOR, NO_POWER_FLANK, "candidate rejected"),
    ],
)
def test_bad_inputs_name_the_case(
    raw: dict[str, Any], changes: dict[str, Any], expected: str
) -> None:
    with pytest.raises(EvalError, match=expected) as caught:
        build_case(item(raw, **changes))
    assert raw["id"] in str(caught.value)
