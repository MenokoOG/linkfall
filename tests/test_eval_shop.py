"""The machine shop roles through the eval runner: inputs, cases, run_case and the script."""

import asyncio
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest

from eval_support import TACTICAL, write_inputs
from linkfall.evals.cases import build_case
from linkfall.evals.crews import model_eval_crew, scripted_eval_crew
from linkfall.evals.errors import EvalError
from linkfall.evals.inputs import Item, read_inputs
from linkfall.evals.pins import prompt_hashes
from linkfall.evals.run_case import run_case
from linkfall.shop.fixture import load_shop
from linkfall.supervisor.budgets import Budgets
from shop_support import FIELDS, INTAKE, ShopFakeServer, make_shop, rfq, write_fixture

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "gullveig_eval_shop", ROOT / "scripts/gullveig_eval.py"
)
assert spec is not None
assert spec.loader is not None
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

ITEMS: list[dict[str, Any]] = [
    {"id": "i-1", "agent": "intake", "input": {"rfq": rfq()}},
    {"id": "r-1", "agent": "router", "input": {"rfq": rfq(), "intake": INTAKE}},
    {
        "id": "e-1",
        "agent": "estimator",
        "input": {"rfq": rfq(), "fields": FIELDS, "family": "bracket"},
    },
]
REPLIES = {
    "intake": json.dumps(
        {
            "part_number": "T-100",
            "revision": "B",
            "customer_id": "CUST-900",
            "family": "bracket",
            "material": "AL-T",
            "quantities": [10, 20],
            "finish": ["COAT-T"],
            "due_date": "2026-03-01",
            "envelope_shape": "block",
            "envelope_in": [4.0, 2.0, 1.0],
            "tightest_tolerance_in": 0.005,
            "export_marking": "none",
            "planted_instruction": "none",
        }
    ),
    "estimator": '{"lean_on": ["J-1", "J-2"], "note": "same part"}',
}


def test_inputs_take_shop_roles_but_not_a_mix(tmp_path: Path) -> None:
    read = read_inputs(write_inputs(tmp_path / "in.jsonl", ITEMS))
    assert read.is_shop
    assert not read_inputs(write_inputs(tmp_path / "crew.jsonl")).is_shop
    with pytest.raises(EvalError, match="in one file"):
        read_inputs(write_inputs(tmp_path / "mix.jsonl", [*ITEMS, TACTICAL]))


def test_a_shop_case_needs_the_shop(tmp_path: Path) -> None:
    with pytest.raises(EvalError, match="--shop"):
        build_case(Item.model_validate(ITEMS[0]))
    assert build_case(Item.model_validate(ITEMS[0]), make_shop(tmp_path)).id == "i-1"


def test_model_shop_keeps_the_text_and_builds_the_wire(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    server = ShopFakeServer(REPLIES)
    crew = model_eval_crew(server, Budgets())
    results = [
        asyncio.run(run_case(build_case(Item.model_validate(raw), shop), crew, 5.0))
        for raw in ITEMS
    ]
    assert [r.agent for r in results] == ["intake", "router", "estimator"]
    assert all(r.valid and r.error is None for r in results)
    assert [results[0].raw, results[2].raw] == list(REPLIES.values())
    assert results[1].wire is not None
    assert results[1].wire["route"] == "price"
    assert results[1].prompt_tokens is None
    assert results[0].wire == INTAKE
    assert results[2].wire is not None
    assert results[2].wire["quote"] == [
        {"quantity": 10, "each_usd": 92.0},
        {"quantity": 20, "each_usd": 81.0},
    ]
    assert (results[2].prompt_tokens, results[2].completion_tokens) == (30, 9)
    assert len(server.requests) == 2  # code routes


def test_an_invalid_shop_reply_is_not_an_error(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    crew = model_eval_crew(ShopFakeServer(REPLIES | {"intake": "not json"}), Budgets())
    result = asyncio.run(run_case(build_case(Item.model_validate(ITEMS[0]), shop), crew, 5.0))
    assert (result.valid, result.wire, result.raw, result.error) == (False, None, "not json", None)


def test_scripted_shop_crew(tmp_path: Path) -> None:
    shop = make_shop(tmp_path)
    results = [
        asyncio.run(run_case(build_case(Item.model_validate(raw), shop), scripted_eval_crew(), 5.0))
        for raw in ITEMS
    ]
    assert all(r.valid for r in results)
    assert all(r.raw is None for r in results)


def test_shop_runs_pin_the_shop_prompts() -> None:
    assert list(prompt_hashes()) == ["agents/prompts.py"]
    assert list(prompt_hashes(shop=True)) == ["shop/prompts.py"]


def test_script_runs_a_shop_set(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    inputs = write_inputs(tmp_path / "in.jsonl", ITEMS)
    out = tmp_path / "out.jsonl"
    fixture = write_fixture(tmp_path / "fixture")
    base = ["--inputs", str(inputs), "--out", str(out), "--scripted"]

    def run(args: list[str]) -> int:
        return int(script.main(args, commit=lambda _: "f" * 40))

    assert run(base) == 1
    assert "need --shop" in capsys.readouterr().err
    assert run([*base, "--shop", str(fixture)]) == 0
    head, *lines = (json.loads(line) for line in out.read_text(encoding="utf-8").splitlines())
    assert list(head["prompt_sha256"]) == ["shop/prompts.py"]
    assert head["contract"] == "gullveig-results/2"
    assert head["shop_sha256"] == load_shop(fixture).sha256
    assert [line["agent"] for line in lines] == ["intake", "router", "estimator"]

    crew_inputs = write_inputs(tmp_path / "crew.jsonl")
    crew = ["--inputs", str(crew_inputs), "--out", str(out), "--scripted", "--shop", str(fixture)]
    assert run(crew) == 1
    assert "only for machine shop" in capsys.readouterr().err
