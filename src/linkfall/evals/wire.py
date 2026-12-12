"""The wire JSON of a reply: the model's own text, or the same shape built for a scripted one."""

import json

from linkfall.agent_name import AgentName
from linkfall.agents.wire import NO_ORDER
from linkfall.supervisor.selector import SelectorOutput
from linkfall.validator.reply import ProposalReply, ProposedAction


def parse_wire(text: str) -> dict[str, object] | None:
    """The JSON object in `text`, or None. NaN and Infinity are not JSON."""

    def refuse(name: str) -> None:
        raise ValueError(name)

    try:
        value = json.loads(text, parse_constant=refuse)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def proposal_wire(agent: AgentName, reply: ProposalReply) -> dict[str, object]:
    action = None if reply.action is None else reply.action.value
    if agent is not AgentName.COMMS:
        return {"action": action, "say": reply.say}
    relayed = reply.action is ProposedAction.RELAY_ORDER and reply.args is not None
    order = reply.args.order.value if relayed and reply.args is not None else NO_ORDER
    return {"action": action or "none", "order": order, "say": reply.say}


def selector_wire(output: SelectorOutput) -> dict[str, object]:
    return {"pick": -1 if output.pick is None else output.pick, "reason": output.reason}
