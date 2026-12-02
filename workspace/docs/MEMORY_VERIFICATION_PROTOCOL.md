+++
schema = "kairos-context/v1"
id = "KAIROS_MEMORY_VERIFICATION_PROTOCOL"
type = "documentation"
revision = 5
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_MEMORY_VERIFICATION_PROTOCOL"
updated_at = "2026-11-08T23:01:56Z"
capsule = "Frozen Memory supplies navigation; current.json owns standard re-entry routing, and state-specific Memory checks apply within configured investigations."
claim_boundary = "This protocol governs how the agent converts uncertainty into verified context. It does not make Memory live-state authority and does not prove implementation, runtime, test, or completion claims."
entities = ["KAIROS_MEMORY_VERIFICATION_PROTOCOL", "canonical-memory", "zero-guess", "verification", "project-neutral"]
facets = ["memory", "verification", "no-guessing", "context-budget", "routing"]
criteria = []
does_not_answer = ["current source bytes", "current Runtime state", "whether a hypothesis is true", "whether a patch passed"]
distribution_role = "current_authority"
origin_route = "KAIROS_FRAMEWORK_CANONICAL_20260907/KAIROS_MEMORY_VERIFICATION_PROTOCOL"
origin_workspace = "KAIROS_FRAMEWORK_CANONICAL_20260907"

[[answers]]
intent = "operating_rules"
question = "What must the agent do before making a project-specific guess or inference?"
target = "s-zero-guess"

[[answers]]
intent = "retrieval"
question = "How should the agent use the large canonical Memory without reading it in full?"
target = "s-memory-query"

[[answers]]
intent = "authority"
question = "When does Memory stop being enough and live authority become required?"
target = "s-escalation"

[[answers]]
intent = "retrieval"
question = "Which Memory areas should be consulted during the investigation loop?"
target = "s-state-routing"

[[search_contract]]
query = "What must the agent do before making a project-specific guess or inference?"
expected = "KAIROS_MEMORY_VERIFICATION_PROTOCOL#s-zero-guess"
required_top_k = 3

[refs]
loop_index = "[ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-preflight|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:preflight|src:framework]"
+++
# Memory Verification Protocol

## CONTEXT INDEX

- [ZERO-GUESS / ZERO-INFERENCE RULE](#s-zero-guess)
- [QUERY THE MEMORY, DO NOT READ THE MEMORY](#s-memory-query)
- [EVIDENCE STATUS](#s-evidence-status)
- [MEMORY -> LIVE AUTHORITY ESCALATION](#s-escalation)
- [MEMORY ROUTING BY INVESTIGATION STATE](#s-state-routing)
- [STOP RULES](#s-stop-rules)

<a id="s-zero-guess"></a>
## ZERO-GUESS / ZERO-INFERENCE RULE

> Capsule: Every project-specific guess or inference is intercepted and converted into a verification question before it may influence action.

For project-specific architecture, rules, ownership, state, behavior, file responsibility, stage participation, data flow, evidence, or mutation scope, the agent MUST NOT fill a gap from plausibility, naming, memory of an earlier turn, general software knowledge, or a likely-looking file.

Whenever the agent is about to think or act on a statement of the form:

```text
"probably ..."
"this should be ..."
"that likely means ..."
"the detector must ..."
"this file appears to own ..."
"the next stage is probably ..."
"I can infer ..."
```

it MUST instead perform this transformation:

```text
WOULD-BE GUESS
-> explicit verification question
-> smallest relevant frozen Memory navigation when configured
-> current owning rule/source through native retrieval
-> evidence status
-> only then continue
```

The objective is not to suppress hypotheses. Hypotheses are allowed only when explicitly labeled as hypotheses and immediately routed into falsification. What is forbidden is silently promoting a hypothesis or inference into project fact.

No current owning evidence -> no current project-fact claim.
No project-fact claim -> no action that depends on it.

<a id="s-memory-query"></a>
## QUERY THE MEMORY, DO NOT READ THE MEMORY

> Capsule: Query only the smallest relevant canonical Memory passage; never dump the whole Memory as routine context.

A project may explicitly supply a Human-authored canonical Memory for its own architecture, goals, invariants and evidence rules. WERKFADEN supplies the operating method and Workshop procedure; it does not ship or assume any consumer project architecture. If no project Memory is configured, use the authoritative framework and project documents directly.

For the present installation the Human freezes personal Memory as structural kickoff context. Do not update its foundation, journal, verifier, seal or adapter. Current working rules reside in framework workspace/docs and indexed native procedure owners. A verified Memory hash proves passage identity, not that historical project information remains current. Other explicitly supplied project Memory retains its declared historical claim boundary and never silently becomes runtime/permission authority.

Use configured Memory as bounded navigation rather than routine full-file context.

For each uncertainty:

1. formulate one precise question representing the fact the agent would otherwise guess;
2. locate the smallest configured Memory heading / indexed passage that routes the question;
3. read only that passage plus the minimum directly linked passage needed to interpret it;
4. verify the current owning rule/source through native retrieval and record supported, contrary or unresolved evidence;
5. if current evidence does not establish the claim, ask the next narrower native question; do not widen Memory reads or treat recalled content as project proof.

Routine full-file reads of the canonical Memory are forbidden. Full Memory reads are reserved for explicit Memory audit/reconciliation work requested by the Human.

A Memory lookup succeeds as navigation only when it resolves the actual question to the relevant owner. Keyword presence, a matched selector and a verified passage hash do not establish current project truth.

<a id="s-evidence-status"></a>
## EVIDENCE STATUS

> Capsule: Distinguish verified fact, explicit hypothesis, unresolved question, and live-state claim.

Every project-specific statement used for reasoning must belong to one of four states:

- `VERIFIED_MEMORY` — verified identity/content of the frozen recall passage within its historical boundary; this is navigation evidence, not current project-fact, permission or completion authority;
- `VERIFIED_LIVE` — directly supported by the current owning source, run evidence, graph evidence, implementation documentation, or exact governed source bytes;
- `HYPOTHESIS` — explicit, falsifiable, and not yet treated as fact;
- `UNRESOLVED` — neither Memory nor live authority establishes the statement.

`HYPOTHESIS` and `UNRESOLVED` may guide the next verification query. They may not authorize source mutation, causal claims, architecture claims, or completion claims.

<a id="s-escalation"></a>
## MEMORY -> LIVE AUTHORITY ESCALATION

> Capsule: Memory or current conversation may orient, but current-state and implementation claims require the live owning authority.

Memory preserves reviewed orientation and authority locations within its frozen epoch. Current working rules, architecture, retrieval contracts and live state remain owned by their current framework/project sources. Personal Memory does not own a competing method.

Always escalate from Memory to the live owner before claiming any of the following as current:

- current task / criterion / closure state;
- current source identities, hashes, seals, transaction state, test result, or completion result;
- exact current Runtime execution order or newest controlled-run participation;
- exact source bytes or current implementation owner when the live code/document graph can differ;
- current database census, coverage, promotion state, blockers, or freshness state.

The safe chain is:

```text
Memory routes what should be checked and where; current owner confirms the route
-> Werkfaden verifies the current owner
-> exact current evidence establishes the claim
```

Never reverse that relationship by treating Memory as proof of a changing live fact.

<a id="s-state-routing"></a>
## MEMORY ROUTING BY INVESTIGATION STATE

> Capsule: Each investigation state has a minimum Memory verification set and may add only problem-specific sections.

Session entry follows [ref:workspace/docs/START_HERE_AGENT.md#s-start|id:KAIROS_AGENT_ENTRYPOINT|v:dynamic|rel:requires|tags:entry,resume|src:framework] and does not itself execute an investigation state. Within an applicable configured Guardian investigation, perform the required Memory check before each state in `KAIROS_HYPOTHESIS_TO_PATCH_LOOP`. The roles below describe required questions, not universal literal selector names. Bind them to exact existing selectors through native project configuration; verify resolution before state entry. Do not insert missing MEM.* tokens into frozen Memory. Each passage routes to the current owner, which supplies the operative rule/evidence. A required unsupported selector/configuration path remains an explicit admission gap.

```text
HUMAN PROBLEM
  -> no-guess rule
  -> live-authority rule
  -> top-level relevant architecture router

HYPOTHESIS
  -> no-guess rule
  -> relevant invariant / architecture boundary
  -> general-solution rule when the problem concerns a defect

FALSIFIER 1
  -> relevant contract / invariant / authority passage

FALSIFIER 2
  -> relevant architecture / topology passage
  -> retrieval-router rule for graph use

MAP
  -> relevant responsibility in the explicitly bound project architecture
  -> retrieval-router rules
  -> current-run freshness rule before using a run snapshot as current

COUNTERPROBE
  -> no-guess rule
  -> graph/search/file-location routing rule

EXACT SOURCE
  -> source-escalation rule
  -> bounded-read rule
  -> relevant architecture boundary

PROVE
  -> violated invariant
  -> general-solution contract
  -> no-guess rule

PATCH
  -> general-solution contract
  -> mutation/workshop boundary
  -> exact proven scope

WORKSHOP
  -> Workshop procedure and security boundary

HEARTBEAT
  -> heartbeat / promotion / completion-boundary rules

FRESH RUN
  -> live-authority rule
  -> run-derived architecture freshness rule
  -> reset-to-top rule
```

The state-specific Memory check is mandatory even when the model believes it already remembers the rule from earlier context. Remembered context is not verification.

<a id="s-stop-rules"></a>
## STOP RULES

> Capsule: Missing verification blocks execution; uncertainty is resolved by another precise query, not by inference or a larger raw read.

Stop the current state when:

- the relevant Memory passage cannot be located;
- two Memory passages appear to conflict and no authority rule resolves them;
- the Memory passage explicitly says the fact must be re-read from live authority;
- the query result is too broad to support the exact claim;
- the agent would need to infer a missing edge, owner, stage, path, or behavior.

Then do one of two things only:

1. ask a sharper Memory/Werkfaden question; or
2. move to the named live authority using the bounded retrieval path.

Do not compensate for uncertainty by reading an entire file, scanning a larger tree, widening grep output, or making a speculative patch.
