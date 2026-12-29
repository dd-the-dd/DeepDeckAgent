from __future__ import annotations

import pickle
from typing import Any


def json_copy(value: Any) -> Any:
    """An independent copy of decoded JSON.

    The state of a game with hundreds of objects on the stack weighs
    megabytes, and it is copied at every decision: a round trip through
    pickle is several times faster than ``copy.deepcopy``.
    """
    return pickle.loads(pickle.dumps(value, pickle.HIGHEST_PROTOCOL))


def apply_merge_patch(target: Any, patch: Any) -> Any:
    """Apply RFC 7396 without mutating the caller's observation.

    Only the objects along patched paths are copied; untouched subtrees are
    shared with ``target``, which is never modified.
    """
    if not isinstance(patch, dict):
        return json_copy(patch)
    result = dict(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = apply_merge_patch(result.get(key), value)
    return result


class ObservationReplica:
    """Keeps a full local state while the server sends compact deltas."""

    def __init__(self) -> None:
        self.sequence = 0
        self.observation: dict[str, Any] = {}

    def replace(self, sequence: int, observation: dict[str, Any]) -> dict[str, Any]:
        """Store a full observation and return an independent copy for the agent.

        One copy is enough: the replica keeps its own, and the agent receives
        the caller's freshly decoded object, so neither can alter the other.
        """
        self.sequence = sequence
        self.observation = json_copy(observation)
        return observation

    def apply(self, sequence: int, previous_sequence: int, patch: dict[str, Any]) -> dict[str, Any]:
        if previous_sequence != self.sequence:
            raise ValueError(
                f"observation delta expected sequence {self.sequence}, received {previous_sequence}"
            )
        self.observation = apply_merge_patch(self.observation, patch)
        self.sequence = sequence
        delivered: dict[str, Any] = json_copy(self.observation)
        return delivered

