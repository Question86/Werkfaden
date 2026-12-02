+++
schema = "kairos-context/v1"
id = "WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX"
type = "documentation"
revision = 5
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX"
updated_at = "2026-11-08T23:01:56Z"
capsule = "Canonical loop routing starts from current.json on entry/resume; Search-and-Graph and operation-specific proof/review gates apply to substantive work without automatic Guardian startup."
claim_boundary = "Canonical loop navigation and source map. Native admission receipts establish the installed epoch; this document does not prove runtime enforcement, project tests or publication permission."
entities = ["WERKFADEN", "KAIROS", "WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX"]
facets = ["loop", "governance-index", "pretooluse", "retrieval", "requirements", "verification"]
criteria = []
does_not_answer = ["live project state", "unconfigured deployment procedure", "application correctness"]
distribution_role = "navigation"
template_source = "kairos/kairos_harness/kairos/templates.py::render_document"
template_source_sha256 = "e8980f750caf167b930c91ab26b68058282fe65a90a308267d2aa789c92c7364"
template_variant = "compact-context-index"

[[answers]]
intent = "action_preflight"
question = "Which rules and sources must an LLM check before each Werkfaden action?"
target = "s-preflight"

[[answers]]
intent = "loop_sequence"
question = "What is the complete Werkfaden requirements to verification loop?"
target = "s-loop"

[[answers]]
intent = "source_authority"
question = "Where are the canonical rules for each Werkfaden loop step?"
target = "s-authorities"

[[answers]]
intent = "test_release"
question = "Which rules distinguish Workshop verification, full tests and deployment?"
target = "s-full-verification"

[refs]
method_owner = "[ref:workspace/docs/HYPOTHESIS_TO_PATCH_LOOP.md#s-loop|id:KAIROS_HYPOTHESIS_TO_PATCH_LOOP|v:dynamic|rel:requires|tags:method,investigation|src:framework]"
procedure = "[ref:AGENTS.md#s-mandatory-context-loop|id:KAIROS_FRAMEWORK_RULES|v:dynamic|rel:requires|tags:procedure|src:framework]"
retrieval = "[ref:kairos/kairos_harness/docs/RETRIEVAL_METHOD.md#s-1-decision-table|id:KAIROS_RETRIEVAL_METHOD|v:dynamic|rel:requires|tags:retrieval|src:framework]"

[[search_contract]]
query = "Which rules and sources must an LLM check before each Werkfaden action?"
expected = "WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX#s-preflight"
required_top_k = 5

[[search_contract]]
query = "What is the complete Werkfaden requirements to verification loop?"
expected = "WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX#s-loop"
required_top_k = 5
+++
# Werkfaden LLM loop governance index

## CONTEXT INDEX

- [Status](#s-status)
- [Preflight](#s-preflight)
- [Loop](#s-loop)
- [Authorities](#s-authorities)
- [Requirements](#s-requirements)
- [Query](#s-query)
- [Result evaluation](#s-results)
- [Context](#s-context)
- [Operation](#s-operation)
- [Patch](#s-patch)
- [Tests](#s-tests)
- [Metadata](#s-metadata)
- [Verify and apply](#s-apply)
- [Deployment](#s-deployment)
- [Full verification](#s-full-verification)
- [Closure](#s-closure)
- [Next requirements](#s-next-requirements)
- [Recovery](#s-recovery)
- [Retention](#s-retention)
- [Admission](#s-admission)

<a id="s-status"></a>
## Status

> Capsule: Canonical source navigation binds the Human requirement to native procedures; runtime enforcement requires separate verified evidence.

This revision binds the Human's 2026-11-07 requirement to existing native procedures and the canonical document lifecycle. Every revision requires verified native framework-document admission; its native receipt binds the installed epoch. This text does not attest its own installation. Structural validation does not install runtime template or host enforcement.

The document-management owner is [ref:docs/CANONICAL_DOCUMENTS.md#s-task-document-lifecycle|id:KAIROS_CANONICAL_DOCUMENTS|v:dynamic|rel:requires|tags:documents|src:framework]. The single review method is [ref:workspace/docs/EVIDENCE_BASED_AI_REVIEW.md#s-change-obligations|id:WERKFADEN_EVIDENCE_BASED_AI_REVIEW|v:dynamic|rel:requires|tags:review|src:framework].

CURRENT names existing native rules, REQUESTED stronger Human requirements whose enforcement must be checked, and PROJECT_BOUND the required exact project owner. Framework references resolve against the framework root; project state/contracts against the bound workspace.

<a id="s-preflight"></a>
## Preflight

> Capsule: Before every substantive action, orient, execute fresh Search and Graph, read the owning rules and evidence, then admit exactly one bounded operation.

REQUESTED mandatory sequence for an initialized project:

1. On first entry, restart or resume, read the bound workspace current.json and follow [ref:workspace/docs/START_HERE_AGENT.md#s-start|id:KAIROS_AGENT_ENTRYPOINT|v:dynamic|rel:requires|tags:entry,resume|src:framework]. Continue its active task/frontier and inspect any existing transaction through native status. Loading this index does not create a Guardian session or restart an investigation. Obtain the exact framework root, workspace, task, criterion, loop gate and relevant transaction identity from their current owners; verify this index identity for the operation profile.
2. State the immediate Human-bounded need and the precise question. Classify the question before constructing its query. Do not inspect project source to invent the requirement.
3. Execute native Search for the precise procedural or project question. For an unresolved identifier, begin with a prose question rather than pretending the identifier was resolved.
4. Execute the appropriate bounded native Graph operation. Use resolve for identity; node for one relation; chase with explicit hops for a dependency chain; census/inventory for totals. Refine Search after Graph when identity resolution changes the question.
5. Evaluate freshness, source authority, evidence boundary, returned versus total counts, truncation, missing identities, contradictions and the actual target sections. Read the governing rule and required evidence. A Search hit is a route, not permission.
6. The trusted controller binds the permitted operation, exact arguments, paths, candidate/state hashes and required evidence to this action. Reject an unknown, ambiguous, stale or unsupported route.
7. Admit one bounded substantive operation. Every further substantive operation starts a new preflight. Do not reuse a previous pair as an implicit exemption from the Human's ALWAYS requirement.
8. Record the matching outcome, promote material evidence and inspect the heartbeat before advancing the frontier.

Host bootstrap reads and the Search/Graph calls themselves constitute the preflight. They do not recursively require another Search/Graph preflight. The host executes that fixed bootstrap; the model cannot invent bootstrap exceptions for patching, tests or deployment. A tool carrying multiple substantive operations requires individually admitted operations or must be rejected.

Before project intake, no project Graph exists. CURRENT bootstrap uses the immutable framework Search without a workspace. Do not fabricate Graph success, create a workspace just for retrieval, or query an unrelated project. If the strict profile must cover cold start too, a verified framework Graph surface is an explicit implementation prerequisite; until then, project-dependent operations remain blocked. Reviewed and authorized cold intake retains its native lifecycle.

No graph rows means only that this surface supplied no graph evidence. It does not prove the application has no dependencies. If the planned operation needs an absent relationship, complete and promote the owning graph/source evidence before admitting it.

Canonical sources: [ref:AGENTS.md#s-mandatory-context-loop|id:KAIROS_FRAMEWORK_RULES|v:dynamic|rel:requires|tags:preflight|src:framework] and [ref:kairos/kairos_harness/docs/LLM_OPERATING_CONTRACT.md#s-context-policy|id:KAIROS_LLM_OPERATING_CONTRACT|v:dynamic|rel:requires|tags:retrieval|src:framework].

<a id="s-loop"></a>
## Loop

> Capsule: Requirements lead to bounded retrieval, evidence, patching, testing, synchronized documentation, apply, authorized deployment, full verification and renewed requirements.

| Order | Step | Mandatory comparison and exit |
| --- | --- | --- |
| 0 | Orientation and preflight | Current need, owning rules, Search, Graph, current evidence and admissible operation agree. |
| 1 | Requirement definition | Human scope, goal, milestone, task, measurable criteria and required evidence agree. |
| 2 | Query formulation | The precise uncertainty and selected native surfaces agree. |
| 3 | SQLite and Graph result evaluation | Routed sections, live source authority, freshness and graph qualification agree. |
| 4 | Context gathering | Required producer/consumer/dependency and evidence claims are supported; gaps stay unresolved. |
| 5 | Operation selection | Ordinary patch, source-set, authority, framework-document or recovery procedure matches exact authority. |
| 6 | Patch and documentation | Candidate code, semantic metadata and declared document scope agree before apply. |
| 7 | Targeted tests | Exact candidate, environment, commands, assertions and observed results agree. |
| 8 | Metadata and native verification | Prepared package, metadata clearance, reviews and shadow verification agree. |
| 9 | Apply and promotion | Exact verified bytes, native heartbeat, source/projection parity and postcheck agree. |
| 10 | Deployment and factual documentation | Project release contract, authorization, artifact identity and actual target agree. |
| 11 | Independent full verification | Installed/released epoch passes the required complete test catalog and current health checks. |
| 12 | Closure or repair | Criteria, evidence, archive, backup and lifecycle permit closure; otherwise return to the owning unresolved requirement. |
| 13 | Renewed requirement definition | Continue the existing task, activate a valid successor, or start numbered Loop N+1 only through its native transition. |

Preflight is repeated before every substantive substep in this table. Documentation is maintained during work and completed with factual outcomes; it is never deferred wholesale until after deployment.

The single current investigation method is [ref:workspace/docs/HYPOTHESIS_TO_PATCH_LOOP.md#s-loop|id:KAIROS_HYPOTHESIS_TO_PATCH_LOOP|v:dynamic|rel:requires|tags:method,investigation|src:framework]. OPERATING_MODEL and LOOP_PROCEDURE are entry/lifecycle navigation to this index and that owner; their abbreviated text cannot waive method states or create another work lane.

<a id="s-authorities"></a>
## Authorities

> Capsule: Procedure, state, requirements, placement, evidence and implementation each have a distinct owner.

| Question | Owning source and exact location |
| --- | --- |
| Framework procedure | AGENTS.md sections s-authority-and-placement, s-mandatory-context-loop, s-fail-closed-boundaries and s-change-discipline. |
| LLM behavior and authority precedence | kairos/kairos_harness/docs/LLM_OPERATING_CONTRACT.md sections s-mandatory-rules, s-authority-policy and s-context-policy. |
| Session read order | kairos/kairos_harness/docs/OPERATIONS.md section s-session-entry. |
| Current identifiers and allowed transitions | PROJECT_BOUND current.json; _LOOP_GATE.md sections s-verdict, s-blockers and s-governance; the actual configured Workshop state and lease. |
| Active work and acceptance | PROJECT_BOUND authoritative goals/*.json and the active tasks/*.md sections s-objective, s-dependencies and s-acceptance, resolved from current.json. |
| Placement | PROJECT_BOUND architecture authority resolved by the owning workspace contract; LLM_OPERATING_CONTRACT.md s-authority-policy identifies the architecture atlas role, not a universal guessed filename. |
| Source facts and outcomes | Exact current admitted source, promoted evidence sections and native receipts within their claim boundary. |
| Navigation | NEURAL_CORTEX.md, ACTIVE.md, _SESSION.md and SQLite locate owners; they cannot replace those owners. |
| Document format and placement | CONTEXT_HEADER_SPEC.md s-required-metadata, s-typed-reference-grammar and s-section-contract; docs/CANONICAL_DOCUMENTS.md s-overview; root AGENTS.md s-authority-and-placement. |

Read [ref:kairos/kairos_harness/docs/LLM_OPERATING_CONTRACT.md#s-authority-policy|id:KAIROS_LLM_OPERATING_CONTRACT|v:dynamic|rel:requires|tags:authority|src:framework]. Never use a ranking score, date, filename or old memory passage to override an owner.

Router presence and writer ownership: [ref:docs/CANONICAL_DOCUMENTS.md#s-router-lifecycle|id:KAIROS_CANONICAL_DOCUMENTS|v:dynamic|rel:requires|tags:routers|src:framework]. Verify generated routers in initialized workspaces; source-only products carry no live project state.

<a id="s-requirements"></a>
## Requirements

> Capsule: Human intent and measurable goal/task criteria precede discovery and determine every acceptance claim.

CURRENT new-project entry is a reviewed kairos-project-kickoff/v1 contract, read-only detect and explicitly authorized init. kickstart prompt renders a prompt; it does not call an LLM. Existing initialized scope is read from its authoritative contracts. A new Human need does not silently inherit an unrelated task or rewrite historical transaction ownership.

For each criterion, bind the desired observable behavior, boundaries, required artifact types, test/environment obligations and success evidence. REQUESTED full-test and deployment requirements must be explicit here; an LLM may not invent what "full" means after a patch passes.

Sources: [ref:docs/PROJECT_KICKSTART.md#s-1-project-intent-precedes-code-discovery|id:KAIROS_PROJECT_KICKSTART|v:dynamic|rel:requires|tags:intent|src:framework], [ref:docs/UNIVERSAL_ONBOARDING.md#s-cold-onboarding|id:KAIROS_UNIVERSAL_ONBOARDING|v:dynamic|rel:requires|tags:intake|src:framework], and [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-task-closure-and-finalization|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:acceptance|src:framework].

Implementation locations for inspection, not independent policy: kickstart/ and kairos/kairos_harness/kairos/goals.py. Actual goal/task sources are project-bound.

Review and maintain the same Task, applicable Report, causal Bug and source-owned Code documents each iteration. Minimum matrix: [ref:docs/CANONICAL_DOCUMENTS.md#s-task-document-lifecycle|id:KAIROS_CANONICAL_DOCUMENTS|v:dynamic|rel:requires|tags:minimum-obligations|src:framework]. Record justified non-impact instead of inventing empty artifacts.

<a id="s-query"></a>
## Query

> Capsule: Construct a precise question, perform Search and Graph before action, and use the native surface suited to the uncertainty.

Framework-rule questions use workspace-free Search against the hash-verified framework corpus. Project fact/state questions name the exact workspace. Both may be required in one preflight; do not route a framework-rule question only into a project corpus that excludes framework documents.

REQUESTED preflight always includes both Search and Graph in initialized projects. CURRENT rules still determine the correct Graph operation and prohibit using section ranking as an aggregation engine. Resolve identities; use exact supplied canonical forms; bound hops and output. A known document ID opens a document; prose locates an unknown owner.

Sources: [ref:kairos/kairos_harness/docs/RETRIEVAL_METHOD.md#s-1-decision-table|id:KAIROS_RETRIEVAL_METHOD|v:dynamic|rel:requires|tags:query|src:framework], [ref:kairos/kairos_harness/docs/SEARCH_INDEX.md#s-kairos-search-query|id:KAIROS_SEARCH_INDEX|v:dynamic|rel:requires|tags:search|src:framework], and [ref:kairos/kairos_harness/docs/SEARCH_INDEX.md#s-kairos-graph|id:KAIROS_SEARCH_INDEX|v:dynamic|rel:requires|tags:graph|src:framework].

Implementation locations: search.py, query.py, graph.py and freshness.py under kairos/kairos_harness/kairos/.

<a id="s-results"></a>
## Result evaluation

> Capsule: Evaluate freshness, ownership, exact identity, claim boundaries, missing evidence and truncation before relying on a SQLite result.

Compare the requested fact with the returned artifact, section, authority, state, source version and claim boundary. Read the actual owning section. Normal freshness must be enabled; a no-refresh result is a stale diagnostic, not current completion evidence.

For Graph, distinguish exact matches, qualified candidates, true totals, returned counts, truncation and the documented no_match cases. An empty resolve result is not a proof of code absence. A source declaration, a model interpretation, a selected test and an executed test are different claims.

Sources: [ref:docs/DATABASE_AND_DYNAMICS.md#s-overview|id:KAIROS_DATABASE_DYNAMICS|v:dynamic|rel:requires|tags:sqlite|src:framework], [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-search-and-freshness|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:freshness|src:framework], and [ref:kairos/kairos_harness/docs/RETRIEVAL_METHOD.md#s-8-reading-an-empty-result|id:KAIROS_RETRIEVAL_METHOD|v:dynamic|rel:requires|tags:no-match|src:framework].

The database is derived. Never repair a missing result by editing SQLite, a router or a receipt. Inspect the owning Markdown, goal contract or source and use native promotion/recovery.

Ranking/scaling acceptance is separate: [ref:docs/CANONICAL_DOCUMENTS.md#s-retrieval-quality|id:KAIROS_CANONICAL_DOCUMENTS|v:dynamic|rel:requires|tags:ranking,scaling|src:framework]. Two embedded exact questions do not establish broad retrieval quality.

<a id="s-context"></a>
## Context

> Capsule: Complete the smallest required evidence chain and turn every unsupported project inference into a new verification question.

Open routed sections, then follow only needed prerequisite, dependency, cause, implementation, evidence and validation references. Select work, depth, breadth, breathe or verify deliberately. Memory may orient; changing state, source identities, seals, tests and implementation facts require the current live owner.

Inside inspection_root, exact bytes follow Search -> source-permit -> source-search with a fresh, unconsumed routing receipt. Respect task/criterion binding, TTL, frozen scope and paths relative to inspection_root. Outside that root, CURRENT rules allow bounded read-only filesystem inspection of the externally located owner; this does not extend source-mutation authority.

Sources: [ref:workspace/docs/MEMORY_VERIFICATION_PROTOCOL.md#s-zero-guess|id:KAIROS_MEMORY_VERIFICATION_PROTOCOL|v:dynamic|rel:requires|tags:no-inference|src:framework], [ref:workspace/docs/MEMORY_VERIFICATION_PROTOCOL.md#s-escalation|id:KAIROS_MEMORY_VERIFICATION_PROTOCOL|v:dynamic|rel:requires|tags:live-authority|src:framework], [ref:kairos/kairos_harness/docs/RETRIEVAL_METHOD.md#s-6-the-source-escalation-is-a-fixed-three-step-chain|id:KAIROS_RETRIEVAL_METHOD|v:dynamic|rel:requires|tags:source-permit|src:framework], and [ref:kairos/kairos_harness/docs/RETRIEVAL_METHOD.md#s-7-inspection-root-is-a-wall-not-a-preference|id:KAIROS_RETRIEVAL_METHOD|v:dynamic|rel:requires|tags:scope|src:framework].

If required evidence is absent or contradictory, return to Query. Do not patch on a plausible location, widen scope to avoid a refusal, or invent missing graph edges.

<a id="s-operation"></a>
## Operation

> Capsule: Select the native lifecycle by the exact change kind and existing authority, never by a likely directory name.

| Exact need | Canonical lifecycle |
| --- | --- |
| Existing source/header bytes; stable membership | Ordinary checkout, code plus metadata review, prepare, metadata-check, verify, apply. |
| Create/delete/rename static non-C-family sources | source-set-checkout -> source-set-prepare -> source-set-verify -> source-set-apply. Retained existing source bytes stay sealed in that migration. |
| Governed local-header topology with unchanged compiler membership/context | authority-checkout, required metadata work, authority-prepare, metadata-check, authority-verify, authority-apply. |
| Compiler translation-unit membership or build/compiler-context change | PROJECT_BOUND reproducible build-authority migration; generic authority migration refuses unsupported scope. |
| Add/replace/remove distributed framework Markdown | framework-documents-plan -> reviewed plan -> framework-documents-checkout -> review -> prepare -> metadata-check -> verify -> apply. |
| Existing selected project Markdown | Declared context-document scope in its supported ordinary/auxiliary transaction. No arbitrary new-file creation through an existing-document interface. |
| Failure, lease or partial apply | Owning native recovery lifecycle from the recorded state. |

Sources: [ref:AGENTS.md#s-change-discipline|id:KAIROS_FRAMEWORK_RULES|v:dynamic|rel:requires|tags:lifecycle|src:framework], [ref:docs/WORKSHOP.md#s-universal-source-set-mutation|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:source-set|src:framework], [ref:docs/WORKSHOP.md#s-authority-migration|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:authority|src:framework], and [ref:docs/WORKSHOP.md#s-framework-document-authority|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:framework-documents|src:framework].

C/C++/CUDA membership is compiler-authoritative through compile_commands.json with bounded local header closure. Static-language membership remains exact and hash-backed; imports, binary names and runtime plausibility do not establish membership.

<a id="s-patch"></a>
## Patch

> Capsule: Edit only admitted candidate paths and maintain source and affected semantic documentation in the same transaction.

Resolve exact source ownership and affected documents before checkout. Check live status, baseline, seal, lease and recycling admission. Use returned work-tree paths. Source implementation Markdown is selected through its owning source; additional existing context documents are declared explicitly. Newly discovered document impact uses include-documents and invalidates earlier preparation/verification.

Maintain capsule, answers, refs, claim_boundary, entities, facets, does_not_answer, search_contract, affected sections, capsules and context index. Preserve historical pinned provenance. Do not substitute a timestamp or a larger revision for semantic maintenance.

Sources: [ref:docs/UNIVERSAL_ONBOARDING.md#s-single-mutation-boundary|id:KAIROS_UNIVERSAL_ONBOARDING|v:dynamic|rel:requires|tags:mutation|src:framework], [ref:docs/WORKSHOP.md#s-semantic-context-transactions|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:source-document|src:framework], and [ref:docs/WORKSHOP.md#s-metadata-aftercheck|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:metadata|src:framework].

Implementation locations: workshop/src/runtime_sync_workshop/_core_checkout.py, _core_prepare.py, context_documents.py and metadata_gate.py.

New Markdown requires registered template/renderer origin: [ref:docs/CANONICAL_DOCUMENTS.md#s-template-admission|id:KAIROS_CANONICAL_DOCUMENTS|v:dynamic|rel:requires|tags:templates|src:framework]. Derive review obligations before questions: [ref:workspace/docs/EVIDENCE_BASED_AI_REVIEW.md#s-change-obligations|id:WERKFADEN_EVIDENCE_BASED_AI_REVIEW|v:dynamic|rel:requires|tags:review-obligations|src:framework]; verify their semantic adequacy under s-question-adequacy.

<a id="s-tests"></a>
## Tests

> Capsule: Execute requirement-linked tests against exact candidate bytes and retain actual results, including negative and recovery paths.

PROJECT_BOUND test obligations come from criterion acceptance, source/build authority, configured test/parity adapters and the applicable release/test catalog. Retrieve those owners with Search and Graph. Do not infer commands from filename conventions or treat a selected test as an execution.

Record command argv, environment/toolchain, candidate/input hashes, exit status, assertions, observed results and evidence location. Cover the changed behavior and relevant refusal, rollback and recovery cases. Run write-capable builds/tests on admitted candidates or isolated snapshots. A green metadata review is not a build or application test.

Sources: [ref:docs/WORKSHOP.md#s-transaction-evidence|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:test-evidence|src:framework] and [ref:docs/KNOWN_LIMITATIONS.md#s-verification-boundary|id:KAIROS_KNOWN_LIMITATIONS|v:dynamic|rel:requires|tags:test-boundary|src:framework].

For framework maintenance, test catalogs include kairos/kairos_harness/tests/, kickstart/tests/, workshop/tests/ and the applicable cold-bootstrap/ecosystem gates. Historical CI recipes must be checked for current applicability before reuse.

<a id="s-metadata"></a>
## Metadata

> Capsule: Complete the source and document review before prepared-package clearance; a changed candidate invalidates earlier clearance.

CURRENT ordinary code-patch order: checkout -> edit code and semantic Markdown -> metadata-plan -> complete review/metadata_audit.json -> prepare -> metadata-check -> verify -> apply.

For each changed existing source/header, at least one of the eight semantic header fields must change accurately, and every field needs a reasoned decision. Complete the generated evidence and spot checks; do not manufacture cosmetic changes. Pure Markdown work with unchanged code follows its own document review without an invented code/header change.

Sources: [ref:docs/WORKSHOP.md#s-metadata-aftercheck|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:clearance|src:framework] and [ref:workshop/OPERATIONS.md#s-context-review|id:KAIROS_WORKSHOP_OPERATIONS|v:dynamic|rel:requires|tags:review|src:framework].

Required format: [ref:kairos/kairos_harness/docs/CONTEXT_HEADER_SPEC.md#s-first-window-contract|id:KAIROS_CONTEXT_HEADER_SPEC|v:dynamic|rel:requires|tags:header|src:framework] and [ref:kairos/kairos_harness/docs/CONTEXT_HEADER_SPEC.md#s-section-contract|id:KAIROS_CONTEXT_HEADER_SPEC|v:dynamic|rel:requires|tags:sections|src:framework].

<a id="s-apply"></a>
## Verify and apply

> Capsule: Native shadow verification binds the reviewed candidate; apply promotes those exact bytes and requires a verified heartbeat and postcheck.

Verify the complete prepared source/document package in its native shadow. Apply requires current matching scope, hashes, metadata clearance and any explicitly configured Guardian/JEV/parity gates. Reprepare and reverify after any relevant edit. Never reinterpret an earlier candidate's pass as a successor's pass.

Apply writes the admitted source and already-reviewed Markdown, then the governed heartbeat projects it into SQLite. Inspect verified heartbeat, promoted artifacts, missing sources, pending/failed promotions, native postcheck and resulting seal. Documentation is part of the applied package before the final heartbeat.

Sources: [ref:docs/WORKSHOP.md#s-semantic-context-transactions|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:apply|src:framework] and [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-material-heartbeat|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:heartbeat|src:framework].

Implementation locations: _core_verify.py and _core_apply.py under workshop/src/runtime_sync_workshop/; heartbeat.py, promoter.py and health.py under kairos/kairos_harness/kairos/. This synchronization result does not establish deployed application behavior.

<a id="s-deployment"></a>
## Deployment

> Capsule: Deployment requires a project-owned release procedure, exact artifact/target identity and the applicable explicit authorization.

PROJECT_BOUND: resolve the exact release/deployment owner, target environment, artifact digest, migration/rollback plan and acceptance checks. CURRENT framework authority does not supply a universal deployment command or equate apply with process/binary deployment. Git and remote publication retain their separate explicit approval boundary.

Document planned deployment before execution and actual artifact, target, receipt and observed outcome afterward. If no deployment contract exists, the operation is unresolved and blocked; the model must not invent a service command, destination or rollback method.

Sources: [ref:AGENTS.md#s-change-discipline|id:KAIROS_FRAMEWORK_RULES|v:dynamic|rel:requires|tags:publication|src:framework], [ref:docs/PORTABILITY_SCOPE.md#s-portability-acceptance|id:KAIROS_PORTABILITY_SCOPE|v:dynamic|rel:requires|tags:release|src:framework], and [ref:review/JEV_APPLY_POLICY.md#s-limitations-not-yet-secure-enough-for-production-release-autho|id:KAIROS_JEV_APPLY_POLICY|v:dynamic|rel:requires|tags:review-boundary|src:framework].

Framework CI files, including .github/workflows/alpha6-release-gate.yml and v3-final-seal.yml, describe version/branch-specific workflows. They are evidence of those recipes, not standing approval to push, tag or deploy the current project.

<a id="s-full-verification"></a>
## Full verification

> Capsule: The Human-requested full test gate independently checks the exact installed or deployed epoch against a defined complete test catalog.

REQUESTED: after apply and any authorized deployment, reopen requirements and evidence independently and run the complete applicable test catalog, not merely the changed-file tests. Bind the tested source, package, installed artifact and environment epochs. If verification runs only on a candidate copy, its result must not be presented as deployed-target verification.

CURRENT native verification includes document validation and full health. PROJECT_BOUND application, integration, domain, build, migration, deployment-smoke and rollback obligations must be named by the requirement/test/release contracts. A missing catalog is a requirement gap, not permission to call a narrow run a full test.

For the framework, retrieve and review the applicable harness, Kickstart, Workshop, cold-bootstrap and ecosystem suites. Execute only the current admitted recipe in an isolated environment; do not execute historical CI mutation/publication steps as tests.

Sources: [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-verification|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:full-health|src:framework], [ref:docs/KNOWN_LIMITATIONS.md#s-verification-boundary|id:KAIROS_KNOWN_LIMITATIONS|v:dynamic|rel:requires|tags:application-tests|src:framework], and [ref:docs/PORTABILITY_SCOPE.md#s-portability-acceptance|id:KAIROS_PORTABILITY_SCOPE|v:dynamic|rel:requires|tags:acceptance|src:framework].

Every failure returns to orientation, Search, Graph and the owning unresolved requirement. Preserve the failed evidence and distinguish infrastructure failure from a product defect.

<a id="s-closure"></a>
## Closure

> Capsule: Evidence-linked criteria, required artifact types, source parity, closed contracts, archive and verified backup govern completion.

Close a task only after every criterion has the required promoted success evidence and artifact types. Check exact source/result scope; no pending or failed promotion may remain. Close milestone/goal only when their children permit it. Finalization additionally requires the immutable promoted archive, final verified heartbeat and verified backup.

Sources: [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-task-closure-and-finalization|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:closure|src:framework], [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-health-backup-and-restore|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:backup|src:framework], and [ref:kairos/kairos_harness/docs/SYSTEM_SYNTHESIS.md#s-completion-boundary|id:KAIROS_SYSTEM_SYNTHESIS|v:dynamic|rel:requires|tags:completion|src:framework].

Implementation locations: readiness.py, goals.py, backup.py and loops.py under kairos/kairos_harness/kairos/. Inspect the actual gate and receipt; this index does not close any existing project work.

<a id="s-next-requirements"></a>
## Next requirements

> Capsule: Return to Human-bounded requirement definition after verification, while distinguishing another work iteration from numbered Loop N+1.

If a criterion fails or a gap remains, continue the active task through a new bounded action. If a successor task already exists, use its native activation/closure path. Reassess changed needs with the Human's actual instructions; do not invent a new product goal.

CURRENT numbered transition requires finalized Loop N, fresh successor identifiers and the native project-kickoff/new-loop lifecycle. BREATHE only checkpoints context and never increments the semantic loop. Returning to requirement analysis does not authorize editing runtime state or incrementing a loop counter.

Source: [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-numbered-loop-transition|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:loop-transition|src:framework].

<a id="s-recovery"></a>
## Recovery

> Capsule: A refusal preserves state and evidence; resume only through the operation that owns the recorded failure.

After any failed command, inspect current state, lease, receipt and exact baseline before retrying. Re-run orientation, Search and Graph for the recovery need. Never widen a permit, delete a lease, rewrite a seal, adopt drift, fake a receipt or repeat apply merely to repair documentation.

Sources: [ref:docs/LOOP_PROCEDURE.md#s-overview|id:KAIROS_LOOP_PROCEDURE|v:dynamic|rel:requires|tags:recover|src:framework], [ref:kairos/kairos_harness/docs/OPERATIONS.md#s-reconciliation-and-failure-recovery|id:KAIROS_OPERATIONS|v:dynamic|rel:requires|tags:recovery|src:framework], and [ref:workshop/RECYCLING.md#s-pre-apply-orphans-and-recoveries|id:KAIROS_TX_RECYCLING|v:dynamic|rel:requires|tags:orphans|src:framework].

<a id="s-retention"></a>
## Retention

> Capsule: Transaction recycling preserves historical bytes; storage deletion requires a separately verified retention lifecycle.

Check actual recycling admission before checkout. Review exact changed-file units, preserve complete required evidence and use native submit/drain. A rejected reuse decision does not delete old bytes; compacting worktrees does not prove a reduction in total retained storage.

Keep policy checks bounded. Record query/graph identities, state hashes, decisions and native evidence locators without copying full Memory, source corpora or SQLite images into every hook record. Required native receipts remain native; the model cannot suppress them or manually trim their database.

Sources: [ref:workshop/RECYCLING.md#s-authority-and-trigger|id:KAIROS_TX_RECYCLING|v:dynamic|rel:requires|tags:admission|src:framework], [ref:workshop/RECYCLING.md#s-supported-catch-up-sequence|id:KAIROS_TX_RECYCLING|v:dynamic|rel:requires|tags:recycling|src:framework], and [ref:workshop/RECYCLING.md#s-crash-safety|id:KAIROS_TX_RECYCLING|v:dynamic|rel:requires|tags:retention|src:framework].

A complete root/supersession, byte-budget, quarantine/grace and verified-sweep policy is repair work, not an existing universal garbage-collection command.

<a id="s-admission"></a>
## Admission

> Capsule: Maintain every revision through native framework-document governance and verify host enforcement separately.

The source map is complete for the requested loop roles; project-specific architecture, tests and deployment still require their own bound sources. A controller must resolve those paths from actual project authority and deny unresolved scope.

The stronger Search-plus-Graph and full-test obligations are the Human-required operating profile; their runtime enforcement requires separate evidence. Reconcile the existing LLM operating/retrieval contracts in the same reviewed framework-document transaction; do not leave two contradictory current procedures. Keep this distributed Markdown registered in the immutable framework inventory, rebuild with the canonical builder, verify answer/search contracts and promote through native verify/apply.

Source: [ref:docs/WORKSHOP.md#s-framework-document-authority|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:admission|src:framework] and [ref:docs/CANONICAL_DOCUMENTS.md#s-distribution-coverage|id:KAIROS_CANONICAL_DOCUMENTS|v:dynamic|rel:requires|tags:index-coverage|src:framework].

Host hooks and logical seals alone are not OS access control. A strict deployment must make the broker/Workshop the only writer and protect policy, source manifests and credentials from model modification. Source: [ref:workshop/SECURITY_BOUNDARY.md#s-overview|id:KAIROS_SECURITY_BOUNDARY|v:dynamic|rel:requires|tags:host-boundary|src:framework].

Maintain this index, its lifecycle owner, entry contracts and existing review method as a consistent verified package. Check live framework search afterward. Runtime template-origin enforcement remains an open code obligation until native rejection tests prove it.
