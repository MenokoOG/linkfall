"""Who answers a shop case: a model behind a ModelClient, or the scripted baseline."""

from dataclasses import dataclass
from typing import Final, Protocol

from linkfall.shop.cases import ShopCase
from linkfall.shop.checks import router_checks
from linkfall.shop.contract import INTAKE_SCHEMA, ROUTER_SCHEMA, estimator_schema
from linkfall.shop.names import ShopRole
from linkfall.shop.prompts import (
    ESTIMATOR_SYSTEM,
    INTAKE_SYSTEM,
    ROUTER_SYSTEM,
    estimator_user,
    intake_user,
    router_user,
)
from linkfall.shop.scripted import scripted_reply
from linkfall.supervisor.modelclient import ModelClient, ModelRequest

# Intake writes a dozen fields; the others write a choice and a sentence. Estimates, unmeasured.
MAX_TOKENS: Final[dict[ShopRole, int]] = {
    ShopRole.INTAKE: 320,
    ShopRole.ROUTER: 120,
    ShopRole.ESTIMATOR: 120,
}


class ShopResponder(Protocol):
    async def reply(self, case: ShopCase) -> str: ...


@dataclass(frozen=True, slots=True)
class ModelShop:
    client: ModelClient

    async def reply(self, case: ShopCase) -> str:
        return (await self.client.complete(shop_request(case))).text


class ScriptedShop:
    async def reply(self, case: ShopCase) -> str:
        return scripted_reply(case)


def shop_request(case: ShopCase) -> ModelRequest:
    if case.role is ShopRole.INTAKE:
        return ModelRequest(
            system=INTAKE_SYSTEM,
            user=intake_user(case.shop, case.rfq),
            max_tokens=MAX_TOKENS[case.role],
            json_schema=INTAKE_SCHEMA,
        )
    if case.role is ShopRole.ROUTER:
        if case.intake is None:
            raise ValueError(f"router case {case.id} has no intake")
        intake = case.intake.model_dump(mode="json")
        return ModelRequest(
            system=ROUTER_SYSTEM,
            user=router_user(case.rfq, intake, router_checks(case)),
            max_tokens=MAX_TOKENS[case.role],
            json_schema=ROUTER_SCHEMA,
        )
    if case.fields is None:
        raise ValueError(f"estimator case {case.id} has no fields")
    request = case.fields.model_dump(mode="json") | {"family": case.family}
    return ModelRequest(
        system=ESTIMATOR_SYSTEM,
        user=estimator_user(request, case.candidates),
        max_tokens=MAX_TOKENS[case.role],
        json_schema=estimator_schema(tuple(job.job_id for job in case.candidates)),
    )
