from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "kairos" / "kairos_harness"))

from kairos.frontmatter import split_frontmatter
from kairos.sections import parse_sections, validate_answer_targets
from kairos.transaction_document import (
    SECTION_SPECS, document_id, document_path, render_transaction_document,
)


class TransactionDocumentTests(unittest.TestCase):
    def _correction_fixture(self):
        import hashlib
        from kairos.transaction_document import REVIEW_CORRECTION_SCHEMA
        original = "Original retained declaration about the exact existing test source"
        row = {"unit_id": "FILE_CHANGE_" + "A" * 32, "path": "tests/test_source.py",
               "baseline_sha256": "c" * 64, "candidate_sha256": "d" * 64,
               "disposition": "RETAIN_EVIDENCE", "reason": original,
               "evidence_refs": ["TX:state.json"], "protected": True}
        packet = {"schema": REVIEW_CORRECTION_SCHEMA, "transaction_id": "TXN_" + "a" * 24,
            "inventory_sha256": "b" * 64, "base_analysis_sha256": "e" * 64,
            "previous_head_sha256": "e" * 64, "request_sha256": "f" * 64,
            "created_at": "2026-10-31T00:00:00Z",
            "author_scope": {"workspace_id": "KAIROS_TEST", "goal_id": "GOAL_KAIROS_001",
                      "milestone_id": "MILESTONE_KAIROS_01", "task_id": "TASK_0001", "loop": 1},
            "rationale": "Correct a misclassified source declaration without changing code permissions",
            "rows": [{"unit_id": row["unit_id"], "path": row["path"],
                      "baseline_sha256": row["baseline_sha256"], "candidate_sha256": row["candidate_sha256"],
                      "expected_reason_sha256": hashlib.sha256(original.encode()).hexdigest(),
                      "reason": "This source defines permanent regression tests rather than implementing the renderer",
                      "evidence_refs": ["TX:review/proof.json"],
                      "evidence_proofs": [{"locator": "TX:review/proof.json", "content_sha256": "1" * 64,
                                           "verification_kind": "EXISTENCE_AND_HASH_ONLY"}]}]}
        packet["subject_scope"] = dict(packet["author_scope"])
        return row, packet

    def _correction_record(self, packet):
        import hashlib
        from kairos.transaction_document import validate_review_correction, render_review_correction
        return {"packet": packet, "receipt_sha256": validate_review_correction(packet),
                "document_sha256": hashlib.sha256(render_review_correction(packet).encode()).hexdigest()}

    def test_correction_chain_changes_only_reason_evidence_and_preserves_original(self):
        import copy
        from kairos.transaction_document import apply_reason_corrections
        row, packet = self._correction_fixture()
        before = copy.deepcopy(row)
        record = self._correction_record(packet)
        effective, head = apply_reason_corrections([row], [record], transaction_id=packet["transaction_id"],
            inventory_sha256=packet["inventory_sha256"], base_analysis_sha256=packet["base_analysis_sha256"])
        self.assertEqual(row, before)
        self.assertEqual(effective[0]["reason"], packet["rows"][0]["reason"])
        self.assertEqual(head, record["receipt_sha256"])
        for key in ("unit_id", "path", "baseline_sha256", "candidate_sha256", "disposition", "protected"):
            self.assertEqual(effective[0][key], before[key])

    def test_correction_chain_refuses_stale_reason_head_and_source_identity(self):
        import copy
        from kairos.transaction_document import apply_reason_corrections
        row, packet = self._correction_fixture()
        for location, key, value in [("packet", "previous_head_sha256", "2" * 64),
                                     ("row", "expected_reason_sha256", "2" * 64),
                                     ("row", "path", "other_source.py"),
                                     ("row", "candidate_sha256", "2" * 64)]:
            with self.subTest(key=key):
                changed = copy.deepcopy(packet)
                (changed if location == "packet" else changed["rows"][0])[key] = value
                with self.assertRaises(ValueError):
                    apply_reason_corrections([row], [self._correction_record(changed)],
                        transaction_id=packet["transaction_id"], inventory_sha256=packet["inventory_sha256"],
                        base_analysis_sha256=packet["base_analysis_sha256"])

    def test_correction_packet_refuses_permission_changes_duplicates_and_unbound_scope_claims(self):
        import copy
        from kairos.transaction_document import validate_review_correction
        _, packet = self._correction_fixture()
        for case in ("permission", "duplicate", "partial-scope", "bad-evidence"):
            changed = copy.deepcopy(packet)
            if case == "permission": changed["rows"][0]["disposition"] = "RETAIN_FOR_REUSE"
            elif case == "duplicate": changed["rows"].append(copy.deepcopy(changed["rows"][0]))
            elif case == "partial-scope": changed["author_scope"]["goal_id"] = None
            else: changed["rows"][0]["evidence_refs"] = [{}]
            with self.subTest(case=case), self.assertRaises(ValueError):
                validate_review_correction(changed)

    def _correction_projection_fixture(self, workspace):
        from kairos.workspace import initialize_workspace
        from kairos.database import KnowledgeDatabase
        from kairos.promoter import promote_document
        initialize_workspace(workspace, workspace_id="KAIROS_TEST")
        database = KnowledgeDatabase(workspace / ".kairos" / "kairos.db")
        row, packet = self._correction_fixture()
        packet["subject_scope"] = {"workspace_id": "KAIROS_TEST", "goal_id": None,
                                   "milestone_id": None, "task_id": None, "loop": None}
        transaction = {"transaction_id": packet["transaction_id"], "state": "ABORTED",
            "purpose": "Preserve immutable original review and correct a declared reason",
            "recycling": {"status": "REVIEWED", "analysis_sha256": packet["base_analysis_sha256"],
                          "inventory_sha256": packet["inventory_sha256"], "decisions": [row]}}
        path = workspace / document_path(packet["transaction_id"])
        path.write_text(render_transaction_document(transaction=transaction, workspace_id="KAIROS_TEST",
            goal_id=None, milestone_id=None, task_id=None, loop=None, revision=1), encoding="utf-8")
        promote_document(path, workspace, database)
        return database, row, packet, transaction, path

    def test_correction_sources_project_current_reason_and_rebuild_from_markdown(self):
        import copy
        from contextlib import closing
        from kairos.database import KnowledgeDatabase
        from kairos.goals import sync_goal_files
        from kairos.promoter import promote_document
        from kairos.transaction_document import render_review_correction, review_correction_identity
        with tempfile.TemporaryDirectory(prefix="correction-source-projection-") as temp:
            workspace = Path(temp) / "workspace"
            database, row, packet, transaction, path = self._correction_projection_fixture(workspace)
            original = copy.deepcopy(transaction["recycling"])
            record = self._correction_record(packet)
            _, relative = review_correction_identity(packet["transaction_id"], record["receipt_sha256"])
            child = workspace / relative
            child.write_text(render_review_correction(packet), encoding="utf-8")
            promote_document(child, workspace, database)
            transaction["recycling_corrections"] = [record]
            text = render_transaction_document(transaction=transaction, workspace_id="KAIROS_TEST",
                goal_id=None, milestone_id=None, task_id=None, loop=None, revision=2)
            path.write_text(text, encoding="utf-8")
            promote_document(path, workspace, database)
            self.assertEqual(transaction["recycling"], original)
            self.assertEqual(split_frontmatter(text).metadata["scope_status"], "SCOPE_UNRESOLVED")
            self.assertNotIn("task", split_frontmatter(text).metadata)
            expected = (row["unit_id"], row["path"], row["disposition"], packet["rows"][0]["reason"])
            with closing(database.connect(read_only=True)) as connection:
                found = connection.execute("SELECT unit_id,path,disposition,reason FROM tx_recycling_atoms WHERE artifact_id=?",
                    (document_id(packet["transaction_id"]),)).fetchone()
                self.assertEqual(tuple(found), expected)
                review = connection.execute("SELECT analysis_sha256,document_revision FROM tx_recycling_reviews WHERE artifact_id=?",
                    (document_id(packet["transaction_id"]),)).fetchone()
                self.assertEqual(tuple(review), (packet["base_analysis_sha256"], 2))
            rebuilt = KnowledgeDatabase(workspace / ".kairos" / "rebuilt.db")
            rebuilt.initialize()
            sync_goal_files(workspace, rebuilt)
            for source in (workspace / "tasks/task_TASK_0001.md", child, path):
                promote_document(source, workspace, rebuilt)
            with closing(rebuilt.connect(read_only=True)) as connection:
                found = connection.execute("SELECT unit_id,path,disposition,reason FROM tx_recycling_atoms WHERE artifact_id=?",
                    (document_id(packet["transaction_id"]),)).fetchone()
                self.assertEqual(tuple(found), expected)

    def test_correction_projection_refuses_stale_reason_without_replacing_atoms(self):
        from contextlib import closing
        from kairos.promoter import promote_document, PromotionError
        from kairos.transaction_document import render_review_correction, review_correction_identity
        with tempfile.TemporaryDirectory(prefix="correction-stale-reason-") as temp:
            workspace = Path(temp) / "workspace"
            database, row, packet, transaction, path = self._correction_projection_fixture(workspace)
            packet["rows"][0]["expected_reason_sha256"] = "2" * 64
            record = self._correction_record(packet)
            _, relative = review_correction_identity(packet["transaction_id"], record["receipt_sha256"])
            child = workspace / relative
            child.write_text(render_review_correction(packet), encoding="utf-8")
            promote_document(child, workspace, database)
            # Construct the exact v3 source directly: the normalizer must reject it
            # independently of the producer's earlier chain validation.
            parsed = split_frontmatter(path.read_text())
            import re
            import json
            section = next(part for part in parse_sections(parsed.body, header_bytes=parsed.header_bytes)
                           if part.section_id == "s-graph-metadata")
            base = json.loads(re.search(r"(?ms)^```json\n(.*?)^```", section.body).group(1))
            payload = {"schema": "werkfaden-tx-recycling-index/v3", "transaction_id": packet["transaction_id"],
                "base_index": base, "correction_sources": [{"artifact_id": split_frontmatter(child.read_text()).metadata["id"],
                "source_path": relative, "receipt_sha256": record["receipt_sha256"],
                "document_sha256": record["document_sha256"]}], "effective_head_sha256": record["receipt_sha256"]}
            text = path.read_text().replace(json.dumps(base, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
                                            json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
            self.assertNotEqual(text, path.read_text())
            text = text.replace("revision = 1\n", "revision = 2\n", 1)
            path.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(PromotionError, "invalid reason correction chain"):
                promote_document(path, workspace, database)
            with closing(database.connect(read_only=True)) as connection:
                reason = connection.execute("SELECT reason FROM tx_recycling_atoms WHERE artifact_id=?",
                    (document_id(packet["transaction_id"]),)).fetchone()[0]
                self.assertEqual(reason, row["reason"])

    def test_correction_projection_refuses_missing_tampered_and_foreign_scope_sources(self):
        import copy
        import json
        import re
        from contextlib import closing
        from kairos.promoter import promote_document, PromotionError
        from kairos.transaction_document import render_review_correction, review_correction_identity
        for case, message in (("missing", "exact correction source must be promoted"),
                              ("digest", "exact correction source must be promoted"),
                              ("subject", "correction source scope, content or exact recipe differs")):
            with self.subTest(case=case), tempfile.TemporaryDirectory(prefix="correction-refusal-") as temp:
                workspace = Path(temp) / "workspace"
                database, row, packet, transaction, path = self._correction_projection_fixture(workspace)
                if case == "subject":
                    packet["subject_scope"] = copy.deepcopy(packet["author_scope"])
                record = self._correction_record(packet)
                _, relative = review_correction_identity(packet["transaction_id"], record["receipt_sha256"])
                child = workspace / relative
                child.write_text(render_review_correction(packet), encoding="utf-8")
                if case != "missing":
                    promote_document(child, workspace, database)
                parsed = split_frontmatter(path.read_text())
                section = next(part for part in parse_sections(parsed.body, header_bytes=parsed.header_bytes)
                               if part.section_id == "s-graph-metadata")
                base = json.loads(re.search(r"(?ms)^```json\n(.*?)^```", section.body).group(1))
                payload = {"schema": "werkfaden-tx-recycling-index/v3", "transaction_id": packet["transaction_id"],
                    "base_index": base, "correction_sources": [{"artifact_id": split_frontmatter(child.read_text()).metadata["id"],
                    "source_path": relative, "receipt_sha256": record["receipt_sha256"],
                    "document_sha256": "2" * 64 if case == "digest" else record["document_sha256"]}],
                    "effective_head_sha256": record["receipt_sha256"]}
                text = path.read_text().replace(json.dumps(base, sort_keys=True, ensure_ascii=False, separators=(",", ":")),
                                                json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")))
                text = text.replace("revision = 1\n", "revision = 2\n", 1)
                with closing(database.connect(read_only=True)) as connection:
                    before = [line for line in connection.iterdump()
                              if not line.startswith(('INSERT INTO "promotion_events"', 'INSERT INTO "sqlite_stat'))]
                    failed_before = connection.execute("SELECT count(*) FROM promotion_events WHERE status='failed'").fetchone()[0]
                path.write_text(text, encoding="utf-8")
                with self.assertRaisesRegex(PromotionError, message):
                    promote_document(path, workspace, database)
                with closing(database.connect(read_only=True)) as connection:
                    after = [line for line in connection.iterdump()
                             if not line.startswith(('INSERT INTO "promotion_events"', 'INSERT INTO "sqlite_stat'))]
                    self.assertEqual(after, before)
                    self.assertEqual(connection.execute("SELECT count(*) FROM promotion_events WHERE status='failed'").fetchone()[0],
                                     failed_before + 1)

    def test_corrected_paged_reviews_cover_513_and_4097_units_from_sources(self):
        import copy
        import hashlib
        import json
        from contextlib import closing
        from kairos.workspace import initialize_workspace
        from kairos.database import KnowledgeDatabase
        from kairos.goals import sync_goal_files
        from kairos.constants import MAX_DOCUMENT_BYTES, MAX_HEADER_BYTES
        from kairos.promoter import promote_document
        from kairos.transaction_document import (render_recycling_chunk, recycling_chunk_identity,
            render_review_correction, review_correction_identity, review_correction_bytes)
        for count in (513, 4097):
            with self.subTest(count=count), tempfile.TemporaryDirectory(prefix="correction-paged-rebuild-") as temp:
                workspace = Path(temp) / "workspace"
                initialize_workspace(workspace, workspace_id="KAIROS_TEST")
                database = KnowledgeDatabase(workspace / ".kairos/kairos.db")
                row, correction = self._correction_fixture()
                scope = {"goal": correction["author_scope"]["goal_id"],
                         "milestone": correction["author_scope"]["milestone_id"],
                         "task": correction["author_scope"]["task_id"], "loop": 1}
                rows = []
                for index in range(count):
                    item = copy.deepcopy(row)
                    item.update(unit_id="FILE_CHANGE_" + format(index, "032X"),
                                path="tests/test_source_" + str(index) + ".py")
                    rows.append(item)
                parent = workspace / document_path(correction["transaction_id"])
                parent.write_text(render_transaction_document(transaction={
                    "transaction_id": correction["transaction_id"], "state": "ABORTED",
                    "purpose": "Preserve the parent before publishing bounded subordinate review sources"},
                    workspace_id="KAIROS_TEST", goal_id=scope["goal"], milestone_id=scope["milestone"],
                    task_id=scope["task"], loop=1, revision=1), encoding="utf-8")
                promote_document(parent, workspace, database)
                sources, chunks = [], []
                for start in range(0, count, 512):
                    index = start // 512
                    selected = rows[start:start + 512]
                    bounds = [start, start + len(selected)]
                    descriptor = {"inventory_sha256": correction["inventory_sha256"], "chunk_index": index,
                                  "range": bounds, "unit_ids": [item["unit_id"] for item in selected]}
                    chunk_sha = hashlib.sha256(review_correction_bytes(descriptor)).hexdigest()
                    packet = {"schema": "werkfaden-tx-recycling-chunk-receipt/v1",
                        "transaction_id": correction["transaction_id"], "inventory_sha256": correction["inventory_sha256"],
                        "chunk_index": index, "range": bounds, "chunk_sha256": chunk_sha,
                        "created_at": correction["created_at"], "scope": scope, "decisions": selected}
                    receipt = hashlib.sha256(review_correction_bytes(packet)).hexdigest()
                    text = render_recycling_chunk(transaction_id=correction["transaction_id"],
                        workspace_id="KAIROS_TEST", packet=packet, receipt_sha256=receipt)
                    self.assertLessEqual(len(text.encode("utf-8")), MAX_DOCUMENT_BYTES)
                    self.assertLessEqual(split_frontmatter(text).header_bytes, MAX_HEADER_BYTES)
                    _, relative = recycling_chunk_identity(correction["transaction_id"], correction["inventory_sha256"], index)
                    source = workspace / relative
                    source.write_text(text, encoding="utf-8")
                    promote_document(source, workspace, database)
                    sources.append(source)
                    chunks.append({"chunk_index": index, "range": bounds, "chunk_sha256": chunk_sha,
                        "receipt_sha256": receipt, "document_sha256": hashlib.sha256(text.encode()).hexdigest(),
                        "decisions": selected})
                transaction = {"transaction_id": correction["transaction_id"], "state": "ABORTED",
                    "purpose": "Correct a bounded reason within a complete paged review without changing permissions",
                    "recycling": {"status": "REVIEWED", "inventory_sha256": correction["inventory_sha256"],
                        "analysis_sha256": correction["base_analysis_sha256"], "global_unit_count": count,
                        "chunks": chunks, "decisions": rows}}
                correction["rows"][0].update(unit_id=rows[-1]["unit_id"], path=rows[-1]["path"])
                record = self._correction_record(correction)
                _, relative = review_correction_identity(correction["transaction_id"], record["receipt_sha256"])
                child = workspace / relative
                child.write_text(render_review_correction(correction), encoding="utf-8")
                promote_document(child, workspace, database)
                transaction["recycling_corrections"] = [record]
                parent = workspace / document_path(correction["transaction_id"])
                text = render_transaction_document(transaction=transaction, workspace_id="KAIROS_TEST",
                    goal_id=scope["goal"], milestone_id=scope["milestone"], task_id=scope["task"], loop=1, revision=2)
                # The parent carries only compact chunk/correction references.
                self.assertLess(len(text.encode("utf-8")), 40_000)
                parent.write_text(text, encoding="utf-8")
                promote_document(parent, workspace, database)
                rebuilt = KnowledgeDatabase(workspace / ".kairos/rebuilt.db")
                rebuilt.initialize()
                sync_goal_files(workspace, rebuilt)
                for source in [workspace / "tasks/task_TASK_0001.md", *sources, child, parent]:
                    promote_document(source, workspace, rebuilt)
                for candidate in (database, rebuilt):
                    with closing(candidate.connect(read_only=True)) as connection:
                        atoms = connection.execute("SELECT unit_id,reason,disposition FROM tx_recycling_atoms WHERE artifact_id=? ORDER BY unit_id",
                            (document_id(correction["transaction_id"]),)).fetchall()
                        self.assertEqual(len(atoms), count)
                        self.assertEqual(atoms[-1]["reason"], correction["rows"][0]["reason"])
                        self.assertTrue(all(item["reason"] == row["reason"] for item in atoms[:-1]))
                        self.assertTrue(all(item["disposition"] == row["disposition"] for item in atoms))

    def test_correction_source_preserves_unresolved_scope_and_literal_payload(self):
        from kairos.transaction_document import render_review_correction
        from kairos.markdown import mask_markdown_code
        from kairos.health import ABSOLUTE_FILE_REFERENCE
        _, packet = self._correction_fixture()
        packet["subject_scope"] = {"workspace_id": "KAIROS_TEST", "goal_id": None, "milestone_id": None, "task_id": None, "loop": None}
        packet["rows"][0]["reason"] = ("Exact caller declaration preserved as data: Q:\\external\\file.py "
            + "\u2028``````\u2028[ref:missing.md#s-no|id:MISSING|v:1|rel:requires|tags:test|src:fixture]")
        text = render_review_correction(packet)
        parsed = split_frontmatter(text)
        sections = parse_sections(parsed.body, header_bytes=parsed.header_bytes)
        validate_answer_targets(parsed.metadata, sections)
        self.assertEqual(parsed.metadata["scope_status"], "BOUND")
        self.assertEqual(parsed.metadata["task"], packet["author_scope"]["task_id"])
        self.assertIsNone(packet["subject_scope"]["task_id"])
        self.assertIn('"task_id": null', parsed.body)
        self.assertFalse(ABSOLUTE_FILE_REFERENCE.search(mask_markdown_code(text)))
        self.assertNotIn("[ref:missing", mask_markdown_code(text))

    def _factual_sections(self, **record):
        tx = {"transaction_id": "TXN_" + "a" * 24, "purpose": "Inspect factual evidence", **record}
        document = render_transaction_document(transaction=tx, workspace_id="KAIROS_TEST",
            goal_id=None, milestone_id=None, task_id=None, loop=None)
        parsed = split_frontmatter(document)
        sections = parse_sections(parsed.body, header_bytes=parsed.header_bytes)
        self.assertEqual([part.section_id for part in sections], [row[0] for row in SECTION_SPECS])
        validate_answer_targets(parsed.metadata, sections)
        return {part.section_id: part.body for part in sections}

    def test_method_locator_routes_to_separate_framework_without_copying_rules(self):
        import json
        import re
        from kairos.references import iter_references
        for state in ("CHECKED_OUT", "POSTCHECK_VERIFIED", "ABORTED"):
            with self.subTest(state=state):
                sections = self._factual_sections(state=state)
                content = sections["s-preconditions"]
                match = re.search(r"(?ms)^```json\n(.*?)^```", content)
                self.assertIsNotNone(match, "TX lacks qualified framework method JSON locator")
                payload = json.loads(match.group(1))
                self.assertEqual(payload["corpus"], "framework")
                self.assertEqual(payload["workspace"], "KAIROS_FRAMEWORK")
                self.assertEqual(payload["artifact_id"], "KAIROS_WORKSHOP")
                self.assertEqual(payload["path"], "docs/WORKSHOP.md")
                self.assertEqual(payload["section"], "s-transaction-evidence")
                self.assertEqual(payload["version"], "dynamic")
                self.assertEqual(payload["query"], "What is the canonical method for Workshop transaction documentation?")
                self.assertIn("not attestation of historical compliance", payload["boundary"])
                self.assertEqual(list(iter_references(content)), [])
                self.assertNotIn("checkout ->", content)
                self.assertLess(len(content.encode()), 1000)

    def test_native_shadow_receipts_and_candidate_hashes_survive_without_status(self):
        sections = self._factual_sections(state="POSTCHECK_VERIFIED",
            prepared_work_package_sha256="b" * 64, verified_work_package_sha256="b" * 64,
            shadow={"adapter": "native", "receipts": [{"receipt_id": "PR_native", "verified": True}],
                    "database": {"source.py": {"content_sha256": "c" * 64}},
                    "context_documents": {"docs/rules.md": {"revision": 3}}})
        evidence = sections["s-tests"]
        for value in ("POSTCHECK_VERIFIED", "PR_native", '"verified": true', "b" * 64, "c" * 64, "docs/rules.md"):
            self.assertIn(value, evidence)
        self.assertNotIn("Shadow verification: unknown", evidence)
        self.assertIn("do not establish unit-test execution", evidence)

    def test_native_receipt_summary_avoids_repeated_contract_bloat(self):
        sections = self._factual_sections(state="SHADOW_VERIFIED", shadow={"adapter": "native",
            "receipts": [{"receipt_id": "PR_exact", "artifact_id": "CODE_exact", "content_sha256": "d" * 64,
                          "verified": True, "search_contracts": [{"query": "repeated-payload-" * 5000}]}]})
        evidence = sections["s-tests"]
        self.assertIn("PR_exact", evidence)
        self.assertIn("d" * 64, evidence)
        self.assertNotIn("repeated-payload-", evidence)
        self.assertIn("complete receipts remain in TX state", evidence)
        self.assertLess(len(evidence.encode()), 2500)

    def test_selection_and_declared_pass_never_become_executed_test_proof(self):
        sections = self._factual_sections(state="CHECKED_OUT", dependent_tests=["test_selected"],
            test_changes=[{"test": "test_edited", "classification": "changed"}],
            transaction_notes=[{"kind": "verification", "summary": "PASS declared by caller",
                "verification": "DECLARED_NOT_INDEPENDENTLY_VERIFIED", "evidence_locator": "review/result.json"}])
        evidence = sections["s-tests"]
        for value in ("test_selected", "test_edited", "PASS declared by caller", "DECLARED_NOT_INDEPENDENTLY_VERIFIED",
                      "review/result.json", "selection is not execution", "classification is not execution",
                      "Absent execution receipts remain unknown"):
            self.assertIn(value, evidence)
        self.assertIn('"not recorded"', evidence)

    def test_adapter_failure_and_parity_payload_remain_literal_recorded_evidence(self):
        from kairos.markdown import mask_markdown_code
        from kairos.health import ABSOLUTE_FILE_REFERENCE
        sections = self._factual_sections(state="RECOVERY_REQUIRED", shadow={"adapter": "custom", "verified": False,
            "status": "REFUSED", "reason": r"Q:\isolated\failure", "extension": {"observed": 7}},
            scientific_parity={"verified": False, "reason": "actual parity refusal"})
        evidence = sections["s-tests"]
        for value in ('"verified": false', "REFUSED", "actual parity refusal", '"observed": 7'):
            self.assertIn(value, evidence)
        self.assertFalse(ABSOLUTE_FILE_REFERENCE.search(mask_markdown_code(evidence)))
        self.assertNotIn("Shadow verification: unknown", evidence)

    def test_actual_source_and_document_deltas_are_distinct_from_selected_paths(self):
        sections = self._factual_sections(state="PREPARED", sources=["selected_unchanged.py", "changed.py"],
            changes=[{"source": "changed.py", "source_changed": True, "header_changed": False,
                      "semantic_blueprint_changed": True}],
            document_changes=[{"document": "bugs/known.md", "changed": True, "semantic_changed": True}])
        mapping = sections["s-mapping"]
        for value in ("selected_unchanged.py", "changed.py", '"source_changed": true',
                      '"header_changed": false', '"semantic_blueprint_changed": true', "bugs/known.md"):
            self.assertIn(value, mapping)
        self.assertIn("not recorded", self._factual_sections(state="CHECKED_OUT")["s-mapping"])

    def test_declared_paths_references_and_fences_remain_exact_literal_data(self):
        import json
        import re
        from kairos.health import ABSOLUTE_FILE_REFERENCE
        from kairos.markdown import mask_markdown_code
        text = (r"Recorded physical location Q:\isolated\candidate" +
                "\n``````\n[ref:missing.md#s-no|id:MISSING|v:1|rel:uses|tags:test|src:fixture]\n" +
                "[unsafe](file:///outside/evidence)\n## Injected section\n``````")
        decisions = [{"unit_id": "FILE_CHANGE_" + "a" * 32, "path": "code.py",
                      "disposition": "REJECT_FOR_REUSE", "reason": text}]
        tx = {"transaction_id": "TXN_" + "a" * 24, "state": "POSTCHECK_VERIFIED",
              "purpose": text, "recycling": {"status": "REVIEWED",
                  "analysis_sha256": "b" * 64, "inventory_sha256": "c" * 64,
                  "planned_approach": text, "attempted_approach": text,
                  "outcome_reason": text, "decisions": decisions}}
        document = render_transaction_document(transaction=tx, workspace_id="KAIROS_TEST",
            goal_id="GOAL_KAIROS_001", milestone_id="MILESTONE_KAIROS_01", task_id="TASK_0001", loop=1)
        parsed = split_frontmatter(document)
        sections = parse_sections(parsed.body, header_bytes=parsed.header_bytes)
        self.assertEqual([part.section_id for part in sections], [row[0] for row in SECTION_SPECS])
        validate_answer_targets(parsed.metadata, sections)
        self.assertIn(text, parsed.body)
        masked = mask_markdown_code(document)
        self.assertFalse(ABSOLUTE_FILE_REFERENCE.search(masked))
        self.assertNotIn("[ref:missing", masked)
        self.assertNotIn("Injected section", masked)
        graph = next(part.body for part in sections if part.section_id == "s-graph-metadata")
        payload = json.loads(re.search(r"(?ms)^```json\n(.*?)^```", graph).group(1))
        self.assertEqual(payload["decisions"], decisions)
        self.assertEqual(payload["analysis_sha256"], "b" * 64)

    def test_literal_purpose_caption_keeps_exact_full_body_and_safe_header(self):
        from kairos.health import ABSOLUTE_FILE_REFERENCE
        from kairos.markdown import mask_markdown_code
        for purpose in [r"Inspect D:\external\file.py", "Inspect file:///external/file.py",
                        "Inspect [ref:missing.md#s-no|id:MISSING|v:1|rel:uses|tags:test|src:fixture]"]:
            with self.subTest(purpose=purpose):
                document = render_transaction_document(transaction={
                    "transaction_id": "TXN_" + "b" * 24, "state": "ABORTED", "purpose": purpose},
                    workspace_id="KAIROS_TEST", goal_id=None, milestone_id=None, task_id=None, loop=None)
                parsed = split_frontmatter(document)
                self.assertIn(purpose, parsed.body)
                self.assertNotIn(purpose, parsed.metadata["capsule"])
                self.assertFalse(ABSOLUTE_FILE_REFERENCE.search(mask_markdown_code(document)))

    def test_search_contract_questions_match_exact_answer_handles(self):
        for state in ("CHECKED_OUT", "ABORTED", "POSTCHECK_VERIFIED"):
            with self.subTest(state=state):
                tx = {"transaction_id": "TXN_" + "f" * 24, "state": state,
                      "purpose": "Verify exact transaction retrieval questions"}
                text = render_transaction_document(transaction=tx, workspace_id="KAIROS_TX_TEST",
                    goal_id=None, milestone_id=None, task_id=None, loop=None,
                    task_reference_exists=False)
                metadata = split_frontmatter(text).metadata
                answers = {(row["question"], row["target"]) for row in metadata["answers"]}
                for contract in metadata["search_contract"]:
                    target = contract["expected"].split("#", 1)[1]
                    self.assertIn((contract["query"], target), answers)

    def test_repeated_transaction_vocabulary_promotes_with_exact_contracts(self):
        from kairos.database import KnowledgeDatabase
        from kairos.promoter import promote_document
        from kairos.workspace import initialize_workspace
        with tempfile.TemporaryDirectory(prefix="tx-contract-collision-") as directory:
            workspace = Path(directory) / "workspace"
            initialize_workspace(workspace, workspace_id="KAIROS_TX_COLLISION_TEST")
            database = KnowledgeDatabase(workspace / ".kairos" / "kairos.db")
            database.initialize()
            for index in range(24):
                transaction_id = "TXN_" + format(index, "024x")
                text = render_transaction_document(transaction={
                    "transaction_id": transaction_id,
                    "state": "ABORTED" if index % 2 else "POSTCHECK_VERIFIED",
                    "purpose": "Distinct transaction evidence with repeated generic failure vocabulary",
                }, workspace_id="KAIROS_TX_COLLISION_TEST", goal_id=None,
                    milestone_id=None, task_id=None, loop=None, task_reference_exists=False)
                path = workspace / document_path(transaction_id)
                path.write_text(text, encoding="utf-8")
                with self.subTest(transaction_id=transaction_id):
                    promote_document(path, workspace, database)

    def test_bound_history_with_long_scope_retains_first_window_contract(self):
        from kairos.constants import MAX_HEADER_BYTES
        purpose = "Recover complete verified framework source membership without repeating Apply and preserve native terminal evidence and scope"
        tx = {"transaction_id":"TXN_"+"a"*24,"state":"POSTCHECK_VERIFIED","purpose":purpose,
              "baseline_package_sha256":"b"*64,"verified_work_package_sha256":"c"*64,
              "tx_event_id":"TXE_"+"D"*32,
              "historical_scope":{"operation":"BIND","scope_status":"BOUND","receipt_sha256":"e"*64}}
        scope={"workspace_id":"FRAMEWORK_DEVELOPMENT","goal_id":"GOAL_FRAMEWORK_PRODUCT_READINESS_20261025",
               "milestone_id":"MILESTONE_FRAMEWORK_P0_BASELINE","task_id":"TASK_FRAMEWORK_P0_BOOTSTRAP","loop":1}
        text=render_transaction_document(transaction=tx,**scope,revision=100,task_reference_exists=True)
        parsed=split_frontmatter(text)
        sections=parse_sections(parsed.body,header_bytes=parsed.header_bytes)
        self.assertLessEqual(parsed.header_bytes,MAX_HEADER_BYTES)
        self.assertEqual([s.section_id for s in sections],[s[0] for s in SECTION_SPECS])
        self.assertEqual(len(parsed.metadata["answers"]),6)
        self.assertEqual(len(parsed.metadata["search_contract"]),2)
        self.assertEqual(parsed.metadata["task"],scope["task_id"])
        self.assertEqual(parsed.metadata["tx_event_id"],tx["tx_event_id"])
        self.assertIn(purpose,parsed.body)
        self.assertIn("task",parsed.metadata["refs"])
        self.assertIn("history_method",parsed.metadata["refs"])
        validate_answer_targets(parsed.metadata,sections)

    def test_bound_history_recycling_hash_and_escaped_utf8_purpose_fit_budget(self):
        from kairos.constants import MAX_HEADER_BYTES
        for purpose in ("Complete original purpose "*20, 'ä😀"\n'*80):
            with self.subTest(purpose=purpose[:20]):
                tx={"transaction_id":"TXN_"+"a"*24,"state":"POSTCHECK_VERIFIED","purpose":purpose,
                    "baseline_package_sha256":"b"*64,"verified_work_package_sha256":"c"*64,
                    "tx_event_id":"TXE_"+"D"*32,
                    "historical_scope":{"operation":"BIND","scope_status":"BOUND","receipt_sha256":"e"*64},
                    "recycling":{"status":"REVIEWED","analysis_sha256":"f"*64,"decisions":[]}}
                text=render_transaction_document(transaction=tx,workspace_id="FRAMEWORK_DEVELOPMENT",
                    goal_id="GOAL_FRAMEWORK_PRODUCT_READINESS_20261025",milestone_id="MILESTONE_FRAMEWORK_P0_BASELINE",
                    task_id="TASK_FRAMEWORK_P0_BOOTSTRAP",loop=1,revision=100000,task_reference_exists=True)
                parsed=split_frontmatter(text)
                sections=parse_sections(parsed.body,header_bytes=parsed.header_bytes)
                self.assertLessEqual(parsed.header_bytes,MAX_HEADER_BYTES)
                self.assertEqual(parsed.metadata["recycling_analysis_sha256"],"f"*64)
                self.assertEqual(parsed.metadata["tx_event_id"],tx["tx_event_id"])
                self.assertIn(purpose,parsed.body)
                self.assertEqual(len(parsed.metadata["answers"]),6)
                self.assertEqual(len(parsed.metadata["search_contract"]),2)
                self.assertEqual([s.section_id for s in sections],[s[0] for s in SECTION_SPECS])
                validate_answer_targets(parsed.metadata,sections)

    def test_machine_json_is_literal_bounded_data_without_live_external_references(self):
        from kairos.markdown import mask_markdown_code
        from kairos.health import ABSOLUTE_FILE_REFERENCE
        from kairos.transaction_document import _json
        evidence = {"candidate": r"Q:\isolated\candidate", "delimiter": "``````", "reference": "[ref:missing.md#s-no|id:MISSING|v:1|rel:uses|tags:test|src:fixture]"}
        encoded = _json(evidence)
        self.assertIn(r"Q:\\isolated\\candidate", encoded)
        self.assertFalse(ABSOLUTE_FILE_REFERENCE.search(mask_markdown_code(encoded)))
        self.assertNotIn("[ref:missing", mask_markdown_code(encoded))
        self.assertTrue(encoded.startswith("\n```````json\n"))
        truncated = _json({"payload": "x" * 200}, limit=20)
        self.assertIn("TRUNCATED", truncated)
        self.assertTrue(truncated.startswith("\n```text\n"))
        self.assertLess(len(truncated), 120)
        tx = {"transaction_id": "TXN_" + "e" * 24, "state": "CHECKED_OUT", "purpose": "Inspect bounded literal machine evidence", "journal": [{"event": "CHECKOUT_COMPLETED", "details": evidence}]}
        document = render_transaction_document(transaction=tx, workspace_id="KAIROS_TEST", goal_id="GOAL_KAIROS_001", milestone_id="MILESTONE_KAIROS_01", task_id="TASK_0001", loop=1)
        frontmatter = split_frontmatter(document)
        sections = parse_sections(frontmatter.body, header_bytes=frontmatter.header_bytes)
        self.assertEqual([part.section_id for part in sections], [row[0] for row in SECTION_SPECS])
        self.assertFalse(ABSOLUTE_FILE_REFERENCE.search(mask_markdown_code(document)))
        validate_answer_targets(frontmatter.metadata, sections)

    def test_explicit_historical_binding_is_not_described_as_a_new_checkout_observation(self):
        tx = {"transaction_id": "TXN_" + "d" * 24, "state": "ABORTED",
              "purpose": "Retain original historical evidence without inventing a checkout observation",
              "historical_scope": {"operation": "BIND", "scope_status": "BOUND", "receipt_sha256": "c" * 64}}
        document = render_transaction_document(
            transaction=tx, workspace_id="KAIROS_TEST", goal_id="GOAL_KAIROS_001",
            milestone_id="MILESTONE_KAIROS_01", task_id="TASK_0001", loop=3)
        frontmatter = split_frontmatter(document)
        sections = parse_sections(frontmatter.body, header_bytes=frontmatter.header_bytes)
        ownership = next(section.body for section in sections if section.section_id == "s-ownership")
        self.assertIn("explicitly receipt-bound", ownership)
        self.assertNotIn("checkout-bound", ownership)
        self.assertEqual(frontmatter.metadata["loop"], 3)
        # Existing records without an explicit history transition retain their old rendering.
        tx.pop("historical_scope")
        ordinary = render_transaction_document(
            transaction=tx, workspace_id="KAIROS_TEST", goal_id="GOAL_KAIROS_001",
            milestone_id="MILESTONE_KAIROS_01", task_id="TASK_0001", loop=3)
        self.assertIn("Historical scope is checkout-bound.", ordinary)

    def test_complete_method_grammar_and_scope(self):
        tx = {"transaction_id": "TXN_" + "a" * 24, "state": "CHECKED_OUT",
              "purpose": "Repair parser with bounded scope",
              "sources": ["runtime/parser.cpp"], "baseline_package_sha256": "b" * 64,
              "journal": [{"event": "CHECKOUT_COMPLETED"}]}
        rendered = render_transaction_document(
            transaction=tx, workspace_id="KAIROS_TEST",
            goal_id="GOAL_KAIROS_001", milestone_id="MILESTONE_KAIROS_01",
            task_id="TASK_0001", loop=1,
        )
        fm = split_frontmatter(rendered)
        sections = parse_sections(fm.body, header_bytes=fm.header_bytes)
        validate_answer_targets(fm.metadata, sections)
        self.assertEqual(fm.metadata["type"], "transaction")
        self.assertEqual(fm.metadata["state"], "partial")
        self.assertEqual([section.section_id for section in sections], [row[0] for row in SECTION_SPECS])
        self.assertEqual(len(fm.metadata["search_contract"]), 2)
        self.assertEqual(len(fm.metadata["answers"]), 6)
        self.assertEqual(document_path(tx["transaction_id"]), "reports/" + document_id(tx["transaction_id"]) + ".md")

    def test_legacy_transaction_never_borrows_current_task_scope(self):
        tx = {"transaction_id": "TXN_" + "c" * 24, "state": "ABORTED",
              "purpose": "Historical attempt without a trustworthy original scope"}
        document = render_transaction_document(
            transaction=tx, workspace_id="KAIROS_TEST",
            goal_id=None, milestone_id=None, task_id=None, loop=None,
        )
        meta = split_frontmatter(document).metadata
        self.assertEqual(meta["scope_status"], "SCOPE_UNRESOLVED")
        self.assertEqual(meta["route"], "HISTORICAL_UNRESOLVED/" + document_id(tx["transaction_id"]))
        for key in ("goal", "milestone", "task", "loop"):
            self.assertNotIn(key, meta)

    def test_postcheck_document_never_claims_production_deployment(self):
        tx = {"transaction_id": "TXN_" + "b" * 24, "state": "POSTCHECK_VERIFIED",
              "purpose": "Repair scoped parser behavior",
              "postcheck_package_sha256": "a" * 64}
        rendered = render_transaction_document(
            transaction=tx, workspace_id="KAIROS_TEST",
            goal_id="GOAL_KAIROS_001", milestone_id="MILESTONE_KAIROS_01",
            task_id="TASK_0001", loop=1,
        )
        metadata = split_frontmatter(rendered).metadata
        self.assertEqual(metadata["state"], "completed")
        self.assertIn("not JEV authenticity", metadata["claim_boundary"])
        self.assertIn("deployment beyond", rendered)

if __name__ == "__main__":
    unittest.main()
