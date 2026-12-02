+++
schema = "kairos-context/v1"
id = "KAIROS_TX_RECYCLING"
type = "documentation"
revision = 8
state = "active"
authority = "operating_contract"
workspace = "KAIROS_FRAMEWORK"
route = "KAIROS_FRAMEWORK/KAIROS_TX_RECYCLING"
updated_at = "2026-11-08T05:49:59Z"
capsule = "Committed history has a bounded native reader and exact note identities; legacy migration and retirement remain gated."
claim_boundary = "Defines supported recycling procedure and refusal boundaries; live policy, exact source and verified native receipts own actual transaction state, results and retention clearance."
entities = ["KAIROS", "KAIROS_TX_RECYCLING"]
facets = ["recycling", "retention", "paged-review", "recovery", "workspace-administration"]
criteria = []
does_not_answer = ["live project state", "current acceptance without verified evidence"]
distribution_role = "current_authority"

[[answers]]
intent = "procedure"
question = "How do I recycle old Workshop transactions safely?"
target = "s-supported-catch-up-sequence"

[[answers]]
intent = "procedure"
question = "How do I review more than 512 changed files without incomplete recycling clearance?"
target = "s-paginated-review"

[[answers]]
intent = "procedure"
question = "How does interrupted transaction compaction resume?"
target = "s-crash-safety"

[refs]
method = "[ref:docs/LLM_LOOP_GOVERNANCE_INDEX.md#s-retention|id:WERKFADEN_LLM_LOOP_GOVERNANCE_INDEX|v:dynamic|rel:requires|tags:retention,governance|src:framework]"
workshop = "[ref:docs/WORKSHOP.md#s-overview|id:KAIROS_WORKSHOP|v:dynamic|rel:requires|tags:workshop,authority|src:framework]"

[[answers]]
intent = "history_information"
question = "What information must survive retirement of historical Workshop environments?"
target = "s-documentation-contract"

[[search_contract]]
query = "What information must survive retirement of historical Workshop environments?"
expected = "KAIROS_TX_RECYCLING#s-documentation-contract"
required_top_k = 5

[[search_contract]]
query = "How do I recycle old Workshop transactions safely?"
expected = "KAIROS_TX_RECYCLING#s-supported-catch-up-sequence"
required_top_k = 5

[[search_contract]]
query = "How do I review more than 512 changed files without incomplete recycling clearance?"
expected = "KAIROS_TX_RECYCLING#s-paginated-review"
required_top_k = 5

[[search_contract]]
query = "How does interrupted transaction compaction resume?"
expected = "KAIROS_TX_RECYCLING#s-crash-safety"
required_top_k = 5
[[answers]]
intent = "storage_sequence"
question = "In what order are compact history implementation, budget activation and legacy retirement permitted?"
target = "s-documentation-contract"

[[search_contract]]
query = "In what order are compact history implementation, budget activation and legacy retirement permitted?"
expected = "KAIROS_TX_RECYCLING#s-documentation-contract"
required_top_k = 5

+++
# Workshop TX recycling and legacy backlog recovery

## CONTEXT INDEX

- [Authority and trigger](#s-authority-and-trigger)
- [Supported catch-up sequence](#s-supported-catch-up-sequence)
- [Paginated review](#s-paginated-review)
- [Pre-apply orphans and recoveries](#s-pre-apply-orphans-and-recoveries)
- [Crash safety](#s-crash-safety)
- [Documentation contract](#s-documentation-contract)
- [Still out of scope](#s-still-out-of-scope)


The current full-vault implementation is opt-in. The Human-required target is compact retrospective information, specified in s-documentation-contract. Existing protected payloads remain intact until the native successor demonstrates that contract; there is no automatic destructive upgrade.

<a id="s-authority-and-trigger"></a>
## Authority and trigger

> Capsule: Configured policy and live Engine admission enforce recycling; derived routing does not replace the gate.

The declared runtime policy sets `transaction_documents_required=true` and
`tx_retention_required=true` in the canonical Workshop configuration. After seal, change policy only through the native policy migration lifecycle; never edit live configuration to clear a recycling gate.
`tx_max_materialized=10` is the absolute configured limit; the default
`tx_recycle_trigger=9` deliberately blocks a **new** checkout when
nine materialized TX already exist. An existing messy workspace with 11,
50 or 200 TX is not rejected by the **maintenance** operations.

Workshop's public Engine lease admission is the enforcement point, shared
by ordinary, auxiliary and migration checkout callers. KAIROS's
`current.json`, `NEURAL_CORTEX.md`, `ACTIVE.md` and `_LOOP_GATE.md`
are **derived routing**, not a replacement for the live Engine gate.

KAIROS's numbered goal/task Loop is NOT incremented when a transaction is
recycled. The recycling operation sits between patch-session transactions
under the existing task, and uses its own transaction history.

<a id="s-supported-catch-up-sequence"></a>
## Supported catch-up sequence

> Capsule: Inspect, review exact file units, submit evidence and drain only eligible terminal candidates.

From the Workshop entry point, with its canonical `--config`:

1. `tx-recycle-status --refresh-loop` — enumerate all existing materialized
   TX. The KAIROS Loop Gate then points to `s-tx-recycling`.
2. `tx-recycle-drain --max-items 100` — first resume interrupted
   compactions, then process eligible, already reviewed terminal TX.
   For old terminal TX, the command backfills a KAIROS transaction report
   if absent. For unreviewed candidates, it builds an immutable
   baseline-versus-work inventory and an editable proposal template.
   Every TX that cannot safely progress is returned with a named blocker. The fair drain cursor rotates past a bounded batch of blocked predecessors instead of rescanning the same first hundred indefinitely.
   The operation does not manufacture an agent verdict.
3. For each terminal TX that still needs a decision, open the
   `proposal_path` returned by `tx-recycle-inspect <TX-ID>` or drain.
   Fill **planned_approach**, **attempted_approach**, **outcome_reason**,
   and one decision per changed file unit (`FILE_CHANGE_<hash>`, not a semantically verified atomic). Each decision must name an
   exact unit ID, select `RETAIN_FOR_REUSE`, `RETAIN_EVIDENCE`, or
   `REJECT_FOR_REUSE`, provide a concrete rationale and refer to an
   existing `TX:<TX-relative-file>` or `KAIROS:<workspace-file>`.
   An empty candidate still requires `no_changes_reason`.
4. `tx-recycle-submit <TX-ID> --analysis <edited-proposal.json>`.
   The Engine verifies exact candidate inventory coverage, retains the
   entire TX as SHA-addressed objects, and publishes the recycling
   outcome inside the canonical `transaction` Markdown document.
   The KAIROS Heartbeat promotes the document and normalizes the exact
   decision rows into `tx_recycling_reviews` and
   `tx_recycling_atoms`. The SQL projection must match the record.
5. `tx-recycle-drain --max-items 100` again. Only a terminal TX with a
   reviewed, still-current inventory and verified Markdown/SQL evidence
   can relinquish its materialized working directories. Repeat until
   there are **at most eight** materialized TX.
6. `tx-recycle-status --refresh-loop` confirms admission. Retry new
   Checkout only after the live Engine count is under nine.

Any failed individual TX remains intact and is reported; other eligible TX
continue within the batch limit. A backlog larger than `max-items` is
processed by running the command again. No destructive "force" shortcut
is offered. When all remaining TX are protected or unreadable, Checkout
correctly remains blocked: safe reduction below nine is not always possible.

<a id="s-paginated-review"></a>
## Paginated review

> Capsule: Hash-bound partial pages preserve progress; only exact full coverage can authorize completed review.

For inventories exceeding512changed file units, inspect deterministic bounded pages with `tx-recycle-inspect <TX-ID> --chunk-index <N> --chunk-size <1..512>`. The native proposal binds one global inventory hash, the page index/range and exact page hash. Submit each completed page using `tx-recycle-submit <TX-ID> --analysis <page.json>`. Partial page receipts preserve searchable progress and grant no completed-review or compaction clearance. After full exact non-overlapping coverage, inspect again without a chunk index and submit the native completion proposal. A changed source/inventory or invalid/missing/overlapping page is refused. Receipt existence and the agent rationale do not prove semantic truth.

<a id="s-pre-apply-orphans-and-recoveries"></a>
## Pre-apply orphans and recoveries

> Capsule: Use the owning recovery path and preserve every byte before retiring an eligible orphan.

A missing Workshop lease does **not** prove that a patch was never applied.
An unleased `CHECKED_OUT`, `PREPARED` or `SHADOW_VERIFIED` TX may be
explicitly retired with `tx-recycle-retire-orphan <TX-ID> --reason ...`
only when there is no Apply/permit/rollback evidence, no active lease and
no Guardian-required control plane. Its full bytes are vaulted first.
`APPLYING`, `RECOVERY_REQUIRED` and Guardian-enforced states use their
existing proper recovery commands, not this shortcut.

Verified, never-applied candidates must remain `RETAIN_FOR_REUSE` when
recycled. A `REJECT_FOR_REUSE` decision means "do not carry this
approach into new work"; it does NOT erase the historical bytes from the
vault. The code can be recovered with `tx-rehydrate`, but any reused
part needs its own fresh validation. The current implementation has no shared vault collector. Full historical executability is not a durable retention requirement: native migration must first preserve the information contract below, prove active/recovery/reuse dependencies and commit verified source/SQL retirement. Existing restore commands must reject information-only history as a complete runnable snapshot rather than invent missing bytes.

<a id="s-crash-safety"></a>
## Crash safety

> Capsule: Verified complete archives and durable compaction plans precede materialized-byte removal.

Before any working directory is renamed, the Engine preserves and
rereads every TX file in a SHA-addressed complete manifest, verifies the
reviewed inventory, and writes a durable `compaction-plan.json`.
Original folders are renamed under `.reclaim/`; a receipt and the
updated KAIROS transaction document are verified before removing the
staged copies. The next `tx-recycle-drain` resumes any interrupted
plan. The retention process lock is released by the OS on process exit,
including crashes. Missing bytes or inconsistent hashes stop only that
TX and surface a diagnostic.

<a id="s-documentation-contract"></a>
## Documentation contract

> Capsule: Retain fixed transaction anchors, exact decision provenance and verified Markdown/SQL parity.

The existing 18 fixed KAIROS section anchors remain in place. The TX
Markdown describes **what code/approach was planned, what was actually
attempted, why it failed or was retained/rejected**, plus the original
and candidate hashes, per-file decision IDs, evidence locators and the
vault receipt. The full machine decision ledger is stored once under
`s-graph-metadata` and projected into SQL. Any item the agent cannot
justify must be retained as unresolved evidence; a file's existence
does not prove the truth of its content.

The existing TypeSafe JEV review is a candidate attempt assessment,
not a deployment authority. A semantic decision in the recycling
report is evidence-attributed agent judgment, not an independently
verified correctness theorem. Apply and deployment remain distinct
events.

The Human clarification replaces indefinite historical executability as the target. This section is the single information-retention owner; do not create a second policy file or copy its method into every transaction. The target constraints below are mandatory implementation/activation acceptance criteria. They do not assert that legacy admission already enforces them or grant historical deletion. Authorized framework repair continues through the existing sealed Workshop policy and bounded native candidate/review/recovery lifecycle; the stricter successor may be activated only after its complete proof, with no disabled gate or manual state adoption.

**Implementation order.** A dependency names the exact evidence needed by the next phase; it does not require a broad criterion to be accepted before implementing the code that criterion needs. Record phase evidence in the existing task/report and native receipts, never in a second status registry. The ordered handoffs are:

| Phase | Required handoff and permitted next work |
| --- | --- |
| Definition | Native admission of this information/protection contract and checklist permits bounded accounting implementation. |
| Accounting | Native admission of the configured-root census and independent admission checks, with exact positive/negative scope evidence and explicit unknowns, permits isolated compact writer/reader and migration-preview implementation. This does not attest complete output closure, calibrated limits or finished storage criteria. |
| Candidate proof | The exact writer/reader and preview must demonstrate the retained-information checklist, stable references and recovery behavior in isolated candidates. Measure their current/checkpoint/active-TX/output envelope; do not substitute legacy full-history size or a guessed reserve for the intended operational shape. |
| Calibration and activation | Bind complete configured output scope, stable measured inventories and high/low reserves to the exact verified candidate. Native policy migration and applicable deployment gates own activation. Missing proof refuses activation, without forbidding isolated implementation that produces the missing evidence. |
| Retirement | Apply the native retirement protocol below to exact eligible payloads after coverage/protection/projection proof and the required authorization. Preview and candidate tests grant no production deletion. Maintenance remains available under the active admission policy. |
| Acceptance | Only executed installed-epoch accounting, information-completeness, recovery, stress and retained-byte-growth evidence can close the linked broad criteria and storage acceptance task. An earlier handoff never closes them. |

**Durable information.** Every original attempt retains its actual project/goal/task/criterion/loop/TX/event identities (or explicit unresolved original scope), causal parent/successor links, action/state/order, affected paths and change kind, exact before/candidate/applied hashes and sizes, lossless changed byte spans with original coordinates and sufficient context, rationale, review/test inputs and observed outcomes, and resolvable evidence locators. Adds/deletes preserve their required content; binary, Unicode and line-ending changes cannot be reduced to a textual approximation. Hashes, a successful state, a model summary or a diff requiring a deleted base are insufficient. Failed/superseded attempts and corrected reasons remain attributable; no invented ownership or upgraded NOT_RUN/unknown result.

**Operational material.** Keep the verified current live state and at most one verified current recovery checkpoint. The single active Workshop lease may additionally own its exact prepared candidate and necessary crash-recovery preimages/staging until terminal projection and recovery are resolved. An explicitly pending Guardian/review/reuse/dependency obligation protects its exact needed bytes until that obligation is natively discharged; it does not permanently pin every file from an old tree. No timeout or age alone grants deletion. A superseded checkpoint, closed shadow/build/test tree, full historical SQLite/FTS image or rollback environment has no permanent protection merely because an old manifest mentions it.

**Finite budget.** Before admitting growth, bind the current checkpoint's exact measured path/byte inventory, the selected transaction's measured worst-case recovery/staging envelope, explicit temporary-test output bounds and project high/low watermarks. These are finite byte amounts for the exact configured roots, not a count of directories or a percentage guessed from free disk. The low watermark includes current required state and durable compact information; the high watermark adds only the bound active/recovery/output reserve. Unknown/unreadable roots or missing bounds refuse ordinary growth while supported audit, reconciliation and essential recovery remain accessible. The history contract defines the one-checkpoint/one-active-TX bound; the existing storage-accounting task owns byte calibration, native activation and its evidence. It must count both object stores without overlap and separate logical bytes, physical file identity and platform-reported allocation. Until accurate calibration and native admission are installed, an absent legacy budget is an OPEN gate, not evidence of bounded storage.

**Native retirement.** Enumerate every candidate path/object and its actual independent protection root. Treat historical manifests as records, not automatic permanent roots. Under the native writer/retention lock, freeze the exact source inventory and destination history, validate every changed unit and surviving locator, reread the compact payload, project it through the existing transaction Markdown/SQL owner, and commit the hash-bound coverage/retirement receipt before releasing staged payloads or pool capacity. No missing source, dangling reference, unresolved ownership, active lease, unfinished Apply/recovery or unprocessed candidate may be erased. Crash/replay must resume the same idempotent intent; never repeat successful Apply. Shared objects are freed only after exact global live/current/recovery/pending/history reachability proves no surviving consumer needs them. A count, compression result or cleaner working-tree list is not that proof.

The representative acceptance checklist is mandatory before any historical payload retirement:

| Case | Required native evidence |
| --- | --- |
| Applied code and semantic Markdown | Exact old/new changed bytes, mapping, reasons and actual postcheck remain readable. |
| Documentation-only changes | Superseded rules remain inspectable as history without retaining a second current method. |
| Failed, aborted and superseded candidates | Original attempt/outcome/parent identity survives; reusable pending bytes stay protected. |
| Add/delete/rename and authority changes | Exact membership/config/header provenance survives; no invented preimage or compiler participation. |
| Binary, Unicode and LF/CRLF | Lossless content and original byte coordinates; reconstructable changed records with no deleted-base dependency. |
| Review, tests and dependent references | Exact claim boundary/input/output identities and resolvable evidence; unknown and NOT_RUN stay explicit. |
| Crash, replay and stale/tampered inventory | Resume without premature deletion, duplicate completion or lost evidence; fail closed on missing coverage. |
| Repeated tiny edits and mixed legacy history | Measured unique/allocated growth follows retained information, not full environments; protected/unresolved legacy work survives. |

The bounded tx-history-preview <TX-ID> --path <exact-native-unit-path> command measures one materialized changed unit. It compares unique raw/compressed file objects with self-contained file-edge, aligned-page and bounded-resynchronization byte spans, rereads decoded payloads and rejects observed inventory/state drift. Unknown preimages stay unknown. Its span codec retains exact binary bytes, coordinates and bounded edge context; it cannot reconstruct omitted unchanged environments. The diagnostic creates no archive, lease, retirement receipt or replacement-persistence activation. A compact preview is never a complete legacy vault archive, even if a caller forges a complete flag. Per-unit codec proof is not complete provenance, all-unit coverage or migration proof.

Native snapshot information adjuncts use werkfaden-transaction-information/v1 with exact state/inventory identity and bounded self-contained byte-change records. Readback verifies retained objects; committed compaction projects the hash-bound information reference in the existing TX Markdown/SQL lifecycle. Their coverage explicitly states complete_history=false, retirement_authorized=false and legacy_archive_dependent evidence payloads. They may preserve changed-byte information, but cannot replace full evidence readers, current checkpoints or retire legacy objects. Information v2 binds the exact typed proof/owner set from native review, partial review and corrections. A changed-unit binding preserves original hash identity and self-contained change bytes without claiming full historical-file reconstruction or a new execution. Exact observed review/test payloads remain independently readable with their frozen content hashes, using compression only when smaller. Missing pinned bytes and unsupported proof kinds remain unresolved; prose note references are not guessed. The coverage field evidence_scope=state_declared_proofs never establishes complete history or retirement authorization, including for an empty proof set. Existing v1 coverage remains unchanged. Use tx-history-read TX for the projected committed-compaction snapshot. No selector pages its combined unit/evidence index; --path REL selects native changed spans; --evidence LOCATOR --content-sha256 HASH selects a frozen proof. --offset/--limit count the output page_unit (index_rows, spans or bytes); owners use --owners-offset/--owners-limit. The output states its actual verification_scope and snapshot/current state identities. It never labels later native events as already captured or permits history reconstruction as an execution requirement. Compacted atomic-note inventory can use the original review/state/unit identity from this information without complete legacy archives; a corrupt present reference refuses without fallback, while an absent reference retains the exact legacy route. Completion of the integrated writer/history reader, calibration/admission, legacy migration and shared-object collector still requires implementation and executed positive/negative/recovery/end-to-end proof. This policy revision grants none of their deletion receipts and does not relabel an incomplete archive as complete.

The isolated mirror backend current-checkpoint/v1 keeps a single database-checkpoint/current.db and current.json under the native retention lock. Source prevalidation and SQLite-owned destination journaling protect its update; the writer streams the resulting identity into an immutable runtime-sync-mirror/v2 descriptor rather than another historical database CAS object. Readback verifies actual bytes and head, refuses pending recovery, mismatches and superseded identities, and never restores an older database or falls back to legacy objects. Database commit and head publication are separate; an interrupted pair remains refused until a validated native retry. Its history_complete and retirement_authorized flags remain false. The productive default remains legacy-object/v1; unknown modes refuse before writes. A candidate mode is not native policy activation, complete information preservation or permission to delete legacy bytes. The calibration/activation and retirement handoffs above still govern. Active transaction baselines and required crash preimages remain separately protected; they are not made permanent historical environments by this backend.

<a id="s-still-out-of-scope"></a>
## Still out of scope

> Capsule: File-level coverage is not semantic correctness, deployed-binary proof or automatic cross-transaction adoption.

Automatic semantic hunk extraction, cross-TX matching, merging code
into a successor TX, proof-carrying adoption by that successor, and
actual deployed-binary verification are separate future capabilities.
The initial file-level units support reliable audit coverage, not
semantic patch correctness. Old TX may lack retrievable historical
test logs. In that case the record must say "unknown" and preserve
the evidence; do not infer successful tests from age or state alone.
