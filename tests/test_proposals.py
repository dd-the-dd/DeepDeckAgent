"""Priority decisions whose actions the server lists only for the card the agent opens."""

import json
import time
from collections import deque
from typing import Any

import pytest

from deepdeck_agent import Agent, AgentConfig, Decision
from deepdeck_agent.client import AgentClient
from deepdeck_agent.protocol import AgentCapabilities, GameSharing

PASS = {"id": "pass", "kind": "passPriority"}
FULL = {"kind": "fullObservation", "sequence": 1, "observation": {"players": [{"id": "me"}]}}
SAME = {"kind": "observationUnchanged", "sequence": 1}


def asked(
    request_id: str, update: dict[str, Any], options: list[dict[str, Any]], **more: Any
) -> dict[str, Any]:
    return {
        "type": "decisionRequested",
        "schemaVersion": "mtg-agent/v1",
        "observationSchemaVersion": "mtg-player-observation/v1",
        "requestId": request_id,
        "contextId": "game",
        "playerId": "me",
        "deadlineUnixMs": int(time.time() * 1000) + 5_000,
        "observationUpdate": update,
        "decision": {"id": "d", "kind": "priority", "options": options, **more},
    }


class Socket:
    """The server's messages, in order, and what the agent sent."""

    def __init__(self, *messages: dict[str, Any]) -> None:
        self.messages = deque(messages)
        self.sent: list[dict[str, Any]] = []

    async def recv(self) -> str:
        return json.dumps(self.messages.popleft())

    async def send(self, text: str) -> None:
        self.sent.append(json.loads(text))


class Opener(Agent):
    """Opens these cards one after the other, and plays the first action it is offered."""

    def __init__(self, *cards: str) -> None:
        self.cards = cards
        self.opened: list[bool] = []
        self.was_deferred: list[bool] = []

    async def make_decision(self, decision: Decision) -> Any:
        self.was_deferred.append(decision.deferred)
        for card in self.cards:
            self.opened.append(await decision.open(card))
            if self.opened[-1]:
                break
        return decision.choose(decision.actions[-1])


def client(agent: Agent, socket: Socket) -> AgentClient:
    config = AgentConfig(
        agent_id="a",
        name="a",
        version="1",
        author="a",
        formats=("legacy",),
        priority_proposals=True,
    )
    made = AgentClient(
        "ws://unused",
        config.manifest(),
        agent,
        observation_stream=config.observation_stream,
        timeout_category=config.speeds[0].protocol_timeout,
        game_sharing=GameSharing.PUBLIC_REPLAY,
    )
    made._socket = socket  # type: ignore[assignment]
    return made


@pytest.mark.asyncio
async def test_a_refused_card_then_an_opened_one() -> None:
    bolt = {"id": "cast", "kind": "castSpell", "cardInstanceId": "bolt"}
    event = {"type": "decisionResolved", "requestId": "other"}
    socket = Socket(
        event,
        asked("d#1", SAME, [PASS], optionsDeferred=True, refusal="noLegalAction"),
        asked("d#2", SAME, [PASS, bolt], optionsDeferred=True, openedCardInstanceId="bolt"),
    )
    agent = Opener("land", "bolt")
    made = client(agent, socket)
    await made._decision(asked("d", FULL, [PASS], optionsDeferred=True))
    assert agent.opened == [False, True]
    sent = {"type": "decisionSubmitted"}
    assert socket.sent == [
        {**sent, "requestId": "d", "proposal": "open", "cardInstanceId": "land"},
        {**sent, "requestId": "d#1", "proposal": "open", "cardInstanceId": "bolt"},
        {**sent, "requestId": "d#2", "actionId": "cast"},
    ]
    assert list(made._held) == [event]


@pytest.mark.asyncio
async def test_the_server_may_send_the_full_list_instead() -> None:
    options = [PASS, {"id": "cast", "kind": "castSpell", "cardInstanceId": "bolt"}]
    socket = Socket(asked("d", {**FULL, "sequence": 2}, options))
    agent = Opener("bolt")
    await client(agent, socket)._decision(asked("d", FULL, [PASS], optionsDeferred=True))
    assert agent.opened == [True]
    assert socket.sent[-1] == {"type": "decisionSubmitted", "requestId": "d", "actionId": "cast"}


@pytest.mark.asyncio
async def test_a_usual_request_is_answered_at_once() -> None:
    socket = Socket()
    agent = Opener()
    await client(agent, socket)._decision(asked("d", FULL, [PASS]))
    assert agent.was_deferred == [False]
    assert socket.sent == [{"type": "decisionSubmitted", "requestId": "d", "actionId": "pass"}]


def test_the_capability_is_written_only_when_used() -> None:
    assert "priorityProposals" not in AgentCapabilities().model_dump(by_alias=True, mode="json")
    used = AgentCapabilities(priority_proposals=True).model_dump(by_alias=True, mode="json")
    assert used["priorityProposals"] is True


@pytest.mark.asyncio
async def test_what_is_stated_is_sent_and_its_refusal_read() -> None:
    refused = asked("d#1", SAME, [PASS], optionsDeferred=True, refusal="illegalNumber")
    socket = Socket(refused)
    agent = Opener()
    seen: list[Any] = []

    async def state_x(decision: Decision) -> Any:
        choices = {"decisions": {"xValue": 9}}
        seen.append((await decision.open("bolt", choices), decision.refusal))
        return decision.choose(decision.actions[-1])

    agent.make_decision = state_x  # type: ignore[method-assign]
    await client(agent, socket)._decision(asked("d", FULL, [PASS], optionsDeferred=True))
    assert seen == [(False, "illegalNumber")]
    assert socket.sent[0]["choices"] == {"decisions": {"xValue": 9}}


def test_submitting_declares_both_capabilities() -> None:
    config = AgentConfig(
        agent_id="a",
        name="a",
        version="1",
        author="a",
        formats=("legacy",),
        priority_submissions=True,
    )
    said = config.manifest().model_dump(by_alias=True, mode="json")["capabilities"]
    assert said["priorityProposals"] is True and said["prioritySubmissions"] is True
    assert "prioritySubmissions" not in AgentCapabilities().model_dump(by_alias=True, mode="json")
