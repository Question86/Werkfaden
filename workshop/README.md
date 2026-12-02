+++
schema = "kairos-context/v1"
id = "KAIROS_WORKSHOP_README"
type = "documentation"
revision = 5
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_WORKSHOP_README"
updated_at = "2026-11-08T00:25:10Z"
capsule = "Workshop entry and operations retain metadata/Guardian gates and accurately route the opt-in ordinary JEV candidate check, unsupported routes and canonical investigation method."
claim_boundary = "This framework source owns the procedure and rules it states; it does not prove live project state, project outcomes, or facts outside its declared scope."
entities = ["KAIROS", "KAIROS_WORKSHOP_README"]
facets = ["ai-review", "guardian", "workshop", "entry"]
criteria = []
does_not_answer = ["live project state", "project-specific execution outcome"]
distribution_role = "current_authority"

[[answers]]
intent = "workshop"
question = "What is the Runtime Sync Workshop?"
target = "s-overview"

[[answers]]
intent = "ai_review"
question = "Does Workshop enforce JEV AI approval before Apply?"
target = "s-standalone-ai-review"

[[search_contract]]
query = "What is the Runtime Sync Workshop?"
expected = "KAIROS_WORKSHOP_README#s-overview"
required_top_k = 1

[refs]
loop_index = "[ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-preflight|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:loop,preflight|src:framework]"
method_owner = "[ref:workspace/docs/HYPOTHESIS_TO_PATCH_LOOP.md#s-loop|id:KAIROS_HYPOTHESIS_TO_PATCH_LOOP|v:dynamic|rel:requires|tags:method,investigation|src:framework]"
+++
# Runtime Sync Workshop

## CONTEXT INDEX

- `s-standalone-ai-review` â€” Conditional ordinary JEV admission, combined Guardian/metadata checks and unsupported routes.

- [`s-overview`](#s-overview) â€” This package is a project-neutral, fail-closed synchronizer for a configured source tree,
- [Overview](#s-overview)
- [Standalone AI review and combined branch](#s-standalone-ai-review)

<a id="s-overview"></a>
## Overview

> Capsule: This package is a project-neutral, fail-closed synchronizer for a configured source tree,

This package is a project-neutral, fail-closed synchronizer for a configured source tree,
blueprints, and KAIROS projection. It is intentionally unbound: copy
`../templates/workshop.config.template.json`, bind every absolute authority path, and run
`python workshop.py status` before any transaction.

The machine owns only its configured transaction and state trees. It never edits a live
source or blueprint path until a sealed checkout, honest metadata review, mechanical
preparation, isolated verification, and a governed postcheck all pass. SQLite remains a
KAIROS heartbeat projection; the Workshop does not write it directly.

Ordinary code patches require semantic header edits and an explicit aftercheck:

```text
checkout -> edit code and metadata -> metadata-plan -> complete audit
-> prepare -> metadata-check -> verify -> apply
```

Every changed source/header needs an actual semantic header change and field-by-field review.
The plan supplies reproducible source/document spot checks; `metadata-check` grants the bound
clearance required by verification and apply. Regenerated hashes and an unrelated prose addition
do not satisfy this obligation. Metadata must be finished before apply. See [operations](OPERATIONS.md)
and the [metadata aftercheck contract](../docs/WORKSHOP.md#s-metadata-aftercheck) for scope and evidence.
The check validates review work and evidence bindings; it does not prove natural-language truth.

Authority migrations apply the same aftercheck to changes in existing source/header bytes,
using `authority-prepare`, then `metadata-check`, `authority-verify` and `authority-apply`.
Static source-set migrations keep retained existing source bytes unchanged; code edits to those
paths require the ordinary workflow. New and removed files retain their migration reviews.

No parity/build adapter is shipped. A project that needs one must provide and hash its own
adapter under the generic parity extension boundary.

<a id="s-standalone-ai-review"></a>
## Standalone AI review and combined branch

> Capsule: Ordinary Apply conditionally checks a bound JEV workflow; standalone review alone grants no mutation authority.

The publication combines Guardian v2 with the metadata-aware Workshop core. Existing deterministic gates retain their own scope. Optional JEV submission, separate evidence-sufficiency questions and reconsideration tools live under `review/`; see [the operating instructions](../review/README.md) and [the comparison](../review/COMPARISON.md). Ordinary `WorkshopEngine.apply` consumes a candidate-bound workflow only when the project explicitly binds `jev_apply_required=true`. The local receipt is unsigned and is not deployment or provider-authenticated evidence. Auxiliary, authority, bootstrap and source-set Apply still require separate integration; see [the exact candidate policy](../review/JEV_APPLY_POLICY.md#s-correct-usage). A metadata reviewer field or Guardian receipt is not evidence of an AI call.

When Guardian is required, normal-transaction context documents remain unsupported and fail closed; separately proven auxiliary scope is required. Without Guardian enforcement, the existing context-document transaction path retains its metadata checks.
