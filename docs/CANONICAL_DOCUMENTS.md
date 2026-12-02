+++
schema = "kairos-context/v1"
id = "KAIROS_CANONICAL_DOCUMENTS"
type = "documentation"
revision = 5
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_CANONICAL_DOCUMENTS"
updated_at = "2026-11-08T00:25:10Z"
capsule = "Canonical roles, reuse-first creation and producer-owned views prevent parallel work methods."
claim_boundary = "This framework source owns the stable architecture it states; live project state, project-specific evidence, and execution results remain owned by their project authorities."
entities = ["KAIROS", "KAIROS_CANONICAL_DOCUMENTS"]
facets = ["documents", "authority", "placement", "distribution-coverage", "render-templates", "task-document-lifecycle", "template-provenance", "retrieval-quality"]
criteria = []
does_not_answer = ["live project state", "project-specific execution outcome"]
distribution_role = "current_authority"
template_source = "kairos/kairos_harness/kairos/templates.py::render_document"
template_source_sha256 = "e8980f750caf167b930c91ab26b68058282fe65a90a308267d2aa789c92c7364"
template_variant = "compact-context-index"

[[answers]]
intent = "documents"
question = "Which documents are canonical in KAIROS and what are their roles?"
target = "s-overview"

[[answers]]
intent = "templates"
question = "Which Markdown templates are render inputs rather than project evidence?"
target = "s-render-templates"

[[answers]]
intent = "document_maintenance"
question = "Which task report bug and code documents must be maintained in every iteration?"
target = "s-task-document-lifecycle"

[[answers]]
intent = "router_lifecycle"
question = "Why are routers absent from a source-only framework and who generates them?"
target = "s-router-lifecycle"

[[answers]]
intent = "template_admission"
question = "May an agent create a document without an approved template or renderer?"
target = "s-template-admission"

[refs]
loop_index = "[ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-preflight|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:loop,preflight|src:framework]"
method_owner = "[ref:workspace/docs/HYPOTHESIS_TO_PATCH_LOOP.md#s-loop|id:KAIROS_HYPOTHESIS_TO_PATCH_LOOP|v:dynamic|rel:requires|tags:method,investigation|src:framework]"
format = "[ref:kairos/kairos_harness/docs/CONTEXT_HEADER_SPEC.md#s-required-metadata|id:KAIROS_CONTEXT_HEADER_SPEC|v:dynamic|rel:requires|tags:format|src:framework]"

[[search_contract]]
query = "Which documents are canonical in KAIROS and what are their roles?"
expected = "KAIROS_CANONICAL_DOCUMENTS#s-overview"
required_top_k = 1

[[search_contract]]
query = "Which Markdown templates are render inputs rather than project evidence?"
expected = "KAIROS_CANONICAL_DOCUMENTS#s-render-templates"
required_top_k = 1

[[search_contract]]
query = "Which task report bug and code documents must be maintained in every iteration?"
expected = "KAIROS_CANONICAL_DOCUMENTS#s-task-document-lifecycle"
required_top_k = 5
+++
# Canonical documents

## CONTEXT INDEX

- [Overview](#s-overview)
- [Distribution coverage](#s-distribution-coverage)
- [Render templates](#s-render-templates)
- [Task document lifecycle](#s-task-document-lifecycle)
- [Template and renderer admission](#s-template-admission)
- [Generated router lifecycle](#s-router-lifecycle)
- [Retrieval quality and scaling](#s-retrieval-quality)

<a id="s-overview"></a>
## Overview

> Capsule: The initializer creates a minimal generic set of authoritative documents:

The initializer creates a minimal generic set of authoritative documents:

- `AGENTS.md` — operating contract and authority boundaries;
- `goals/` — the starter objective, milestone, and criteria;
- `tasks/` — the first bounded task;
- `reports/`, `bugs/`, and `code/` — typed evidence templates populated by the starter;
- `docs/KAIROS_STARTER_ARCHITECTURE.md` — the self-model used for first retrieval;
- `archive/` and `.kairos/` — generated loop and projection surfaces.

The harness templates under `kairos/kairos_harness/templates/` define the schemas for later
task, report, bug, code, decision, research, and router documents. Every maintained source
document must carry a complete `kairos-context/v1` header, stable section anchors, typed
references, and a resolvable search contract.

The existing directory roles resolve against the exact framework root and bound instance:

| Existing surface | Retained responsibility and consolidation rule |
| --- | --- |
| Framework `workspace/docs/` | Single current working-method owner: HYPOTHESIS_TO_PATCH_LOOP and EVIDENCE_BASED_AI_REVIEW. Entry and subsystem docs route here instead of duplicating a shorter method. |
| Framework `docs/` | Central index, architecture, distribution/intake and mutation contracts. Keep their distinct authority; reduce method repetition to typed routes to workspace/docs. |
| `kairos/kairos_harness/docs/` | Retrieval, metadata, projection and harness interfaces. These constrain implementation; they do not select a competing investigation method. |
| Bound project `docs/` such as `.kairos/development/workspace/docs/` | Instance architecture, exact source index and native generated tool/method projections. Preserve instance identity and exact-renderer contracts; change a generated view through its producer, matcher and native admission together. |
| Bound project `decisions/` | Selected tradeoffs, causal reasons and historical alternatives. Preserve their epoch and pinned references; a historical implementation proposal or test intention is not current runtime state. |

Merge by semantic ownership and typed references, not by concatenating these directories or
copying every byte into another root. Preserve IDs, meaningful revisions and provenance.
Retire a redundant current method only through its native admission/migration with resolvable
historical references. Generated routers, tool views, ledgers and historical-method documents
remain producer-owned projections; editing their rendered output cannot repair the owner.
The legacy framework `workspace/AGENTS.md` is an ancestor host instruction surface outside
the admitted framework-document list, not an additional method authority; its routing needs
a supported source/admission repair rather than a direct live edit.

<a id="s-distribution-coverage"></a>
## Distribution coverage

> Capsule: Every distributed Markdown file has an explicit source or render-template role; relevant sources must be in the immutable framework index.

The version3 framework index manifest records every distributed Markdown input with its exact
raw-byte SHA-256, canonical normalized-content SHA-256 and role. Raw identity binds the source
file; normalized identity binds its SQLite projection so LF and CRLF do not change the logical
knowledge content. Legacy version2 verification remains supported for genuine version2 bundles;
a build emits version3 and must not relabel an unverified old bundle. Current procedures, navigation, reference, historical evidence, publication
views and quarantine notices remain separate declared roles. Every such source has a complete
context header, resolvable section answers and actual database admission. A source omitted from
the index, an unknown role or incomplete metadata blocks build/export. The seven named render
inputs below are the only template exceptions; their hashes and this searchable catalog are
recorded too. Historical release material describes its own epoch and grants no current
execution authority. Successful selected queries alone do not prove corpus coverage.

<a id="s-render-templates"></a>
## Render templates

> Capsule: Seven typed Markdown templates are render inputs; this catalog exposes their purpose without treating placeholder content as project evidence.

All paths below are relative to the framework checkout under
kairos/kairos_harness/templates/. Their placeholders become a new project artifact only
through native rendering, validation and promotion; the template itself proves no task,
result, diagnosis or implementation in a consumer project.

| Template | Rendered artifact purpose |
| --- | --- |
| TASK_TEMPLATE.md | Bounded objective and acceptance criteria |
| REPORT_TEMPLATE.md | Performed work, evidence and limitations |
| BUG_TEMPLATE.md | Observed causal defect and resolution frontier |
| CODE_TEMPLATE.md | Exact implementation mapping and source evidence |
| DECISION_TEMPLATE.md | Chosen tradeoff, rationale and validation |
| RESEARCH_TEMPLATE.md | Bounded source facts and evidential limits |
| ROUTER_TEMPLATE.md | Typed navigation to owning authorities |

<a id="s-task-document-lifecycle"></a>
## Task document lifecycle

> Capsule: Review task, report, bug and code impact every iteration; maintain existing semantic owners.

This section owns the document-management method. Entry contracts and the loop index route here; do not copy it into every task or transaction.

| Artifact | Minimum obligation at every substantive iteration | Maintenance and creation |
| --- | --- | --- |
| Task | Read Human intent, objective, dependencies and acceptance; preserve unresolved scope. | Maintain the same task while its bounded requirement is unchanged. A new requirement gets one native task, never an unrelated historical owner. |
| Report | Keep actual work, result, commands/hashes/receipts, failures, limitations and next action current for the task. | Maintain the applicable task report. A new query, retry, score or rewording does not justify a new report. A separate report needs a distinct claim/evidence boundary. |
| Bug | Check observed failures, impact, current diagnosis, repair and regression evidence. | Maintain the existing causal bug. Create one only for a distinct observed defect; otherwise record no new observed defect in the report. |
| Code | Review source identity, interfaces, invariants, dependencies, metadata, graph/refs and test links for affected sources. | Maintain source-owned implementation documents. With unchanged code, record reviewed non-impact instead of inventing an empty code document or cosmetic change. |
| Research or decision | Preserve a needed bounded source fact or material tradeoff. | Update its semantic owner; new questions or evidence boundaries must justify separation. |
| Router/state | Verify current pointers, counts, omissions and source/SQL/scope parity. | Native initialization/heartbeat regenerates these; agents never hand-edit them. |

Every row is considered for the task. Non-impact requires a concrete reason and cannot waive the criterion's required_artifact_types. Before a new Markdown file, inspect the existing semantic owner and bind task, type, stable ID, path, approved template/renderer, claim boundary and why reuse is insufficient. A new maintained document additionally requires a concrete, reviewable benefit to controlled execution of the Werkfaden loop: name the otherwise unenforceable boundary or distinct claim/provenance obligation, the native owner and validation, and its retention lifetime. More context, another retry, a copied method or an extra snapshot is not that benefit.

Changed semantics require a higher revision of the same artifact. Unchanged semantics require no timestamp/revision churn. Review all affected header fields, answers, sections and typed references. Keep code and affected Markdown in one verified apply/heartbeat, preserving historical pinned provenance. Promote material outcomes in the same heartbeat and inspect actual receipts and pending/failed counts.

<a id="s-template-admission"></a>
## Template and renderer admission

> Capsule: No new maintained Markdown may originate from an unregistered template or ad hoc structure.

Every maintained Markdown document must originate from an approved template/native renderer and pass its declared type/role contract. A header alone does not establish an approved creation path.

| Role | Approved origin | Native owner |
| --- | --- | --- |
| Task/report/bug/code/decision/research | Corresponding six *_TEMPLATE.md inputs and type-specific *_document functions in kairos/templates.py | Creation and promotion |
| Router | ROUTER_TEMPLATE.md and router_document | Canonical projection |
| Framework documentation/reference/navigation/publication view | Shared render_document and CONTEXT_HEADER_SPEC | Framework-document transaction |
| Gate/session | Existing canonical renderers using the common header/section core | Canonical projection |
| Transaction | tx_documents.py renderer and fixed 18-section method | Workshop lifecycle |
| Loop archive | Existing native finalization/archive renderer | Finalization |

The seven Markdown render inputs are catalogued in s-render-templates. The shared executable core is kairos/kairos_harness/kairos/templates.py. Its registered compact-context-index variant preserves native header and semantic section rendering and emits title/anchor index links within the existing first-window budget.

Bind type/role, template_source, exact origin SHA256 and declared variant in creation evidence. Placeholders remain render input and never live searchable facts. A legacy migration binds exact old bytes and reviewed new rendering; it cannot invent historical template provenance.

Markdown examples and executable renderers currently coexist; neither proves the other was used. Keep their type/section contracts aligned. Current admission establishes structural and retrieval invariants but does not itself enforce this entire origin registry. A native code gate must reject missing/unknown origin, altered template hash, unsupported variant or mismatched type at every creation/promotion/import/build/export boundary. Until its positive and negative tests pass, the enforcement gap stays open. A self-declared hash or policy sentence is not that gate.

Do not add a schema, competing policy file or exception merely to admit an unregistered draft. Reuse the canonical renderer; necessary schema changes need one reviewed owner and migration.

<a id="s-router-lifecycle"></a>
## Generated router lifecycle

> Capsule: Runtime routers belong to initialized projects; source-only frameworks intentionally omit live project state.

Initialized workspaces have NEURAL_CORTEX.md, ACTIVE.md and CLOSED.md as type=router; _SESSION.md is type=session, _LOOP_GATE.md type=gate and current.json carries identifiers. Initialization and heartbeat derive bounded pointers, counts and query fallbacks from authoritative contracts and promoted evidence.

A portable framework/template directory is not an initialized project workspace. Do not manufacture dummy routers because a router template exists. Missing, stale or foreign runtime routers in an initialized project require native health/heartbeat/recovery, never manual router edits.

The immutable framework builder also creates KAIROS_WORKSPACE_TOOLS and KAIROS_CONTEXT_TOOLS inside its projection. They need not exist as editable Markdown source files; generated status and source bindings must remain visible. The agent verifies routing parity; the projector owns writes. Semantically unchanged routers are not rewritten.

<a id="s-retrieval-quality"></a>
## Retrieval quality and scaling

> Capsule: Header completeness, useful ranking, graph coverage and bounded storage require separate acceptance evidence.

An exact declared question returning its own section proves that search contract, not general ranking or scale. Test procedural questions in framework authority and changing facts in the bound project corpus; record routing errors separately from in-corpus ranking failures.

Before inspecting results, define expected owners and semantic reasons for representative Human paraphrases, German/English aliases, short ambiguous queries, similar historical reports, broad identifiers and negative/qualified cases. Preserve baseline failures. Report hit@1/hit@k, misleading authority/history placement, no-match/truncation, output bytes/tokens, latency and corpus size.

Compare metadata or ranking-code repairs on held-out questions rather than only questions just embedded in headers. Never repair a ranking problem by treating the highest report as the rule, duplicating keywords or creating competing rule documents. Improve the actual canonical owner's facets, answer questions and typed evidence relations.

A zero-row graph means missing representation, not zero dependencies. Source availability, represented paths and executed behavior remain different facts. Storage/load tests separately cover SQL history, mirrors, vaults, build/test artifacts and duplicate namespaces. Resource caps are safety bounds; preserve native receipts and protected history until verified retirement.
