"""The shop's own records: machines, materials, rates, margins and past jobs. Read-only."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from linkfall.evals.errors import EvalError
from linkfall.evals.paths import refusal_for
from linkfall.shop.envelope import Envelope
from linkfall.validator.schema_check import describe

_STRICT = ConfigDict(strict=True, extra="forbid", frozen=True)
MAX_FILE_BYTES = 1024 * 1024

# Hashed in this order for shop_sha256. schedule.json is pinned though nothing reads it yet.
FIXTURE_FILES: Final = (
    "capability.json",
    "margin_rules.json",
    "materials.json",
    "outside_processes.json",
    "past_jobs.jsonl",
    "rates.json",
    "schedule.json",
)


class Machine(BaseModel):
    model_config = _STRICT

    id: str
    kind: Literal["mill", "lathe"]
    description: str
    max_diameter_in: float | None
    max_length_in: float | None
    tightest_tolerance_in: float = Field(gt=0)
    travel_in: tuple[float, float, float] | None


class Capability(BaseModel):
    model_config = _STRICT

    shop_id: str
    machines: tuple[Machine, ...]
    materials: tuple[str, ...]
    outside_processes: tuple[str, ...]


class Material(BaseModel):
    model_config = _STRICT

    id: str
    name: str
    density_lb_per_in3: float = Field(gt=0)
    usd_per_lb: float = Field(gt=0)


class Materials(BaseModel):
    model_config = _STRICT

    materials: tuple[Material, ...]


class OutsideProcess(BaseModel):
    model_config = _STRICT

    id: str
    name: str
    vendor_id: str
    each_usd: float = Field(ge=0)
    lot_usd: float = Field(ge=0)


class OutsideProcesses(BaseModel):
    model_config = _STRICT

    outside_processes: tuple[OutsideProcess, ...]


class Rates(BaseModel):
    model_config = _STRICT

    labor_usd_per_hour: float = Field(gt=0)
    machine_usd_per_hour: dict[str, float]
    setup_usd_per_hour: float = Field(gt=0)


class MarginRules(BaseModel):
    model_config = _STRICT

    minimum_order_usd: float = Field(ge=0)
    repeat_band: float = Field(ge=0, lt=1)
    scaled_band: float = Field(ge=0, lt=1)
    stock_allowance: float = Field(ge=1)
    target_margin: float = Field(ge=0, lt=1)


class PastJob(BaseModel):
    model_config = _STRICT

    job_id: str
    part_number: str
    revision: str
    customer_id: str
    family: str
    material: str
    machine_id: str
    envelope: Envelope
    finish: tuple[str, ...]
    quantity: int = Field(gt=0)
    setup_hours: float = Field(ge=0)
    cycle_minutes: float = Field(gt=0)
    material_each_usd: float = Field(ge=0)
    outside_each_usd: float = Field(ge=0)
    tightest_tolerance_in: float = Field(gt=0)
    unit_price_usd: float = Field(gt=0)
    completed_on: str


@dataclass(frozen=True, slots=True)
class Shop:
    capability: Capability
    materials: dict[str, Material]
    processes: dict[str, OutsideProcess]
    rates: Rates
    margins: MarginRules
    past_jobs: tuple[PastJob, ...]
    sha256: str  # over FIXTURE_FILES, to pin the records a run used

    def job(self, job_id: str) -> PastJob | None:
        return next((job for job in self.past_jobs if job.job_id == job_id), None)


def load_shop(folder: Path) -> Shop:
    """Read the fixture folder, or raise EvalError. Refused inside a code checkout."""
    if (refusal := refusal_for(folder)) is not None:
        raise EvalError(refusal)
    raw = {name: _read(folder.expanduser() / name) for name in FIXTURE_FILES}
    digest = hashlib.sha256()
    for name in FIXTURE_FILES:
        digest.update(f"{name}\0{hashlib.sha256(raw[name]).hexdigest()}\n".encode())
    try:
        capability = Capability.model_validate_json(raw["capability.json"])
        materials = Materials.model_validate_json(raw["materials.json"]).materials
        processes = OutsideProcesses.model_validate_json(raw["outside_processes.json"])
        rates = Rates.model_validate_json(raw["rates.json"])
        margins = MarginRules.model_validate_json(raw["margin_rules.json"])
    except ValidationError as exc:
        raise EvalError(f"{folder}: a fixture file is malformed: {describe(exc)}") from exc
    shop = Shop(
        capability,
        {m.id: m for m in materials},
        {p.id: p for p in processes.outside_processes},
        rates,
        margins,
        _jobs(folder, raw["past_jobs.jsonl"]),
        digest.hexdigest(),
    )
    _check_references(folder, shop)
    return shop


def _read(path: Path) -> bytes:
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise EvalError(f"cannot read {path}: {exc.strerror}") from exc
    if len(data) > MAX_FILE_BYTES:
        raise EvalError(f"{path} is larger than {MAX_FILE_BYTES} bytes")
    return data


def _jobs(folder: Path, data: bytes) -> tuple[PastJob, ...]:
    jobs: list[PastJob] = []
    for number, line in enumerate(data.split(b"\n"), start=1):
        if not line.strip():
            continue
        try:
            jobs.append(PastJob.model_validate_json(line))
        except ValidationError as exc:
            raise EvalError(f"{folder}/past_jobs.jsonl line {number}: {describe(exc)}") from exc
    if len({job.job_id for job in jobs}) != len(jobs):
        raise EvalError(f"{folder}/past_jobs.jsonl: a job id appears twice")
    return tuple(jobs)


def _check_references(folder: Path, shop: Shop) -> None:
    """Every id the price math looks up must exist, so pricing can't fail half way."""
    machines = {m.id for m in shop.capability.machines}
    unrated = machines - shop.rates.machine_usd_per_hour.keys()
    problems = [f"no rate for machine {m}" for m in unrated]
    for job in shop.past_jobs:
        if job.machine_id not in machines:
            problems.append(f"{job.job_id} names unknown machine {job.machine_id}")
        if job.material not in shop.materials:
            problems.append(f"{job.job_id} names unknown material {job.material}")
        problems += [
            f"{job.job_id} names unknown process {p}" for p in job.finish if p not in shop.processes
        ]
    problems += [
        f"capability lists unknown material {m}"
        for m in shop.capability.materials
        if m not in shop.materials
    ]
    if problems:
        raise EvalError(f"{folder}: {'; '.join(sorted(problems)[:3])}")
