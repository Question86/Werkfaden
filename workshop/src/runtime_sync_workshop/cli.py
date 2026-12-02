from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ._cli_core_v1 import load_cli_core
from .auxiliary import AuxiliaryDocumentTransaction
from .engine import WorkshopEngine
from .guardian import guardian_required
from .migration import AuthorityMigration
from .universal_migration import UniversalSourceSetMigration
from .util import WorkshopError

_legacy = load_cli_core()
DEFAULT_CONFIG = _legacy.DEFAULT_CONFIG


def _subparsers(parser: argparse.ArgumentParser) -> argparse._SubParsersAction:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action
    raise RuntimeError("legacy Workshop parser has no subparsers")


def _add_guard_args(parser: argparse.ArgumentParser) -> None:
    if not any(action.dest == "guardian" for action in parser._actions):
        parser.add_argument("--guardian", default="", help="active GRD2_ patch-session guardian")
    if not any(action.dest == "guardian_state_ticket" for action in parser._actions):
        parser.add_argument(
            "--guardian-state-ticket",
            default="",
            help="PATCH state ticket returned by guard-enter before checkout",
        )
    if not any(action.dest == "guardian_memory_ref" for action in parser._actions):
        parser.add_argument("--guardian-memory-ref", action="append", default=[], help=argparse.SUPPRESS)


def _parser() -> argparse.ArgumentParser:
    parser = _legacy._parser()
    parser.add_argument("--expected-scope-file", default="",
                        help="reviewed werkfaden-operation-scope/v1 contract; reject changed project/task identity")
    sub = _subparsers(parser)

    guard_start = sub.add_parser(
        "guard-start",
        help="start one deterministic Human-problem-to-patch investigation ledger",
    )
    guard_start.add_argument("--problem", required=True)
    guard_start.add_argument("--memory-file", required=True)
    guard_start.add_argument(
        "--memory-ref",
        action="append",
        required=True,
        help="relevant canonical Memory passage/code consulted for HUMAN PROBLEM; repeatable",
    )

    guard_step = sub.add_parser(
        "guard-step",
        help="advance exactly one guardian state; out-of-order transitions fail closed",
    )
    guard_step.add_argument("guardian_id")
    guard_step.add_argument("--step", required=True)
    guard_step.add_argument("--summary", required=True)
    guard_step.add_argument(
        "--memory-ref",
        action="append",
        required=True,
        help="relevant canonical Memory passage/code re-verified for this state; repeatable",
    )
    guard_step.add_argument(
        "--evidence",
        action="append",
        default=[],
        help="evidence/receipt/graph handle supporting this state; repeatable",
    )
    guard_step.add_argument(
        "--source",
        action="append",
        default=[],
        help="exact governed source frozen by PROVE; only meaningful for PROVE",
    )

    guard_status = sub.add_parser("guard-status", help="show one guardian state")
    guard_status.add_argument("guardian_id")
    guard_status.add_argument("--full", action="store_true")


    _add_guard_args(sub.choices["checkout"])

    step = sub.choices.get("guard-step")
    if step is not None:
        if not any(action.dest == "scope_file" for action in step._actions):
            step.add_argument(
                "--scope-file",
                default="",
                help="werkfaden-patch-scope/v1 JSON used by PROVE; omit for normal source-only scope",
            )
        if not any(action.dest == "state_ticket" for action in step._actions):
            step.add_argument("--state-ticket", required=True, help="state ticket returned by guard-enter")
        for action in step._actions:
            if action.dest == "memory_ref":
                action.required = False

    checkout = sub.choices.get("checkout")
    if checkout is not None:
        if not any(action.dest == "guardian_state_ticket" for action in checkout._actions):
            checkout.add_argument("--guardian-state-ticket", default="", help="PATCH state ticket returned by guard-enter")
        for action in checkout._actions:
            if action.dest == "guardian_memory_ref":
                action.required = False

    if "guard-enter" not in sub.choices:
        command = sub.add_parser("guard-enter", help="read state-relevant canonical Memory and issue a one-state execution ticket")
        command.add_argument("guardian_id")
        command.add_argument("--step", required=True, choices=("HYPOTHESIS", "FALSIFIER_1", "FALSIFIER_2", "MAP", "COUNTERPROBE", "EXACT_SOURCE", "PROVE", "PATCH", "HEARTBEAT", "FRESH_RUN"))
        command.add_argument("--memory-ref", action="append", default=[], help="optional extra canonical Memory selector; configured state requirements are always included")

    for name in ("source-set-checkout", "auxiliary-checkout", "authority-checkout"):
        target = sub.choices.get(name)
        if target is not None:
            _add_guard_args(target)

    if "guard-reframe" not in sub.choices:
        command = sub.add_parser("guard-reframe", help="return an idle Guardian session to HYPOTHESIS or MAP without rewriting history")
        command.add_argument("guardian_id")
        command.add_argument("--target", required=True, choices=("HYPOTHESIS", "MAP"))
        command.add_argument("--reason", required=True)
        command.add_argument("--memory-ref", action="append", required=True)

    if "guard-patch-close" not in sub.choices:
        command = sub.add_parser("guard-patch-close", help="close a fully consumed multi-transaction patch session and bind its final verified heartbeat")
        command.add_argument("guardian_id")
        command.add_argument("--state-ticket", required=True)

    if "guard-fresh-run" not in sub.choices:
        command = sub.add_parser("guard-fresh-run", help="close the Guardian only from a content-bound fresh-run receipt")
        command.add_argument("guardian_id")
        command.add_argument("--receipt-file", required=True)
        command.add_argument("--state-ticket", required=True)

    if "guard-reconcile" not in sub.choices:
        command = sub.add_parser("guard-reconcile", help="reconcile a provable Workshop/Guardian crash window without adopting unverified bytes")
        command.add_argument("guardian_id")

    for name, help_text in (("auxiliary-recover", "verify existing auxiliary result and resume its exact terminal receipt"),
                            ("authority-migration-recover", "resume the exact compiler migration terminal receipt without Apply")):
        command = sub.add_parser(name, help=help_text)
        command.add_argument("transaction_id")

    command = sub.add_parser("tx-scope-inspect", help="inspect bounded historical scope evidence without mutation")
    command.add_argument("transaction_id")
    for name in ("tx-history-intake", "tx-scope-bind"):
        command = sub.add_parser(name, help="explicit terminal history intake or verified historical scope binding")
        command.add_argument("transaction_id")
        command.add_argument("--expected-report-sha256", required=True)
        command.add_argument("--reason", required=True)

    if "tx-document-reconcile" not in sub.choices:
        command = sub.add_parser("tx-document-reconcile", help="retry the canonical KAIROS transaction document projection without repeating Apply")
        command.add_argument("transaction_id")
    if "tx-pool-status" not in sub.choices:
        sub.add_parser("tx-pool-status", help="inspect bounded materialized TX worktrees")
    if "tx-compact" not in sub.choices:
        command = sub.add_parser("tx-compact", help="archive every byte and compact one terminal, SQL-documented TX")
        command.add_argument("transaction_id")
    if "tx-rehydrate" not in sub.choices:
        command = sub.add_parser("tx-rehydrate", help="restore a verified terminal TX archive to a new directory")
        command.add_argument("transaction_id")
        command.add_argument("--manifest", required=True)
        command.add_argument("--destination", required=True)
    if "tx-note" not in sub.choices:
        command = sub.add_parser("tx-note", help="append an explicitly evidenced, non-authoritative finding or reuse annotation to a TX")
        command.add_argument("transaction_id")
        command.add_argument("--kind", required=True, choices=("observation", "hypothesis", "failure", "reused_candidate", "discarded_candidate", "next_action", "verification", "review_correction"))
        command.add_argument("--summary", required=True)
        command.add_argument("--evidence", required=True)
        command.add_argument("--atomic-id", default="")
        command.add_argument("--source-tx", default="")
        command.add_argument("--correction", help="bounded reason-only correction request JSON; requires review_correction kind")
    if "tx-recycle-status" not in sub.choices:
        command = sub.add_parser("tx-recycle-status", help="inspect the live TX pool and derive the KAIROS recycling frontier")
        command.add_argument("--refresh-loop", action="store_true", help="also refresh derived KAIROS Loop Gate and current.json")
    if "tx-space-audit" not in sub.choices:
        sub.add_parser("tx-space-audit", help="read-only byte census of materialized TX, vault, reports, receipts and SQLite")
    if "tx-history-preview" not in sub.choices:
        command = sub.add_parser("tx-history-preview", help="measure exact self-contained changed-byte representations for one materialized native unit; no archival or retirement authority")
        command.add_argument("transaction_id")
        command.add_argument("--path", required=True, help="exact path from the native changed-unit inventory")
    command = sub.add_parser("tx-history-read", help="read bounded committed information index, exact unit changes or frozen evidence; no rehydration")
    command.add_argument("transaction_id")
    selectors = command.add_mutually_exclusive_group()
    selectors.add_argument("--path", default="", help="exact native changed-unit path")
    selectors.add_argument("--evidence", default="", help="exact frozen evidence locator; requires --content-sha256")
    command.add_argument("--content-sha256", default="")
    command.add_argument("--offset", type=int, default=0, help="index rows, change spans or payload bytes, as declared by page_unit")
    command.add_argument("--limit", type=int, default=32)
    command.add_argument("--owners-offset", type=int, default=0)
    command.add_argument("--owners-limit", type=int, default=32)
    if "tx-recycle-inspect" not in sub.choices:
        command = sub.add_parser("tx-recycle-inspect", help="hash exact changed TX files and create a decision-proposal template")
        command.add_argument("transaction_id")
        command.add_argument("--chunk-index", type=int, default=None, help="inspect one deterministic bounded page; omit for the global completion proposal")
        command.add_argument("--chunk-size", type=int, default=512, help="maximum decisions in the next page, from1 through512; reduce if the source byte budget refuses it")
    if "tx-recycle-submit" not in sub.choices:
        command = sub.add_parser("tx-recycle-submit", help="validate full recycling coverage, preserve bytes and promote an evidence-bound TX report")
        command.add_argument("transaction_id")
        command.add_argument("--analysis", required=True)
    if "tx-recycle-drain" not in sub.choices:
        command = sub.add_parser("tx-recycle-drain", help="resume safe compactions, backfill legacy TX reports and drain reviewed excess worktrees")
        command.add_argument("--max-items", type=int, default=100)
    if "tx-recycle-retire-orphan" not in sub.choices:
        command = sub.add_parser("tx-recycle-retire-orphan", help="explicitly retire a provably unleased pre-apply orphan without destroying its bytes")
        command.add_argument("transaction_id")
        command.add_argument("--reason", required=True)


    command = sub.add_parser("policy-checkout", help="stage an exact reviewed monotone runtime-policy plan under a native lease")
    command.add_argument("--profile", required=True, choices=("mandatory-runtime/v1",))
    command.add_argument("--expected-plan-sha256", required=True)
    command.add_argument("--purpose", required=True)
    for operation in ("prepare", "verify", "apply", "recover", "abort"):
        command = sub.add_parser("policy-" + operation, help="native runtime-policy " + operation)
        command.add_argument("transaction_id")

    for operation in ("plan", "checkout"):
        command = sub.add_parser("framework-documents-" + operation, help="native framework document " + operation)
        command.add_argument("--candidate-root", required=True)
        if operation == "checkout":
            command.add_argument("--expected-plan-sha256", required=True)
            command.add_argument("--purpose", required=True)
    return parser


def _scope_file(path: str) -> dict | None:
    value = str(path or "").strip()
    if not value:
        return None
    payload = json.loads(Path(value).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise WorkshopError("GUARDIAN_SCOPE_SCHEMA_INVALID", "scope file must contain a JSON object")
    return payload


def _require_guardian_checkout(engine: WorkshopEngine, arguments: argparse.Namespace) -> tuple[str, str]:
    required = guardian_required(engine.config.raw)
    guardian_id = str(getattr(arguments, "guardian", "") or "").strip()
    ticket = str(getattr(arguments, "guardian_state_ticket", "") or "").strip()
    if required and not guardian_id:
        raise WorkshopError("GUARDIAN_REQUIRED", "this checkout requires --guardian after PROVE")
    if guardian_id and not ticket:
        raise WorkshopError("GUARDIAN_MEMORY_GATE_MISSING", "guarded checkout requires --guardian-state-ticket from guard-enter PATCH")
    return guardian_id, ticket


def execute(arguments: argparse.Namespace) -> dict:
    engine = WorkshopEngine(Path(arguments.config))
    expected_path = str(getattr(arguments, "expected_scope_file", "") or "")
    if expected_path:
        path = Path(expected_path)
        from .util import reject_link_components
        reject_link_components(path, label="expected operation scope")
        if not path.is_file() or path.stat().st_size > 65536:
            raise WorkshopError("TX_OPERATION_SCOPE_INVALID", "scope contract must be a bounded regular JSON file")
        try:
            expected = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise WorkshopError("TX_OPERATION_SCOPE_INVALID", "cannot read operation scope contract") from exc
        engine.bind_operation_scope(expected)
    command = arguments.command
    if command == "framework-documents-plan":
        return engine.framework_documents_plan(Path(arguments.candidate_root))
    if command == "framework-documents-checkout":
        return engine.framework_documents_checkout(Path(arguments.candidate_root),
            expected_plan_sha256=arguments.expected_plan_sha256, purpose=arguments.purpose)
    # Inspection is not a Guardian session. Each explicit session operation
    # obtains its owner only when used; native write/checkout gates stay intact.

    if command == "policy-checkout":
        return engine.policy_checkout(arguments.profile, expected_plan_sha256=arguments.expected_plan_sha256,
                                      purpose=arguments.purpose)
    policy_operations = {"policy-prepare": engine.policy_prepare, "policy-verify": engine.policy_verify,
                         "policy-apply": engine.policy_apply, "policy-recover": engine.policy_recover,
                         "policy-abort": engine.policy_abort}
    if command in policy_operations:
        return policy_operations[command](arguments.transaction_id)

    if command == "guard-start":
        return engine.guardian().start(
            problem=arguments.problem,
            memory_file=Path(arguments.memory_file),
            memory_selectors=arguments.memory_ref,
            package_sha256=engine._verified_package(require_seal=True),
        )
    if command == "guard-enter":
        return engine.guardian().enter_state(
            arguments.guardian_id,
            step=arguments.step,
            memory_selectors=arguments.memory_ref,
            package_sha256=engine._verified_package(require_seal=True),
        )
    if command == "guard-step":
        return engine.guardian().advance(
            arguments.guardian_id,
            step=arguments.step,
            summary=arguments.summary,
            state_ticket_id=arguments.state_ticket,
            evidence_refs=arguments.evidence,
            package_sha256=engine._verified_package(require_seal=True),
            sources=arguments.source,
            scope_contract=_scope_file(getattr(arguments, "scope_file", "")),
        )
    if command == "guard-status":
        return engine.guardian().status(arguments.guardian_id, full=arguments.full)
    if command == "guard-reframe":
        return engine.guardian().reframe(
            arguments.guardian_id,
            target=arguments.target,
            reason=arguments.reason,
            memory_selectors=arguments.memory_ref,
            package_sha256=engine._verified_package(require_seal=True),
        )
    if command == "guard-patch-close":
        return engine.guardian().patch_close(
            arguments.guardian_id,
            state_ticket_id=arguments.state_ticket,
            package_sha256=engine._verified_package(require_seal=True),
        )
    if command == "guard-fresh-run":
        return engine.guardian().fresh_run(
            arguments.guardian_id,
            receipt_file=Path(arguments.receipt_file),
            state_ticket_id=arguments.state_ticket,
            package_sha256=engine._verified_package(require_seal=True),
        )
    if command == "guard-reconcile":
        return engine.guardian_reconcile(arguments.guardian_id)

    if command == "auxiliary-recover":
        return AuxiliaryDocumentTransaction(engine).recover(arguments.transaction_id)
    if command == "authority-migration-recover":
        return AuthorityMigration(engine).recover(arguments.transaction_id)

    if command == "tx-scope-inspect":
        return engine.inspect_transaction_scope(arguments.transaction_id)
    if command == "tx-history-intake":
        return engine.intake_transaction_history(arguments.transaction_id,
            expected_report_sha256=arguments.expected_report_sha256, reason=arguments.reason)
    if command == "tx-scope-bind":
        return engine.bind_transaction_scope(arguments.transaction_id,
            expected_report_sha256=arguments.expected_report_sha256, reason=arguments.reason)

    if command == "tx-document-reconcile":
        return engine.reconcile_transaction_document(arguments.transaction_id)
    if command == "tx-pool-status":
        return engine.transaction_pool_status()
    if command == "tx-recycle-status":
        return engine.transaction_pool_status(refresh_loop=arguments.refresh_loop)
    if command == "tx-space-audit":
        return engine.transaction_storage_audit()
    if command == "tx-history-preview":
        return engine.preview_history_change(arguments.transaction_id, arguments.path)
    if command == "tx-history-read":
        return engine.read_transaction_history(arguments.transaction_id, path=arguments.path,
            evidence=arguments.evidence, content_sha256=arguments.content_sha256,
            offset=arguments.offset, limit=arguments.limit,
            owners_offset=arguments.owners_offset, owners_limit=arguments.owners_limit)
    if command == "tx-recycle-inspect":
        return engine.inspect_recycling(arguments.transaction_id, chunk_index=arguments.chunk_index, chunk_size=arguments.chunk_size)
    if command == "tx-recycle-submit":
        return engine.submit_recycling(arguments.transaction_id, Path(arguments.analysis))
    if command == "tx-recycle-drain":
        return engine.drain_recycling(max_items=arguments.max_items)
    if command == "tx-recycle-retire-orphan":
        return engine.retire_orphan_transaction(arguments.transaction_id, reason=arguments.reason)
    if command == "tx-compact":
        return engine.compact_transaction(arguments.transaction_id)
    if command == "tx-rehydrate":
        return engine.rehydrate_transaction(arguments.transaction_id, Path(arguments.manifest), Path(arguments.destination))
    if command == "tx-note":
        correction = None
        if arguments.correction:
            from .util import reject_link_components
            path = Path(arguments.correction)
            reject_link_components(path, label="correction request")
            if not path.is_file() or path.stat().st_size > 2 * 1024 * 1024:
                raise WorkshopError("TX_CORRECTION_REQUEST_INVALID", "correction request is missing or exceeds byte budget")
            try:
                correction = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise WorkshopError("TX_CORRECTION_REQUEST_INVALID", "cannot read correction request JSON") from exc
        return engine.annotate_transaction(arguments.transaction_id, kind=arguments.kind,
                                           summary=arguments.summary, evidence=arguments.evidence,
                                           atomic_id=arguments.atomic_id, source_tx=arguments.source_tx,
                                           correction=correction)

    if command == "checkout":
        guardian_id, ticket = _require_guardian_checkout(engine, arguments)
        return engine.checkout(
            arguments.source,
            purpose=arguments.purpose,
            tests=arguments.test,
            documents=arguments.document,
            guardian_id=guardian_id or None,
            guardian_state_ticket=ticket or None,
        )

    if command == "auxiliary-checkout":
        guardian_id, ticket = _require_guardian_checkout(engine, arguments)
        auxiliary = AuxiliaryDocumentTransaction(engine)
        if not guardian_id:
            return auxiliary.checkout(arguments.document, purpose=arguments.purpose)
        request = {"documents": sorted(set(arguments.document))}
        with engine.guardian_transaction(
            guardian_id=guardian_id,
            kind="auxiliary",
            request=request,
            state_ticket_id=ticket,
        ):
            return auxiliary.checkout(arguments.document, purpose=arguments.purpose)

    if command == "source-set-checkout":
        guardian_id, ticket = _require_guardian_checkout(engine, arguments)
        source_set = UniversalSourceSetMigration(engine)
        if not guardian_id:
            return source_set.checkout(purpose=arguments.purpose)
        status = engine.guardian().status(guardian_id, full=True)
        request = (((status.get("patch_session") or {}).get("available") or {}).get("source_set") or {"operations": []})
        with engine.guardian_transaction(
            guardian_id=guardian_id,
            kind="source_set",
            request=request,
            state_ticket_id=ticket,
        ):
            return source_set.checkout(purpose=arguments.purpose)

    if command == "authority-checkout":
        guardian_id, ticket = _require_guardian_checkout(engine, arguments)
        authority = AuthorityMigration(engine)
        if not guardian_id:
            return authority.checkout(
                candidate_root=Path(arguments.candidate_root),
                compile_commands=Path(arguments.compile_commands),
                purpose=arguments.purpose,
            )
        status = engine.guardian().status(guardian_id, full=True)
        request = (((status.get("patch_session") or {}).get("available") or {}).get("authority") or {"add_headers": [], "remove_headers": []})
        with engine.guardian_transaction(
            guardian_id=guardian_id,
            kind="authority",
            request=request,
            state_ticket_id=ticket,
        ):
            return authority.checkout(
                candidate_root=Path(arguments.candidate_root),
                compile_commands=Path(arguments.compile_commands),
                purpose=arguments.purpose,
            )

    if command == "bootstrap-stage" and guardian_required(engine.config.raw):
        raise WorkshopError(
            "GUARDIAN_MAINTENANCE_BOUNDARY",
            "bootstrap repair is a pre-seal maintenance path and is unavailable while Guardian enforcement is active",
        )

    return _legacy.execute(arguments, engine=engine)


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    arguments = parser.parse_args(argv)
    try:
        result = execute(arguments)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        if arguments.command in {"status", "manifest"} and not result.get("verified", False):
            return 2
        return 0
    except WorkshopError as exc:
        print(json.dumps({"ok": False, "error": exc.as_dict()}, ensure_ascii=False, indent=2, sort_keys=True), file=sys.stderr)
        return 2
    except Exception as exc:
        print(json.dumps({"ok": False, "error": {"code": type(exc).__name__, "message": str(exc)}}, ensure_ascii=False, indent=2, sort_keys=True), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
