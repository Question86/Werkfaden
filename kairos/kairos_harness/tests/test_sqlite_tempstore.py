from __future__ import annotations

import unittest
import hashlib
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from kairos.database import DatabaseError, KnowledgeDatabase, SCHEMA_SQL
from kairos.promoter import PromotionError, promote_document
from kairos.templates import report_document
from kairos.util import atomic_write_text
from kairos.workspace import database_path

from support import WorkspaceTestCase


class SQLiteTempStoreTests(WorkspaceTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.database = KnowledgeDatabase(database_path(self.workspace))
        self.path = self.workspace / "reports" / "REPORT_TEMPSTORE_L001_V01.md"

    def _write_report(self, *, revision: int = 1, outcome: str = "Temp-store promotion test.", criteria: list[str] | None = None) -> None:
        atomic_write_text(
            self.path,
            report_document(
                report_id="REPORT_TEMPSTORE_L001_V01",
                task_id="TASK_0001",
                title="SQLite temp-store promotion",
                workspace_id="KAIROS_TEST",
                goal_id="GOAL_KAIROS_001",
                milestone_id="MILESTONE_KAIROS_01",
                criteria=criteria or [],
                task_path="tasks/task_TASK_0001.md",
                loop=1,
                revision=revision,
                outcome=outcome,
                evidence="The governed connection and relation write set are under test.",
            ),
        )

    def test_every_governed_connection_pins_temp_store_to_memory(self) -> None:
        self.database.initialize()
        writable = self.database.connect()
        try:
            self.assertEqual(writable.execute("PRAGMA temp_store").fetchone()[0], 2)
        finally:
            writable.close()

        read_only = self.database.connect(read_only=True)
        try:
            self.assertEqual(read_only.execute("PRAGMA temp_store").fetchone()[0], 2)
        finally:
            read_only.close()

    def test_failed_relation_promotion_retries_same_event_and_is_idempotent(self) -> None:
        self._write_report()

        import kairos.promoter as promoter_module

        original_verify = promoter_module._verify_contracts
        calls = 0

        def fail_once(connection, metadata):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise PromotionError("forced relation-promotion failure")
            return original_verify(connection, metadata)

        with patch.object(promoter_module, "_verify_contracts", side_effect=fail_once):
            with self.assertRaises(PromotionError):
                promote_document(self.path, self.workspace, self.database)

            connection = self.database.connect(read_only=True)
            try:
                self.assertEqual(
                    connection.execute(
                        "SELECT count(*) FROM artifacts WHERE artifact_id=?",
                        ("REPORT_TEMPSTORE_L001_V01",),
                    ).fetchone()[0],
                    0,
                )
                failed = connection.execute(
                    "SELECT event_id,status FROM promotion_events WHERE artifact_id=?",
                    ("REPORT_TEMPSTORE_L001_V01",),
                ).fetchone()
            finally:
                connection.close()
            self.assertIsNotNone(failed)
            self.assertEqual(failed["status"], "failed")

            receipt = promote_document(self.path, self.workspace, self.database)
            replay = promote_document(self.path, self.workspace, self.database)

        self.assertTrue(receipt["verified"])
        self.assertEqual(replay["receipt_id"], receipt["receipt_id"])
        self.assertEqual(self.database.pending_counts(), (0, 0))
        connection = self.database.connect(read_only=True)
        try:
            rows = connection.execute(
                "SELECT event_id,status FROM promotion_events WHERE artifact_id=?",
                ("REPORT_TEMPSTORE_L001_V01",),
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["event_id"], failed["event_id"])
        self.assertEqual(rows[0]["status"], "applied")

    def test_relation_replacement_accepts_a_larger_revision(self) -> None:
        self._write_report()
        first = promote_document(self.path, self.workspace, self.database)
        self._write_report(revision=2, outcome="Temp-store promotion test, revised.")
        second = promote_document(self.path, self.workspace, self.database)

        self.assertNotEqual(first["receipt_id"], second["receipt_id"])
        self.assertEqual(self.database.pending_counts(), (0, 0))
        connection = self.database.connect(read_only=True)
        try:
            revisions = connection.execute(
                "SELECT revision FROM artifact_revisions WHERE artifact_id=? ORDER BY revision",
                ("REPORT_TEMPSTORE_L001_V01",),
            ).fetchall()
            relations = connection.execute(
                "SELECT count(*) FROM relations WHERE source_artifact_id=?",
                ("REPORT_TEMPSTORE_L001_V01",),
            ).fetchone()[0]
            current = connection.execute(
                "SELECT revision FROM artifacts WHERE artifact_id=?",
                ("REPORT_TEMPSTORE_L001_V01",),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual([row["revision"] for row in revisions], [1, 2])
        self.assertEqual(relations, 1)
        self.assertEqual(current, 2)


class SchemaInitializationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix="kairos-schema-atomic-")
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "fixture.sqlite"

    def _seed(self, version: str) -> None:
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("CREATE TABLE schema_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            connection.execute("INSERT INTO schema_meta VALUES('schema_version', ?)", (version,))
            connection.execute("CREATE TABLE canary(value TEXT NOT NULL)")
            connection.execute("INSERT INTO canary VALUES('preserve this evidence')")
            connection.commit()

    def _snapshot(self):
        with closing(sqlite3.connect(self.path)) as connection:
            return (
                hashlib.sha256(self.path.read_bytes()).hexdigest(),
                connection.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall(),
                connection.execute("SELECT rowid,key,value FROM schema_meta ORDER BY key").fetchall(),
                connection.execute("SELECT * FROM canary").fetchall(),
                connection.execute("PRAGMA journal_mode").fetchone(),
            )

    def _assert_unchanged(self, before) -> None:
        after = self._snapshot()
        # Fail on a bounded digest first; unittest's diff of complete database
        # byte reprs can dwarf the useful failure evidence.
        self.assertEqual(after[0], before[0], "database file bytes changed")
        self.assertEqual(after[1:], before[1:])

    def test_unknown_versions_refuse_without_persistent_changes(self) -> None:
        for version in ("kairos-db/v999999", "kairos-db/v0", "invalid", ""):
            with self.subTest(version=version):
                if self.path.exists():
                    self.path.unlink()
                self._seed(version)
                before = self._snapshot()
                with self.assertRaises(DatabaseError):
                    KnowledgeDatabase(self.path).initialize()
                self._assert_unchanged(before)
                self.assertFalse(self.path.with_name(self.path.name + "-wal").exists())

    def test_late_ddl_failure_rolls_back_catalog_data_marker_and_journal(self) -> None:
        self._seed("kairos-db/v1")
        before = self._snapshot()
        last_table = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA_SQL)[-1]
        original_connect = sqlite3.connect
        handles = []
        admitted = []

        def authorize(action, name, *unused):
            if action == sqlite3.SQLITE_CREATE_TABLE:
                if name == last_table:
                    return sqlite3.SQLITE_DENY
                admitted.append(name)
            return sqlite3.SQLITE_OK

        def connect(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            connection.set_authorizer(authorize)
            handles.append(connection)
            self.addCleanup(connection.close)
            return connection

        with patch("sqlite3.connect", side_effect=connect):
            with self.assertRaisesRegex(sqlite3.DatabaseError, "not authorized"):
                KnowledgeDatabase(self.path).initialize()
        self.assertGreater(len(admitted), 5)
        self._assert_unchanged(before)
        for connection in handles:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")
        # Retry the same input after removing the actual SQLite denial.
        KnowledgeDatabase(self.path).initialize()
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertIsNotNone(connection.execute(
                "SELECT 1 FROM sqlite_master WHERE name=?", (last_table,)
            ).fetchone())
            self.assertEqual(connection.execute("SELECT * FROM canary").fetchall(), before[3])

    def test_planner_failure_rolls_back_new_schema_and_closes_handle(self) -> None:
        self._seed("kairos-db/v1")
        before = self._snapshot()
        original_connect = sqlite3.connect
        handles = []

        class FailedPlanner(sqlite3.Connection):
            def execute(self, sql, *args, **kwargs):
                if sql.startswith("PRAGMA optimize") or sql == "ANALYZE":
                    raise sqlite3.OperationalError("planner failed after schema DDL")
                return super().execute(sql, *args, **kwargs)

        def connect(*args, **kwargs):
            connection = original_connect(*args, factory=FailedPlanner, **kwargs)
            handles.append(connection)
            self.addCleanup(connection.close)
            return connection

        with patch("sqlite3.connect", side_effect=connect):
            with self.assertRaisesRegex(sqlite3.OperationalError, "planner failed"):
                KnowledgeDatabase(self.path).initialize()
        self._assert_unchanged(before)
        for connection in handles:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

    def test_legacy_initialization_replay_preserves_rows_and_marker_identity(self) -> None:
        self._seed("kairos-db/v1")
        database = KnowledgeDatabase(self.path)
        database.initialize()
        before = self._snapshot()
        database.initialize()
        after = self._snapshot()
        self.assertEqual(after[1:], before[1:])
        self.assertEqual(after[2], [(1, "schema_version", "kairos-db/v2")])
        self.assertEqual(after[3], [("preserve this evidence",)])
        with closing(database.connect()) as connection:
            self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(connection.execute("PRAGMA temp_store").fetchone()[0], 2)

    def test_connection_setup_failure_closes_handle(self) -> None:
        original_connect = sqlite3.connect
        handles = []

        class FailedSetup(sqlite3.Connection):
            def execute(self, sql, *args, **kwargs):
                if sql == "PRAGMA temp_store=MEMORY":
                    raise sqlite3.OperationalError("connection setup failed")
                return super().execute(sql, *args, **kwargs)

        def connect(*args, **kwargs):
            connection = original_connect(*args, factory=FailedSetup, **kwargs)
            handles.append(connection)
            self.addCleanup(connection.close)
            return connection

        with patch("sqlite3.connect", side_effect=connect):
            for action in (KnowledgeDatabase(self.path).initialize, KnowledgeDatabase(self.path).connect):
                with self.assertRaisesRegex(sqlite3.OperationalError, "connection setup failed"):
                    action()
        self.assertEqual(len(handles), 2)
        for connection in handles:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
