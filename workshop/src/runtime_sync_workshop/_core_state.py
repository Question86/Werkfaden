from __future__ import annotations

from ._core_contract import EngineCoreContract

import json
import hashlib
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

from .corpus import (
    build_corpus_manifest,
    load_config,
)
from .scientific import ScientificParityGate
from .metadata_gate import MetadataGate
from .context_documents import ContextDocuments
from .util import (
    WorkshopError,
    atomic_write_bytes,
    atomic_write_json,
    canonical_json,
    package_hash,
    read_json,
    reject_link_components,
    sha256_bytes,
    sqlite_snapshot,
    utc_now,
)


TERMINAL_STATES = {"POSTCHECK_VERIFIED", "ABORTED", "ABORTED_STALE_BASELINE", "ROLLED_BACK"}
PRE_APPLY_STATES = {"CHECKED_OUT", "AWAITING_METADATA_REVIEW", "PREPARED", "SHADOW_VERIFIED"}


class StateCore(EngineCoreContract):
    """Private state responsibility; composed only by the canonical engine base."""

    def __init__(self, config_path: Path) -> None:
        # Only the canonical guarded public engine may instantiate this base.
        public = sys.modules.get("runtime_sync_workshop.engine")
        canonical = getattr(public, "WorkshopEngine", None)
        if canonical is None or canonical not in type(self).__mro__:
            raise WorkshopError(
                "PRIVATE_ENGINE_DIRECT_USE",
                "instantiate runtime_sync_workshop.engine.WorkshopEngine",
            )
        self.config = load_config(config_path)
        self.scientific_gate = ScientificParityGate(self.config)
        self.metadata_gate = MetadataGate(self.config)
        self.context_documents = ContextDocuments(self.config)
        self.config.state_directory.mkdir(parents=True, exist_ok=True)
        self.config.transaction_directory.mkdir(parents=True, exist_ok=True)
        (self.config.state_directory / "objects").mkdir(parents=True, exist_ok=True)
        (self.config.state_directory / "receipts").mkdir(parents=True, exist_ok=True)

    @property
    def lease_path(self) -> Path:
        return self.config.state_directory / "lease.json"

    @property
    def seal_path(self) -> Path:
        return self.config.state_directory / "seal.json"

    def _write_receipt(self, kind: str, payload: dict[str, Any]) -> Path:
        stamp = utc_now().replace("-", "").replace(":", "")
        receipt_id = f"{kind.upper()}_{sha256_bytes(canonical_json(payload).encode('utf-8'))[:16]}_{stamp}"
        destination = self.config.state_directory / "receipts" / f"{receipt_id}.json"
        atomic_write_json(destination, {"receipt_id": receipt_id, **payload})
        return destination

    def status(self, *, persist: bool = True) -> dict[str, Any]:
        manifest = build_corpus_manifest(self.config)
        scientific_preflight = self.scientific_gate.preflight()
        lease = read_json(self.lease_path) if self.lease_path.is_file() else None
        seal = read_json(self.seal_path) if self.seal_path.is_file() else None
        result = {
            "schema": "runtime-sync-status/v1",
            "created_at": utc_now(),
            "verified": manifest["verified"],
            "package_sha256": manifest["package_sha256"],
            "counts": manifest["counts"],
            "issue_counts": dict(sorted(Counter(issue["code"] for issue in manifest["issues"]).items())),
            "issues": manifest["issues"],
            "scientific_parity": scientific_preflight,
            "lease": lease,
            "seal": {
                "package_sha256": seal.get("package_sha256"),
                "created_at": seal.get("created_at"),
                "matches_current": seal.get("package_sha256") == manifest["package_sha256"],
            } if isinstance(seal, dict) else None,
        }
        if persist:
            path = self._write_receipt("status", result)
            result["receipt"] = str(path)
        return result

    def _object_path(self, digest: str) -> Path:
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest.lower()):
            raise WorkshopError("OBJECT_HASH_INVALID", f"invalid object digest: {digest}")
        return self.config.state_directory / "objects" / digest[:2] / digest[2:]

    def _store_object(self, raw: bytes) -> str:
        digest = sha256_bytes(raw)
        target = self._object_path(digest)
        if target.is_file():
            if sha256_bytes(target.read_bytes()) != digest:
                raise WorkshopError("OBJECT_STORE_CORRUPT", f"object hash mismatch: {target}")
            return digest
        atomic_write_bytes(target, raw)
        return digest

    def _mirror(self, manifest: dict[str, Any], *, documents: Iterable[str] = ()) -> dict[str, Any]:
        mode = self.config.raw.get("mirror_database_mode", "legacy-object/v1")
        if mode not in ("legacy-object/v1", "current-checkpoint/v1"):
            raise WorkshopError("MIRROR_DATABASE_MODE_INVALID", "unknown database retention mode")
        if mode == "current-checkpoint/v1":
            from .tx_retention import _retention_lock
            with _retention_lock(self):
                self._assert_checkpoint_package(manifest)
                return self._mirror_snapshot(manifest, documents=documents, database_mode=mode)
        return self._mirror_snapshot(manifest, documents=documents, database_mode=mode)

    def _assert_checkpoint_package(self, manifest: dict[str, Any]) -> None:
        current = build_corpus_manifest(self.config)
        if not current["verified"] or current["package_sha256"] != manifest["package_sha256"]:
            raise WorkshopError("DATABASE_CHECKPOINT_PACKAGE_DRIFT", "checkpoint requires the current verified corpus package")

    def _checkpoint_paths(self) -> tuple[Path, Path]:
        root = self.config.state_directory / "database-checkpoint"
        database, head = root / "current.db", root / "current.json"
        for path in (root, database, head, *(Path(str(database) + s) for s in ("-journal", "-wal", "-shm"))):
            reject_link_components(path, label="current database checkpoint")
        return database, head

    @staticmethod
    def _checkpoint_identity(path: Path) -> tuple[str, int]:
        before = path.stat()
        digest, size = hashlib.sha256(), 0
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                digest.update(chunk)
                size += len(chunk)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or size != after.st_size:
            raise WorkshopError("DATABASE_CHECKPOINT_CHANGED", "checkpoint changed during identity verification")
        return digest.hexdigest(), size

    def _write_database_checkpoint(self, manifest: dict[str, Any]) -> dict[str, Any]:
        database, head = self._checkpoint_paths()
        # SQLite owns the in-place destination transaction and crash journal.
        # Do not manufacture another full CAS object or unlink its journal.
        sqlite_snapshot(self.config.kairos_database, database, validate_source=True)
        self._assert_checkpoint_package(manifest)
        digest, size = self._checkpoint_identity(database)
        descriptor = {
            "schema": "runtime-sync-database-checkpoint/v1",
            "path": "database-checkpoint/current.db",
            "sha256": digest,
            "bytes": size,
            "package_sha256": manifest["package_sha256"],
            "role": "CURRENT_AT_WRITE",
            "history_complete": False,
            "retirement_authorized": False,
        }
        # The database transaction and metadata publication are separate commits.
        # A crash between them is refused by readback; a validated native retry
        # republishes a matching head. Never adopt mismatching bytes on read.
        atomic_write_json(head, descriptor)
        return descriptor

    def _read_database_checkpoint(self, mirror: dict[str, Any]) -> Path:
        """Verify a current-only identity; never reconstruct or restore history."""
        from .tx_retention import _retention_lock
        with _retention_lock(self):
            descriptor = mirror.get("database_checkpoint")
            if (mirror.get("schema") != "runtime-sync-mirror/v2" or not isinstance(descriptor, dict)
                    or not isinstance(mirror.get("objects"), dict)
                    or "database:kairos.db" in mirror.get("objects", {})):
                raise WorkshopError("DATABASE_CHECKPOINT_MANIFEST_INVALID", "a checkpoint mirror is required")
            expected = {
                "schema": "runtime-sync-database-checkpoint/v1", "path": "database-checkpoint/current.db",
                "sha256": descriptor.get("sha256"), "bytes": descriptor.get("bytes"),
                "package_sha256": mirror.get("package_sha256"), "role": "CURRENT_AT_WRITE",
                "history_complete": False, "retirement_authorized": False,
            }
            digest = descriptor.get("sha256")
            if (descriptor != expected or type(descriptor.get("bytes")) is not int or descriptor["bytes"] <= 0
                    or not isinstance(digest, str) or len(digest) != 64
                    or any(c not in "0123456789abcdef" for c in digest)
                    or package_hash({k: mirror[k] for k in ("package_sha256", "objects", "database_checkpoint")}) != mirror.get("mirror_sha256")):
                raise WorkshopError("DATABASE_CHECKPOINT_MANIFEST_INVALID", "checkpoint descriptor/hash is invalid")
            database, head = self._checkpoint_paths()
            try:
                for suffix in ("-journal", "-wal", "-shm"):
                    sidecar = Path(str(database) + suffix)
                    if sidecar.exists() and sidecar.stat().st_size:
                        raise WorkshopError("DATABASE_CHECKPOINT_RECOVERY_PENDING", "SQLite checkpoint recovery must finish before readback")
                current = read_json(head)
                actual_digest, actual_size = self._checkpoint_identity(database)
                current_package = current.get("package_sha256")
                if (not isinstance(current_package, str) or len(current_package) != 64
                        or any(c not in "0123456789abcdef" for c in current_package)):
                    raise WorkshopError("DATABASE_CHECKPOINT_MISMATCH", "checkpoint package identity is invalid")
                current_expected = {**expected, "sha256": actual_digest, "bytes": actual_size,
                                    "package_sha256": current_package}
                if current != current_expected:
                    raise WorkshopError("DATABASE_CHECKPOINT_MISMATCH", "checkpoint bytes and published head disagree")
            except (OSError, ValueError, TypeError, AttributeError) as exc:
                raise WorkshopError("DATABASE_CHECKPOINT_MISMATCH", "checkpoint/head is unavailable or invalid") from exc
            if current != descriptor:
                raise WorkshopError("DATABASE_CHECKPOINT_SUPERSEDED", "this mirror describes a superseded current checkpoint, not retained historical database bytes")
            return database

    def _mirror_snapshot(self, manifest: dict[str, Any], *, documents: Iterable[str], database_mode: str) -> dict[str, Any]:
        objects: dict[str, str] = {}
        for relative in documents:
            objects[f"context:{relative}"] = self._store_object(
                (self.config.kairos_workspace / relative).read_bytes()
            )
        for relative in manifest["authority"].get("dependent_tests", {}):
            objects[f"dependent-test:{relative}"] = self._store_object(
                (self.config.codebase_root / relative).read_bytes()
            )
        for relative, record in manifest["records"].items():
            source = record.get("source")
            if source:
                source_path = Path(str(source["path"]))
                objects[f"source:{relative}"] = self._store_object(source_path.read_bytes())
            header = record.get("header")
            if header:
                header_path = Path(str(header["path"]))
                objects[f"header:{header_path.as_posix()}"] = self._store_object(header_path.read_bytes())
            name = record["blueprint"]["filename"]
            objects[f"blueprint:{name}"] = self._store_object((self.config.blueprint_root / name).read_bytes())
            objects[f"managed:{name}"] = self._store_object((self.config.managed_blueprint_root / name).read_bytes())
        objects["authority:CMakeLists.txt"] = self._store_object(self.config.cmake_file.read_bytes())
        objects["authority:DATAFLOW_INDEX.md"] = self._store_object(self.config.dataflow_index.read_bytes())
        for filename in self.config.auxiliary_documents:
            objects[f"auxiliary:{filename}"] = self._store_object(
                (self.config.blueprint_root / filename).read_bytes()
            )
        for relative in self.config.machine_authority_files:
            objects[f"machine-authority:{relative}"] = self._store_object(
                (self.config.machine_root / relative).read_bytes()
            )
        framework = manifest["authority"].get("framework_documents")
        if framework is not None:
            from .corpus import _policy_authority_bytes
            for row in [*framework["documents"], *framework["projection_files"].values()]:
                relative = row["path"]
                raw = _policy_authority_bytes(self.config.codebase_root / relative)
                if sha256_bytes(raw) != row["sha256"]:
                    raise WorkshopError("FRAMEWORK_MIRROR_DRIFT", "framework bytes changed before exact mirror capture")
                objects[f"framework:{relative}"] = self._store_object(raw)
        checkpoint = None
        if database_mode == "current-checkpoint/v1":
            checkpoint = self._write_database_checkpoint(manifest)
        else:
            snapshot = self.config.state_directory / f".snapshot-{manifest['package_sha256'][:16]}-{os.getpid()}.db"
            snapshot.unlink(missing_ok=True)
            try:
                sqlite_snapshot(self.config.kairos_database, snapshot)
                objects["database:kairos.db"] = self._store_object(snapshot.read_bytes())
            finally:
                snapshot.unlink(missing_ok=True)
        mirror = {
            "schema": "runtime-sync-mirror/v2" if checkpoint else "runtime-sync-mirror/v1",
            "created_at": utc_now(),
            "package_sha256": manifest["package_sha256"],
            "objects": dict(sorted(objects.items())),
        }
        identity = {"package_sha256": mirror["package_sha256"], "objects": mirror["objects"]}
        if checkpoint is not None:
            mirror["database_checkpoint"] = checkpoint
            identity["database_checkpoint"] = checkpoint
        mirror["mirror_sha256"] = package_hash(identity)
        # Context-only transactions can leave the source corpus hash unchanged.
        # Name snapshots by their complete object set so earlier recovery points
        # remain immutable. V2 pins database identity, not historical DB storage.
        destination = self.config.state_directory / "mirrors" / f"{mirror['mirror_sha256']}.json"
        if destination.is_file():
            previous = read_json(destination)
            if any(previous.get(k) != mirror.get(k) for k in ("schema", "objects", "package_sha256", "database_checkpoint")):
                raise WorkshopError("MIRROR_STORE_CORRUPT", "content-addressed mirror does not match its object set")
        else:
            atomic_write_json(destination, mirror)
        return mirror

    def seal(self) -> dict[str, Any]:
        if self.lease_path.exists():
            raise WorkshopError("LEASE_ACTIVE", "cannot seal while a transaction holds the global workshop lease", details=read_json(self.lease_path))
        manifest = build_corpus_manifest(self.config)
        if not manifest["verified"]:
            raise WorkshopError("CORPUS_NOT_VERIFIED", "the corpus cannot be sealed while synchronization issues exist", details=manifest["issues"])
        scientific_preflight = self.scientific_gate.preflight()
        mirror = self._mirror(manifest)
        seal = {
            "schema": "runtime-sync-seal/v1",
            "created_at": utc_now(),
            "package_sha256": manifest["package_sha256"],
            "mirror_sha256": mirror["mirror_sha256"],
            "mirror_manifest": str(self.config.state_directory / "mirrors" / f"{mirror['mirror_sha256']}.json"),
            "counts": manifest["counts"],
            "scientific_parity": scientific_preflight,
        }
        atomic_write_json(self.seal_path, seal)
        self._write_receipt("seal", seal)
        return seal

    def _acquire_lease(self, transaction_id: str) -> dict[str, Any]:
        lease = {
            "schema": "runtime-sync-lease/v1",
            "transaction_id": transaction_id,
            "process_id": os.getpid(),
            "acquired_at": utc_now(),
            "state": "ACTIVE",
        }
        self.lease_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(self.lease_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        except FileExistsError as exc:
            raise WorkshopError("LEASE_ACTIVE", "another checkout already owns the global workshop lease", details=read_json(self.lease_path)) from exc
        try:
            os.write(descriptor, (json.dumps(lease, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        return lease

    def _release_lease(self, transaction_id: str) -> None:
        if not self.lease_path.is_file():
            raise WorkshopError("LEASE_MISSING", "workshop lease is missing")
        lease = read_json(self.lease_path)
        if lease.get("transaction_id") != transaction_id:
            raise WorkshopError("LEASE_OWNER_MISMATCH", f"lease belongs to {lease.get('transaction_id')}, not {transaction_id}")
        self.lease_path.unlink()

    def _transaction_path(self, transaction_id: str) -> Path:
        if not re_fullmatch_transaction(transaction_id):
            raise WorkshopError("TRANSACTION_ID_INVALID", f"invalid transaction id: {transaction_id}")
        path = (self.config.transaction_directory / transaction_id).resolve()
        try:
            path.relative_to(self.config.transaction_directory)
        except ValueError as exc:
            raise WorkshopError("PATH_ESCAPE", f"transaction escapes transaction root: {transaction_id}") from exc
        return path

    def _load_transaction(self, transaction_id: str) -> tuple[Path, dict[str, Any]]:
        root = self._transaction_path(transaction_id)
        state_path = root / "state.json"
        if not state_path.is_file():
            raise WorkshopError("TRANSACTION_MISSING", f"transaction does not exist: {transaction_id}")
        return root, read_json(state_path)

    def _save_transaction(self, root: Path, state: dict[str, Any], *, event: str, details: Any = None, diagnostics_prepared: bool = False) -> None:
        if not diagnostics_prepared:
            state["updated_at"] = utc_now()
            state.setdefault("journal", []).append({"event": event, "at": state["updated_at"], "details": details})
        atomic_write_json(root / "state.json", state)

    def _require_lease(self, transaction_id: str) -> None:
        if not self.lease_path.is_file():
            raise WorkshopError("LEASE_MISSING", f"transaction {transaction_id} has no active lease")
        lease = read_json(self.lease_path)
        if lease.get("transaction_id") != transaction_id:
            raise WorkshopError("LEASE_OWNER_MISMATCH", f"lease belongs to {lease.get('transaction_id')}")

    def _assert_live_baseline(self, state: dict[str, Any]) -> dict[str, Any]:
        current = build_corpus_manifest(self.config)
        if not current["verified"]:
            raise WorkshopError("LIVE_CORPUS_DRIFT", "live corpus failed verification while a transaction is open", details=current["issues"])
        if current["package_sha256"] != state["baseline_package_sha256"]:
            raise WorkshopError("LIVE_CORPUS_DRIFT", "live corpus package changed after checkout", details={"baseline": state["baseline_package_sha256"], "current": current["package_sha256"]})
        self.context_documents.assert_baseline(self._transaction_path(state["transaction_id"]), state)
        return current

    def transaction_status(self, transaction_id: str) -> dict[str, Any]:
        root, state = self._load_transaction(transaction_id)
        return {**state, "root": str(root), "lease_owned": self.lease_path.is_file() and read_json(self.lease_path).get("transaction_id") == transaction_id}



def re_fullmatch_transaction(value: str) -> bool:
    if not isinstance(value, str) or not value.startswith("TXN_") or len(value) != 28:
        return False
    return all(char in "0123456789abcdef" for char in value[4:].lower())
