from __future__ import annotations

import copy
from typing import Any

import pytest

from deepdeck_agent import state
from deepdeck_agent.state import ObservationReplica, apply_merge_patch


def observation() -> dict[str, Any]:
    return {
        "turnNumber": 3,
        "players": [{"id": "p1", "hand": [{"instanceId": "c1"}]}],
        "combat": {"attackers": ["a1"], "blockers": {}},
        "stack": [],
    }


def test_merge_patch_applies_rfc_7396_without_mutating_target() -> None:
    target = observation()
    original = copy.deepcopy(target)

    result = apply_merge_patch(
        target,
        {"turnNumber": 4, "combat": {"attackers": None, "blockers": {"b1": "a1"}}, "new": [1]},
    )

    assert result == {
        "turnNumber": 4,
        "players": [{"id": "p1", "hand": [{"instanceId": "c1"}]}],
        "combat": {"blockers": {"b1": "a1"}},
        "stack": [],
        "new": [1],
    }
    assert target == original


def test_merge_patch_copies_only_patched_paths() -> None:
    target = observation()

    result = apply_merge_patch(target, {"turnNumber": 4})

    assert result is not target
    assert result["players"] is target["players"]


def test_merge_patch_does_not_share_patch_values() -> None:
    patch: dict[str, Any] = {"stack": [{"id": "s1"}]}

    result = apply_merge_patch(observation(), patch)
    patch["stack"][0]["id"] = "changed"

    assert result["stack"] == [{"id": "s1"}]


def test_replica_copies_a_full_observation_once(monkeypatch: pytest.MonkeyPatch) -> None:
    copies = 0
    real_copy = state.json_copy

    def counting_copy(value: Any) -> Any:
        nonlocal copies
        copies += 1
        return real_copy(value)

    monkeypatch.setattr(state, "json_copy", counting_copy)
    replica = ObservationReplica()

    returned = replica.replace(1, observation())

    assert copies == 1
    assert returned == replica.observation
    assert returned is not replica.observation


def test_agent_changes_never_reach_the_replica() -> None:
    replica = ObservationReplica()

    full = replica.replace(1, observation())
    full["players"][0]["hand"].clear()
    patched = replica.apply(2, 1, {"turnNumber": 4})
    patched["players"][0]["hand"].append({"instanceId": "mutated"})

    assert replica.observation["players"][0]["hand"] == [{"instanceId": "c1"}]
    assert replica.observation["turnNumber"] == 4


def test_a_copy_of_json_is_equal_and_independent() -> None:
    value = {"é": [1, 1.5, True, None, "x", {"deep": [[]]}], "big": 2**80}

    copied = state.json_copy(value)
    copied["é"][5]["deep"][0].append(1)

    assert value == {"é": [1, 1.5, True, None, "x", {"deep": [[]]}], "big": 2**80}
