# Agent manifest contract

`AgentManifest` models `agent-manifest/v1`, the registration metadata sent to the
authoritative Rust engine. Protocol keys serialize in camel case. Always use
`model_dump(by_alias=True, mode="json", exclude_none=True)` when preparing a wire payload.

The SDK accepts the complete cross-repository contract, including `agentType`, author
`orcid` values, and scientific `publications`. `agentType` remains available for platform
classification even though older Engine builds ignore that field. Optional publication
metadata follows the Engine representation: title, authors, venue, year, DOI, arXiv ID,
URL, and citation.

All protocol models use Pydantic's `extra="forbid"` policy, including nested authors and
publications. An unknown field therefore raises `ValidationError` instead of being silently
discarded. Extending the wire contract requires updating the model and its compatibility
fixture before agents can emit the new field.

## Proposing a priority action

An agent built with `AgentConfig(priority_proposals=True)` declares
`capabilities.priorityProposals` (written only when true). The Engine then lists nothing at a
priority: `decision.deferred` is true and `decision.actions` holds the pass alone. The agent
passes, calls `await decision.open(card_instance_id)` to get that card's legal actions, or
`await decision.list_all()` to get them all, and answers from `decision.actions`. It is asked at
every priority, also when it can do nothing, so its pass must be quick. The Engine may send the
full list at any time; `deferred` is then false. Games must be created with
`recordAnalytics: false`.

`AgentConfig(priority_submissions=True)` goes further: the agent states what it wants to do with
the card, `await decision.open(card_instance_id, {"decisions": {"xValue": 3}})`, and the Engine
only checks it. `decision.refusal` says why it does not follow the rules. The Engine never lists
every action instead, so an agent that settles on nothing passes.

The maximal serialization used for compatibility testing lives at
[`tests/fixtures/agent_manifest_v1_maximal.json`](../tests/fixtures/agent_manifest_v1_maximal.json).
DeepDeckLearner carries the same fixture while its legacy protocol copy remains in place.
