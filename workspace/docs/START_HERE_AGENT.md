+++
schema = "kairos-context/v1"
id = "KAIROS_AGENT_ENTRYPOINT"
type = "documentation"
revision = 6
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_AGENT_ENTRYPOINT"
updated_at = "2026-11-08T23:01:56Z"
capsule = "Standard first entry, restart and resume follow bound current.json, existing task/frontier and native transaction state; Guardian tickets belong to applicable investigations, not session startup."
claim_boundary = "This entrypoint starts the operating method; it does not prove live project state, architecture, implementation, Runtime behavior, or completion."
entities = ["KAIROS_AGENT_ENTRYPOINT", "KAIROS_HYPOTHESIS_TO_PATCH_LOOP", "KAIROS_MEMORY_VERIFICATION_PROTOCOL", "Werkfaden Investigation Guardian"]
facets = ["entrypoint", "bootstrap", "memory-verification", "guardian", "patch-session"]
criteria = []
does_not_answer = ["current project state", "current source bytes", "whether a hypothesis is true"]
distribution_role = "navigation"
origin_route = "KAIROS_FRAMEWORK_CANONICAL_20260907/KAIROS_AGENT_ENTRYPOINT"
origin_workspace = "KAIROS_FRAMEWORK_CANONICAL_20260907"

[[answers]]
intent = "orientation"
question = "How must a fresh agent start work in this workspace?"
target = "s-start"

[[answers]]
intent = "operating_rules"
question = "What mechanically gates every investigation state and coding transaction?"
target = "s-guardian"

[[search_contract]]
query = "How must a fresh agent start work in this workspace?"
expected = "KAIROS_AGENT_ENTRYPOINT#s-start"
required_top_k = 5

[refs]
loop_index = "[ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-preflight|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:preflight|src:framework]"
+++
# START HERE — FRESH AGENT ENTRYPOINT

## CONTEXT INDEX

- [START CONTRACT](#s-start)
- [ZERO-GUESS ENTRY RULE](#s-zero-guess)
- [DETERMINISTIC GUARDIAN](#s-guardian)
- [MANDATORY LOOP](#s-loop)

<a id="s-start"></a>
## START CONTRACT

> Capsule: On first entry, restart or resume, read the bound workspace current.json and continue its existing task and frontier.

For an initialized project, the standard re-entry point is `<bound-workspace>/current.json`. Resolve the workspace from the actual project binding; framework workspace/docs is not the project workspace. Read current.json before selecting work. Follow its active goal, milestone, task, criterion, context_frontier and next_required_read to their owning contracts and native state. Read the applicable operating rules, the active task and criterion, and the existing outcome report needed to establish the next unfinished action.

Inspect any existing Workshop transaction and lease through native status before opening or resuming mutation. Preserve candidate work and distinguish its tested, prepared, verified and applied states. Continue the indicated existing task or native recovery operation from fresh evidence. Do not restart completed work or invent a new goal from source discovery.

A first entry, restart, resume or context compaction does not itself create a Guardian investigation, issue a state ticket, reset proof, or return the task to HYPOTHESIS. Do not force Guardian enforcement through an environment override merely to orient or resume. Historical or stale Guardian sessions are diagnostic records, not session-entry authorities. Any actual configured operation gate still applies to that operation; an unresolved gate blocks that operation and remains documented while independent admitted work may continue.

For a newly selected causal investigation, use the method and the applicable configured Guardian contract. Resume an existing investigation only when its scope and evidence remain valid; never adopt stale proof, edit controlled state or delete a lease to make it valid. current.json locates current owners; it does not itself prove source correctness, authorize Apply or close criteria.

If current.json is missing, malformed, inconsistent or names an unavailable owner, report that exact entry defect and use only its supported diagnostic/recovery route. A genuinely new project without current.json follows reviewed Human kickoff and the native intake lifecycle. Do not initialize another workspace merely to repair entry.

The explicitly supplied personal Memory remains frozen navigation. Its foundation, journal, verifier, seal and adapter are not updated by session entry. Routine full Memory reads remain forbidden.


<a id="s-zero-guess"></a>
## ZERO-GUESS ENTRY RULE

> Capsule: Would-be project guesses become Memory/live-authority questions.

Before acting on a project-specific proposition, ask what fact the action would otherwise assume. Convert every remembered/likely/inferred project fact into a verification question. Current working rules come from framework workspace/docs and their indexed procedure owners. Frozen Memory locates them; verify their current sources. Current project facts require their native owner even if a Memory passage appears to answer them.

```text
would-be guess
-> current owning rule/evidence query
-> relevant frozen Memory navigation when needed
-> current owning rules and live evidence
-> VERIFIED / HYPOTHESIS / UNRESOLVED
-> state action
```

`HYPOTHESIS` and `UNRESOLVED` may drive the next query. They may not authorize architecture claims, causal proof, mutation scope or completion.

<a id="s-guardian"></a>
## DETERMINISTIC GUARDIAN

> Capsule: Configured Guardian investigations retain their ordered evidence and patch-session gates; session entry follows current.json.

The following ticket sequence applies within a configured Guardian investigation. It is not a prerequisite for reading current.json, orienting, or resuming an unrelated existing operation. It enforces recorded evidence order and mutation scope within its supported boundary.

For reasoning states:

```text
guard-enter STATE
-> Memory context + GST_<ticket>
-> perform that state's query/reasoning
-> guard-step STATE --state-ticket GST_<ticket>
```

Search/source receipts used by the state must be generated after and bound to that ticket. Under Guardian enforcement, supported KAIROS source-permit/source-search calls refuse early source escalation.

After PROVE, one patch session may own many Workshop transactions. Before each TX:

```text
guard-enter PATCH
-> PATCH + WORKSHOP Memory context
-> GST_<patch-ticket>
-> guarded checkout using same session/ticket
-> edit code and semantic Markdown / metadata-plan / complete audit
-> prepare / metadata-check / verify / apply
-> real terminal postcheck
-> next PATCH ticket or HEARTBEAT when scope is exhausted
```

The patch session maintains rolling package identity plus available/consumed proven scope. A consumed file cannot be reopened under the same proof. New required scope means reframe to MAP/HYPOTHESIS.

<a id="s-loop"></a>
## MANDATORY LOOP

> Capsule: The canonical method owns ordering; full verification and reassessment have distinct evidence obligations.

Execute [ref:workspace/docs/HYPOTHESIS_TO_PATCH_LOOP.md#s-loop|id:KAIROS_HYPOTHESIS_TO_PATCH_LOOP|v:dynamic|rel:requires|tags:method|src:framework]. This entry does not repeat a shorter sequence. Its close section and the central index require factual document maintenance, project-bound full testing after authorized deployment, and renewed requirement assessment. A fresh-run terminal result alone is not task or requirement acceptance. Missing selectors, release/catalog owners or required unsupported gates remain explicit blockers; do not invent a default or rewrite frozen Memory.

Guardian constrains supported native routes. The universal operation broker and OS writer boundary require their own installed positive/negative evidence; this entry does not establish them.
