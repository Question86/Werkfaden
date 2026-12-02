+++
schema = "kairos-context/v1"
id = "KAIROS_LLM_OPERATING_CONTRACT"
type = "documentation"
revision = 5
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_LLM_OPERATING_CONTRACT"
updated_at = "2026-11-08T23:01:56Z"
capsule = "Mandatory behavior begins with current.json-based task resumption; operation-scoped evidence, review and native mutation rules remain binding."
claim_boundary = "This framework source owns the procedure and rules it states; it does not prove live project state, project outcomes, or facts outside its declared scope."
entities = ["KAIROS", "KAIROS_LLM_OPERATING_CONTRACT"]
facets = ["llm", "operating-contract", "retrieval", "authority"]
criteria = []
does_not_answer = ["live project state", "project-specific execution outcome"]
distribution_role = "current_authority"
template_source = "kairos/kairos_harness/kairos/templates.py::render_document"
template_source_sha256 = "e8980f750caf167b930c91ab26b68058282fe65a90a308267d2aa789c92c7364"
template_variant = "compact-context-index"

[[answers]]
intent = "llm_rules"
question = "What are the mandatory rules for an LLM using KAIROS?"
target = "s-mandatory-rules"

[[answers]]
intent = "authority"
question = "How should an LLM resolve authority in KAIROS?"
target = "s-authority-policy"

[[answers]]
intent = "retrieval"
question = "How should an LLM acquire context in KAIROS?"
target = "s-context-policy"

[refs]
loop_index = "[ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-preflight|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:preflight|src:framework]"
format = "[ref:kairos/kairos_harness/docs/CONTEXT_HEADER_SPEC.md#s-required-metadata|id:KAIROS_CONTEXT_HEADER_SPEC|v:dynamic|rel:requires|tags:format|src:framework]"

[[search_contract]]
query = "What are the mandatory rules for an LLM using KAIROS?"
expected = "KAIROS_LLM_OPERATING_CONTRACT#s-mandatory-rules"
required_top_k = 1
+++
# LLM Operating Contract

## CONTEXT INDEX

- [Overview](#s-overview)
- [Mandatory rules](#s-mandatory-rules)
- [Authority policy](#s-authority-policy)
- [Context policy](#s-context-policy)
- [Scaling and safety](#s-scaling-and-safety)

<a id="s-overview"></a>
## Overview

> Capsule: This contract is materialized as AGENTS.md in each KAIROS workspace.

This contract is materialized as `AGENTS.md` in each KAIROS workspace. Before any project
workspace exists, the packaged framework corpus is already searchable: use `kairos search
"<question>"` without `--workspace` to retrieve the governing KAIROS rule rather than inferring
procedure from filenames or directory layout.

<a id="s-mandatory-rules"></a>
## Mandatory rules

Session entry and resumption follow [ref:workspace/docs/START_HERE_AGENT.md#s-start|id:KAIROS_AGENT_ENTRYPOINT|v:dynamic|rel:requires|tags:entry,resume|src:framework]: read bound current.json first and continue its existing task/frontier. A session restart does not itself require a Guardian ticket or a new investigation.

> Capsule: 1. Write source, metadata, queries, receipts, tests, and generated artifacts in English.

1. Write source, metadata, queries, receipts, tests, and generated artifacts in English.
2. Read operating procedure, live state, transition gate, active task, and evidence under their question-scoped authorities.
3. Search by an explicit question before broad inspection. Before project intake, use the
   workspace-free framework search for KAIROS procedure; after intake, use the project workspace
   for project facts and state.
4. Treat governed Markdown and goal contracts as source; treat SQLite, manifests, runtime files, and routers as derived state.
5. Choose one bounded work, depth, breadth, breathe, or verify action only within the current canonical method state and its admitted scope; a mode is not a substitute investigation procedure.
6. Document material work in the appropriate artifact type and promote it in the same heartbeat.
7. Preserve source facts separately from interpretation, and preserve contradictions and negative claim scope.
8. Do not edit generated routers or SQLite directly.
9. Use normal access with freshness enabled; an explicit stale diagnostic cannot prove current state.
10. Never claim completion while success evidence, a required artifact type, promotion, source, archive, backup, or verification gate is open.

The current investigation/working-method owner is [ref:workspace/docs/HYPOTHESIS_TO_PATCH_LOOP.md#s-loop|id:KAIROS_HYPOTHESIS_TO_PATCH_LOOP|v:dynamic|rel:requires|tags:method,investigation|src:framework]. Resolve it against the verified framework root; project current.json and contracts resolve against the explicit project workspace. Frozen personal Memory is kickoff navigation, not a competing rule/state owner. Unsupported required gates or absent project catalogs remain unresolved; never infer installation or completion from this contract.

Before each substantive initialized-project action execute Search and Graph and review Task/Report/Bug/Code impact under [ref:docs/CANONICAL_DOCUMENTS.md#s-task-document-lifecycle|id:KAIROS_CANONICAL_DOCUMENTS|v:dynamic|rel:requires|tags:maintenance|src:framework]. Reuse the semantic owner instead of creating files for every query/retry.

<a id="s-authority-policy"></a>
## Authority policy

> Capsule: Authority depends on the question. AGENTS.md owns procedure; current.json owns live identifiers; the loop gate owns allowed transitions; goal and task contracts own required work; promoted evidence owns factual outcome claims within its bou

Authority depends on the question. `AGENTS.md` owns procedure; `current.json` owns live identifiers; the loop gate owns allowed transitions; goal and task contracts own required work; promoted evidence owns factual outcome claims within its boundary; the architecture atlas owns placement; metadata only locates these sources.

No timestamp, filename, score, or router can override the owning source.

<a id="s-context-policy"></a>
## Context policy

> Capsule: Use depth for one causal, dependency, provenance, implementation, or evidence path.

- Use `depth` for one causal, dependency, provenance, implementation, or evidence path.
- Use `breadth` when branch selection is uncertain or contradiction is plausible.
- Use `breathe` to checkpoint the exact restart frontier.
- Use `verify` to reopen evidence independently before a claim transition.

Search scores determine inspection order only.

### Retrieval policy

For a project session, read `RETRIEVAL_METHOD.md` before the first project retrieval call. The
pre-project framework search is a narrower bootstrap exception: it exists specifically so the
model can retrieve that operating guidance before a project database exists. Once project state
exists, the measured decision procedure binds normally, and the same question can cost up to
three orders of magnitude more when the wrong surface is used. Four rules from it bind here:

1. Classify within mandatory Search-and-Graph preflight. Search locates prose authority; it cannot aggregate or reach the filesystem. Graph supplies the bounded identity, relation or aggregate operation.
2. A counting or distribution question goes to `--census`, then `--inventory`. Never build
   a corpus total by looping per-document reads.
3. Resolve a name before naming it. `--resolve` reports how many documents carry it: at
   one or two, query it directly; from three, describe the subject in prose instead; at
   twenty-six or more, keep the identifier out of the query entirely.
4. An empty exact lookup is not a finding until its `no_match` block says the corpus
   carries no qualified form of the name. "Stored under a qualified name" and "absent from
   the corpus" are different answers and only the second may be cited.

The step order and cold-start boundary are [ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-preflight|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:preflight|src:framework]. Empty graph evidence cannot establish complete dependencies.

<a id="s-scaling-and-safety"></a>
## Scaling and safety

> Capsule: Respect the enforced managed-document, goal, header, section, reference, query, candidate, result, hop, router, generated-file, and trace bounds. Follow omitted-count database routes instead of expanding dynamic pointer files. Never resolve

Respect the enforced managed-document, goal, header, section, reference, query, candidate, result, hop, router, generated-file, and trace bounds. Follow omitted-count database routes instead of expanding dynamic pointer files. Never resolve a workspace pointer outside the workspace. Frozen provenance directories are not executable, indexable, or authoritative.
