from __future__ import annotations

import unittest
import sqlite3
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from kairos.backup import BackupError, create_backup, recover_artifact_revisions
from kairos.database import KnowledgeDatabase
from kairos.frontmatter import split_frontmatter
from kairos.promoter import PromotionError, promote_document
from kairos.recovery import _derived_paths, rebuild_derived_state
from kairos.util import atomic_write_text
from kairos.workspace import database_path

from support import WorkspaceTestCase


class RevisionRecoveryTests(WorkspaceTestCase):
    def _check_backup_lifetime(self, stage=None) -> None:
        real_sql_connect = sqlite3.connect
        real_public_connect = KnowledgeDatabase.connect
        source_scope = False
        handles = []
        backup_calls = []
        fault_hits = []
        fault = sqlite3.OperationalError(f"isolated backup {stage}")

        class TrackedConnection(sqlite3.Connection):
            def backup(self, target, *, pages=-1, progress=None, name="main", sleep=0.250):
                backup_calls.append((pages, sleep))
                if stage == "backup":
                    fault_hits.append(stage)
                    raise fault
                return super().backup(target, pages=pages, progress=progress, name=name, sleep=sleep)

            def close(self):
                super().close()
                if self.role == "destination" and stage == "destination_close" and not self.close_faulted:
                    self.close_faulted = True
                    fault_hits.append(stage)
                    raise fault

        def public_connect(database, *args, **kwargs):
            nonlocal source_scope
            if not kwargs.get("read_only"):
                return real_public_connect(database, *args, **kwargs)
            source_scope = True
            try:
                return real_public_connect(database, *args, **kwargs)
            finally:
                source_scope = False

        def connect(path, *args, **kwargs):
            is_destination = (
                isinstance(path, Path) and path.name == "kairos.db"
                and path.parent.name.startswith(".BACKUP_") and path.parent.name.endswith(".partial")
            )
            if not source_scope and not is_destination:
                return real_sql_connect(path, *args, **kwargs)
            role = "source" if source_scope else "destination"
            if stage == role + "_open":
                fault_hits.append(stage)
                raise fault
            connection = real_sql_connect(path, *args, factory=TrackedConnection, **kwargs)
            connection.role = role
            connection.close_faulted = False
            handles.append(connection)
            return connection

        try:
            with patch.object(KnowledgeDatabase, "connect", public_connect), patch("sqlite3.connect", side_effect=connect):
                if stage is None:
                    result = create_backup(self.workspace)
                    self.assertTrue(result["verification"]["verified"])
                else:
                    with self.assertRaises(sqlite3.OperationalError) as caught:
                        create_backup(self.workspace)
                    self.assertIs(caught.exception, fault)
                    self.assertEqual(fault_hits, [stage])
            expected = 0 if stage == "source_open" else 1 if stage == "destination_open" else 2
            self.assertEqual(len(handles), expected)
            for connection in handles:
                with self.assertRaises(sqlite3.ProgrammingError):
                    connection.execute("SELECT 1")
            self.assertEqual(backup_calls, [] if stage in {"source_open", "destination_open"} else [(128, 0.05)])
            self.assertEqual(list((self.workspace / "backups").glob(".*.partial")), [])
            with closing(real_sql_connect(database_path(self.workspace))) as source:
                self.assertGreater(source.execute("SELECT count(*) FROM artifacts").fetchone()[0], 0)
        finally:
            for connection in handles:
                sqlite3.Connection.close(connection)

    def test_source_factory_failure_leaves_no_partial_backup(self) -> None:
        self._check_backup_lifetime("source_open")

    def test_destination_factory_failure_closes_source(self) -> None:
        self._check_backup_lifetime("destination_open")

    def test_backup_failure_closes_source_and_destination(self) -> None:
        self._check_backup_lifetime("backup")

    def test_destination_close_failure_still_closes_source(self) -> None:
        self._check_backup_lifetime("destination_close")

    def test_successful_backup_closes_pair_and_verifies_package(self) -> None:
        self._check_backup_lifetime()

    def _task_revision_two_backup(self) -> tuple[str, KnowledgeDatabase]:
        path = self.workspace / "tasks" / "task_TASK_0001.md"
        revised = path.read_text(encoding="utf-8").replace(
            "revision = 1", "revision = 2", 1
        )
        atomic_write_text(path, revised)
        database = KnowledgeDatabase(database_path(self.workspace))
        receipt = promote_document(path, self.workspace, database)
        self.assertTrue(receipt["verified"])
        backup = create_backup(self.workspace, keep=3)
        self.assertTrue(backup["verification"]["verified"])
        return backup["backup_id"], database

    @staticmethod
    def _delete_revision(database: KnowledgeDatabase, artifact_id: str, revision: int) -> None:
        with database.transaction() as connection:
            connection.execute(
                "DELETE FROM artifact_revisions WHERE artifact_id=? AND revision=?",
                (artifact_id, revision),
            )

    def test_verified_backup_recovers_exact_revision_and_replay_is_idempotent(self) -> None:
        backup_id, database = self._task_revision_two_backup()
        self._delete_revision(database, "TASK_0001", 1)

        recovered = recover_artifact_revisions(
            self.workspace,
            backup_id=backup_id,
            revision_identities=["TASK_0001@1"],
        )
        self.assertTrue(recovered["verified"])
        self.assertEqual([row["identity"] for row in recovered["inserted"]], ["TASK_0001@1"])

        replay = recover_artifact_revisions(
            self.workspace,
            backup_id=backup_id,
            revision_identities=["TASK_0001@1"],
        )
        self.assertEqual(replay["inserted"], [])
        self.assertEqual(
            [row["identity"] for row in replay["already_present"]],
            ["TASK_0001@1"],
        )

    def test_missing_backup_revision_aborts_without_partial_insert(self) -> None:
        backup_id, database = self._task_revision_two_backup()
        self._delete_revision(database, "TASK_0001", 1)

        with self.assertRaises(BackupError):
            recover_artifact_revisions(
                self.workspace,
                backup_id=backup_id,
                revision_identities=["TASK_0001@1", "TASK_0001@999"],
            )
        connection = database.connect(read_only=True)
        try:
            count = connection.execute(
                "SELECT count(*) FROM artifact_revisions WHERE artifact_id='TASK_0001' AND revision=1"
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(count, 0)

    def test_conflicting_live_revision_aborts(self) -> None:
        backup_id, database = self._task_revision_two_backup()
        with database.transaction() as connection:
            connection.execute(
                "UPDATE artifact_revisions SET content_sha256=? WHERE artifact_id='TASK_0001' AND revision=1",
                ("0" * 64,),
            )
        with self.assertRaisesRegex(BackupError, "conflicts"):
            recover_artifact_revisions(
                self.workspace,
                backup_id=backup_id,
                revision_identities=["TASK_0001@1"],
            )

    def test_rebuild_uses_same_exact_history_recovery(self) -> None:
        backup_id, _ = self._task_revision_two_backup()
        for path in _derived_paths(self.workspace):
            if path.is_file():
                path.unlink()

        result = rebuild_derived_state(
            self.workspace,
            history_backup_id=backup_id,
            history_references=["TASK_0001@1"],
        )
        self.assertTrue(result["verified"])
        self.assertEqual(
            [row["identity"] for row in result["revision_recovery"]["inserted"]],
            ["TASK_0001@1"],
        )

    def test_changed_bytes_require_revision_and_later_revision_supersedes_failure(self) -> None:
        path = self.workspace / "code" / "CODE_0001_L001_V01.md"
        original = path.read_text(encoding="utf-8")
        changed = original.replace(
            "Convert structured context artifacts",
            "Convert verified structured context artifacts",
            1,
        )
        atomic_write_text(path, changed)
        database = KnowledgeDatabase(database_path(self.workspace))
        with self.assertRaises(PromotionError):
            promote_document(path, self.workspace, database)
        pending, failed = database.pending_counts()
        self.assertEqual((pending, failed), (0, 1))

        revised = changed.replace("revision = 1", "revision = 2", 1)
        atomic_write_text(path, revised)
        receipt = promote_document(path, self.workspace, database)
        self.assertTrue(receipt["verified"])
        self.assertEqual(database.pending_counts(), (0, 0))
        connection = database.connect(read_only=True)
        try:
            statuses = {row[0] for row in connection.execute("SELECT status FROM promotion_events WHERE artifact_id='CODE_0001_L001_V01'")}
            revision = connection.execute("SELECT revision FROM artifacts WHERE artifact_id='CODE_0001_L001_V01'").fetchone()[0]
        finally:
            connection.close()
        self.assertIn("superseded", statuses)
        self.assertIn("applied", statuses)
        self.assertEqual(revision, 2)

    def test_missing_managed_source_blocks_heartbeat(self) -> None:
        from kairos.heartbeat import run_heartbeat

        first = run_heartbeat(self.workspace, requested_mode="work")
        self.assertTrue(first["verified"])
        path = self.workspace / "reports" / "report_TASK_0001_L001_V01.md"
        path.unlink()
        result = run_heartbeat(self.workspace, requested_mode="verify")
        self.assertFalse(result["verified"])
        self.assertIn("reports/report_TASK_0001_L001_V01.md", result["missing_sources"])


if __name__ == "__main__":
    unittest.main()
