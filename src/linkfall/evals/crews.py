"""The agents an eval run can use: the real model ones, or the scripted stand-ins."""

from dataclasses import dataclass

from linkfall.agents.contract import Agent
from linkfall.agents.model_agents import ModelComms, ModelSelector, ModelTactical
from linkfall.agents.scripted import ScriptedComms, ScriptedSelector, ScriptedTactical
from linkfall.evals.recording import RecordingClient
from linkfall.supervisor.budgets import Budgets
from linkfall.supervisor.modelclient import ModelClient
from linkfall.supervisor.selector import Selector


@dataclass(frozen=True, slots=True)
class EvalCrew:
    tactical: Agent
    comms: Agent
    selector: Selector
    recorder: RecordingClient | None  # None for the scripted crew, which has no text


def model_eval_crew(client: ModelClient, budgets: Budgets) -> EvalCrew:
    recorder = RecordingClient(client)
    return EvalCrew(
        ModelTactical(recorder, budgets),
        ModelComms(recorder, budgets),
        ModelSelector(recorder, budgets),
        recorder,
    )


def scripted_eval_crew() -> EvalCrew:
    return EvalCrew(ScriptedTactical(), ScriptedComms(), ScriptedSelector(), None)
