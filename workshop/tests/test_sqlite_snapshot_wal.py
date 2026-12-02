from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workshop" / "src"))
from runtime_sync_workshop.util import WorkshopError, sqlite_snapshot


class SQLiteWALSnapshotTests(unittest.TestCase):
    def test_uncheckpointed_committed_wal_rows_are_in_snapshot(self):
        with tempfile.TemporaryDirectory(prefix="werkfaden-wal-") as temp:
            source = Path(temp) / "live.db"
            backup = Path(temp) / "candidate-baseline.db"
            connection = sqlite3.connect(source)
            try:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute("PRAGMA wal_autocheckpoint=0")
                connection.execute("CREATE TABLE work (id INTEGER PRIMARY KEY, claim TEXT NOT NULL)")
                connection.execute("INSERT INTO work(id, claim) VALUES (1,'retained WAL fact')")
                connection.commit()
                self.assertTrue(Path(str(source) + "-wal").is_file())
                sqlite_snapshot(source, backup)
                with closing(sqlite3.connect(backup)) as restored:
                    self.assertEqual(
                        restored.execute("SELECT claim FROM work WHERE id=1").fetchone(),
                        ("retained WAL fact",),
                    )
                    self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            finally:
                connection.close()


class SQLiteSnapshotConnectionTests(unittest.TestCase):
    def _check_lifetime(self, stage=None):
        with tempfile.TemporaryDirectory(prefix="werkfaden-snapshot-handles-") as temp:
            source = Path(temp) / "source.db"
            destination = Path(temp) / "snapshot.db"
            real_connect = sqlite3.connect
            with closing(real_connect(source)) as seed:
                seed.execute("CREATE TABLE canary(value TEXT)")
                seed.execute("INSERT INTO canary VALUES('retained fact')")
                seed.commit()
            handles = []
            calls = []
            fault = sqlite3.OperationalError(f"isolated snapshot {stage}")

            class TrackedConnection(sqlite3.Connection):
                def backup(self, *args, **kwargs):
                    if stage == "backup":
                        raise fault
                    return super().backup(*args, **kwargs)

                def execute(self, sql, *args, **kwargs):
                    if self.role == "destination" and stage == "integrity" and sql == "PRAGMA integrity_check":
                        return SimpleNamespace(fetchone=lambda: ("injected failed integrity",))
                    return super().execute(sql, *args, **kwargs)

                def close(self):
                    super().close()
                    if self.role == "destination" and stage == "destination_close" and not self.close_faulted:
                        self.close_faulted = True
                        raise fault

            def connect(path, *args, **kwargs):
                role = "source" if path == f"file:{source.as_posix()}?mode=ro" else "destination"
                calls.append(role)
                if stage == role + "_open":
                    raise fault
                connection = real_connect(path, *args, factory=TrackedConnection, **kwargs)
                connection.role = role
                connection.close_faulted = False
                handles.append(connection)
                return connection

            try:
                with patch("sqlite3.connect", side_effect=connect):
                    if stage is None:
                        sqlite_snapshot(source, destination)
                    elif stage == "integrity":
                        with self.assertRaises(WorkshopError) as caught:
                            sqlite_snapshot(source, destination)
                        self.assertEqual(caught.exception.code, "SQLITE_SNAPSHOT_INVALID")
                    else:
                        with self.assertRaises(sqlite3.OperationalError) as caught:
                            sqlite_snapshot(source, destination)
                        self.assertIs(caught.exception, fault)
                expected = 0 if stage == "source_open" else 1 if stage == "destination_open" else 2
                self.assertEqual(len(handles), expected)
                self.assertEqual(calls, ["source"] if stage == "source_open" else ["source", "destination"])
                for connection in handles:
                    with self.assertRaises(sqlite3.ProgrammingError):
                        connection.execute("SELECT 1")
                if stage is None:
                    with closing(real_connect(destination)) as restored:
                        self.assertEqual(restored.execute("SELECT value FROM canary").fetchall(), [("retained fact",)])
                        self.assertEqual(restored.execute("PRAGMA integrity_check").fetchone(), ("ok",))
            finally:
                # Fault controls against the old implementation must also release
                # their genuinely leaked handles before removing this fixture.
                for connection in handles:
                    sqlite3.Connection.close(connection)

    def test_source_open_failure_never_opens_destination(self):
        self._check_lifetime("source_open")

    def test_destination_open_failure_closes_source(self):
        self._check_lifetime("destination_open")

    def test_backup_failure_closes_both_handles(self):
        self._check_lifetime("backup")

    def test_integrity_failure_closes_both_handles(self):
        self._check_lifetime("integrity")

    def test_destination_close_failure_still_closes_source(self):
        self._check_lifetime("destination_close")

    def test_success_closes_both_handles_and_preserves_data(self):
        self._check_lifetime()


if __name__ == "__main__":
    unittest.main()
