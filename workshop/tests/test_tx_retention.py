from __future__ import annotations

import json
import base64
import hashlib
import io
import random
import zlib
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workshop" / "src"))
from runtime_sync_workshop.tx_retention import (
    snapshot, compact, rehydrate, enforce_pool_limit, assert_verified_snapshot,
    recover_interrupted_compactions, storage_inventory,
    history_spans, decode_history_span, history_change_preview,
)
from runtime_sync_workshop.tx_recycling import pool_status, drain, inventory
from runtime_sync_workshop.util import WorkshopError


class FakeEngine:
    def __init__(self, root):
        self.config = SimpleNamespace(
            state_directory=root / "state", transaction_directory=root / "transactions",
            kairos_workspace=root / "workspace",
            kairos_database=root / "workspace" / ".kairos" / "kairos.db",
            codebase_root=root / "codebase", runtime_root=root / "codebase",
            kairos_harness=root / "harness", machine_root=root / "machine",
            blueprint_root=root / "blueprints", managed_blueprint_root=root / "workspace" / "code",
            include_roots=(),
            raw={"tx_retention_required": True, "transaction_documents_required": True,
                 "tx_max_materialized": 2, "tx_recycle_trigger": 2},
        )
        self.lease_path = self.config.state_directory / "lease.json"
        self.seal_path = self.config.state_directory / "seal.json"
        self.config.transaction_directory.mkdir(parents=True, exist_ok=True)

    def _transaction_path(self, tx):
        return self.config.transaction_directory / tx

    def _load_transaction(self, tx):
        directory = self._transaction_path(tx)
        return directory, json.loads((directory / "state.json").read_text(encoding="utf-8"))


class TransactionRetentionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="workshop-vault-test-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.engine = FakeEngine(self.root)

    def make_tx(self, suffix, state, *, verified=False):
        txid = "TXN_" + suffix * 24
        root = self.engine._transaction_path(txid)
        (root / "work").mkdir(parents=True)
        (root / "baseline").mkdir(parents=True)
        (root / "review").mkdir(parents=True)
        (root / "work" / "code.py").write_text("value = " + suffix, encoding="utf-8")
        (root / "baseline" / "code.py").write_text("value = 0", encoding="utf-8")
        (root / "review" / "receipt.json").write_text('{"checked": true}', encoding="utf-8")
        data = {"transaction_id": txid, "state": state, "purpose": "Investigate parser correctness and error handling",
                "verified_work_package_sha256": "verified-" + suffix if verified else None}
        (root / "state.json").write_text(json.dumps(data), encoding="utf-8")
        return txid, root

    def compact_mocks(self):
        from contextlib import ExitStack
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch("runtime_sync_workshop.tx_recycling.assert_reviewed"))
        stack.enter_context(patch("runtime_sync_workshop.tx_retention._assert_document_projected"))
        stack.enter_context(patch("runtime_sync_workshop.tx_documents.update_document"))
        stack.enter_context(patch("runtime_sync_workshop.tx_documents.assert_projected"))
        return stack

    def assert_history_roundtrip(self, before, after, strategy):
        records = list(history_spans(io.BytesIO(before), io.BytesIO(after), strategy=strategy))
        old_at = new_at = 0
        reconstructed = bytearray()
        for raw in records:
            row = decode_history_span(raw, hashlib.sha256(raw).hexdigest())
            a, b = row['before_offset'], row['after_offset']
            self.assertGreaterEqual(a, old_at)
            self.assertGreaterEqual(b, new_at)
            self.assertEqual(before[old_at:a], after[new_at:b], 'an omitted gap changed')
            self.assertEqual(before[a:a + row['before_size']], row['before'])
            self.assertEqual(after[b:b + row['after_size']], row['after'])
            reconstructed.extend(before[old_at:a])
            reconstructed.extend(row['after'])
            old_at, new_at = a + row['before_size'], b + row['after_size']
        self.assertEqual(before[old_at:], after[new_at:], 'an omitted tail changed')
        reconstructed.extend(before[old_at:])
        self.assertEqual(bytes(reconstructed), after)
        self.assertEqual(records, list(history_spans(io.BytesIO(before), io.BytesIO(after), strategy=strategy)))
        return records

    def test_public_information_reader_refuses_invalid_requests_before_authority_lookup(self):
        from runtime_sync_workshop.tx_retention import transaction_information_read
        for request in ({"path": "x", "evidence": "TX:work/x", "content_sha256": "0" * 64},
                        {"content_sha256": "0" * 64}, {"evidence": "TX:work/x"},
                        {"path": []}, {"offset": True}, {"offset": -1},
                        {"limit": 0}, {"limit": 65537}, {"owners_offset": 1},
                        {"owners_limit": 129}):
            with self.subTest(request=request), self.assertRaises(WorkshopError) as error:
                transaction_information_read(self.engine, "TXN_not_loaded", **request)
            self.assertEqual(error.exception.code, "TX_INFORMATION_REQUEST_INVALID")
        with self.assertRaises(WorkshopError) as error:
            transaction_information_read(self.engine, "TXN_not_loaded", limit=129)
        self.assertEqual(error.exception.code, "TX_INFORMATION_LIMIT")

    def freeze_information_proofs(self, tx, root, pairs):
        units = inventory(self.engine, tx, persist=False)["units"]
        proofs = [{"locator": locator, "content_sha256": digest,
                   "verification_kind": "EXISTENCE_AND_HASH_ONLY"} for locator, digest in pairs]
        state = json.loads((root / "state.json").read_bytes())
        state["recycling"] = {"status": "REVIEWED", "decisions": [
            {"unit_id": unit["unit_id"], "evidence_refs": [p["locator"] for p in proofs],
             "evidence_proofs": proofs} for unit in units]}
        (root / "state.json").write_text(json.dumps(state), encoding="utf-8")

    def test_information_evidence_uses_changed_unit_identity_without_full_source_copy(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, read_information_evidence, _object_path
        tx, root = self.make_tx("a", "ABORTED")
        before = b"A" * 300000 + b"old" + b"B" * 300000
        after = b"A" * 300000 + b"new" + b"B" * 300000
        (root / "baseline/code.py").write_bytes(before)
        (root / "work/code.py").write_bytes(after)
        old_sha, new_sha = hashlib.sha256(before).hexdigest(), hashlib.sha256(after).hexdigest()
        self.freeze_information_proofs(tx, root, [("TX:work/code.py", new_sha), ("TX:baseline/code.py", old_sha)])
        ref = information_snapshot(self.engine, tx)
        data = read_information_history(self.engine, ref, verify_records=True)
        self.assertEqual(data["coverage"]["evidence_payloads"], "declared_proofs_bound")
        self.assertEqual([row["binding"]["kind"] for row in data["evidence"]], ["unit_identity"] * 2)
        self.assertFalse(_object_path(self.engine.config.state_directory / "tx-vault", new_sha).exists())
        os.replace(root / "work", root / "moved-work")
        os.replace(root / "baseline", root / "moved-baseline")
        page = read_information_evidence(self.engine, ref, "TX:work/code.py", new_sha, span_limit=1)
        self.assertEqual(page["binding_kind"], "unit_identity")
        self.assertEqual(page["changed_bytes"]["header"]["after_sha256"], new_sha)
        self.assertIn("not historical full-file", page["claim_boundary"])

    def test_information_evidence_preserves_frozen_log_not_later_live_bytes(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, read_information_evidence, _store, vault_dir, _object_path
        tx, root = self.make_tx("a", "ABORTED")
        observed = b"NOT_RUN remains NOT_RUN; observed failure\n" * 2000
        log = root / "review/result.txt"
        log.write_bytes(observed)
        digest = hashlib.sha256(observed).hexdigest()
        _store(vault_dir(self.engine), log)
        self.freeze_information_proofs(tx, root, [("TX:review/result.txt", digest)])
        log.write_bytes(b"later unrelated PASS")
        ref = information_snapshot(self.engine, tx)
        data = read_information_history(self.engine, ref, verify_records=True)
        binding = data["evidence"][0]["binding"]
        self.assertEqual(binding["encoding"], "zlib")
        _object_path(vault_dir(self.engine), digest).unlink()
        log.unlink()
        page = read_information_evidence(self.engine, ref, "TX:review/result.txt", digest, byte_offset=7, byte_limit=53)
        self.assertEqual(base64.b64decode(page["observed_payload"]["payload"]), observed[7:60])
        self.assertEqual(page["observed_payload"]["next_offset"], 60)
        self.assertLess(binding["object"]["size"], len(observed))
        import copy
        from runtime_sync_workshop.tx_retention import _store_chunks, _history_json
        encoded = _object_path(vault_dir(self.engine), binding["object"]["sha256"]).read_bytes()
        for fault in ("trailing", "truncated", "overrun"):
            altered = copy.deepcopy(data)
            if fault == "overrun":
                altered["evidence"][0]["binding"]["raw_size"] = 0
            else:
                raw = encoded + b"trailing" if fault == "trailing" else encoded[:-1]
                altered["evidence"][0]["binding"]["object"] = _store_chunks(vault_dir(self.engine), (raw,))
            bad = _store_chunks(vault_dir(self.engine), (_history_json(altered),))
            with self.subTest(fault=fault), self.assertRaises(WorkshopError):
                read_information_history(self.engine, bad, verify_records=True)

    def test_information_evidence_missing_bytes_and_prose_are_not_invented(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, read_information_evidence
        tx, root = self.make_tx("a", "ABORTED")
        missing = hashlib.sha256(b"missing original evidence").hexdigest()
        self.freeze_information_proofs(tx, root, [("TX:review/missing.txt", missing)])
        state = json.loads((root / "state.json").read_bytes())
        state["transaction_notes"] = [{"evidence": "Some prose mentioning a possible file is not a typed frozen proof"}]
        (root / "state.json").write_text(json.dumps(state), encoding="utf-8")
        ref = information_snapshot(self.engine, tx)
        data = read_information_history(self.engine, ref, verify_records=True)
        self.assertEqual(data["coverage"]["evidence_payloads"], "declared_proofs_unresolved")
        self.assertEqual(data["evidence_issues"], ["untyped_transaction_note_evidence"])
        result = read_information_evidence(self.engine, ref, "TX:review/missing.txt", missing)
        self.assertEqual(result["unresolved_reason"], "missing_pinned_bytes")
        self.assertFalse(data["coverage"]["complete_history"])
        with self.assertRaises(WorkshopError):
            read_information_evidence(self.engine, ref, "TX:review/missing.txt", "0" * 64)

    def test_information_evidence_rejects_unsafe_locator_even_with_retained_hash(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, _store, vault_dir
        tx, root = self.make_tx("a", "ABORTED")
        retained = _store(vault_dir(self.engine), root / "work/code.py")
        for locator in ("TX:../secret", "TX:/state.json", "KAIROS:C:/secret", "OTHER:review/log"):
            self.freeze_information_proofs(tx, root, [(locator, retained["sha256"])])
            with self.subTest(locator=locator), self.assertRaises(WorkshopError):
                information_snapshot(self.engine, tx)

    def test_information_evidence_payload_corruption_and_forged_coverage_refuse(self):
        import copy
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, read_information_evidence, _store_chunks, _history_json, _object_path, vault_dir
        tx, root = self.make_tx("a", "ABORTED")
        payload = b"raw evidence\x00\xff"
        path = root / "review/log.bin";path.write_bytes(payload)
        digest = hashlib.sha256(payload).hexdigest()
        self.freeze_information_proofs(tx, root, [("TX:review/log.bin", digest)])
        ref = information_snapshot(self.engine, tx)
        data = read_information_history(self.engine, ref, verify_records=True)
        self.assertEqual(data["evidence"][0]["binding"]["encoding"], "raw")
        for fault in ("owner", "omission", "identity", "kind"):
            altered = copy.deepcopy(data)
            if fault == "owner": altered["evidence"][0]["owners"] = ["invented"]
            elif fault == "omission": altered["evidence"] = []
            elif fault == "identity": altered["evidence"][0]["proof"]["content_sha256"] = "0" * 64
            else: altered["evidence"][0]["binding"]["kind"] = "foreign"
            bad = _store_chunks(vault_dir(self.engine), (_history_json(altered),))
            with self.subTest(fault=fault), self.assertRaises(WorkshopError):
                read_information_history(self.engine, bad, verify_records=True)
        obj = data["evidence"][0]["binding"]["object"]
        _object_path(vault_dir(self.engine), obj["sha256"]).write_bytes(b"corrupt")
        with self.assertRaises(WorkshopError):
            read_information_evidence(self.engine, ref, "TX:review/log.bin", digest)
        for kwargs in ({"byte_limit": 65537}, {"span_limit": 129}, {"byte_offset": True}):
            with self.assertRaises(WorkshopError):
                read_information_evidence(self.engine, ref, "TX:review/log.bin", digest, **kwargs)

    def test_information_evidence_refuses_review_without_declared_proof_set(self):
        from runtime_sync_workshop.tx_retention import information_snapshot
        tx, root = self.make_tx("a", "ABORTED")
        state = json.loads((root / "state.json").read_bytes())
        state["recycling"] = {"status": "REVIEWED"}
        (root / "state.json").write_text(json.dumps(state), encoding="utf-8")
        with self.assertRaises(WorkshopError) as error:
            information_snapshot(self.engine, tx)
        self.assertEqual(error.exception.code, "TX_INFORMATION_EVIDENCE_INVALID")

    def test_information_v1_remains_readable_with_original_coverage(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, _store_chunks, _history_json, vault_dir, INFORMATION_SCHEMA
        tx, _ = self.make_tx("a", "ABORTED")
        data = read_information_history(self.engine, information_snapshot(self.engine, tx))
        data["schema"] = INFORMATION_SCHEMA
        data.pop("evidence");data.pop("evidence_issues")
        data["coverage"].pop("evidence_scope")
        data["coverage"]["evidence_payloads"] = "legacy_archive_dependent"
        legacy = _store_chunks(vault_dir(self.engine), (_history_json(data),))
        self.assertEqual(read_information_history(self.engine, legacy, verify_records=True), data)

    def test_information_snapshot_persists_deduplicated_exact_changes_without_old_trees(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, read_information_unit
        tx, root = self.make_tx("a", "ABORTED")
        before = b"A" * 300000 + b"old" + b"B" * 300000
        after = b"A" * 300000 + b"new" + b"B" * 300000
        for name in ("code.py", "same.bin"):
            (root / "baseline" / name).write_bytes(before)
            (root / "work" / name).write_bytes(after)
        ref = information_snapshot(self.engine, tx)
        data = read_information_history(self.engine, ref, verify_records=True)
        self.assertEqual(len(data["units"]), 2)
        self.assertEqual(len({row["record"]["sha256"] for row in data["units"]}), 1)
        self.assertLess(data["units"][0]["record"]["size"], 4096)
        self.assertFalse(data["coverage"]["complete_history"])
        self.assertFalse(data["coverage"]["retirement_authorized"])
        self.assertEqual(information_snapshot(self.engine, tx), ref)
        os.replace(root / "work", root / "moved-work")
        os.replace(root / "baseline", root / "moved-baseline")
        page = read_information_unit(self.engine, ref, "code.py", limit=1)
        self.assertEqual(page["header"]["before_sha256"], hashlib.sha256(before).hexdigest())
        decoded = decode_history_span(json.dumps(page["spans"][0], sort_keys=True, separators=(",", ":")).encode(),
                                      hashlib.sha256(json.dumps(page["spans"][0], sort_keys=True, separators=(",", ":")).encode()).hexdigest())
        self.assertIn(b"old", decoded["before"])
        self.assertIn(b"new", decoded["after"])
        self.assertFalse((root / "work").exists())

    def test_information_snapshot_noop_unknown_baseline_and_missing_work_are_explicit(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history
        tx, root = self.make_tx("a", "ABORTED")
        (root / "work/code.py").write_bytes((root / "baseline/code.py").read_bytes())
        ref = information_snapshot(self.engine, tx)
        first = set((self.engine.config.state_directory / "tx-vault/objects").rglob("*"))
        self.assertEqual(information_snapshot(self.engine, tx), ref)
        self.assertEqual(set((self.engine.config.state_directory / "tx-vault/objects").rglob("*")), first)
        self.assertEqual(read_information_history(self.engine, ref)["units"], [])
        (root / "work/new.bin").write_bytes(b"unknown preimage")
        data = read_information_history(self.engine, information_snapshot(self.engine, tx), verify_records=True)
        unit = data["units"][0]
        self.assertEqual(unit["unit"]["category"], "baseline_unknown")
        self.assertEqual(unit["header"]["before_status"], "unknown")
        self.assertIsNone(unit["header"]["before_size"])
        os.replace(root / "work", root / "moved-work")
        missing = read_information_history(self.engine, information_snapshot(self.engine, tx))
        self.assertEqual(missing["coverage"]["changed_units"], "unresolved_work_missing")
        self.assertIsNone(missing["inventory_sha256"])

    def test_information_snapshot_refuses_omitted_changed_bytes_and_source_drift(self):
        from runtime_sync_workshop.tx_retention import information_snapshot
        tx, root = self.make_tx("a", "ABORTED")
        with patch("runtime_sync_workshop.tx_retention.history_spans", return_value=iter(())):
            with self.assertRaises(WorkshopError) as error:
                information_snapshot(self.engine, tx)
        self.assertEqual(error.exception.code, "TX_INFORMATION_COVERAGE")
        from runtime_sync_workshop import tx_retention as retention
        original = retention._store_chunks
        def drift(vault, chunks):
            ref = original(vault, chunks)
            (root / "work/code.py").write_bytes(b"drift")
            return ref
        with patch.object(retention, "_store_chunks", side_effect=drift):
            with self.assertRaises(WorkshopError) as error:
                information_snapshot(self.engine, tx)
        self.assertEqual(error.exception.code, "TX_HISTORY_INPUT_CHANGED")

    def test_information_records_refuse_corruption_and_bound_unit_pages(self):
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, read_information_unit, _object_path
        tx, root = self.make_tx("a", "ABORTED")
        (root / "baseline/code.py").write_bytes(bytes(range(256)) * 90)
        (root / "work/code.py").write_bytes(bytes(reversed(range(256))) * 90)
        ref = information_snapshot(self.engine, tx)
        data = read_information_history(self.engine, ref)
        page = read_information_unit(self.engine, ref, "code.py", limit=1)
        self.assertEqual(len(page["spans"]), 1)
        self.assertEqual(page["next_offset"], 1)
        second = read_information_unit(self.engine, ref, "code.py", offset=1, limit=1)
        self.assertNotEqual(page["spans"], second["spans"])
        for options in ({"offset": -1}, {"limit": 0}, {"limit": 129}, {"offset": True}):
            with self.assertRaises(WorkshopError):
                read_information_unit(self.engine, ref, "code.py", **options)
        with self.assertRaises(WorkshopError):
            read_information_unit(self.engine, ref, "../code.py")
        blob = _object_path(self.engine.config.state_directory / "tx-vault", data["units"][0]["record"]["sha256"])
        blob.write_bytes(b"corrupt")
        with self.assertRaises(WorkshopError):
            read_information_history(self.engine, ref, verify_records=True)

    def test_information_manifest_refuses_foreign_schema_forged_units_and_unknown_size(self):
        import copy
        from runtime_sync_workshop.tx_retention import information_snapshot, read_information_history, _store_chunks, _history_json
        tx, _ = self.make_tx("a", "ABORTED")
        data = read_information_history(self.engine, information_snapshot(self.engine, tx))
        for fault in ("schema", "size", "unknown", "identity", "inventory", "permission"):
            altered = copy.deepcopy(data)
            if fault == "schema": altered["schema"] = "foreign/v1"
            elif fault == "size": altered["units"][0]["header"]["after_size"] = True
            elif fault == "unknown": altered["units"][0]["header"]["before_status"] = "unknown"
            elif fault == "identity": altered["units"][0]["unit"]["unit_id"] = "FILE_CHANGE_" + "0" * 32
            elif fault == "inventory": altered["inventory_sha256"] = None
            else: altered["coverage"]["retirement_authorized"] = True
            ref = _store_chunks(self.engine.config.state_directory / "tx-vault", (_history_json(altered),))
            with self.subTest(fault=fault), self.assertRaises(WorkshopError):
                read_information_history(self.engine, ref, verify_records=True)

    def test_full_archive_rejects_information_from_another_state_of_same_transaction(self):
        from runtime_sync_workshop.tx_retention import _store_chunks, _history_json, _verified_plan, read_information_history
        tx, root = self.make_tx("a", "ABORTED")
        archived = snapshot(self.engine, tx, include_entire_tx=True)
        vault = self.engine.config.state_directory / "tx-vault"
        manifest = json.loads(Path(archived["manifest"]).read_bytes())
        info = read_information_history(self.engine, manifest["information_history"])
        altered_state = json.loads((root / "state.json").read_bytes())
        altered_state["purpose"] = "Another historical purpose must not be bound to this exact snapshot"
        info["state_reference"] = _store_chunks(vault, (_history_json(altered_state),))
        manifest["information_history"] = _store_chunks(vault, (_history_json(info),))
        raw = _history_json(manifest)
        sha = hashlib.sha256(raw).hexdigest()
        path = vault / "manifests" / (tx + "-" + sha + ".json")
        path.write_bytes(raw)
        (root / "compaction-plan.json").write_text(json.dumps(
            {"transaction_id": tx, "manifest": str(path), "manifest_sha256": sha}), encoding="utf-8")
        with self.assertRaises(WorkshopError) as error:
            _verified_plan(self.engine, root, tx)
        self.assertEqual(error.exception.code, "TX_INFORMATION_INVALID")
        for reference in (None, [], {"sha256": "0" * 64, "size": True},
                          {"sha256": "0" * 64, "size": "1"}):
            with self.subTest(reference=reference), self.assertRaises(WorkshopError):
                read_information_history(self.engine, reference)

    def test_verified_candidate_refuses_corrupt_information_or_manifest_before_apply(self):
        from runtime_sync_workshop.tx_retention import read_information_history, _object_path
        for fault in ("information", "manifest"):
            with self.subTest(fault=fault):
                tx, _ = self.make_tx("a" if fault == "information" else "b", "SHADOW_VERIFIED", verified=True)
                archived = snapshot(self.engine, tx)
                assert_verified_snapshot(self.engine, tx)
                path = Path(archived["manifest"])
                if fault == "manifest":
                    path.write_bytes(path.read_bytes() + b" ")
                else:
                    manifest = json.loads(path.read_bytes())
                    info = read_information_history(self.engine, manifest["information_history"])
                    blob = _object_path(self.engine.config.state_directory / "tx-vault", info["units"][0]["record"]["sha256"])
                    blob.write_bytes(b"corrupt compact information")
                with self.assertRaises(WorkshopError):
                    assert_verified_snapshot(self.engine, tx)

    def test_information_staging_interruption_leaves_no_published_object_and_retry_is_exact(self):
        from runtime_sync_workshop.tx_retention import _store_chunks, _information_blob
        vault = self.engine.config.state_directory / "tx-vault"
        def interrupted():
            yield b"partial"
            raise RuntimeError("staging interruption")
        with self.assertRaises(RuntimeError):
            _store_chunks(vault, interrupted())
        self.assertEqual(list(vault.rglob("*")), [])
        ref = _store_chunks(vault, (b"complete", b" record"))
        self.assertEqual(_information_blob(self.engine, ref).read_bytes(), b"complete record")
        self.assertEqual(_store_chunks(vault, (b"complete record",)), ref)

    def test_archived_evidence_reads_only_selected_object_without_rehydration(self):
        from runtime_sync_workshop.tx_retention import archived_evidence, _sha256_file
        tx, root = self.make_tx("a", "ABORTED")
        self.compact_mocks()
        compact(self.engine, tx)
        self.assertFalse((root / "work").exists())
        with patch("runtime_sync_workshop.tx_retention._sha256_file", wraps=_sha256_file) as hashed:
            blob = archived_evidence(self.engine, tx, "work/code.py")
        self.assertEqual(blob.read_bytes(), b"value = a")
        self.assertEqual([call.args[0] for call in hashed.call_args_list], [blob])
        self.assertFalse((root / "work").exists())
        self.assertIsNone(archived_evidence(self.engine, tx, "work/missing.py"))
        for relative in ("../state.json", "/state.json", "C:/state.json", "work//code.py"):
            with self.subTest(relative=relative), self.assertRaises(WorkshopError):
                archived_evidence(self.engine, tx, relative)

    def test_archived_evidence_requires_commit_bound_state_and_exact_blob(self):
        from runtime_sync_workshop.tx_retention import archived_evidence
        for fault in ("commit", "state", "bytes", "missing"):
            with self.subTest(fault=fault):
                suffix = {"commit": "a", "state": "b", "bytes": "c", "missing": "d"}[fault]
                tx, root = self.make_tx(suffix, "ABORTED")
                self.compact_mocks()
                compact(self.engine, tx)
                blob = archived_evidence(self.engine, tx, "work/code.py")
                if fault == "commit":
                    (root / "compaction-committed.json").unlink()
                    self.assertIsNone(archived_evidence(self.engine, tx, "work/code.py"))
                    continue
                if fault == "state":
                    state = json.loads((root / "state.json").read_text(encoding="utf-8"))
                    state["compaction"]["manifest_sha256"] = "0" * 64
                    (root / "state.json").write_text(json.dumps(state), encoding="utf-8")
                elif fault == "bytes":
                    blob.write_bytes(b"tampered")
                else:
                    blob.unlink()
                with self.assertRaises(WorkshopError):
                    archived_evidence(self.engine, tx, "work/code.py")

    def test_history_exact_binary_unicode_newline_membership_and_page_edges(self):
        randomizer = random.Random(71)
        cases = [(b'', b''), (b'', b'added\x00\xff'), (b'deleted\x00', b''),
                 ('Gr\u00fc\u00dfe\r\n'.encode(), 'Gr\u00fc\u00dfe\n'.encode())]
        for size in (1, 31, 32, 4095, 4096, 4097, 8192, 131073):
            raw = randomizer.randbytes(size)
            cases.extend([(raw, raw), (raw, b'X' + raw[1:]), (raw, raw[:-1]),
                          (raw, raw[:size // 2] + b'\x00INSERT\xff' + raw[size // 2:]),
                          (raw, b'X' + raw[1:-1] + b'Y')])
        for a, b in cases:
            for strategy in ('span', 'pages', 'resync'):
                with self.subTest(size=len(a), after=len(b), strategy=strategy):
                    self.assert_history_roundtrip(a, b, strategy)

    def test_history_tiny_edits_bound_retained_bytes_and_noop_has_no_spans(self):
        raw = random.Random(123).randbytes(1024 * 1024)
        for strategy in ('span', 'pages', 'resync'):
            self.assertEqual(list(history_spans(io.BytesIO(raw), io.BytesIO(raw), strategy=strategy)), [])
        changed = b'X' + raw[1:-1] + b'Y'
        pages = self.assert_history_roundtrip(raw, changed, 'pages')
        self.assertLess(sum(map(len, pages)), 1500)
        inserted = raw[:500000] + b'insert' + raw[500000:]
        span = self.assert_history_roundtrip(raw, inserted, 'span')
        self.assertLess(sum(map(len, span)), 1000)
        separated = raw[:10000] + b'first insertion' + raw[10000:900000] + b'second insertion' + raw[900000:]
        resynced = self.assert_history_roundtrip(raw, separated, 'resync')
        self.assertLess(sum(map(len, resynced)), 3000)

    def test_history_reader_rejects_corruption_truncation_schema_and_bombs(self):
        raw = next(history_spans(io.BytesIO(b'before'), io.BytesIO(b'after'), strategy='span'))
        digest = hashlib.sha256(raw).hexdigest()
        for bad in (raw[:-1], raw + b' ', raw.replace(b'before_offset', b'wrong_offset')):
            with self.assertRaises(WorkshopError):
                decode_history_span(bad, digest)
        row = json.loads(raw)
        mutations = [dict(schema='wrong'), dict(before_offset=True), dict(after_offset=-1),
                     dict(before_size=4097), dict(encoding='unknown'), dict(payload='!'),
                     dict(before_size=1, after_size=1, encoding='zlib-base64',
                          payload=base64.b64encode(zlib.compress(b'A' * 1000000)).decode()),
                     dict(encoding='zlib-base64', payload=base64.b64encode(zlib.compress(b'beforeafter') + b'trailing').decode())]
        for mutation in mutations:
            bad = json.dumps({**row, **mutation}, sort_keys=True, separators=(',', ':')).encode()
            with self.subTest(mutation=list(mutation)), self.assertRaises(WorkshopError):
                decode_history_span(bad, hashlib.sha256(bad).hexdigest())

    def test_history_codec_bounds_each_stream_read(self):
        class Bounded(io.BytesIO):
            def read(self, size=-1):
                self_test.assertTrue(0 <= size <= 65536)
                return super().read(size)
        self_test = self
        a = random.Random(19).randbytes(200000)
        b = a[:190000] + b'insert' + a[190000:]
        for strategy in ('span', 'pages', 'resync'):
            records = history_spans(Bounded(a), Bounded(b), strategy=strategy)
            for raw in records:
                row = decode_history_span(raw, hashlib.sha256(raw).hexdigest())
                self.assertLessEqual(max(row['before_size'], row['after_size']), 4096)

    def test_history_mixed_edits_preserve_every_changed_byte(self):
        rng = random.Random(83)
        for case in range(20):
            a = rng.randbytes(131073) if case % 2 else b'repeated\x00\xff' * 14000
            b = a
            for _ in range(5):
                position = rng.randrange(len(b) + 1)
                remove = rng.randrange(min(9000, len(b) - position) + 1)
                b = b[:position] + rng.randbytes(rng.randrange(9000)) + b[position + remove:]
            for strategy in ('span', 'pages', 'resync'):
                with self.subTest(case=case, strategy=strategy):
                    self.assert_history_roundtrip(a, b, strategy)

    def test_history_resync_refuses_midscan_truncation(self):
        class Truncated(io.BytesIO):
            reads = 0
            def read(self, size=-1):
                self.reads += 1
                if self.reads == 2:
                    self.truncate(0)
                return super().read(size)
        with self.assertRaises(WorkshopError) as caught:
            list(history_spans(Truncated(b'before'), io.BytesIO(b'after'), strategy='resync'))
        self.assertEqual(caught.exception.code, 'TX_HISTORY_INPUT_CHANGED')

    def test_history_preview_replay_is_readonly_and_unknown_baseline_stays_unknown(self):
        tx, root = self.make_tx('a', 'ABORTED')
        def tree():
            return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in self.root.rglob('*') if p.is_file()}
        initial = tree()
        preview = history_change_preview(self.engine, tx, 'code.py')
        self.assertEqual(preview, history_change_preview(self.engine, tx, 'code.py'))
        self.assertEqual(tree(), initial)
        self.assertTrue(preview['decoded_spans_verified'])
        self.assertFalse(preview['complete_history'])
        self.assertFalse(preview['retirement_authorized'])
        (root / 'baseline/code.py').unlink()
        unknown = history_change_preview(self.engine, tx, 'code.py')
        self.assertEqual(unknown['before_status'], 'unknown')
        self.assertIsNone(unknown['before_size'])
        self.assertEqual(unknown['unit']['category'], 'baseline_unknown')
        for name in ('../state.json', 'missing.py', str(root / 'work/code.py')):
            with self.assertRaises(WorkshopError):
                history_change_preview(self.engine, tx, name)

    def test_history_preview_framework_machine_alias_and_deleted_unit(self):
        tx, root = self.framework_tx()
        result = history_change_preview(self.engine, tx, 'machine/workshop.config.json')
        self.assertEqual(result['before_status'], 'present')
        self.assertEqual(result['before_size'], (root / 'baseline/framework-machine/workshop.config.json').stat().st_size)
        result = history_change_preview(self.engine, tx, 'framework/docs/retired.md')
        self.assertEqual(result['after_status'], 'absent')
        self.assertEqual(result['representations']['span']['retained_payload_bytes'], len(b'historical'))

    def test_history_preview_refuses_changed_input_and_never_accepts_as_full_archive(self):
        tx, root = self.make_tx('a', 'ABORTED')
        original = history_spans
        def mutate(*args, **kwargs):
            yield from original(*args, **kwargs)
            (root / 'work/code.py').write_bytes(b'substituted')
        with patch('runtime_sync_workshop.tx_retention.history_spans', side_effect=mutate):
            with self.assertRaises(WorkshopError) as caught:
                history_change_preview(self.engine, tx, 'code.py')
        self.assertEqual(caught.exception.code, 'TX_HISTORY_INPUT_CHANGED')
        manifest = self.engine.config.state_directory / 'tx-vault/manifests/fake.json'
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps(dict(schema='werkfaden-history-change-preview/v1',
                                            transaction_id=tx, complete=True, files={})))
        dest = self.root / 'must-not-exist'
        with self.assertRaises(WorkshopError) as caught:
            rehydrate(self.engine, tx, manifest, dest)
        self.assertEqual(caught.exception.code, 'TX_ARCHIVE_MANIFEST_INVALID')
        self.assertFalse(dest.exists())

    def test_history_preview_public_engine_cli_restart_preserves_native_state(self):
        from contextlib import redirect_stdout
        from runtime_sync_workshop.cli import main
        from runtime_sync_workshop.engine import WorkshopEngine
        fixture = self.storage_engine()
        checkout = fixture.checkout()
        tx = checkout['transaction_id']
        root = Path(checkout['work_directory']).parent
        before = {p: p.read_bytes() for p in (fixture.engine.lease_path, fixture.engine.seal_path,
                                             root / 'state.json', fixture.project / 'app.py')}
        api = fixture.engine.preview_history_change(tx, 'app.py')
        restarted = WorkshopEngine(fixture.engine.config.config_path)
        self.assertEqual(api, restarted.preview_history_change(tx, 'app.py'))
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            status = main(['--config', str(fixture.engine.config.config_path),
                           'tx-history-preview', tx, '--path', 'app.py'])
        self.assertEqual(status, 0, stdout.getvalue())
        self.assertEqual(api, json.loads(stdout.getvalue()))
        self.assertEqual(before, {p: p.read_bytes() for p in before})
        self.assertFalse((fixture.engine.config.state_directory / 'tx-vault').exists())

    def framework_tx(self, suffix="f"):
        import hashlib
        from runtime_sync_workshop.corpus import FRAMEWORK_PROJECTION_SCHEMA
        txid, root = self.make_tx(suffix, "POSTCHECK_VERIFIED", verified=True)
        rows = []
        for name, raw in {"docs/kept.md": b"kept", "docs/changed.md": b"before",
                          "docs/retired.md": b"historical"}.items():
            path = root / "baseline/framework" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
            rows.append(dict(path=name, size=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
        for name, raw in {"docs/kept.md": b"kept", "docs/changed.md": b"after",
                          "docs/new.md": b"new"}.items():
            path = root / "work/framework" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        old = root / "baseline/framework-machine/workshop.config.json"
        old.parent.mkdir(parents=True)
        old.write_bytes(b'{"framework_documents":null}')
        current = root / "work/machine/workshop.config.json"
        current.parent.mkdir(parents=True)
        current.write_bytes(b'{"framework_documents":{"namespace":"KAIROS_FRAMEWORK"}}')
        manifest = root / "baseline/manifest.json"
        manifest.write_bytes(b"{}\n")
        scope = dict(schema=FRAMEWORK_PROJECTION_SCHEMA, baseline_product=rows,
                     baseline_machine={"workshop.config.json": hashlib.sha256(old.read_bytes()).hexdigest()},
                     baseline_manifest_sha256=hashlib.sha256(manifest.read_bytes()).hexdigest())
        path = root / "review/framework_scope.json"
        path.write_text(json.dumps(scope), encoding="utf-8")
        state = json.loads((root / "state.json").read_text(encoding="utf-8"))
        state["framework_projection"] = dict(schema=FRAMEWORK_PROJECTION_SCHEMA,
                                             scope_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        (root / "state.json").write_text(json.dumps(state), encoding="utf-8")
        return txid, root

    def test_framework_prepare_retry_accepts_only_the_exact_selected_native_overlay(self):
        import copy
        import hashlib
        from contextlib import ExitStack
        from runtime_sync_workshop import corpus

        for selected_as in ("sources", "dependent_tests"):
            with self.subTest(selected_as=selected_as):
                root = self.root / selected_as
                live = root / "live"
                work = root / "work/framework"
                (root / "review").mkdir(parents=True)
                live.mkdir()
                work.mkdir(parents=True)
                (live / "code.py").write_bytes(b"old")
                (work / "code.py").write_bytes(b"old")
                (root / "work/code.py").write_bytes(b"native candidate")
                original = [dict(path="code.py", size=3, sha256=hashlib.sha256(b"old").hexdigest())]
                config = SimpleNamespace(codebase_root=live)
                pristine = dict(transaction_id="TXN_retry", framework_projection=dict(overlay_sources={}),
                                sources=[], dependent_tests=[])
                pristine[selected_as] = ["code.py"]
                review = root / "review/framework_review.json"
                review.write_text("{}", encoding="utf-8")

                def inspect_product(config, path, kind):
                    raw = (path / "code.py").read_bytes()
                    return [dict(path="code.py", size=len(raw), sha256=hashlib.sha256(raw).hexdigest())]

                with ExitStack() as stack:
                    stack.enter_context(patch.object(corpus, "_framework_scope", return_value=dict(baseline_product=original)))
                    stack.enter_context(patch.object(corpus, "_framework_inspect", side_effect=inspect_product))
                    builder = stack.enter_context(patch.object(corpus.subprocess, "run", side_effect=RuntimeError("builder-boundary")))
                    with self.assertRaises(WorkshopError) as refused:
                        corpus.framework_projection_prepare(config, root, copy.deepcopy(pristine))
                    self.assertEqual(refused.exception.code, "FRAMEWORK_REVIEW_REQUIRED")
                    builder.assert_not_called()
                    self.assertEqual((live / "code.py").read_bytes(), b"old")
                    self.assertEqual((work / "code.py").read_bytes(), b"native candidate")
                    review.write_text(json.dumps(dict(schema=corpus.FRAMEWORK_PROJECTION_SCHEMA,
                        transaction_id="TXN_retry", reviewer="test", entries=[],
                        reason="No framework Markdown changed in this exact selected-source retry regression.")), encoding="utf-8")
                    # Fresh state on each invocation models the failed outer save.
                    for attempt in range(2):
                        with self.assertRaisesRegex(RuntimeError, "builder-boundary"):
                            corpus.framework_projection_prepare(config, root, copy.deepcopy(pristine))
                    self.assertEqual(builder.call_count, 2)
                    self.assertEqual((work / "code.py").read_bytes(), b"native candidate")
                    # Neither foreign bytes nor a now-unselected native copy may pass.
                    for raw, state in [(b"foreign", copy.deepcopy(pristine)),
                                       (b"native candidate", dict(pristine, sources=[], dependent_tests=[]))]:
                        (work / "code.py").write_bytes(raw)
                        with self.assertRaises(WorkshopError) as refused:
                            corpus.framework_projection_prepare(config, root, state)
                        self.assertEqual(refused.exception.code, "FRAMEWORK_SOURCE_SCOPE_INVALID")
                    self.assertEqual(builder.call_count, 2)
                    self.assertEqual((live / "code.py").read_bytes(), b"old")

    def test_framework_inventory_includes_deleted_members_and_exact_machine_preimage(self):
        import hashlib
        txid, root = self.framework_tx()
        result = inventory(self.engine, txid, persist=False)
        rows = {row["path"]: row for row in result["units"]}
        self.assertEqual(set(rows), {"code.py", "framework/docs/changed.md", "framework/docs/retired.md",
                                    "framework/docs/new.md", "machine/workshop.config.json"})
        retired = rows["framework/docs/retired.md"]
        self.assertEqual(retired["category"], "deleted")
        self.assertEqual(retired["baseline_sha256"], hashlib.sha256(b"historical").hexdigest())
        self.assertIsNone(retired["candidate_sha256"])
        machine = rows["machine/workshop.config.json"]
        self.assertEqual(machine["category"], "modified")
        self.assertEqual(machine["baseline_sha256"], hashlib.sha256(
            (root / "baseline/framework-machine/workshop.config.json").read_bytes()).hexdigest())
        self.assertEqual(rows["framework/docs/new.md"]["category"], "baseline_unknown")
        self.assertEqual(result["inventory_sha256"], inventory(self.engine, txid, persist=False)["inventory_sha256"])

    def test_framework_inventory_does_not_invent_deletion_of_unchanged_machine_authority(self):
        txid, root = self.framework_tx()
        (root / "work/machine/workshop.config.json").unlink()
        result = inventory(self.engine, txid, persist=False)
        self.assertNotIn("machine/workshop.config.json", {row["path"] for row in result["units"]})

    def test_framework_inventory_refuses_missing_changed_or_extra_frozen_baseline(self):
        for suffix, operation in [("a", "missing"), ("b", "changed"), ("c", "extra")]:
            with self.subTest(operation=operation):
                txid, root = self.framework_tx(suffix)
                path = root / "baseline/framework/docs/retired.md"
                if operation == "missing":
                    path.unlink()
                elif operation == "changed":
                    path.write_bytes(b"foreign historical bytes")
                else:
                    (path.parent / "unknown.md").write_bytes(b"not frozen")
                with self.assertRaises(WorkshopError) as caught:
                    inventory(self.engine, txid, persist=False)
                self.assertEqual(caught.exception.code, "FRAMEWORK_RECYCLING_BASELINE_DRIFT")

    def test_framework_inventory_refuses_missing_changed_or_conflicting_machine_preimage(self):
        for suffix, operation in [("a", "missing"), ("b", "changed"), ("c", "conflict")]:
            with self.subTest(operation=operation):
                txid, root = self.framework_tx(suffix)
                path = root / "baseline/framework-machine/workshop.config.json"
                if operation == "missing":
                    path.unlink()
                elif operation == "changed":
                    path.write_bytes(b"foreign config")
                else:
                    path = root / "baseline/machine/workshop.config.json"
                    path.parent.mkdir()
                    path.write_bytes(b"conflicting owner")
                with self.assertRaises(WorkshopError) as caught:
                    inventory(self.engine, txid, persist=False)
                self.assertEqual(caught.exception.code, "FRAMEWORK_RECYCLING_BASELINE_DRIFT")

    def test_framework_inventory_requires_unchanged_frozen_scope_and_manifest(self):
        for suffix, relative in [("a", "review/framework_scope.json"), ("b", "baseline/manifest.json")]:
            with self.subTest(relative=relative):
                txid, root = self.framework_tx(suffix)
                path = root / relative
                path.write_bytes(path.read_bytes() + b" ")
                with self.assertRaises(WorkshopError) as caught:
                    inventory(self.engine, txid, persist=False)
                self.assertEqual(caught.exception.code, "FRAMEWORK_SCOPE_CHANGED")

    def test_legacy_inventory_keeps_unknown_preimages_without_inventing_framework_authority(self):
        txid, root = self.framework_tx()
        state = json.loads((root / "state.json").read_text(encoding="utf-8"))
        state.pop("framework_projection")
        (root / "state.json").write_text(json.dumps(state), encoding="utf-8")
        rows = {row["path"]: row for row in inventory(self.engine, txid, persist=False)["units"]}
        self.assertNotIn("framework/docs/retired.md", rows)
        self.assertEqual(rows["machine/workshop.config.json"]["category"], "baseline_unknown")

    def _junction(self, link, target):
        if sys.platform != "win32":
            self.skipTest("a real Windows junction is required")
        try:
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        except (AttributeError, OSError) as exc:
            self.skipTest(f"Windows junction creation unavailable: {exc}")
        self.assertEqual(link.lstat().st_reparse_tag, stat.IO_REPARSE_TAG_MOUNT_POINT)
        self.assertEqual(link.resolve(), target.resolve())

        def remove_link():
            self.assertEqual(link.lstat().st_reparse_tag, stat.IO_REPARSE_TAG_MOUNT_POINT)
            self.assertEqual(link.resolve(), target.resolve())
            self.assertTrue(link.parent.resolve().is_relative_to(self.root.resolve()))
            self.assertTrue(target.resolve().is_relative_to(self.root.resolve()))
            link.rmdir()

        self.addCleanup(remove_link)
        return link

    def test_windows_junction_descendant_root_and_ancestor_are_rejected(self):
        from runtime_sync_workshop.tx_retention import _safe_files
        from runtime_sync_workshop.tx_recycling import _files
        root = self.root / "source-tree"
        root.mkdir()
        canary = self.root / "canary"
        (canary / "nested").mkdir(parents=True)
        (canary / "nested" / "proof.txt").write_text("keep canary", encoding="utf-8")
        link = self._junction(root / "portal", canary)
        for target in (root, link, link / "nested"):
            with self.subTest(target=target):
                with self.assertRaises(WorkshopError) as caught:
                    list(_safe_files(target))
                self.assertEqual(caught.exception.code, "PATH_LINK_UNSAFE")
        with self.assertRaises(WorkshopError) as caught:
            _files(link)
        self.assertEqual(caught.exception.code, "PATH_LINK_UNSAFE")
        self.assertEqual((canary / "nested" / "proof.txt").read_text(encoding="utf-8"), "keep canary")

    def test_windows_junction_snapshot_refuses_before_storing_any_file(self):
        txid, root = self.make_tx("a", "ABORTED")
        canary = self.root / "outside"
        canary.mkdir()
        (canary / "proof.txt").write_text("keep canary", encoding="utf-8")
        self._junction(root / "work" / "portal", canary)
        with patch("runtime_sync_workshop.tx_retention._store", side_effect=AssertionError("archive read before path validation")) as store:
            with self.assertRaises(WorkshopError) as caught:
                snapshot(self.engine, txid, include_entire_tx=True)
        self.assertEqual(caught.exception.code, "PATH_LINK_UNSAFE")
        store.assert_not_called()
        self.assertTrue((root / "work" / "code.py").is_file())
        self.assertEqual((canary / "proof.txt").read_text(encoding="utf-8"), "keep canary")

    def test_windows_junction_staging_is_refused_before_move_or_delete(self):
        from runtime_sync_workshop.tx_retention import _resume_compaction_locked
        txid, root = self.make_tx("b", "ABORTED")
        canary = self.root / "outside"
        canary.mkdir()
        (canary / "proof.txt").write_text("keep canary", encoding="utf-8")
        self._junction(root / ".reclaim", canary)
        plan = {"manifest_sha256": "test", "reclaimed_worktree_bytes": 0}
        with patch("runtime_sync_workshop.tx_retention._verified_plan", return_value=(plan, self.root / "manifest")), \
             patch("runtime_sync_workshop.tx_retention.os.replace") as move, \
             patch("runtime_sync_workshop.tx_retention.shutil.rmtree") as remove:
            with self.assertRaises(WorkshopError) as caught:
                _resume_compaction_locked(self.engine, txid)
        self.assertEqual(caught.exception.code, "PATH_LINK_UNSAFE")
        move.assert_not_called()
        remove.assert_not_called()
        self.assertTrue((root / "work" / "code.py").is_file())
        self.assertEqual((canary / "proof.txt").read_text(encoding="utf-8"), "keep canary")

    def test_windows_junction_transaction_alias_is_rejected_by_pool_and_recovery(self):
        from runtime_sync_workshop.tx_retention import materialized_worktrees
        txid, root = self.make_tx("d", "ABORTED")
        alias_id = "TXN_" + "e" * 24
        self._junction(self.engine.config.transaction_directory / alias_id, root)
        operations = (
            lambda: materialized_worktrees(self.engine),
            lambda: recover_interrupted_compactions(self.engine),
            lambda: storage_inventory(self.engine),
            lambda: snapshot(self.engine, alias_id, include_entire_tx=True),
        )
        for operation in operations:
            with self.subTest(operation=operation):
                with self.assertRaises(WorkshopError) as caught:
                    operation()
                self.assertEqual(caught.exception.code, "PATH_LINK_UNSAFE")
        self.assertTrue((root / "work" / "code.py").is_file())

    def test_windows_junction_recycling_receipt_root_is_rejected(self):
        txid, root = self.make_tx("f", "ABORTED")
        canary = self.root / "outside-receipts"
        canary.mkdir()
        (canary / "proof.txt").write_text("keep canary", encoding="utf-8")
        self.engine.config.state_directory.mkdir(parents=True, exist_ok=True)
        self._junction(self.engine.config.state_directory / "tx-recycling", canary)
        with self.assertRaises(WorkshopError) as caught:
            inventory(self.engine, txid, persist=True)
        self.assertEqual(caught.exception.code, "PATH_LINK_UNSAFE")
        self.assertFalse((canary / "inventories").exists())
        self.assertEqual((canary / "proof.txt").read_text(encoding="utf-8"), "keep canary")
        self.assertTrue((root / "work" / "code.py").is_file())

    def test_windows_junction_restore_destination_ancestor_is_rejected(self):
        txid, root = self.make_tx("c", "ABORTED")
        archived = snapshot(self.engine, txid, include_entire_tx=True)
        canary = self.root / "outside"
        canary.mkdir()
        (canary / "proof.txt").write_text("keep canary", encoding="utf-8")
        link = self._junction(self.root / "restore-link", canary)
        with self.assertRaises(WorkshopError) as caught:
            rehydrate(self.engine, txid, Path(archived["manifest"]), link / "restored")
        self.assertEqual(caught.exception.code, "PATH_LINK_UNSAFE")
        self.assertFalse((canary / "restored").exists())
        self.assertEqual((canary / "proof.txt").read_text(encoding="utf-8"), "keep canary")

    def storage_file(self, relative, data):
        for name in ("state_directory", "codebase_root", "kairos_harness", "machine_root",
                     "blueprint_root", "managed_blueprint_root"):
            getattr(self.engine.config, name).mkdir(parents=True, exist_ok=True)
        self.engine.config.kairos_database.parent.mkdir(parents=True, exist_ok=True)
        if not self.engine.config.kairos_database.exists():
            self.engine.config.kairos_database.write_bytes(b"")
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_storage_counts_both_object_stores_in_disjoint_fixture(self):
        self.storage_file("state/objects/aa/state", b"1234567890123")
        self.storage_file("state/tx-vault/objects/bb/vault", b"12345")
        self.storage_file("transactions/TXN_fixture/work/source", b"123")
        self.engine.config.kairos_database.write_bytes(b"12")
        result = storage_inventory(self.engine)
        self.assertTrue(result["complete"], result["issues"])
        self.assertEqual(result["totals"]["measured_total_bytes"], 23)
        self.assertEqual(result["totals"]["state_object_bytes"], 13)
        self.assertEqual(result["unique_file_logical_bytes"], 23)
        self.assertEqual(result["hardlink_aliases"], 0)
        self.assertIsNone(result["over_budget"])

    def test_storage_overlapping_roots_count_paths_once_and_all_classes(self):
        self.engine.config.codebase_root = self.root
        self.engine.config.runtime_root = self.root
        self.engine.config.include_roots = (self.root / "state",)
        samples = {"state/objects/one": 3, "state/tx-vault/objects/two": 5,
                   "state/tx-vault/manifests/manifest": 7, "state/mirrors/index": 11,
                   "transactions/TXN_a/.reclaim/work/data": 13, "transactions/TXN_a/work/build/result": 17,
                   "workspace/backups/backup": 19, "workspace/archive/report.md": 23,
                   "workspace/reports/current.md": 29, "workspace/.kairos/kairos.db-wal": 31,
                   "workspace/.kairos/kairos.db-shm": 37, "state/receipts/native": 41,
                   "machine/authority": 43, "codebase/test-output": 47}
        for name, size in samples.items():
            self.storage_file(name, b"x" * size)
        result = storage_inventory(self.engine)
        self.assertTrue(result["complete"], result["issues"])
        self.assertEqual(result["totals"]["measured_total_bytes"], sum(samples.values()))
        self.assertEqual(sum(v for k, v in result["totals"].items() if k != "measured_total_bytes"), sum(samples.values()))
        self.assertEqual(result["totals"]["sqlite_bytes"], 68)
        self.assertEqual(result["totals"]["reclaim_bytes"], 13)
        self.assertEqual(result["totals"]["mirror_bytes"], 11)

    def test_storage_hardlink_identity_is_not_content_equality(self):
        first = self.storage_file("state/objects/a", b"same bytes")
        second = self.root / "state/tx-vault/objects/b"
        second.parent.mkdir(parents=True)
        os.link(first, second)
        self.storage_file("state/tx-vault/objects/independent", b"same bytes")
        result = storage_inventory(self.engine)
        self.assertTrue(result["complete"], result["issues"])
        self.assertEqual(result["observed_logical_bytes"], 30)
        self.assertEqual(result["unique_file_logical_bytes"], 20)
        self.assertEqual(result["hardlink_aliases"], 1)
        self.assertEqual(result["cross_class_hardlink_aliases"], 1)

    def test_storage_external_root_is_explicit_and_missing_is_not_zero(self):
        self.storage_file("external/build/result", b"abcd")
        self.engine.config.raw["storage_external_roots"] = ["../external"]
        result = storage_inventory(self.engine)
        self.assertTrue(result["complete"], result["issues"])
        self.assertEqual(result["totals"]["storage_external_roots[0]_bytes"], 4)
        self.engine.config.raw["storage_external_roots"].append("../missing-output")
        result = storage_inventory(self.engine)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["totals"]["measured_total_bytes"])
        self.assertTrue(any(row["code"] == "ROOT_MISSING" for row in result["issues"]))
        self.engine.config.raw["tx_total_storage_budget_bytes"] = 10**9
        with self.assertRaises(WorkshopError) as caught:
            enforce_pool_limit(self.engine)
        self.assertEqual(caught.exception.code, "TX_STORAGE_INVENTORY_INCOMPLETE")

    def test_storage_unreadable_subtree_is_reported_and_blocks_admission(self):
        unreadable = self.root / "state" / "objects"
        self.storage_file("state/objects/canary", b"retained")
        original = Path.iterdir
        def denied(path):
            if path == unreadable:
                raise PermissionError("fixture denied")
            return original(path)
        self.engine.config.raw["tx_total_storage_budget_bytes"] = 10**9
        with patch.object(Path, "iterdir", denied):
            result = storage_inventory(self.engine)
            self.assertFalse(result["complete"])
            self.assertTrue(any(row["code"] == "PATH_UNAVAILABLE" for row in result["issues"]))
            with self.assertRaises(WorkshopError) as caught:
                enforce_pool_limit(self.engine)
            self.assertEqual(caught.exception.code, "TX_STORAGE_INVENTORY_INCOMPLETE")
        self.assertTrue(unreadable.is_dir())

    def test_storage_mutation_between_passes_is_not_stable_evidence(self):
        from runtime_sync_workshop import tx_retention
        path = self.storage_file("state/objects/changing", b"one")
        original = tx_retention._storage_scan
        calls = []
        def scan(roots):
            result = original(roots)
            calls.append(result)
            if len(calls) == 1:
                path.write_bytes(b"changed")
            return result
        with patch.object(tx_retention, "_storage_scan", scan):
            result = storage_inventory(self.engine)
        self.assertFalse(result["stable"])
        self.assertFalse(result["complete"])
        self.assertIsNone(result["allocated_file_bytes"])

    def test_storage_allocation_failure_is_unknown_not_logical_fallback(self):
        self.storage_file("state/objects/file", b"x" * 8192)
        with patch("runtime_sync_workshop.tx_retention._storage_allocation", side_effect=OSError("unsupported")):
            result = storage_inventory(self.engine)
        self.assertFalse(result["complete"])
        self.assertEqual(result["observed_logical_bytes"], 8192)
        self.assertIsNone(result["allocated_file_bytes"])

    def test_storage_sparse_allocation_is_distinct_from_logical_bytes(self):
        path = self.storage_file("state/objects/sparse", b"")
        if os.name == "nt":
            import ctypes
            import msvcrt
            from ctypes import wintypes
            call = ctypes.WinDLL("kernel32", use_last_error=True).DeviceIoControl
            call.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                             ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
            call.restype = wintypes.BOOL
            with path.open("r+b") as stream:
                returned = wintypes.DWORD()
                if not call(msvcrt.get_osfhandle(stream.fileno()), 0x900c4, None, 0,
                            None, 0, ctypes.byref(returned), None):
                    self.fail(str(ctypes.WinError(ctypes.get_last_error())))
        with path.open("r+b") as stream:
            stream.seek(8 * 1024 * 1024)
            stream.write(b"x")
        result = storage_inventory(self.engine)
        self.assertTrue(result["complete"], result["issues"])
        self.assertEqual(result["unique_file_logical_bytes"], 8 * 1024 * 1024 + 1)
        self.assertLess(result["allocated_file_bytes"], result["unique_file_logical_bytes"])

    def test_storage_invalid_configuration_is_refused(self):
        for value in (None, True, False, 0, -1, 1.5, "100", [], {}):
            self.engine.config.raw["tx_total_storage_budget_bytes"] = value
            with self.assertRaises(WorkshopError) as caught:
                storage_inventory(self.engine)
            self.assertEqual(caught.exception.code, "TX_STORAGE_BUDGET_INVALID")
        self.engine.config.raw.pop("tx_total_storage_budget_bytes")
        self.engine.config.raw["storage_external_roots"] = "../external"
        with self.assertRaises(WorkshopError) as caught:
            storage_inventory(self.engine)
        self.assertEqual(caught.exception.code, "TX_STORAGE_ROOTS_INVALID")

    @unittest.skipUnless(os.name == "nt", "requires Windows native compression")
    def test_storage_compressed_file_uses_actual_allocation(self):
        import ctypes
        import msvcrt
        from ctypes import wintypes
        path = self.storage_file("state/objects/compressed", b"repeated bytes\n" * 65536)
        call = ctypes.WinDLL("kernel32", use_last_error=True).DeviceIoControl
        call.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
        call.restype = wintypes.BOOL
        with path.open("r+b") as stream:
            mode, returned = wintypes.WORD(2), wintypes.DWORD()
            if not call(msvcrt.get_osfhandle(stream.fileno()), 0x9c040, ctypes.byref(mode),
                        ctypes.sizeof(mode), None, 0, ctypes.byref(returned), None):
                self.fail(str(ctypes.WinError(ctypes.get_last_error())))
        self.assertTrue(path.stat().st_file_attributes & 0x800)
        result = storage_inventory(self.engine)
        self.assertTrue(result["complete"], result["issues"])
        self.assertLess(result["allocated_file_bytes"], result["unique_file_logical_bytes"])

    def test_storage_real_engine_refuses_growth_but_allows_audit_and_abort(self):
        from workshop.tests.test_context_transactions import ContextTransactionTests
        fixture = ContextTransactionTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.engine.config.raw.update(tx_retention_required=True, transaction_documents_required=True)
        tx = fixture.checkout()["transaction_id"]
        fixture.engine.config.raw["tx_total_storage_budget_bytes"] = 1
        result = fixture.engine.transaction_storage_audit()
        self.assertTrue(result["complete"], result["issues"])
        self.assertTrue(result["over_budget"])
        fixture.engine.abort(tx)
        self.assertEqual(fixture.engine._load_transaction(tx)[1]["state"], "ABORTED")
        before = sorted(path.name for path in fixture.engine.config.transaction_directory.iterdir())
        with self.assertRaises(WorkshopError) as caught:
            fixture.checkout()
        self.assertEqual(caught.exception.code, "TX_STORAGE_BUDGET_EXCEEDED")
        self.assertEqual(before, sorted(path.name for path in fixture.engine.config.transaction_directory.iterdir()))
        self.assertFalse(fixture.engine.lease_path.exists())


    def storage_engine(self):
        from workshop.tests.test_context_transactions import ContextTransactionTests
        fixture = ContextTransactionTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        return fixture

    def assert_storage_checkout_refused(self, fixture, operation, code):
        engine = fixture.engine
        before = sorted(engine.config.transaction_directory.iterdir())
        seal = engine.seal_path.read_bytes()
        source = (fixture.project / "app.py").read_bytes()
        with self.assertRaises(WorkshopError) as caught:
            operation()
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(before, sorted(engine.config.transaction_directory.iterdir()))
        self.assertEqual(seal, engine.seal_path.read_bytes())
        self.assertEqual(source, (fixture.project / "app.py").read_bytes())
        self.assertFalse(engine.lease_path.exists())

    def test_storage_budget_is_independent_of_absent_or_false_retention(self):
        from runtime_sync_workshop.universal_migration import UniversalSourceSetMigration
        for flag in ("absent", False):
            with self.subTest(retention=flag):
                fixture = self.storage_engine()
                raw = fixture.engine.config.raw
                raw.pop("tx_retention_required", None)
                if flag is False:
                    raw["tx_retention_required"] = False
                raw["tx_total_storage_budget_bytes"] = 10**12
                tx = fixture.checkout()["transaction_id"]
                raw["tx_total_storage_budget_bytes"] = 1
                audit = fixture.engine.transaction_storage_audit()
                self.assertTrue(audit["complete"], audit["issues"])
                self.assertTrue(audit["over_budget"])
                fixture.engine.abort(tx)
                self.assertEqual(fixture.engine._load_transaction(tx)[1]["state"], "ABORTED")
                for operation in (
                    fixture.checkout,
                    lambda: UniversalSourceSetMigration(fixture.engine).checkout(
                        purpose="Verify byte admission on source-set checkout"),
                ):
                    self.assert_storage_checkout_refused(
                        fixture, operation, "TX_STORAGE_BUDGET_EXCEEDED")

    def test_storage_invalid_budget_blocks_before_lease_without_retention(self):
        fixture = self.storage_engine()
        fixture.engine.config.raw["tx_retention_required"] = False
        for value in (None, True, False, 0, -1, 1.5, "100", [], {}):
            with self.subTest(budget=value):
                fixture.engine.config.raw["tx_total_storage_budget_bytes"] = value
                self.assert_storage_checkout_refused(
                    fixture, fixture.checkout, "TX_STORAGE_BUDGET_INVALID")

    def test_storage_missing_evidence_blocks_without_retention(self):
        fixture = self.storage_engine()
        fixture.engine.config.raw.update(
            tx_retention_required=False, tx_total_storage_budget_bytes=10**12,
            storage_external_roots=[str(fixture.root / "missing-output")])
        audit = fixture.engine.transaction_storage_audit()
        self.assertFalse(audit["complete"])
        self.assertIsNone(audit["over_budget"])
        self.assert_storage_checkout_refused(
            fixture, fixture.checkout, "TX_STORAGE_INVENTORY_INCOMPLETE")

    def test_storage_unconfigured_budget_does_not_scan_checkout(self):
        fixture = self.storage_engine()
        fixture.engine.config.raw.pop("tx_total_storage_budget_bytes", None)
        fixture.engine.config.raw["tx_retention_required"] = False
        with patch("runtime_sync_workshop.tx_retention.storage_inventory",
                   side_effect=AssertionError("unconfigured admission must not scan")):
            tx = fixture.checkout()["transaction_id"]
        fixture.engine.abort(tx)

    def test_storage_budget_exact_boundary_keeps_pool_policy_independent(self):
        self.storage_file("state/objects/one", b"abc")
        self.engine.config.raw["tx_retention_required"] = False
        self.make_tx("a", "ABORTED")
        self.make_tx("b", "ABORTED")
        audit = storage_inventory(self.engine)
        self.assertTrue(audit["complete"], audit["issues"])
        exact = audit["totals"]["measured_total_bytes"]
        self.engine.config.raw["tx_total_storage_budget_bytes"] = exact
        self.assertEqual(enforce_pool_limit(self.engine), {"enabled": False})
        self.engine.config.raw["tx_total_storage_budget_bytes"] = exact - 1
        with self.assertRaises(WorkshopError) as caught:
            enforce_pool_limit(self.engine)
        self.assertEqual(caught.exception.code, "TX_STORAGE_BUDGET_EXCEEDED")


    def test_storage_census_and_budget_block_only_new_work(self):
        self.storage_file("workspace/.kairos/kairos.db", b"")
        txid, root = self.make_tx("a", "ABORTED")
        self.engine.config.raw["tx_total_storage_budget_bytes"] = 1
        census = storage_inventory(self.engine)
        self.assertTrue(census["over_budget"])
        self.assertGreater(census["totals"]["tx_directory_bytes"], 0)
        with self.assertRaises(WorkshopError) as blocked:
            enforce_pool_limit(self.engine)
        self.assertEqual(blocked.exception.code, "TX_STORAGE_BUDGET_EXCEEDED")
        self.assertTrue((root / "work").is_dir())

    def test_verified_candidate_snapshots_are_immutable_across_revisions(self):
        txid, root = self.make_tx("a", "SHADOW_VERIFIED", verified=True)
        initial = snapshot(self.engine, txid)
        (root / "work" / "code.py").write_text("value = changed", encoding="utf-8")
        newer = snapshot(self.engine, txid)
        self.assertNotEqual(initial["sha256"], newer["sha256"])
        self.assertTrue(Path(initial["manifest"]).is_file())
        assert_verified_snapshot(self.engine, txid)

    def test_compact_requires_recycling_and_preserves_all_bytes(self):
        txid, root = self.make_tx("b", "ABORTED")
        with self.assertRaises(WorkshopError) as caught:
            compact(self.engine, txid)
        self.assertEqual(caught.exception.code, "TX_RECYCLING_REVIEW_REQUIRED")
        with self.compact_mocks():
            result = compact(self.engine, txid)
        self.assertFalse((root / "work").exists())
        self.assertTrue((root / "state.json").is_file())
        restored = self.root / "rehydrated"
        recovered = rehydrate(self.engine, txid, Path(result["archive"]["manifest"]), restored)
        self.assertGreaterEqual(recovered["restored_files"], 4)
        self.assertEqual((restored / "work" / "code.py").read_text(encoding="utf-8"), "value = b")

    def test_pool_blocks_at_trigger_without_erasing_terminal_or_open_work(self):
        txid_a, root_a = self.make_tx("c", "CHECKED_OUT")
        txid_b, root_b = self.make_tx("d", "ABORTED")
        with self.assertRaises(WorkshopError) as caught:
            enforce_pool_limit(self.engine)
        self.assertEqual(caught.exception.code, "TX_RECYCLING_REQUIRED")
        self.assertEqual(caught.exception.details["need_to_retire"], 1)
        self.assertTrue((root_a / "work").is_dir())
        self.assertTrue((root_b / "work").is_dir())

    def test_archived_terminal_releases_slot_after_explicit_review(self):
        txid_a, root_a = self.make_tx("e", "ABORTED")
        txid_b, root_b = self.make_tx("f", "CHECKED_OUT")
        with self.compact_mocks():
            compact(self.engine, txid_a)
        result = enforce_pool_limit(self.engine)
        self.assertFalse(result["required"])
        self.assertEqual(result["materialized_count"], 1)
        self.assertFalse((root_a / "work").exists())
        self.assertTrue((root_b / "work").exists())

    def test_compaction_crash_can_be_retried_without_resnapshotting_partial_tx(self):
        txid, root = self.make_tx("a", "ABORTED")
        with self.compact_mocks():
            with patch("runtime_sync_workshop.tx_retention.shutil.rmtree", side_effect=OSError("synthetic interruption")):
                with self.assertRaisesRegex(OSError, "synthetic interruption"):
                    compact(self.engine, txid)
            self.assertTrue((root / "compaction-plan.json").is_file())
            self.assertTrue((root / ".reclaim" / "work" / "code.py").is_file())
            retry = compact(self.engine, txid)
            self.assertFalse((root / ".reclaim").exists())
        restore = self.root / "crash-restored"
        rehydrate(self.engine, txid, Path(retry["archive"]["manifest"]), restore)
        self.assertEqual((restore / "work" / "code.py").read_text(encoding="utf-8"), "value = a")

    def test_staged_compaction_still_owns_pool_slot_until_projection_commit(self):
        from runtime_sync_workshop.tx_retention import materialized_worktrees
        txid, root = self.make_tx("a", "ABORTED")
        with patch("runtime_sync_workshop.tx_recycling.assert_reviewed"), \
             patch("runtime_sync_workshop.tx_retention._assert_document_projected"), \
             patch("runtime_sync_workshop.tx_documents.update_document"), \
             patch("runtime_sync_workshop.tx_documents.assert_projected",
                   side_effect=WorkshopError("SYNTHETIC_SQL_OUTAGE", "projection interrupted")):
            with self.assertRaises(WorkshopError):
                compact(self.engine, txid)
        self.assertFalse((root / "work").exists())
        self.assertTrue((root / ".reclaim" / "work").exists())
        self.assertEqual(len(materialized_worktrees(self.engine)), 1)
        self.assertFalse((root / "compaction-committed.json").exists())
        with self.compact_mocks():
            recovered = recover_interrupted_compactions(self.engine)
        self.assertEqual(recovered[0]["status"], "RECOVERED")
        self.assertEqual(len(materialized_worktrees(self.engine)), 0)
        with patch("runtime_sync_workshop.tx_retention._verified_plan",
                   side_effect=AssertionError("committed plans must not be rehashed")):
            self.assertEqual(recover_interrupted_compactions(self.engine), [])

    def test_fair_drain_reaches_tail_after_200_blocked_predecessors(self):
        self.engine.config.raw.update({"tx_max_materialized": 10, "tx_recycle_trigger": 9})
        target = None
        for number in range(221):
            txid = "TXN_" + format(number, "024x")
            root = self.engine._transaction_path(txid)
            (root / "work").mkdir(parents=True)
            (root / "baseline").mkdir()
            (root / "review").mkdir()
            (root / "work" / "patch.py").write_text("x = 1", encoding="utf-8")
            payload = {"transaction_id": txid, "state": "ABORTED",
                       "purpose": "Historical individual transaction under review"}
            if number == 220:
                payload["recycling"] = {"status": "REVIEWED", "decisions": []}
                target = root
            (root / "state.json").write_text(json.dumps(payload), encoding="utf-8")
        with self.compact_mocks(), patch("runtime_sync_workshop.tx_documents.assert_projected"):
            for _ in range(3):
                drain(self.engine, max_items=100)
        self.assertIsNotNone(target)
        self.assertFalse((target / "work").exists())

    def test_recovery_queue_rotates_beyond_200_corrupt_predecessors(self):
        from runtime_sync_workshop.tx_retention import recover_interrupted_compactions
        seen = []
        for i in range(220):
            txid = "TXN_" + format(i, "024x")
            root = self.engine._transaction_path(txid)
            root.mkdir(parents=True, exist_ok=True)
            (root / "compaction-plan.json").write_text("{}", encoding="utf-8")
        def recover_one(engine, txid):
            seen.append(txid)
            if txid != "TXN_" + format(219, "024x"):
                raise WorkshopError("SYNTHETIC_CORRUPT", "archived bytes require operator recovery")
            return {"transaction_id": txid, "state": "RECOVERED"}
        with patch("runtime_sync_workshop.tx_retention._resume_compaction_locked", side_effect=recover_one):
            recover_interrupted_compactions(self.engine, max_items=90)
            recover_interrupted_compactions(self.engine, max_items=90)
            final = recover_interrupted_compactions(self.engine, max_items=90)
        # Three bounded batches of 90 may revisit early blockers after reaching
        # the end; fairness means all 220 unique TX were reached, not no replay.
        self.assertEqual(len(set(seen)), 220)
        self.assertLessEqual(len(seen), 270)
        self.assertTrue(any(row["status"] == "RECOVERED" and
                            row["transaction_id"] == "TXN_" + format(219, "024x")
                            for row in final))

    def test_legacy_excess_over_ten_is_batched_without_global_failure(self):
        self.engine.config.raw.update({"tx_max_materialized": 10, "tx_recycle_trigger": 9})
        for i in range(14):
            tid, root = self.make_tx(format(i, "x"), "ABORTED" if i != 13 else "CHECKED_OUT")
            if i == 5:
                (root / "state.json").write_text("{broken json", encoding="utf-8")
            elif i < 12:
                data = json.loads((root / "state.json").read_text(encoding="utf-8"))
                data["recycling"] = {"status": "REVIEWED", "decisions": []}
                (root / "state.json").write_text(json.dumps(data), encoding="utf-8")
        with self.compact_mocks():
            result = drain(self.engine, max_items=100)
        self.assertEqual(result["initial_materialized"], 14)
        self.assertTrue(result["target_reached"])
        self.assertEqual(result["materialized"], 8)
        self.assertEqual(len(result["processed"]), 6)
        self.assertTrue((self.engine._transaction_path("TXN_" + "5" * 24) / "work").exists())
        self.assertTrue((self.engine._transaction_path("TXN_" + "d" * 24) / "work").exists())

    def test_unreviewed_backlog_generates_proposals_and_keeps_bytes(self):
        self.engine.config.raw.update({"tx_max_materialized": 10, "tx_recycle_trigger": 9})
        for i in range(12):
            self.make_tx(format(i, "x"), "ABORTED")
        with patch("runtime_sync_workshop.tx_documents.assert_projected"):
            result = drain(self.engine, max_items=100)
        self.assertEqual(result["materialized"], 12)
        self.assertFalse(result["target_reached"])
        self.assertTrue(result["blocked"])
        self.assertTrue(all("proposal_path" in item for item in result["blocked"]))
        for item in result["blocked"]:
            self.assertTrue(Path(item["proposal_path"]).is_file())
        self.assertEqual(len([root for root in self.engine.config.transaction_directory.iterdir() if (root / "work").is_dir()]), 12)

if __name__ == "__main__":
    unittest.main()
