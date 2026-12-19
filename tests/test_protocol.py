import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from deepdeck_agent.client import AgentClient
from deepdeck_agent.protocol import (
    AgentManifest,
    DecisionRequest,
    GameSharing,
    ObservationStream,
    RegistrationAccepted,
    TimeoutCategory,
)

FIXTURE = Path(__file__).parent / "fixtures" / "agent_manifest_v1_maximal.json"


def maximal_manifest_payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_maximal_manifest_round_trips_with_protocol_aliases() -> None:
    payload = maximal_manifest_payload()

    manifest = AgentManifest.model_validate(payload)

    assert manifest.model_dump(by_alias=True, mode="json", exclude_none=True) == payload


@pytest.mark.parametrize(
    ("path", "extra"),
    [
        ((), {"unexpected": True}),
        (("authors", 0), {"affiliation": "Example University"}),
        (("publications", 0), {"abstract": "Not part of agent-manifest/v1"}),
    ],
)
def test_manifest_rejects_unknown_fields_at_every_protocol_level(
    path: tuple[str | int, ...], extra: dict[str, object]
) -> None:
    payload = maximal_manifest_payload()
    target: object = payload
    for part in path:
        target = target[part]  # type: ignore[index]
    assert isinstance(target, dict)
    target.update(extra)

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        AgentManifest.model_validate(payload)


def test_decision_request_accepts_engine_authoritative_clock() -> None:
    request = DecisionRequest.model_validate(
        {
            "type": "decisionRequested",
            "schemaVersion": "mtg-agent/v1",
            "observationSchemaVersion": "mtg-player-observation/v1",
            "requestId": "decision-1",
            "contextId": "game-1",
            "playerId": "player-1",
            "deadlineUnixMs": 12_000,
            "clock": {
                "remainingMs": 60_000,
                "incrementMs": 1_000,
                "incrementPolicy": "per-turn",
                "delayMs": 250,
                "reserveMs": 5_000,
                "softDeadlineUnixMs": 11_500,
                "hardDeadlineUnixMs": 12_000,
            },
            "observationUpdate": {
                "kind": "fullObservation",
                "sequence": 1,
                "observation": {},
            },
            "decision": {"id": "decision-1", "options": []},
        }
    )

    assert request.clock is not None
    assert request.clock.delay_ms == 250


def test_the_agent_sees_the_deadline_of_its_answer() -> None:
    from deepdeck_agent.client import decision_payload
    from deepdeck_agent.decisions import Decision
    from deepdeck_agent.views import Game

    request = DecisionRequest.model_validate(
        {
            "type": "decisionRequested",
            "schemaVersion": "mtg-agent/v1",
            "observationSchemaVersion": "mtg-player-observation/v1",
            "requestId": "decision-1",
            "contextId": "game-1",
            "playerId": "player-1",
            "deadlineUnixMs": 12_000,
            "observationUpdate": {"kind": "fullObservation", "sequence": 1, "observation": {}},
            "decision": {"id": "decision-1", "options": []},
        }
    )

    decision = Decision("decision-1", "player-1", decision_payload(request), Game({}, "player-1"))
    assert decision.deadline_unix_ms == 12_000
    assert Decision("d", "p", {}, Game({}, "p")).deadline_unix_ms is None


def test_an_agent_may_declare_and_register_the_research_time_control() -> None:
    payload = maximal_manifest_payload()
    payload["compatibility"]["timeControls"] = ["research"]  # type: ignore[index]
    payload["compatibility"]["gameSharing"] = ["public-replay"]  # type: ignore[index]
    manifest = AgentManifest.model_validate(payload)
    assert manifest.compatibility.time_controls == [TimeoutCategory.RESEARCH]

    client = AgentClient(
        "ws://127.0.0.1:1/agents",
        manifest,
        agent=object(),  # type: ignore[arg-type]
        observation_stream=ObservationStream.FULL,
        timeout_category=TimeoutCategory.RESEARCH,
        game_sharing=GameSharing.PUBLIC_REPLAY,
    )
    assert client.timeout_category.value == "research"

    accepted = RegistrationAccepted.model_validate(
        {
            "type": "registrationAccepted",
            "protocolVersion": "mtg-agent/v1",
            "agentId": manifest.agent_id,
            "controllerId": f"agent:{manifest.agent_id}",
            "observationStream": "full-observation-stream",
            "timeoutCategory": "research",
            "decisionTimeoutMs": 1_200_000,
            "startingAnalysisTimeoutMs": 6_000_000,
            "gameSharing": "public-replay",
        }
    )
    assert accepted.timeout_category is TimeoutCategory.RESEARCH
