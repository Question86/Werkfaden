+++
schema = "kairos-context/v1"
id = "KAIROS_WORKSHOP_OPERATIONS"
type = "documentation"
revision = 10
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_WORKSHOP_OPERATIONS"
updated_at = "2026-11-08T02:17:49Z"
capsule = "Workshop operations bind all-root storage evidence and independent byte-budget admission to the single information-only retention owner; calibrated policy activation remains required."
claim_boundary = "This framework source owns the procedure and rules it states; it does not prove live project state, project outcomes, or facts outside its declared scope."
entities = ["KAIROS", "KAIROS_WORKSHOP_OPERATIONS"]
facets = ["ai-review", "guardian", "workshop", "operations", "transaction", "semantic-context", "metadata-aftercheck", "scratch-retention"]
criteria = []
does_not_answer = ["live project state", "project-specific execution outcome"]
distribution_role = "current_authority"

[[answers]]
intent = "workshop"
question = "What is the operational sequence for a Workshop transaction?"
target = "s-overview"

[[answers]]
intent = "context_review"
question = "How do I include and review affected Markdown in a Workshop transaction?"
target = "s-context-review"

[[answers]]
intent = "scratch_retention"
question = "Which Workshop scratch artifacts must be retained?"
target = "s-scratch-retention"

[[answers]]
intent = "ai_review"
question = "Does Workshop enforce JEV AI approval before Apply?"
target = "s-standalone-ai-review"

[[search_contract]]
query = "What is the operational sequence for a Workshop transaction?"
expected = "KAIROS_WORKSHOP_OPERATIONS#s-overview"
required_top_k = 1

[refs]
loop_index = "[ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-preflight|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:loop,preflight|src:framework]"
method_owner = "[ref:workspace/docs/HYPOTHESIS_TO_PATCH_LOOP.md#s-loop|id:KAIROS_HYPOTHESIS_TO_PATCH_LOOP|v:dynamic|rel:requires|tags:method,investigation|src:framework]"
+++
# Workshop operations

## CONTEXT INDEX

- `s-standalone-ai-review` â€” Conditional ordinary JEV admission, combined Guardian/metadata checks and unsupported routes.

- [`s-overview`](#s-overview) â€” Update source and semantic metadata, complete the aftercheck, then verify and apply the bound package.
- [`s-context-review`](#s-context-review) â€” Review semantic headers and sections before preparing the complete source and document package.
- [`s-scratch-retention`](#s-scratch-retention) â€” Keep active transactions and recovery evidence; bound disposable experiments without deleting governed knowledge.
- [Overview](#s-overview)
- [Context review](#s-context-review)
- [Scratch retention](#s-scratch-retention)
- [Standalone AI review and combined branch](#s-standalone-ai-review)

<a id="s-overview"></a>
## Overview

> Capsule: Update source and semantic metadata, complete the aftercheck, then verify and apply the bound package.

1. Bind and validate a project configuration.
2. Run `python workshop.py status`; resolve every issue at its owning authority.
3. Run `python workshop.py seal` to create the only checkout source.
4. Run `checkout --source <relative unit> --document <affected workspace-relative.md> --purpose "<bounded purpose>"`; repeat `--source` and `--document` as needed. The implementation Markdown is included automatically; extra documents are selected explicitly.
5. Edit only the returned `transactions/<id>/work/` files. For every changed source/header, update its semantic metadata header; complete the source review and every selected document review.
6. Run `metadata-plan <transaction-id>`. Read the selected source/document evidence and complete the pending field decisions and spot checks in `review/metadata_audit.json`.
7. Run `prepare <transaction-id>`, then `metadata-check <transaction-id>`, then `verify <transaction-id>`. A required metadata clearance must exist before verification or apply.
8. Run `apply <transaction-id>`; inspect the postcheck receipt and confirm the lease was released.

These metadata-plan/check steps apply to ordinary transactions with changed code bytes. Pure
Markdown changes retain their existing document-review requirements. Project-specific parity
checks, where implemented, are a separate obligation; metadata clearance is not a build/test result.

Mapping changes, membership migrations, and parity adapters require separate review. On a
refusal, stop, inspect state and hashes, and start a fresh bounded transaction after the
cause is resolved. Never hand-edit state, leases, seals, receipts, or the database.

For an authority migration that changes existing source/header bytes, update the corresponding
semantic headers, run `metadata-plan`, and complete the audit before `authority-prepare`. Then
run `metadata-check`, `authority-verify` and `authority-apply`. Newly created and removed files
keep the migration's creation/removal review; no previous header is invented for a new file.

Keep existing source bytes unchanged during a static source-set migration. If
`source-set-prepare` reports `ORDINARY_METADATA_PATCH_REQUIRED`, move the listed existing-source
edits to an ordinary transaction with the metadata workflow above; perform the membership
migration separately. New, removed and renamed source paths retain their source-set lifecycle.

<a id="s-context-review"></a>
## Context review

> Capsule: Review semantic headers and sections before preparing the complete source and document package.

Use `--config <project-workshop-config>` before the command when invoking the unbound package.
For example, from the package root:

```text
python workshop/workshop.py --config <config> checkout --source app.py --document docs/API.md --purpose "Update behavior and its documented API contract"
```

The checkout returns the transaction identifier, `work_directory`, `metadata_review` and
`document_review`. The source and its implementation Markdown are under `work/` and
`work/blueprints/`; additional documents are under `work/documents/`, preserving their workspace
paths. Edit the copies rather than the live project or workspace.

For the source review, check the implementation document's `capsule`, `answers`, `refs`,
`claim_boundary`, `entities`, `facets`, `does_not_answer`, `search_contract` and affected sections
against the candidate code. At least one actual value in those eight header fields must change
for each changed source/header; updating only a body sentence, revision or timestamp is insufficient.
Every field also needs its own audit decision and concrete explanation, including correct values
left unchanged. This is required for Python/TypeScript/Rust and other admitted languages as well
as C-family patches. For each additional document, complete
its entry in `review/context_review.json`:

```json
{
  "document": "docs/API.md",
  "metadata_impact": "updated",
  "reason": "The new return behavior changes the documented API answer and claim boundary.",
  "reviewer": "<reviewer identity>",
  "reviewed_at": "<UTC timestamp>",
  "reviewed_fields": ["capsule", "answers", "refs", "claim_boundary", "sections"]
}
```

Use `updated` when semantic content changed. Use `none` only after checking all five fields and
finding the current claims remain accurate; the document's semantic content must then remain
unchanged. Changing only a revision or timestamp cannot satisfy `updated`. The Workshop generates
the required revision/timestamp advances during preparation. This `none` decision concerns an
additional document and does not waive the changed source's semantic-header obligation. Review
sections and answer targets, not only top-level frontmatter. Do not change historical references
merely to match a new revision.

The required aftercheck uses the generated template rather than a hand-made PASS receipt:

```text
python workshop/workshop.py --config <config> metadata-plan <transaction-id>
# Read the selected source/document evidence and complete review/metadata_audit.json.
python workshop/workshop.py --config <config> prepare <transaction-id>
python workshop/workshop.py --config <config> metadata-check <transaction-id>
python workshop/workshop.py --config <config> verify <transaction-id>
python workshop/workshop.py --config <config> apply <transaction-id>
```

Fill the generated audit in place. This fragment shows the field-review and metadata-evidence
shape; replace placeholders with the plan's real sample ID, an exact candidate quotation and
your concrete findings. Keep every generated field and sample, including source quotes and ranges.

```json
{
  "field_reviews": {
    "capsule": {"action": "updated", "reason": "Explain how the changed capsule matches the candidate.", "sample_ids": ["<generated sample ID>"]},
    "claim_boundary": {"action": "unchanged", "reason": "Explain why the existing boundary still holds.", "sample_ids": ["<generated sample ID>"]}
  },
  "samples": [{
    "id": "<generated sample ID>",
    "verdict": "pass",
    "reason": "Explain what the selected source lines establish for this claim.",
    "metadata_evidence": [{"field": "capsule", "quote": "<exact quotation from the candidate capsule>"}]
  }]
}
```

Use `updated` only when that field's actual value changed, otherwise `unchanged`. Each field
needs a reason and at least one valid sample ID. A quoted field must link back to that sample.

Use the plan's exact sample locations and revision anchors. Explain the claim being checked,
what the cited source establishes, and why the changed or retained header value is accurate.
Provide a real reviewer label and an RFC-3339 timestamp. A missing, partial or failed check blocks
progress: correct the documentation, refresh stale plan evidence, and review it again. The gate
checks the evidence bindings and declared work; the agent remains responsible for the meaning.
Never mark unsupported relationships or broad claims as proved just to complete a sample.

To add an affected existing document discovered during editing:

```text
python workshop/workshop.py --config <config> include-documents <transaction-id> --document docs/OTHER.md --reason "The patch also changes the consumer contract documented here"
```

This preserves current work, checks the live baseline, adds the document and resets the transaction
to `CHECKED_OUT`. Complete its review, refresh the plan and audit for a code patch, and rerun
`prepare`, `metadata-check`, `verify` and any separately implemented parity gate.
Every selected document must be reviewed, including selected documents that remain unchanged.
Generated authority and `code/*.md` documents cannot be added this way; use their source or
authority lifecycle. The ordinary context scope supports existing documents only.

Any source, Markdown, scope or review change after metadata clearance requires fresh preparation,
metadata checking and verification. Clearance is tied to the reviewed candidate; do not carry it
over to a different patch. The required metadata work must finish before apply, never afterwards.

After `apply`, require `POSTCHECK_VERIFIED` and `bit_exact=true`. Its heartbeat must have promoted
the changed Markdown before success is reported. If apply enters `RECOVERY_REQUIRED`, preserve
the work and rollback directories and follow recovery. A semantic correction found after a
successful apply starts a new bounded transaction.

<a id="s-scratch-retention"></a>
## Scratch retention

> Capsule: Keep active transactions and recovery evidence; bound disposable experiments without deleting governed knowledge.

Keep experiments in an identified temporary directory and remove disposable test outputs when
their evidence has been recorded. Reuse a transaction's work tree instead of accumulating unnamed
copies. The Workshop implements opt-in recycling retention, not automatic deletion by age. With `transaction_documents_required=true` and `tx_retention_required=true`, a new checkout is blocked at the default threshold of nine materialized or uncommitted-compaction TX. `tx-recycle-inspect` inventories file changes; an agent submits reasons and hash-bound evidence with `tx-recycle-submit`; `tx-recycle-drain` reclaims only terminal, reviewed, SQL-projected transactions. File-level changes are not semantic repair atomics. Documentation does not attest production deployment.

Never delete an active, leased or recovery-required transaction, a current seal's content-addressed
objects, or work/baseline/rollback bytes still required by recovery. Retain terminal receipts and
the information needed to explain an applied change under [ref:workshop/RECYCLING.md#s-documentation-contract|id:KAIROS_TX_RECYCLING|v:dynamic|rel:requires|tags:history,retirement|src:framework]. That owner specifies lossless changes, one current recovery checkpoint, the active transaction envelope and exact native retirement proof. Historical environment executability is not a permanent retention objective. Any later pruning must enumerate disposable
paths, confirm their terminal state and preserve referenced evidence before deleting them.
Configured dependent tests and governed Markdown are source artifacts, not disposable Workshop
outputs. Scratch cleanup does not erase knowledge from the KAIROS database.

The native tx-space-audit v2 measures the union of configured project/workspace/harness/authority/state/transaction/include directories and exact SQLite/WAL/SHM leaves. It includes both object stores, mirrors, backups, outputs under those roots and per-transaction .reclaim. Additional output directories require explicit storage_external_roots in governed config, resolved relative to its machine root; no environment TEMP or external directory is silently assumed. Configuration changes still require the supported verified authority/policy migration, not a live JSON edit. Logical class totals count each pathname once; unique file metrics deduplicate device/file identity, not equal content. Allocation comes from FileCompressionInfo on Windows or st_blocks where available, and excludes filesystem overhead, alternate streams and exclusive-block/dedup claims. Unavailable or changing evidence returns complete=false and unknown aggregate metrics; a configured tx_total_storage_budget_bytes refuses new checkout on incomplete evidence or excess logical bytes, independently of whether tx_retention_required is absent, false or true. Only an absent budget is disabled; a present value must be a positive integer, excluding null and booleans. The pool-retention policy remains independently optional. Audit/reconciliation/recovery are not blocked by that admission check. Two equal metadata passes do not establish writer-locked calibration, reserved growth, high/low watermarks or complete external output coverage; those activation requirements remain open. The shared Engine lease boundary evaluates both policies before creating a transaction. An absent byte budget does not trigger a storage scan. This repair neither selects project-specific limits nor expands the mandatory-runtime/v1 policy writer to allow threshold changes.

Unknown legacy history is `SCOPE_UNRESOLVED`, not the current Task. Missing document projections are durable pending obligations. Pool capacity is released only by `compaction-committed.json` after archive and SQL proof. Supported maintenance entry points: `tx-recycle-status --refresh-loop`, `tx-recycle-inspect`, `tx-recycle-submit`, `tx-recycle-drain`, `tx-document-reconcile`. Full command reference: `workshop/RECYCLING.md` (supplementary non-bootstrap source).

<a id="s-standalone-ai-review"></a>
## Standalone AI review and combined branch

> Capsule: JEV admission is opt-in for ordinary Apply only; a local JEV receipt is not provider-authenticated.

The publication combines Guardian v2 with the metadata-aware Workshop core. Existing deterministic gates retain their own scope. Optional JEV submission, separate evidence-sufficiency questions and reconsideration tools live under `review/`; see [the operating instructions](../review/README.md) and [the comparison](../review/COMPARISON.md). Ordinary `WorkshopEngine.apply` consumes a candidate-bound workflow only when the project explicitly binds `jev_apply_required=true`. The local receipt is unsigned and is not deployment or provider-authenticated evidence. Auxiliary, authority, bootstrap and source-set Apply still require separate integration; see [the exact candidate policy](../review/JEV_APPLY_POLICY.md#s-correct-usage). A metadata reviewer field or Guardian receipt is not evidence of an AI call.

When Guardian is required, normal-transaction context documents remain unsupported and fail closed; separately proven auxiliary scope is required. Without Guardian enforcement, the existing context-document transaction path retains its metadata checks.
