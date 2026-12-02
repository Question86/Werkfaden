from __future__ import annotations

import unittest
import os
import gc
import sqlite3
from contextlib import closing
from unittest.mock import patch

from kairos.database import KnowledgeDatabase
from kairos.heartbeat import run_heartbeat
from kairos.query import compile_query
from kairos.search import search_database, _candidate_rows, fts_match
from kairos.templates import research_document
from kairos.util import atomic_write_text, atomic_write_json, read_json
from kairos.workspace import database_path, initialize_workspace

from support import WorkspaceTestCase


# Independent pre-optimization oracle: preserve columns, weights, joins and LIMIT.
# Do not derive this SQL from the implementation being checked.
_CLASSIC_CANDIDATE_SQL = """
SELECT f.artifact_id, f.section_id, f.title, f.capsule AS search_capsule,
       s.capsule AS section_capsule, a.path, a.document_type, a.state,
       a.authority, a.route, a.goal_id, a.milestone_id, a.task_id,
       a.updated_at, a.claim_boundary,
       bm25(section_fts,0.0,0.0,10.0,8.0,12.0,6.0,4.0,1.0) AS fts_rank
FROM section_fts f
JOIN sections s ON s.artifact_id=f.artifact_id AND s.section_id=f.section_id
JOIN artifacts a ON a.artifact_id=f.artifact_id
WHERE section_fts MATCH ?
ORDER BY fts_rank
LIMIT ?
"""


def _classic_candidates(connection, frame, candidate_limit):
    match = fts_match(frame.tokens)
    if not match:
        return []
    return [dict(row) for row in connection.execute(
        _CLASSIC_CANDIDATE_SQL, (match, candidate_limit)
    )]


class PromotionSearchTests(WorkspaceTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.database = KnowledgeDatabase(database_path(self.workspace))

    def test_native_rank_preserves_classic_candidates_and_complete_search_payload(self) -> None:
        queries = (
            "Where does workspace orientation begin?",
            "Which authority decides current state?",
            "How do documents become searchable without a full scan?",
            "Why can metadata become stale after an out-of-band document write?",
            "What must TASK_0001 achieve?",
            "reports/report_TASK_0001_L001_V01.md",
            "zznonexistenttermzz",
        )
        with closing(self.database.connect(read_only=True)) as connection:
            for query in queries:
                for budget in (1, 10, 100):
                    with self.subTest(query=query, budget=budget):
                        frame = compile_query(query)
                        self.assertEqual(
                            [dict(row) for row in _candidate_rows(connection, frame, budget)],
                            _classic_candidates(connection, frame, budget),
                        )
        for query in queries:
            for mode in ("breadth", "depth", "work", "breathe", "verify"):
                with self.subTest(query=query, mode=mode):
                    actual = search_database(self.database, query, mode=mode, record_trace=False)
                    with patch("kairos.search._candidate_rows", _classic_candidates):
                        expected = search_database(self.database, query, mode=mode, record_trace=False)
                    actual.pop("elapsed_ms")
                    expected.pop("elapsed_ms")
                    self.assertEqual(actual, expected)

    def test_native_rank_avoids_external_order_sort(self) -> None:
        statements = []
        with closing(self.database.connect(read_only=True)) as connection:
            connection.set_trace_callback(statements.append)
            _candidate_rows(connection, compile_query("workspace authority"), 10)
            connection.set_trace_callback(None)
            sql = next(sql for sql in statements if "FROM section_fts" in sql)
            plan = [row[3].upper() for row in connection.execute("EXPLAIN QUERY PLAN " + sql)]
        self.assertTrue(any("VIRTUAL TABLE" in item for item in plan), plan)
        self.assertFalse(any("TEMP B-TREE FOR ORDER BY" in item for item in plan), plan)

    def test_native_rank_preserves_ties_and_filters_orphans_before_limit(self) -> None:
        # Deliberately corrupt only this disposable test projection. Never
        # promote it or treat injected index rows as positive source evidence.
        with closing(self.database.connect()) as connection:
            identities = [tuple(row) for row in connection.execute(
                "SELECT s.artifact_id,s.section_id FROM sections s "
                "JOIN artifacts a ON a.artifact_id=s.artifact_id "
                "ORDER BY s.artifact_id,s.section_id LIMIT 2"
            )]
            self.assertEqual(len(identities), 2)
            rows = [("MISSING_ARTIFACT", "missing-section"),
                    (identities[0][0], "missing-section"), *identities]
            try:
                for index, identity in enumerate(rows):
                    connection.execute(
                        "INSERT INTO section_fts(rowid,artifact_id,section_id,title,capsule,questions,entities,facets,body) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        (-100 + index, *identity, "tieprobezz", "tieprobezz",
                         "tieprobezz", "tieprobezz", "tieprobezz", "tieprobezz"),
                    )
                frame = compile_query("tieprobezz")
                for budget in (1, 2, 10):
                    with self.subTest(budget=budget):
                        actual = [dict(row) for row in _candidate_rows(connection, frame, budget)]
                        self.assertEqual(actual, _classic_candidates(connection, frame, budget))
                        self.assertEqual(len(actual), min(2, budget))
                        self.assertEqual(len({row["fts_rank"] for row in actual}), 1)
                        self.assertTrue(all((row["artifact_id"], row["section_id"]) in identities for row in actual))
            finally:
                connection.rollback()

    def test_initializer_refreshes_legacy_small_corpus_statistics_after_growth(self) -> None:
        original_connect = sqlite3.connect
        legacy_workspace = self.workspace / "legacy-growth-fixture"
        # Reproduce retained small-corpus statistics, not a version-dependent
        # assumption that plain optimize must already have created sqlite_stat1.
        with patch("kairos.database._maintain_planner_statistics", return_value=None):
            initialize_workspace(legacy_workspace, workspace_id="KAIROS_LEGACY_STATS_TEST")
            with closing(original_connect(database_path(legacy_workspace))) as seed:
                seed.execute("ANALYZE")
                seed.commit()
            config_path = legacy_workspace / ".kairos" / "config.json"
            config = read_json(config_path)
            config["governance_enforcement"] = "audit"
            config["governance_audit_allows_finalization"] = True
            atomic_write_json(config_path, config)
            changed = []
            # Sufficient growth above the explicitly seeded corpus to cross the
            # engine-owned size eligibility threshold; all rows stay below1000.
            for number in range(512):
                artifact_id = f"RESEARCH_STATS_{number:04d}_L001_V01"
                relative = f"research/{artifact_id}.md"
                atomic_write_text(legacy_workspace / relative, research_document(
                    research_id=artifact_id, task_id="TASK_0001",
                    title=f"Statistics growth evidence {number}",
                    question=f"What does statistics fixture evidence {artifact_id} establish?",
                    source_uri="https://www.sqlite.org/pragma.html#pragma_optimize",
                    source_kind="internet", source_fact=f"Synthetic growth item {number} for optimizer regression only.",
                    interpretation="This fixture establishes no project or scientific outcome.",
                    workspace_id="KAIROS_LEGACY_STATS_TEST", task_path="tasks/task_TASK_0001.md",
                    goal_id="GOAL_KAIROS_001", milestone_id="MILESTONE_KAIROS_01",
                    criteria=["CRIT_KAIROS_002"], loop=1,
                ))
                changed.append(relative)
            heartbeat = run_heartbeat(legacy_workspace, requested_mode="breadth", changed_paths=changed)
            self.assertTrue(heartbeat["verified"], heartbeat)
        database = KnowledgeDatabase(database_path(legacy_workspace))
        with closing(database.connect(read_only=True)) as connection:
            count = connection.execute("SELECT count(*) FROM artifacts").fetchone()[0]
            before = connection.execute(
                "SELECT stat FROM sqlite_stat1 WHERE idx='sqlite_autoindex_artifacts_1'"
            ).fetchone()
        self.assertGreater(count, 1)
        self.assertTrue(before is None or int(before[0].split()[0]) < count, before)
        database.initialize()
        with closing(database.connect(read_only=True)) as connection:
            after = connection.execute(
                "SELECT stat FROM sqlite_stat1 WHERE idx='sqlite_autoindex_artifacts_1'"
            ).fetchone()
            self.assertIsNotNone(after)
            self.assertEqual(int(after[0].split()[0]), count)
            self.assertEqual(connection.execute("SELECT count(*) FROM artifacts").fetchone()[0], count)



    def test_statistics_maintenance_creates_missing_statistics_through_sqlite(self) -> None:
        from kairos.database import _maintain_planner_statistics
        database = KnowledgeDatabase(self.workspace / "fresh-statistics.sqlite")
        with closing(database.connect()) as connection:
            connection.execute("CREATE TABLE statistics_fixture(key TEXT PRIMARY KEY, value TEXT)")
            connection.executemany("INSERT INTO statistics_fixture VALUES(?,?)",
                                   [(str(number), "fixture") for number in range(10)])
            self.assertIsNone(connection.execute(
                "SELECT name FROM sqlite_master WHERE name='sqlite_stat1'").fetchone())
            _maintain_planner_statistics(connection)
            row = connection.execute(
                "SELECT stat FROM sqlite_stat1 WHERE idx='sqlite_autoindex_statistics_fixture_1'"
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(int(row[0].split()[0]), 10)
            connection.rollback()

    def test_legacy_statistics_maintenance_is_bounded_and_restores_connection_limit(self) -> None:
        from kairos.database import _maintain_planner_statistics
        database = KnowledgeDatabase(database_path(self.workspace))
        with closing(database.connect()) as connection:
            connection.execute("PRAGMA analysis_limit=321")
            statements = []
            connection.set_trace_callback(statements.append)
            with patch("kairos.database.sqlite3.sqlite_version_info", (3, 45, 3)):
                _maintain_planner_statistics(connection)
            self.assertIn("PRAGMA analysis_limit=1000", statements)
            self.assertIn("ANALYZE", statements)
            self.assertEqual(connection.execute("PRAGMA analysis_limit").fetchone()[0], 321)
            connection.rollback()

    def test_unsupported_statistics_engine_is_refused_before_database_open(self) -> None:
        from kairos.database import DatabaseError
        target = self.workspace / "unsupported-statistics.sqlite"
        database = KnowledgeDatabase(target)
        with patch("kairos.database.sqlite3.sqlite_version_info", (3, 31, 1)):
            with patch.object(database, "connect") as connect:
                with self.assertRaisesRegex(DatabaseError, "SQLite 3.32 or newer"):
                    database.initialize()
                connect.assert_not_called()
        self.assertFalse(target.exists())

    def test_failed_optimizer_does_not_commit_version_marker_and_closes_connection(self) -> None:
        with closing(self.database.connect(read_only=True)) as connection:
            before = tuple(connection.execute(
                "SELECT rowid, value FROM schema_meta WHERE key='schema_version'"
            ).fetchone())
        captured = []
        original_connect = sqlite3.connect
        class FailedOptimizeConnection(sqlite3.Connection):
            def execute(self, sql, *args, **kwargs):
                if sql.startswith("PRAGMA optimize") or sql == "ANALYZE":
                    raise sqlite3.OperationalError("isolated optimizer failure")
                return super().execute(sql, *args, **kwargs)
        def failing_connect(*args, **kwargs):
            kwargs["factory"] = FailedOptimizeConnection
            connection = original_connect(*args, **kwargs)
            captured.append(connection)
            self.addCleanup(connection.close)
            return connection
        with patch("sqlite3.connect", failing_connect):
            with self.assertRaisesRegex(sqlite3.OperationalError, "isolated optimizer failure"):
                self.database.initialize()
        self.assertEqual(len(captured), 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            captured[0].execute("SELECT 1")
        with closing(self.database.connect(read_only=True)) as connection:
            after = tuple(connection.execute(
                "SELECT rowid, value FROM schema_meta WHERE key='schema_version'"
            ).fetchone())
        self.assertEqual(after, before)

    def test_untraced_search_uses_only_closed_read_only_connections(self) -> None:
        captured = []
        original = KnowledgeDatabase.connect
        def capture(database, **kwargs):
            self.assertEqual(kwargs, {"read_only": True})
            connection = original(database, **kwargs)
            self.addCleanup(connection.close)
            self.assertEqual(connection.execute("PRAGMA query_only").fetchone()[0], 1)
            captured.append(connection)
            return connection
        with patch.object(KnowledgeDatabase, "connect", capture):
            with patch.object(KnowledgeDatabase, "initialize", side_effect=AssertionError("read-only search must not initialize")):
                result = search_database(self.database, "workspace authority", record_trace=False)
        self.assertTrue(result["results"])
        self.assertTrue(captured)
        for connection in captured:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

    def test_strict_reconciliation_closes_its_real_connection_before_return(self) -> None:
        from kairos.reconcile import reconcile_documents
        captured = []
        original = KnowledgeDatabase.connect
        def capture(database, **kwargs):
            connection = original(database, **kwargs)
            self.addCleanup(connection.close)
            captured.append(connection)
            return connection
        enabled = gc.isenabled()
        gc.disable()
        try:
            with patch.object(KnowledgeDatabase, "connect", capture):
                result = reconcile_documents(self.workspace, verify_content_hashes=True)
            self.assertEqual(len(captured), 1)
            self.assertFalse(result.missing)
            with self.assertRaises(sqlite3.ProgrammingError):
                captured[0].execute("SELECT 1")
        finally:
            if enabled:
                gc.enable()

    def test_strict_reconciliation_closes_connection_when_query_or_iteration_fails(self) -> None:
        from kairos.reconcile import reconcile_documents
        original = KnowledgeDatabase.connect
        for failure in ("query", "iteration"):
            captured = []
            class QueryFailure:
                def __init__(self, connection):
                    self.connection = connection
                def execute(self, sql):
                    if failure == "query":
                        raise RuntimeError("isolated query failure")
                    cursor = self.connection.execute(sql)
                    def rows():
                        yield next(iter(cursor))
                        raise RuntimeError("isolated iteration failure")
                    return rows()
                def close(self):
                    self.connection.close()
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    return self.connection.__exit__(*args)
            def capture(database, **kwargs):
                connection = original(database, **kwargs)
                self.addCleanup(connection.close)
                captured.append(connection)
                return QueryFailure(connection)
            enabled = gc.isenabled()
            gc.disable()
            try:
                with self.subTest(failure=failure):
                    with patch.object(KnowledgeDatabase, "connect", capture):
                        with self.assertRaisesRegex(RuntimeError, "isolated " + failure + " failure"):
                            reconcile_documents(self.workspace, verify_content_hashes=True)
                    self.assertEqual(len(captured), 1)
                    with self.assertRaises(sqlite3.ProgrammingError):
                        captured[0].execute("SELECT 1")
            finally:
                if enabled:
                    gc.enable()

    def test_strict_reconciliation_detects_same_size_same_mtime_source_drift(self) -> None:
        from kairos.reconcile import reconcile_documents
        path = next((self.workspace / "reports").glob("*.md"))
        initial = path.read_bytes()
        self.assertIn(b"Capsule:", initial)
        stat = path.stat()
        altered = initial.replace(b"Capsule:", b"Copsule:", 1)
        self.assertEqual(len(initial), len(altered))
        path.write_bytes(altered)
        os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        fast = reconcile_documents(self.workspace)
        strict = reconcile_documents(self.workspace, verify_content_hashes=True)
        self.assertNotIn(path.resolve(), fast.changed)
        self.assertIn(path.resolve(), strict.changed)

    def test_causal_question_returns_root_cause_and_depth_chain(self) -> None:
        payload = search_database(
            self.database,
            "Why can metadata become stale after an out-of-band document write?",
            mode="depth",
            max_hops=3,
            record_trace=False,
        )
        self.assertEqual(payload["primary"]["artifact_id"], "BUG_0001_L001_V01")
        self.assertEqual(payload["primary"]["section_id"], "s-root-cause")
        chain = [(item["via"], item["section_id"]) for item in payload["context_chase"]]
        self.assertGreaterEqual(len(chain), 2)
        self.assertEqual(chain[0], ("next", "s-resolution"))
        self.assertEqual(chain[1], ("validated_by", "s-regression"))

    def test_exact_identifier_returns_task_sections(self) -> None:
        payload = search_database(
            self.database,
            "What must TASK_0001 achieve?",
            mode="breadth",
            record_trace=False,
        )
        self.assertTrue(any(item["artifact_id"] == "TASK_0001" for item in payload["results"]))
        self.assertIn("TASK_0001", payload["query_frame"]["exact_identifiers"])

    def test_query_handles_are_english(self) -> None:
        connection = self.database.connect(read_only=True)
        try:
            languages = {row[0] for row in connection.execute("SELECT DISTINCT language FROM query_handles")}
        finally:
            connection.close()
        self.assertEqual(languages, {"en"})

    def test_architecture_placement_and_contextual_knowledge_intents_are_explicit(self) -> None:
        frame = compile_query(
            "Where should I put future cultural knowledge in the KAIROS architecture?"
        )
        self.assertIn("architecture", frame.intents)
        self.assertIn("content_placement", frame.intents)
        self.assertIn("contextual_knowledge", frame.intents)
        self.assertIn("belongs_to", frame.preferred_relations)
        self.assertIn("derived_from", frame.preferred_relations)

        promotion = compile_query(
            "How does a new document become searchable without a full scan?"
        )
        self.assertIn("promotion", promotion.intents)

        authority = compile_query("Which source decides whether KAIROS may finalize?")
        self.assertIn("authority", authority.intents)

    def test_external_research_enters_the_same_heartbeat_search_graph(self) -> None:
        path = self.workspace / "research" / "RESEARCH_9001_L001_V01.md"
        question = "Which source fact explains why context metadata must be promoted in the same heartbeat?"
        atomic_write_text(
            path,
            research_document(
                research_id="RESEARCH_9001_L001_V01",
                task_id="TASK_0001",
                title="External evidence ingestion",
                question=question,
                source_uri="https://docs.python.org/3/library/sqlite3.html",
                source_kind="internet",
                source_fact="The bounded source fact distinguishes durable source records from a delayed derived search projection.",
                interpretation="KAIROS should promote the derived projection before the heartbeat can be verified.",
                workspace_id="KAIROS_TEST",
                task_path="tasks/task_TASK_0001.md",
                goal_id="GOAL_KAIROS_001",
                milestone_id="MILESTONE_KAIROS_01",
                criteria=["CRIT_KAIROS_002"],
                loop=1,
            ),
        )
        heartbeat = run_heartbeat(
            self.workspace,
            requested_mode="breadth",
            changed_paths=["research/RESEARCH_9001_L001_V01.md"],
        )
        self.assertTrue(heartbeat["verified"])
        payload = search_database(self.database, question, mode="breadth", record_trace=False)
        self.assertEqual(payload["primary"]["artifact_id"], "RESEARCH_9001_L001_V01")
        self.assertEqual(payload["primary"]["section_id"], "s-fact")



class CriterionAcceptanceTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.database = KnowledgeDatabase(database_path(self.workspace))

    def goal(self):
        return read_json(self.workspace / "goals/GOAL_KAIROS_001.json")

    def coverage(self):
        from kairos.goals import coverage_report
        return {row["criterion_id"]: row for row in coverage_report(self.database)}

    def report(self, *, accepted=(), criteria=("CRIT_KAIROS_002", "CRIT_KAIROS_003"), identity="REPORT_BOUND_001"):
        from kairos.goals import criterion_contract_sha256
        from kairos.templates import report_document
        bindings = [{"criterion_id": criterion,
                     "contract_sha256": criterion_contract_sha256(self.goal(), criterion),
                     "evidence_section": "s-evidence"} for criterion in accepted]
        relative = "reports/report_" + identity.removeprefix("REPORT_") + ".md"
        text = report_document(report_id=identity, task_id="TASK_0001", title="Explicit criterion evidence",
            workspace_id="KAIROS_TEST", goal_id="GOAL_KAIROS_001", milestone_id="MILESTONE_KAIROS_01",
            criteria=list(criteria), task_path="tasks/task_TASK_0001.md", loop=1, state="success",
            outcome="The named bounded operation succeeded; only explicit bindings claim criterion acceptance.",
            evidence="Executed fixture proof belongs only to the explicitly selected criteria.",
            limitations="No other criterion or product release is accepted.", criterion_acceptance=bindings)
        atomic_write_text(self.workspace / relative, text)
        result = run_heartbeat(self.workspace, requested_mode="verify", changed_paths=[relative])
        self.assertTrue(result["verified"], result)
        return relative

    def test_success_report_without_acceptance_is_searchable_but_never_accepts(self):
        self.report()
        coverage = self.coverage()
        for criterion in ("CRIT_KAIROS_002", "CRIT_KAIROS_003"):
            self.assertFalse(coverage[criterion]["requirements_met"])
            self.assertEqual(coverage[criterion]["accepted_report_count"], 0)
            self.assertGreaterEqual(coverage[criterion]["unbound_success_report_count"], 1)
        with closing(self.database.connect(read_only=True)) as connection:
            self.assertEqual(connection.execute(
                "SELECT DISTINCT coverage_state FROM goal_coverage WHERE artifact_id='REPORT_BOUND_001'"
            ).fetchall()[0][0], "referenced")
        self.assertEqual(search_database(self.database, "REPORT_BOUND_001", record_trace=False)["primary"]["artifact_id"], "REPORT_BOUND_001")

    def test_only_explicit_selected_criterion_is_accepted(self):
        self.report(accepted=("CRIT_KAIROS_002",))
        coverage = self.coverage()
        self.assertTrue(coverage["CRIT_KAIROS_002"]["requirements_met"])
        self.assertEqual(coverage["CRIT_KAIROS_002"]["accepted_report_count"], 1)
        self.assertFalse(coverage["CRIT_KAIROS_003"]["requirements_met"])
        with closing(self.database.connect(read_only=True)) as connection:
            row = connection.execute(
                "SELECT section_id,evidence_note FROM goal_coverage WHERE artifact_id='REPORT_BOUND_001' AND criterion_id='CRIT_KAIROS_002'"
            ).fetchone()
        self.assertEqual(row["section_id"], "s-evidence")
        self.assertEqual(read_json(self.workspace / ".kairos/goal_manifest.json")["schema"], "kairos-goal-reconciliation-manifest/v1")
        import json
        self.assertEqual(json.loads(row["evidence_note"])["status"], "CURRENT")

    def test_goal_contract_edit_invalidates_read_and_native_sql_without_repromoting_report(self):
        self.report(accepted=("CRIT_KAIROS_002",))
        with closing(self.database.connect(read_only=True)) as connection:
            receipts = [tuple(row) for row in connection.execute(
                "SELECT receipt_id,receipt_json FROM promotion_receipts WHERE artifact_id='REPORT_BOUND_001'")]
        goal = self.goal()
        goal["milestones"][0]["criteria"][1]["evidence_required"] += " New required counterexample."
        atomic_write_json(self.workspace / "goals/GOAL_KAIROS_001.json", goal)
        result = run_heartbeat(self.workspace, requested_mode="verify", use_reconciliation=True)
        self.assertTrue(result["verified"], result)
        coverage = self.coverage()["CRIT_KAIROS_002"]
        self.assertFalse(coverage["requirements_met"])
        self.assertEqual(coverage["stale_acceptance_count"], 1)
        with closing(self.database.connect(read_only=True)) as connection:
            self.assertEqual([tuple(row) for row in connection.execute(
                "SELECT receipt_id,receipt_json FROM promotion_receipts WHERE artifact_id='REPORT_BOUND_001'")], receipts)
            self.assertEqual(connection.execute(
                "SELECT coverage_state FROM goal_coverage WHERE artifact_id='REPORT_BOUND_001' AND criterion_id='CRIT_KAIROS_002'"
            ).fetchone()[0], "referenced")

    def test_legacy_sql_migration_is_idempotent_and_read_does_not_trust_old_success_rows(self):
        from kairos.goals import sync_goal_files
        self.report()
        # Only this disposable projection simulates the pre-fix implicit rows.
        with closing(self.database.connect()) as connection:
            connection.execute("UPDATE goal_coverage SET coverage_state='evidenced',evidence_note='legacy implicit success' WHERE artifact_id='REPORT_BOUND_001'")
            connection.commit()
        self.assertFalse(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])
        sync_goal_files(self.workspace, self.database)
        with closing(self.database.connect(read_only=True)) as connection:
            first = [tuple(row) for row in connection.execute("SELECT * FROM goal_coverage ORDER BY criterion_id,artifact_id,section_id")]
        self.database = KnowledgeDatabase(database_path(self.workspace))
        sync_goal_files(self.workspace, self.database)
        with closing(self.database.connect(read_only=True)) as connection:
            second = [tuple(row) for row in connection.execute("SELECT * FROM goal_coverage ORDER BY criterion_id,artifact_id,section_id")]
        self.assertEqual(second, first)
        self.assertFalse(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])

    def test_reconciliation_failure_rolls_back_then_native_restart_recovers(self):
        from kairos.goals import project_goal_coverage, sync_goal_files
        self.report()
        with closing(self.database.connect()) as connection:
            connection.execute("UPDATE goal_coverage SET coverage_state='evidenced',evidence_note='legacy' WHERE artifact_id='REPORT_BOUND_001'")
            connection.commit()
            before = [tuple(row) for row in connection.execute("SELECT * FROM goal_coverage ORDER BY criterion_id,artifact_id,section_id")]
        def interrupted(connection, metadata, now):
            result = project_goal_coverage(connection, metadata, now)
            if metadata["id"] == "REPORT_BOUND_001":
                raise RuntimeError("injected reconciliation interruption")
            return result
        with patch("kairos.goals.project_goal_coverage", side_effect=interrupted):
            with self.assertRaisesRegex(RuntimeError, "injected reconciliation"):
                sync_goal_files(self.workspace, self.database)
        with closing(self.database.connect(read_only=True)) as connection:
            self.assertEqual([tuple(row) for row in connection.execute("SELECT * FROM goal_coverage ORDER BY criterion_id,artifact_id,section_id")], before)
        self.assertFalse(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])
        self.database = KnowledgeDatabase(database_path(self.workspace))
        sync_goal_files(self.workspace, self.database)
        with closing(self.database.connect(read_only=True)) as connection:
            self.assertEqual(connection.execute(
                "SELECT DISTINCT coverage_state FROM goal_coverage WHERE artifact_id='REPORT_BOUND_001'"
            ).fetchall()[0][0], "referenced")

    def test_contract_hash_binds_semantics_and_criterion_but_not_lifecycle(self):
        from kairos.goals import criterion_contract_sha256, GoalError
        import json
        goal = self.goal()
        original = criterion_contract_sha256(goal, "CRIT_KAIROS_002")
        self.assertNotEqual(original, criterion_contract_sha256(goal, "CRIT_KAIROS_003"))
        self.assertEqual(original, criterion_contract_sha256(json.loads(json.dumps(goal, indent=4)), "CRIT_KAIROS_002"))
        closed = json.loads(json.dumps(goal))
        closed["state"] = "completed"
        for milestone in closed["milestones"]:
            milestone["state"] = "completed"
            for criterion in milestone["criteria"]:
                criterion["state"] = "completed"
        self.assertEqual(original, criterion_contract_sha256(closed, "CRIT_KAIROS_002"))
        changed = json.loads(json.dumps(goal))
        changed["objective"] += " Additional contractual obligation."
        self.assertNotEqual(original, criterion_contract_sha256(changed, "CRIT_KAIROS_002"))
        with self.assertRaises(GoalError):
            criterion_contract_sha256(goal, "CRIT_NOT_PRESENT")

    def test_real_reconciliation_process_death_preserves_projection_then_native_retry_migrates(self):
        import subprocess, sys
        from pathlib import Path
        from kairos.goals import sync_goal_files
        self.report()
        with closing(self.database.connect()) as connection:
            connection.execute("UPDATE goal_coverage SET coverage_state='evidenced',evidence_note='legacy' WHERE artifact_id='REPORT_BOUND_001'")
            connection.commit()
            before = [tuple(row) for row in connection.execute("SELECT * FROM goal_coverage ORDER BY criterion_id,artifact_id,section_id")]
        script = '''
import os,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,sys.argv[1])
from kairos.database import KnowledgeDatabase
from kairos.goals import project_goal_coverage,sync_goal_files
from kairos.workspace import database_path
workspace=Path(sys.argv[2])
def interrupted(connection,metadata,now):
    result=project_goal_coverage(connection,metadata,now)
    if metadata['id']=='REPORT_BOUND_001':
        os._exit(74)
    return result
with patch('kairos.goals.project_goal_coverage',side_effect=interrupted):
    sync_goal_files(workspace,KnowledgeDatabase(database_path(workspace)))
'''
        result = subprocess.run([sys.executable, "-B", "-c", script,
            str(Path(__file__).resolve().parents[1]), str(self.workspace)], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 74, result.stderr.decode(errors="replace"))
        with closing(self.database.connect(read_only=True)) as connection:
            self.assertEqual([tuple(row) for row in connection.execute("SELECT * FROM goal_coverage ORDER BY criterion_id,artifact_id,section_id")], before)
        self.assertFalse(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])
        sync_goal_files(self.workspace, self.database)
        with closing(self.database.connect(read_only=True)) as connection:
            self.assertEqual(connection.execute("SELECT DISTINCT coverage_state FROM goal_coverage WHERE artifact_id='REPORT_BOUND_001'").fetchall()[0][0], "referenced")

    def test_completed_legacy_criterion_requires_explicit_current_contract_migration(self):
        from kairos.goals import sync_goal_files
        from kairos.health import health_audit
        self.report()
        goal = self.goal()
        goal["milestones"][0]["criteria"][1]["state"] = "completed"
        atomic_write_json(self.workspace / "goals/GOAL_KAIROS_001.json", goal)
        sync_goal_files(self.workspace, self.database)
        self.assertEqual(self.coverage()["CRIT_KAIROS_002"]["declared_state"], "completed")
        self.assertFalse(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])
        self.assertTrue(any("CRIT_KAIROS_002" in failure for failure in health_audit(self.workspace)["failures"]))
        self.report(accepted=("CRIT_KAIROS_002",), identity="REPORT_MIGRATED_001")
        self.assertTrue(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])
        self.assertFalse(any("CRIT_KAIROS_002" in failure for failure in health_audit(self.workspace)["failures"]))

    def test_missing_projected_evidence_section_never_accepts_a_current_binding(self):
        from kairos.goals import GoalError, sync_goal_files
        self.report(accepted=("CRIT_KAIROS_002",))
        # Corrupt only this isolated derived projection; keep source unchanged.
        with closing(self.database.connect()) as connection:
            connection.execute("DELETE FROM sections WHERE artifact_id='REPORT_BOUND_001' AND section_id='s-evidence'")
            connection.commit()
        self.assertFalse(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])
        with self.assertRaisesRegex(GoalError, "acceptance section is absent"):
            sync_goal_files(self.workspace, self.database)

    def test_source_only_native_rebuild_preserves_explicit_acceptance(self):
        import shutil, tempfile
        from pathlib import Path
        from kairos.cli import build_parser, execute
        from kairos.goals import coverage_report
        self.report(accepted=("CRIT_KAIROS_002",))
        with tempfile.TemporaryDirectory(prefix="criterion-rebuild-") as directory:
            rebuilt = Path(directory) / "workspace"
            rebuilt.mkdir()
            shutil.copy2(self.workspace / "AGENTS.md", rebuilt / "AGENTS.md")
            (rebuilt / ".kairos").mkdir()
            shutil.copy2(self.workspace / ".kairos/config.json", rebuilt / ".kairos/config.json")
            for root in ("tasks", "reports", "bugs", "code", "decisions", "research", "docs", "goals"):
                if (self.workspace / root).exists():
                    shutil.copytree(self.workspace / root, rebuilt / root)
            result, code = execute(build_parser().parse_args(["rebuild-derived", "--workspace", str(rebuilt)]))
            self.assertEqual(code, 0, result)
            coverage = {row["criterion_id"]: row for row in coverage_report(KnowledgeDatabase(database_path(rebuilt)))}
            self.assertTrue(coverage["CRIT_KAIROS_002"]["requirements_met"])
            self.assertFalse(coverage["CRIT_KAIROS_003"]["requirements_met"])

    def test_missing_stale_malformed_and_partial_bindings_cannot_accept(self):
        from kairos.frontmatter import split_frontmatter, validate_metadata, HeaderError
        from kairos.promoter import prepare_document, PromotionError
        import copy
        relative = self.report(accepted=("CRIT_KAIROS_002",))
        metadata = split_frontmatter((self.workspace / relative).read_text(encoding="utf-8")).metadata
        for mutation in ("state", "foreign", "duplicate", "digest", "field"):
            invalid = copy.deepcopy(metadata)
            if mutation == "state":
                invalid["state"] = "partial"
            elif mutation == "foreign":
                invalid["criterion_acceptance"][0]["criterion_id"] = "CRIT_NOT_DECLARED"
            elif mutation == "duplicate":
                invalid["criterion_acceptance"] *= 2
            elif mutation == "digest":
                invalid["criterion_acceptance"][0]["contract_sha256"] = "0"
            else:
                invalid["criterion_acceptance"][0]["invented_permission"] = True
            with self.subTest(mutation=mutation):
                with self.assertRaises(HeaderError):
                    validate_metadata(invalid)
        text = (self.workspace / relative).read_text(encoding="utf-8")
        atomic_write_text(self.workspace / relative, text.replace('evidence_section = "s-evidence"', 'evidence_section = "s-absent"'))
        with self.assertRaises(PromotionError):
            prepare_document(self.workspace / relative, self.workspace)

    def test_native_report_cli_requires_explicit_unique_selected_acceptance(self):
        from kairos.cli import build_parser, execute
        from kairos.frontmatter import split_frontmatter
        args = ["new-report", "--workspace", str(self.workspace), "--id", "REPORT_CLI_BOUND_001", "--task", "TASK_0001",
                "--title", "Explicit native acceptance", "--goal", "GOAL_KAIROS_001", "--milestone", "MILESTONE_KAIROS_01",
                "--criteria", "CRIT_KAIROS_002,CRIT_KAIROS_003", "--state", "success",
                "--outcome", "The explicitly named fixture criterion passes.", "--evidence", "Bound fixture evidence only.",
                "--accept-criterion", "CRIT_KAIROS_002"]
        result, code = execute(build_parser().parse_args(args))
        self.assertEqual(code, 0, result)
        self.assertTrue(self.coverage()["CRIT_KAIROS_002"]["requirements_met"])
        self.assertFalse(self.coverage()["CRIT_KAIROS_003"]["requirements_met"])
        path = self.workspace / "reports/report_CLI_BOUND_001.md"
        self.assertEqual(len(split_frontmatter(path.read_text(encoding="utf-8")).metadata["criterion_acceptance"]), 1)
        duplicate = args.copy()
        duplicate[duplicate.index("REPORT_CLI_BOUND_001")] = "REPORT_CLI_DUPLICATE_001"
        with self.assertRaises(ValueError):
            execute(build_parser().parse_args(duplicate + ["--accept-criterion", "CRIT_KAIROS_002"]))
        self.assertFalse((self.workspace / "reports/report_CLI_DUPLICATE_001.md").exists())

if __name__ == "__main__":
    unittest.main()
