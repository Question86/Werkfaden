"""Content-addressed, fail-closed Workshop transaction retention.

Only terminal and fully projected TX worktrees can be compacted. Every original
byte is copied and re-read before any original directory is removed. Shared
objects are NOT garbage-collected by this module.
"""
from __future__ import annotations

import hashlib
import base64
import io
import json
import os
import shutil
import stat
import tempfile
import threading
import zlib
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .util import WorkshopError, atomic_write_json, sha256_bytes, utc_now, read_json, reject_link_components

TERMINAL = {"POSTCHECK_VERIFIED", "ABORTED", "ABORTED_STALE_BASELINE", "ROLLED_BACK", "ABORTED_ORPHANED_CHECKOUT"}
LARGE_DIRS = ("baseline", "work", "rollback", "shadow")

HISTORY_SPAN_SCHEMA = "werkfaden-history-byte-span/v1"
HISTORY_BLOCK = 4096


def _history_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def decode_history_span(raw: bytes, expected_sha256: str) -> dict[str, Any]:
    """Read one bounded, independently hash-bound before/after byte span.

    This proves payload integrity, not original file coverage or provenance.
    A history owner must separately bind the span hash and original inventory.
    """
    try:
        if len(raw) > 16384 or sha256_bytes(raw) != expected_sha256:
            raise ValueError("span hash or encoded size")
        row = json.loads(raw)
        if (set(row) != {"schema", "before_offset", "after_offset", "before_size",
                        "after_size", "encoding", "payload"}
                or row["schema"] != HISTORY_SPAN_SCHEMA or _history_json(row) != raw):
            raise ValueError("noncanonical span schema")
        for key in ("before_offset", "after_offset", "before_size", "after_size"):
            if type(row[key]) is not int or row[key] < 0:
                raise ValueError("invalid byte coordinate")
        size = row["before_size"] + row["after_size"]
        if max(row["before_size"], row["after_size"]) > HISTORY_BLOCK or not size:
            raise ValueError("invalid span size")
        payload = base64.b64decode(row["payload"], validate=True)
        if row["encoding"] == "zlib-base64":
            decoder = zlib.decompressobj()
            payload = decoder.decompress(payload, size + 1)
            if not decoder.eof or decoder.unconsumed_tail or decoder.unused_data:
                raise ValueError("incomplete, oversized or trailing compressed payload")
        elif row["encoding"] != "base64":
            raise ValueError("unknown span encoding")
        if len(payload) != size:
            raise ValueError("payload size differs from coordinates")
        return {**row, "before": payload[:row["before_size"]],
                "after": payload[row["before_size"]:]}
    except (ValueError, TypeError, KeyError, AttributeError, zlib.error) as exc:
        raise WorkshopError("TX_HISTORY_SPAN_INVALID", "invalid exact change span",
                            details={"reason": str(exc)}) from exc


def _history_edge(before: Any, after: Any, before_size: int, after_size: int,
                  *, reverse: bool = False, limit: int | None = None) -> int:
    """Count equal edge bytes with bounded reads, including binary/newline bytes."""
    bound = min(before_size, after_size) if limit is None else limit
    matched = 0
    while matched < bound:
        count = min(65536, bound - matched)
        before.seek(before_size - matched - count if reverse else matched)
        after.seek(after_size - matched - count if reverse else matched)
        a, b = before.read(count), after.read(count)
        if len(a) != count or len(b) != count:
            raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "change input was truncated")
        if reverse:
            a, b = a[::-1], b[::-1]
        if a != b:
            return matched + next(i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1])
        matched += count
    return matched


def _history_encode(a: bytes, b: bytes, old_at: int, new_at: int) -> bytes:
    payload = a + b
    compressed = zlib.compress(payload, 9)
    use_compressed = len(compressed) < len(payload)
    return _history_json({"schema": HISTORY_SPAN_SCHEMA,
        "before_offset": old_at, "after_offset": new_at,
        "before_size": len(a), "after_size": len(b),
        "encoding": "zlib-base64" if use_compressed else "base64",
        "payload": base64.b64encode(compressed if use_compressed else payload).decode("ascii")})


def _history_resync(before: Any, after: Any, old_size: int, new_size: int):
    """Bounded lookahead finds exact anchors after insertions/deletions.

    Anchor selection affects size only. Every omitted gap is compared byte for
    byte. No anchor means retaining the examined bytes, never guessing equality.
    """
    old_at = new_at = 0
    while old_at < old_size or new_at < new_size:
        before.seek(old_at)
        after.seek(new_at)
        a, b = before.read(65536), after.read(65536)
        if len(a) != min(65536, old_size - old_at) or len(b) != min(65536, new_size - new_at):
            raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "change input was truncated")
        if a == b:
            old_at += len(a)
            new_at += len(b)
            continue
        prefix = next((i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]), min(len(a), len(b)))
        old_start, new_start = old_at + max(0, prefix - 32), new_at + max(0, prefix - 32)
        old_at += prefix
        new_at += prefix
        before.seek(old_at)
        after.seek(new_at)
        a, b = before.read(65536), after.read(65536)
        if len(a) != min(65536, old_size - old_at) or len(b) != min(65536, new_size - new_at):
            raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "change input was truncated")
        anchors = []
        for offset in range(0, len(a) - 31, 256):
            found = b.find(a[offset:offset + 32])
            if found >= 0:
                anchors.append((offset + found, offset, found))
        if anchors:
            _, old_skip, new_skip = min(anchors)
            old_end, new_end = old_at + old_skip + 32, new_at + new_skip + 32
        else:
            old_end, new_end = old_at + len(a), new_at + len(b)
        for offset in range(0, max(old_end - old_start, new_end - new_start), HISTORY_BLOCK):
            old_pos, new_pos = min(old_start + offset, old_end), min(new_start + offset, new_end)
            before.seek(old_pos)
            after.seek(new_pos)
            a = before.read(min(HISTORY_BLOCK, old_end - old_pos))
            b = after.read(min(HISTORY_BLOCK, new_end - new_pos))
            if len(a) != min(HISTORY_BLOCK, old_end - old_pos) or len(b) != min(HISTORY_BLOCK, new_end - new_pos):
                raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "change input was truncated")
            yield _history_encode(a, b, old_pos, new_pos)
        old_at, new_at = old_end, new_end


def history_spans(before: Any, after: Any, *, strategy: str):
    """Yield canonical self-contained spans; no historical base is needed to read them.

    Streams are seekable binary inputs. Equal gaps are omitted, so these records
    cannot reconstitute an entire old environment. Each retained side is at most
    4096 bytes. The span strategy trims shared file edges; pages trim each changed
    aligned page. Resync searches a bounded window for exact shared anchors.
    All strategies retain unchanged edge context where available.
    """
    if strategy not in {"span", "pages", "resync"}:
        raise WorkshopError("TX_HISTORY_STRATEGY_INVALID", "unknown change representation")
    before.seek(0, 2)
    after.seek(0, 2)
    old_size, new_size = before.tell(), after.tell()
    if strategy == "resync":
        yield from _history_resync(before, after, old_size, new_size)
        return
    if strategy == "span":
        prefix = _history_edge(before, after, old_size, new_size)
        if prefix == old_size == new_size:
            return
        suffix = _history_edge(before, after, old_size, new_size, reverse=True,
                               limit=min(old_size, new_size) - prefix)
        start = max(0, prefix - 32)
        old_end, new_end = min(old_size, old_size - suffix + 32), min(new_size, new_size - suffix + 32)
    else:
        start, old_end, new_end = 0, old_size, new_size
    for position in range(start, max(old_end, new_end), HISTORY_BLOCK):
        old_at, new_at = min(position, old_end), min(position, new_end)
        before.seek(old_at)
        after.seek(new_at)
        a = before.read(min(HISTORY_BLOCK, old_end - old_at))
        b = after.read(min(HISTORY_BLOCK, new_end - new_at))
        if len(a) != min(HISTORY_BLOCK, old_end - old_at) or len(b) != min(HISTORY_BLOCK, new_end - new_at):
            raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "change input was truncated")
        if strategy == "pages":
            if a == b:
                continue
            prefix = next((i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]), min(len(a), len(b)))
            suffix = 0
            while suffix < min(len(a), len(b)) - prefix and a[-suffix - 1] == b[-suffix - 1]:
                suffix += 1
            trim = max(0, prefix - 32)
            a, b = a[trim:len(a) - max(0, suffix - 32)], b[trim:len(b) - max(0, suffix - 32)]
            old_at += trim
            new_at += trim
        yield _history_encode(a, b, old_at, new_at)


def history_change_preview(engine: Any, transaction_id: str, relative: str) -> dict[str, Any]:
    """Measure one exact native changed unit without writing history or granting retirement."""
    from contextlib import ExitStack
    from .tx_recycling import inventory
    first = inventory(engine, transaction_id, persist=False)
    matches = [unit for unit in first["units"] if unit["path"] == relative]
    if len(matches) != 1:
        raise WorkshopError("TX_HISTORY_UNIT_UNKNOWN", "path is not one exact native changed unit")
    unit = {k: v for k, v in matches[0].items() if k != "preview"}
    root, state = engine._load_transaction(transaction_id)
    state_sha = _sha256_file(root / "state.json")
    old = root / "baseline" / relative
    if "framework_projection" in state and relative.startswith("machine/"):
        old = root / "baseline/framework-machine" / relative.removeprefix("machine/")
    new = root / "work" / relative
    sides = [(old, unit["baseline_sha256"]), (new, unit["candidate_sha256"])]
    metadata = {"schema": "werkfaden-history-change-preview/v1", "transaction_id": transaction_id,
        "inventory_sha256": first["inventory_sha256"], "state_sha256": state_sha, "unit": unit,
        "before_status": "unknown" if unit["category"] == "baseline_unknown" else "present",
        "after_status": "absent" if unit["category"] == "deleted" else "present",
        "complete_history": False, "retirement_authorized": False}
    with ExitStack() as stack:
        streams, unique, full_bytes, compressed_bytes = [], set(), 0, 0
        for path, digest in sides:
            reject_link_components(path, label="history change input")
            if digest is None:
                if path.exists():
                    raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "absent input appeared")
                streams.append(io.BytesIO())
                continue
            stream = stack.enter_context(path.open("rb"))
            streams.append(stream)
            actual, size, compressor, compressed_size = hashlib.sha256(), 0, zlib.compressobj(9), 0
            for chunk in iter(lambda: stream.read(65536), b""):
                actual.update(chunk)
                size += len(chunk)
                compressed_size += len(compressor.compress(chunk))
            compressed_size += len(compressor.flush())
            if actual.hexdigest() != digest:
                raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "input differs from native inventory")
            if digest not in unique:
                unique.add(digest)
                full_bytes += size
                compressed_bytes += compressed_size
        metadata["before_size"] = streams[0].seek(0, 2) if unit["baseline_sha256"] else None
        metadata["after_size"] = streams[1].seek(0, 2) if unit["candidate_sha256"] else None
        header = _history_json(metadata) + b"\n"
        costs = {}
        for strategy in ("span", "pages", "resync"):
            digest, size, count, payload_size = hashlib.sha256(header), len(header), 0, 0
            for raw in history_spans(*streams, strategy=strategy):
                decoded = decode_history_span(raw, sha256_bytes(raw))
                for side, stream in zip(("before", "after"), streams):
                    stream.seek(decoded[side + "_offset"])
                    if stream.read(decoded[side + "_size"]) != decoded[side]:
                        raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "decoded span differs from source")
                digest.update(raw + b"\n")
                size += len(raw) + 1
                count += 1
                payload_size += decoded["before_size"] + decoded["after_size"]
            costs[strategy] = {"record_bytes": size, "record_sha256": digest.hexdigest(),
                               "span_count": count, "retained_payload_bytes": payload_size}
    if (inventory(engine, transaction_id, persist=False)["inventory_sha256"] != first["inventory_sha256"]
            or _sha256_file(root / "state.json") != state_sha):
        raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "transaction changed during preview")
    return {**metadata, "representations": costs,
        "selected": min(costs, key=lambda key: (costs[key]["record_bytes"], key)),
        "full_unique_blob_bytes": full_bytes, "compressed_unique_blob_bytes": compressed_bytes,
        "decoded_spans_verified": True}


INFORMATION_SCHEMA = "werkfaden-transaction-information/v1"
CHANGE_RECORD_SCHEMA = "werkfaden-history-change-record/v1"


def _store_chunks(vault: Path, chunks: Any) -> dict[str, Any]:
    """Stage a bounded-memory immutable object through the existing CAS writer."""
    reject_link_components(vault, label="information vault")
    vault.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=vault, prefix=".information-", delete=False) as stream:
            temporary = Path(stream.name)
            for chunk in chunks:
                stream.write(chunk)
            stream.flush()
            os.fsync(stream.fileno())
        return _store(vault, temporary)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _information_blob(engine: Any, reference: Any) -> Path:
    if (not isinstance(reference, dict) or set(reference) != {"sha256", "size"}
            or type(reference["size"]) is not int or reference["size"] < 0):
        raise WorkshopError("TX_INFORMATION_INVALID", "invalid information object reference")
    blob = _object_path(vault_dir(engine), str(reference["sha256"]))
    reject_link_components(blob, label="information object")
    if (not blob.is_file() or blob.stat().st_size != reference["size"]
            or _sha256_file(blob) != reference["sha256"]):
        raise WorkshopError("TX_INFORMATION_CORRUPT", "information object differs from its exact reference")
    return blob


def _verified_history_spans(before: Any, after: Any, strategy: str):
    """Verify omitted intervals as well as payloads before retaining changed bytes."""
    sizes = [stream.seek(0, 2) for stream in (before, after)]
    previous = [0, 0]

    def equal_gap(ends):
        if ends[0] - previous[0] != ends[1] - previous[1]:
            raise WorkshopError("TX_INFORMATION_COVERAGE", "omitted interval lengths differ")
        for stream, position in zip((before, after), previous):
            stream.seek(position)
        remaining = ends[0] - previous[0]
        while remaining:
            count = min(65536, remaining)
            a, b = before.read(count), after.read(count)
            if len(a) != count or a != b:
                raise WorkshopError("TX_INFORMATION_COVERAGE", "omitted source bytes differ")
            remaining -= count

    for raw in history_spans(before, after, strategy=strategy):
        decoded = decode_history_span(raw, sha256_bytes(raw))
        offsets = [decoded[side + "_offset"] for side in ("before", "after")]
        lengths = [decoded[side + "_size"] for side in ("before", "after")]
        if any(at < last or at + size > total for at, size, last, total in zip(offsets, lengths, previous, sizes)):
            raise WorkshopError("TX_INFORMATION_COVERAGE", "span coordinates exceed source coverage")
        equal_gap(offsets)
        for stream, side, at, size in zip((before, after), ("before", "after"), offsets, lengths):
            stream.seek(at)
            if stream.read(size) != decoded[side]:
                raise WorkshopError("TX_INFORMATION_COVERAGE", "span payload differs from source bytes")
        previous[:] = [at + size for at, size in zip(offsets, lengths)]
        yield raw
    equal_gap(sizes)


def information_snapshot(engine: Any, transaction_id: str) -> dict[str, Any]:
    """Persist changed-byte information, with explicit legacy evidence dependency.

    This is a native snapshot adjunct. It cannot authorize retirement or replace
    the remaining archive/evidence/current-checkpoint producers.
    """
    from contextlib import ExitStack
    from .tx_recycling import inventory
    _checked_transaction_path(engine, transaction_id)
    root, state = engine._load_transaction(transaction_id)
    state_sha = _sha256_file(root / "state.json")
    vault = vault_dir(engine)
    try:
        first = inventory(engine, transaction_id, persist=False)
    except WorkshopError as exc:
        if exc.code != "TX_RECYCLING_WORK_MISSING":
            raise
        first = None
    units = []
    for unit in first["units"] if first else []:
        relative = unit["path"]
        old = root / "baseline" / relative
        if "framework_projection" in state and relative.startswith("machine/"):
            old = root / "baseline/framework-machine" / relative.removeprefix("machine/")
        paths = (old, root / "work" / relative)
        with ExitStack() as stack:
            streams = []
            for path, digest in zip(paths, (unit["baseline_sha256"], unit["candidate_sha256"])):
                reject_link_components(path, label="information source")
                if digest is None:
                    if path.exists():
                        raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "absent source appeared")
                    streams.append(io.BytesIO())
                else:
                    if _sha256_file(path) != digest:
                        raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "source differs from native inventory")
                    streams.append(stack.enter_context(path.open("rb")))
            header = {
                "schema": CHANGE_RECORD_SCHEMA,
                "before_sha256": unit["baseline_sha256"], "after_sha256": unit["candidate_sha256"],
                "before_size": streams[0].seek(0, 2) if unit["baseline_sha256"] else None,
                "after_size": streams[1].seek(0, 2) if unit["candidate_sha256"] else None,
                "before_status": "unknown" if unit["category"] == "baseline_unknown" else "present",
                "after_status": "absent" if unit["category"] == "deleted" else "present",
            }
            costs = {}
            for strategy in ("span", "pages", "resync"):
                costs[strategy] = sum(len(raw) + 1 for raw in _verified_history_spans(*streams, strategy))
            selected = min(costs, key=lambda key: (costs[key], key))
            count = [0]
            def chunks():
                yield _history_json(header) + b"\n"
                for raw in _verified_history_spans(*streams, selected):
                    count[0] += 1
                    yield raw + b"\n"
            record = _store_chunks(vault, chunks())
        units.append({"unit": {k: v for k, v in unit.items() if k != "preview"},
                      "header": header, "record": record, "span_count": count[0], "strategy": selected})
    if first and inventory(engine, transaction_id, persist=False)["inventory_sha256"] != first["inventory_sha256"]:
        raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "inventory changed during information snapshot")
    evidence, evidence_issues = _capture_information_evidence(engine, root, state, units)
    state_reference = _store(vault, root / "state.json")
    if state_reference["sha256"] != state_sha or _sha256_file(root / "state.json") != state_sha:
        raise WorkshopError("TX_HISTORY_INPUT_CHANGED", "native state changed during information snapshot")
    payload = {
        "schema": INFORMATION_EVIDENCE_SCHEMA, "transaction_id": transaction_id,
        "evidence": evidence, "evidence_issues": evidence_issues,
        "state_reference": state_reference,
        "inventory_sha256": first["inventory_sha256"] if first else None,
        "units": units,
        "coverage": {"changed_units": "exact_at_write" if first else "unresolved_work_missing",
                     "scope": "native_changed_units", "evidence_scope": "state_declared_proofs",
                     "evidence_payloads": "declared_proofs_unresolved" if any(row["binding"]["kind"] == "unresolved" for row in evidence) else "declared_proofs_bound",
                     "complete_history": False, "retirement_authorized": False},
    }
    raw = _history_json(payload)
    if len(raw) > 8 * 1024 * 1024:
        raise WorkshopError("TX_INFORMATION_LIMIT", "information manifest requires bounded paging")
    reference = _store_chunks(vault, (raw,))
    read_information_history(engine, reference, verify_records=True)
    return reference


def read_information_history(engine: Any, reference: dict[str, Any], *, verify_records: bool = False) -> dict[str, Any]:
    """Read hash-bound information; verification does not grant retirement."""
    if (not isinstance(reference, dict) or set(reference) != {"sha256", "size"}
            or type(reference["size"]) is not int or reference["size"] < 0):
        raise WorkshopError("TX_INFORMATION_INVALID", "invalid information manifest reference")
    if reference["size"] > 8 * 1024 * 1024:
        raise WorkshopError("TX_INFORMATION_LIMIT", "information manifest exceeds its bound")
    raw = _information_blob(engine, reference).read_bytes()
    try:
        data = json.loads(raw)
        schema = data["schema"]
        v2 = schema == INFORMATION_EVIDENCE_SCHEMA
        fields = {"schema", "transaction_id", "state_reference", "inventory_sha256", "units", "coverage"}
        if v2:
            fields.update({"evidence", "evidence_issues"})
        coverage = [
            {"changed_units": status, "scope": "native_changed_units", "evidence_payloads": evidence_status,
             "complete_history": False, "retirement_authorized": False,
             **({"evidence_scope": "state_declared_proofs"} if v2 else {})}
            for status in ("exact_at_write", "unresolved_work_missing")
            for evidence_status in (("declared_proofs_bound", "declared_proofs_unresolved") if v2 else ("legacy_archive_dependent",))]
        if (set(data) != fields or schema not in {INFORMATION_SCHEMA, INFORMATION_EVIDENCE_SCHEMA}
                or _history_json(data) != raw or data["coverage"] not in coverage):
            raise ValueError("information schema or coverage")
        state_path = _information_blob(engine, data["state_reference"])
        if state_path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("state exceeds bounded history reader")
        state = json.loads(state_path.read_bytes())
        if state["transaction_id"] != data["transaction_id"] or not isinstance(data["units"], list):
            raise ValueError("information transaction identity")
        if data["coverage"]["changed_units"] == "unresolved_work_missing" and (data["units"] or data["inventory_sha256"] is not None):
            raise ValueError("unresolved inventory claims units")
        if data["inventory_sha256"] is not None and (
                not isinstance(data["inventory_sha256"], str) or len(data["inventory_sha256"]) != 64
                or any(c not in "0123456789abcdef" for c in data["inventory_sha256"])):
            raise ValueError("invalid inventory digest")
        if data["coverage"]["changed_units"] == "exact_at_write" and data["inventory_sha256"] is None:
            raise ValueError("exact coverage requires inventory identity")
        paths = set()
        for entry in data["units"]:
            if set(entry) != {"unit", "header", "record", "span_count", "strategy"}:
                raise ValueError("information unit schema")
            unit, header = entry["unit"], entry["header"]
            if (set(unit) != {"unit_id", "path", "category", "baseline_sha256", "candidate_sha256", "candidate_size"}
                    or set(header) != {"schema", "before_sha256", "after_sha256", "before_size",
                                       "after_size", "before_status", "after_status"}
                    or header["schema"] != CHANGE_RECORD_SCHEMA
                    or entry["strategy"] not in {"span", "pages", "resync"}):
                raise ValueError("change identity or header schema")
            path = Path(unit["path"])
            if (path.is_absolute() or path.root or path.drive or ".." in path.parts or not path.parts
                    or ":" in unit["path"] or path.as_posix() != unit["path"]):
                raise ValueError("invalid information path")
            for side in ("before", "after"):
                digest, size = header[side + "_sha256"], header[side + "_size"]
                if digest is None:
                    if size is not None or header[side + "_status"] != ("unknown" if side == "before" else "absent"):
                        raise ValueError("unknown source was assigned content")
                elif (not isinstance(digest, str) or len(digest) != 64
                      or any(c not in "0123456789abcdef" for c in digest)
                      or type(size) is not int or size < 0 or header[side + "_status"] != "present"):
                    raise ValueError("invalid source digest/size/status")
            category = ("deleted" if header["after_sha256"] is None else
                        "baseline_unknown" if header["before_sha256"] is None else "modified")
            from .tx_recycling import _canonical
            identity = {"tx": data["transaction_id"], "path": unit["path"],
                        "before": unit["baseline_sha256"], "after": unit["candidate_sha256"]}
            if (unit["category"] != category or header["before_sha256"] == header["after_sha256"]
                    or type(unit["candidate_size"]) is not int
                    or unit["candidate_size"] != (header["after_size"] or 0)
                    or unit["unit_id"] != "FILE_CHANGE_" + sha256_bytes(_canonical(identity))[:32].upper()):
                raise ValueError("native change identity differs")
            if (unit["path"] in paths or unit["baseline_sha256"] != header["before_sha256"]
                    or unit["candidate_sha256"] != header["after_sha256"]
                    or type(entry["span_count"]) is not int or entry["span_count"] < 0):
                raise ValueError("information unit identity")
            paths.add(unit["path"])
            if verify_records:
                _read_information_unit(engine, entry, offset=0, limit=1)
        if v2:
            _validate_information_evidence(engine, data, state, verify_records)
        return data
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise WorkshopError("TX_INFORMATION_INVALID", "information schema or provenance differs") from exc


def _read_information_unit(engine: Any, entry: dict[str, Any], *, offset: int, limit: int) -> dict[str, Any]:
    header = entry["header"]
    blob = _information_blob(engine, entry["record"])
    selected, count, previous, digest = [], 0, [0, 0], hashlib.sha256()
    with blob.open("rb") as stream:
        first = stream.readline(16386)
        if first != _history_json(header) + b"\n" or header.get("schema") != CHANGE_RECORD_SCHEMA:
            raise WorkshopError("TX_INFORMATION_INVALID", "change record header differs")
        digest.update(first)
        sizes = [header[side + "_size"] or 0 for side in ("before", "after")]
        for raw in iter(lambda: stream.readline(16386), b""):
            if not raw.endswith(b"\n"):
                raise WorkshopError("TX_INFORMATION_INVALID", "unterminated or oversized span")
            decoded = decode_history_span(raw[:-1], sha256_bytes(raw[:-1]))
            ends = []
            for i, side in enumerate(("before", "after")):
                at, size = decoded[side + "_offset"], decoded[side + "_size"]
                if at < previous[i] or at + size > sizes[i]:
                    raise WorkshopError("TX_INFORMATION_COVERAGE", "stored span exceeds file coordinates")
                ends.append(at)
            if ends[0] - previous[0] != ends[1] - previous[1]:
                raise WorkshopError("TX_INFORMATION_COVERAGE", "stored omitted lengths differ")
            previous = [decoded[side + "_offset"] + decoded[side + "_size"] for side in ("before", "after")]
            if offset <= count < offset + limit:
                selected.append(json.loads(raw))
            count += 1
            digest.update(raw)
    if (digest.hexdigest() != entry["record"]["sha256"] or count != entry["span_count"]
            or sizes[0] - previous[0] != sizes[1] - previous[1]):
        raise WorkshopError("TX_INFORMATION_CORRUPT", "change record count, digest or tail differs")
    return {"header": header, "spans": selected, "span_count": count,
            "next_offset": offset + len(selected) if offset + len(selected) < count else None}


def read_information_unit(engine: Any, reference: dict[str, Any], relative: str, *, offset: int = 0, limit: int = 32) -> dict[str, Any]:
    """Page one exact unit's retained byte spans without reconstructing old files."""
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 128:
        raise WorkshopError("TX_INFORMATION_LIMIT", "invalid information page")
    data = read_information_history(engine, reference)
    entries = [entry for entry in data["units"] if entry["unit"]["path"] == relative]
    if len(entries) != 1:
        raise WorkshopError("TX_HISTORY_UNIT_UNKNOWN", "information path is not an exact native changed unit")
    return _read_information_unit(engine, entries[0], offset=offset, limit=limit)



INFORMATION_EVIDENCE_SCHEMA = "werkfaden-transaction-information/v2"


def _information_locator(locator: str) -> tuple[str, str]:
    if not isinstance(locator, str) or not 1 <= len(locator) <= 500 or ":" not in locator:
        raise WorkshopError("TX_INFORMATION_EVIDENCE_INVALID", "invalid evidence locator")
    scope, relative = locator.split(":", 1)
    path = Path(relative.split("#", 1)[0].replace("\\", "/"))
    if (scope not in {"TX", "KAIROS"} or path.root or path.drive or not path.parts
            or ".." in path.parts or ":" in relative.split("#", 1)[0]):
        raise WorkshopError("TX_INFORMATION_EVIDENCE_INVALID", "unsafe evidence locator")
    return scope, path.as_posix()


def _information_unit_binding(state, units, proof):
    scope, relative = _information_locator(proof["locator"])
    if scope != "TX":
        return None
    for prefix, side in (("work/", "after"), ("baseline/", "before")):
        if not relative.startswith(prefix):
            continue
        path = relative.removeprefix(prefix)
        if side == "before" and "framework_projection" in state and path.startswith("framework-machine/"):
            path = "machine/" + path.removeprefix("framework-machine/")
        for unit in units:
            if unit["unit"]["path"] == path and unit["header"][side + "_sha256"] == proof["content_sha256"]:
                return {"kind": "unit_identity", "unit_id": unit["unit"]["unit_id"], "side": side}
    return None


def _declared_information_evidence(state: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Enumerate frozen typed proofs, without guessing references from prose."""
    groups = {}
    sources = []
    review = state.get("recycling") or {}
    if review.get("status") == "REVIEWED":
        if not isinstance(review.get("decisions"), list):
            raise WorkshopError("TX_INFORMATION_EVIDENCE_INVALID", "review has no declared proof set")
        sources.extend(("review:" + row["unit_id"], row) for row in review["decisions"])
    else:
        for page in (state.get("recycling_progress") or {}).get("chunks", []):
            sources.extend(("partial:" + row["unit_id"], row) for row in page["decisions"])
    for correction in state.get("recycling_corrections", []):
        sources.extend(("correction:" + correction["receipt_sha256"] + ":" + row["unit_id"], row)
                       for row in correction["packet"]["rows"])
    for owner, row in sources:
        proofs, refs = row["evidence_proofs"], row["evidence_refs"]
        if (not isinstance(proofs, list) or not isinstance(refs, list)
                or {p["locator"] for p in proofs} != set(refs) or len(proofs) != len(refs)):
            raise WorkshopError("TX_INFORMATION_EVIDENCE_INVALID", "frozen proof and locator coverage differs")
        for proof in proofs:
            proof = {key: proof[key] for key in ("locator", "content_sha256", "verification_kind")}
            digest = proof["content_sha256"]
            _object_path(Path("."), digest)
            _information_locator(proof["locator"])
            key = _history_json(proof)
            entry = groups.setdefault(key, {"proof": proof, "owners": []})
            if owner not in entry["owners"]:
                entry["owners"].append(owner)
    entries = []
    for key in sorted(groups):
        entry = groups[key]
        entry["owners"].sort()
        entries.append(entry)
    issues = ["untyped_transaction_note_evidence"] if any(
        note.get("evidence") for note in state.get("transaction_notes", [])) else []
    return entries, issues


def _capture_information_payload(engine: Any, source: Path, expected: str) -> dict[str, Any]:
    vault = vault_dir(engine)
    reject_link_components(source, label="frozen evidence source")
    reject_link_components(vault, label="evidence vault")
    vault.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        digest, size, compressor = hashlib.sha256(), 0, zlib.compressobj(9)
        with tempfile.NamedTemporaryFile(mode="wb", dir=vault, prefix=".evidence-", delete=False) as out:
            temporary = Path(out.name)
            with source.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
                    size += len(chunk)
                    out.write(compressor.compress(chunk))
            out.write(compressor.flush())
            out.flush()
            os.fsync(out.fileno())
        if digest.hexdigest() != expected or _sha256_file(source) != expected:
            raise WorkshopError("TX_INFORMATION_EVIDENCE_CHANGED", "frozen evidence differs from its recorded hash")
        compressed = temporary.stat().st_size < size
        reference = _store(vault, temporary if compressed else source)
        return {"kind": "exact_payload", "encoding": "zlib" if compressed else "raw",
                "object": reference, "raw_size": size}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _capture_information_evidence(engine: Any, root: Path, state: dict[str, Any], units: list[dict[str, Any]]):
    entries, issues = _declared_information_evidence(state)
    for entry in entries:
        proof = entry["proof"]
        if proof["verification_kind"] != "EXISTENCE_AND_HASH_ONLY":
            entry["binding"] = {"kind": "unresolved", "reason": "unsupported_proof_kind"}
            continue
        locator, expected = proof["locator"], proof["content_sha256"]
        unit_binding = _information_unit_binding(state, units, proof)
        if unit_binding is not None:
            entry["binding"] = unit_binding
            continue
        source = _object_path(vault_dir(engine), expected)
        reject_link_components(source, label="retained frozen evidence")
        if not source.exists():
            from .tx_recycling import _evidence_path
            source = _evidence_path(engine, root, locator)
            if source is None or _sha256_file(source) != expected:
                entry["binding"] = {"kind": "unresolved", "reason": "missing_pinned_bytes"}
                continue
        entry["binding"] = _capture_information_payload(engine, source, expected)
    return entries, issues


def _read_information_payload(engine: Any, binding: dict[str, Any], proof: dict[str, Any],
                              offset: int, limit: int) -> dict[str, Any]:
    blob = _information_blob(engine, binding["object"])
    digest, seen, selected = hashlib.sha256(), 0, bytearray()
    decoder = zlib.decompressobj() if binding["encoding"] == "zlib" else None
    def consume(chunk):
        nonlocal seen
        stop = seen + len(chunk)
        if stop > binding["raw_size"]:
            raise WorkshopError("TX_INFORMATION_EVIDENCE_CORRUPT", "decoded evidence exceeds its bound")
        digest.update(chunk)
        start, end = max(offset, seen), min(offset + limit, stop)
        if start < end:
            selected.extend(chunk[start - seen:end - seen])
        seen = stop
    try:
        with blob.open("rb") as stream:
            for chunk in iter(lambda: stream.read(65536), b""):
                if decoder is None:
                    consume(chunk)
                    continue
                pending = chunk
                while True:
                    output = decoder.decompress(pending, 65536)
                    pending = decoder.unconsumed_tail
                    consume(output)
                    if decoder.unused_data:
                        raise ValueError("trailing compressed evidence")
                    if not pending and len(output) < 65536:
                        break
        if decoder is not None and (not decoder.eof or decoder.unused_data or decoder.unconsumed_tail):
            raise ValueError("incomplete compressed evidence")
        if seen != binding["raw_size"] or digest.hexdigest() != proof["content_sha256"]:
            raise ValueError("frozen evidence size or content hash differs")
    except (ValueError, zlib.error) as exc:
        raise WorkshopError("TX_INFORMATION_EVIDENCE_CORRUPT", "encoded evidence differs from frozen proof") from exc
    return {"encoding": "base64", "payload": base64.b64encode(selected).decode("ascii"),
            "offset": offset, "raw_size": seen,
            "next_offset": offset + len(selected) if offset + len(selected) < seen else None}


def _validate_information_evidence(engine: Any, data: dict[str, Any], state: dict[str, Any],
                                   verify_records: bool) -> None:
    expected, issues = _declared_information_evidence(state)
    evidence = data["evidence"]
    if (not isinstance(evidence, list) or data["evidence_issues"] != issues
            or [{k: row[k] for k in ("proof", "owners")} for row in evidence] != expected):
        raise ValueError("evidence is not exact frozen-state proof coverage")
    by_id = {row["unit"]["unit_id"]: row for row in data["units"]}
    for row in evidence:
        if set(row) != {"proof", "owners", "binding"}:
            raise ValueError("evidence record schema")
        proof, binding = row["proof"], row["binding"]
        kind = binding["kind"]
        if kind == "unit_identity":
            if (set(binding) != {"kind", "unit_id", "side"}
                    or binding != _information_unit_binding(state, data["units"], proof)
                    or proof["verification_kind"] != "EXISTENCE_AND_HASH_ONLY"):
                raise ValueError("evidence does not bind that exact native unit")
            unit = by_id[binding["unit_id"]]
            if verify_records:
                _read_information_unit(engine, unit, offset=0, limit=1)
        elif kind == "exact_payload":
            if (set(binding) != {"kind", "encoding", "object", "raw_size"}
                    or binding["encoding"] not in {"raw", "zlib"}
                    or type(binding["raw_size"]) is not int or binding["raw_size"] < 0
                    or proof["verification_kind"] != "EXISTENCE_AND_HASH_ONLY"):
                raise ValueError("exact payload schema")
            if verify_records:
                _read_information_payload(engine, binding, proof, offset=0, limit=1)
        elif kind == "unresolved":
            if set(binding) != {"kind", "reason"} or binding["reason"] not in {"missing_pinned_bytes", "unsupported_proof_kind"}:
                raise ValueError("unresolved evidence schema")
        else:
            raise ValueError("unknown evidence binding")
    status = "declared_proofs_unresolved" if any(row["binding"]["kind"] == "unresolved" for row in evidence) else "declared_proofs_bound"
    if data["coverage"]["evidence_payloads"] != status:
        raise ValueError("evidence coverage status differs")


def read_information_evidence(engine: Any, reference: dict[str, Any], locator: str, content_sha256: str,
                              *, byte_offset: int = 0, byte_limit: int = 65536,
                              span_offset: int = 0, span_limit: int = 32) -> dict[str, Any]:
    """Read exact observed payloads or original unit identity/changed spans.

    A unit binding is not a reconstructed historical full file or new execution.
    """
    if (type(byte_offset) is not int or byte_offset < 0 or type(byte_limit) is not int or not 1 <= byte_limit <= 65536
            or type(span_offset) is not int or span_offset < 0 or type(span_limit) is not int or not 1 <= span_limit <= 128):
        raise WorkshopError("TX_INFORMATION_LIMIT", "invalid evidence page")
    data = read_information_history(engine, reference)
    rows = [row for row in data.get("evidence", []) if row["proof"]["locator"] == locator
            and row["proof"]["content_sha256"] == content_sha256]
    if len(rows) != 1:
        raise WorkshopError("TX_INFORMATION_EVIDENCE_UNKNOWN", "no unique frozen proof for locator and content hash")
    row = rows[0]
    result = {"proof": row["proof"], "owners": row["owners"], "binding_kind": row["binding"]["kind"]}
    if row["binding"]["kind"] == "unit_identity":
        unit = next(unit for unit in data["units"] if unit["unit"]["unit_id"] == row["binding"]["unit_id"])
        result["changed_bytes"] = _read_information_unit(engine, unit, offset=span_offset, limit=span_limit)
        result["claim_boundary"] = "Original file identity and retained changed bytes; not historical full-file reconstruction."
    elif row["binding"]["kind"] == "exact_payload":
        result["observed_payload"] = _read_information_payload(engine, row["binding"], row["proof"], byte_offset, byte_limit)
        result["claim_boundary"] = "Exact recorded payload bytes; no independent truth or execution approval."
    else:
        result["unresolved_reason"] = row["binding"]["reason"]
    return result



def committed_information(engine: Any, transaction_id: str):
    """Load the projected committed snapshot without reading a legacy archive."""
    from .tx_documents import assert_projected
    _checked_transaction_path(engine, transaction_id)
    root, state = engine._load_transaction(transaction_id)
    first_sha = _sha256_file(root / "state.json")
    try:
        record = state.get("compaction") or {}
        if "information_history" not in record:
            raise WorkshopError("TX_INFORMATION_UNAVAILABLE", "no committed information reference; use the owning legacy/intake route")
        if state.get("state") not in TERMINAL or not _compaction_committed(root):
            raise ValueError("information has no terminal committed compaction")
        receipt = read_json(root / "compaction.json")
        plan = read_json(root / "compaction-plan.json")
        if (record != receipt or record.get("schema") != "werkfaden-tx-compaction/v1"
                or record.get("transaction_id") != transaction_id
                or plan.get("transaction_id") != transaction_id
                or plan.get("schema") != "werkfaden-tx-compaction-plan/v1"):
            raise ValueError("current compaction differs from its native receipts")
        assert_projected(engine, transaction_id)
        data = read_information_history(engine, record["information_history"])
        source = json.loads(_information_blob(engine, data["state_reference"]).read_bytes())
        if (data["transaction_id"] != transaction_id
                or source.get("schema") != state.get("schema")
                or source.get("baseline_package_sha256") != state.get("baseline_package_sha256")
                or _sha256_file(root / "state.json") != first_sha):
            raise ValueError("information source identity or current state changed")
        return state, data, source, first_sha
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise WorkshopError("TX_INFORMATION_AUTHORITY_INVALID", "committed information authority cannot be verified") from exc


def information_note_inventory(engine: Any, transaction_id: str) -> dict[str, Any]:
    """Read original reviewed unit identities; no complete-file payload claim."""
    from .tx_recycling import REVIEW_SCHEMA, _canonical
    state, data, source, _ = committed_information(engine, transaction_id)
    review = source.get("recycling") or {}
    if (data["coverage"]["changed_units"] != "exact_at_write" or review.get("status") != "REVIEWED"
            or review != state.get("recycling") or review.get("schema") != REVIEW_SCHEMA
            or review.get("transaction_id") != transaction_id
            or review.get("inventory_sha256") != data["inventory_sha256"]):
        raise WorkshopError("TX_INFORMATION_REVIEW_INVALID", "snapshot does not bind the original complete review")
    unsigned = {k: v for k, v in review.items()
                if k not in {"status", "analysis_sha256", "review_path", "vault_manifest"}}
    if sha256_bytes(_canonical(unsigned)) != review.get("analysis_sha256"):
        raise WorkshopError("TX_INFORMATION_REVIEW_INVALID", "original review receipt digest differs")
    units = [entry["unit"] for entry in data["units"]]
    decisions = review.get("decisions")
    keys = ("unit_id", "path", "category", "baseline_sha256", "candidate_sha256")
    if (not isinstance(decisions, list) or len(decisions) != len(units)
            or any({k: a.get(k) for k in keys} != {k: b.get(k) for k in keys}
                   for a, b in zip(units, decisions))):
        raise WorkshopError("TX_INFORMATION_REVIEW_INVALID", "original review and changed-unit identities differ")
    return {"inventory_sha256": data["inventory_sha256"], "units": units}


def transaction_information_read(engine: Any, transaction_id: str, *, path: str = "",
                                 evidence: str = "", content_sha256: str = "",
                                 offset: int = 0, limit: int = 32,
                                 owners_offset: int = 0, owners_limit: int = 32) -> dict[str, Any]:
    """Bounded native index, change-span or frozen-evidence read."""
    if (not all(isinstance(value, str) for value in (path, evidence, content_sha256))
            or path and evidence or bool(evidence) != bool(content_sha256)
            or type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 65536
            or type(owners_offset) is not int or owners_offset < 0
            or type(owners_limit) is not int or not 1 <= owners_limit <= 128
            or owners_offset and not evidence):
        raise WorkshopError("TX_INFORMATION_REQUEST_INVALID", "invalid selector or bounded page")
    if not evidence and limit > 128:
        raise WorkshopError("TX_INFORMATION_LIMIT", "index/span pages contain at most128 rows")
    state, data, source, state_sha = committed_information(engine, transaction_id)
    reference = state["compaction"]["information_history"]
    result = {"schema": "werkfaden-transaction-information-read/v1", "transaction_id": transaction_id,
              "information_reference": reference, "format": data["schema"], "coverage": data["coverage"],
              "evidence_issues": data.get("evidence_issues", []),
              "snapshot_state_sha256": data["state_reference"]["sha256"],
              "current_state_sha256": state_sha, "current_event_id": state.get("tx_event_id"),
              "snapshot_scope": "committed_compaction",
              "original_scope": source.get("original_scope"),
              "historical_scope_status": (source.get("historical_scope") or {}).get("scope_status"),
              "scope_route": f"tx-scope-inspect {transaction_id}",
              "claim_boundary": "Committed compaction snapshot. Later events remain in native transaction state; no retirement or execution clearance."}
    if path:
        result.update(page_unit="spans", verification_scope="selected_unit_record", page=read_information_unit(engine, reference, path, offset=offset, limit=limit))
    elif evidence:
        row = next((row for row in data.get("evidence", []) if row["proof"]["locator"] == evidence
                    and row["proof"]["content_sha256"] == content_sha256), None)
        if row is None:
            raise WorkshopError("TX_INFORMATION_EVIDENCE_UNKNOWN", "no exact frozen locator/hash pair")
        kind = row["binding"]["kind"]
        if kind != "exact_payload" and limit > 128:
            raise WorkshopError("TX_INFORMATION_LIMIT", "span pages contain at most128 records")
        page = read_information_evidence(engine, reference, evidence, content_sha256,
                    byte_offset=offset, byte_limit=min(limit, 65536),
                    span_offset=offset, span_limit=min(limit, 128))
        owners = page.pop("owners")
        page.update(owner_count=len(owners), owners=owners[owners_offset:owners_offset + owners_limit],
                    owners_offset=owners_offset,
                    owners_next_offset=owners_offset + owners_limit if owners_offset + owners_limit < len(owners) else None,
                    binding=row["binding"])
        result.update(page_unit="bytes" if kind == "exact_payload" else "spans" if kind == "unit_identity" else "unresolved",
                      verification_scope="selected_frozen_payload" if kind == "exact_payload" else "selected_unit_identity_and_record" if kind == "unit_identity" else "unresolved_evidence_metadata", page=page)
    else:
        if limit > 128:
            raise WorkshopError("TX_INFORMATION_LIMIT", "index pages contain at most128 rows")
        rows = [{"row_kind": "unit", **row["unit"], "span_count": row["span_count"]} for row in data["units"]]
        rows.extend({"row_kind": "evidence", **row["proof"], "binding_kind": row["binding"]["kind"],
                     "owner_count": len(row["owners"])} for row in data.get("evidence", []))
        result.update(page_unit="index_rows", verification_scope="snapshot_authority_and_index", offset=offset, total_rows=len(rows),
                      rows=rows[offset:offset + limit],
                      next_offset=offset + limit if offset + limit < len(rows) else None)
    root, _ = engine._load_transaction(transaction_id)
    if _sha256_file(root / "state.json") != state_sha:
        raise WorkshopError("TX_INFORMATION_CHANGED", "native state changed during read")
    return result


def vault_dir(engine: Any) -> Path:
    return engine.config.state_directory / "tx-vault"

def _safe_files(root: Path):
    """Validate every component before traversing or returning any file."""
    reject_link_components(root, label="transaction archive root")
    if not root.is_dir():
        raise WorkshopError("TX_ARCHIVE_PATH_UNSAFE", "transaction root is not an ordinary directory")
    pending = [root]
    files = []
    while pending:
        current = pending.pop()
        reject_link_components(current, label="transaction archive directory")
        for path in current.iterdir():
            try:
                info = path.lstat()
            except OSError as exc:
                raise WorkshopError("PATH_UNVERIFIABLE", f"cannot inspect transaction archive entry: {path}") from exc
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise WorkshopError("PATH_LINK_UNSAFE", f"transaction archive contains a symlink or reparse point: {path}")
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode):
                files.append(path)
    yield from sorted(files)


def _checked_transaction_path(engine: Any, transaction_id: str) -> None:
    # Validate the unresolved path before the Engine resolves it; otherwise a
    # junction to another location inside the transaction root would be hidden.
    engine._transaction_path(transaction_id)
    path = engine.config.transaction_directory / transaction_id
    reject_link_components(path, label="transaction root")
    reject_link_components(path / "state.json", label="transaction state")


def _object_path(vault: Path, digest: str) -> Path:
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise WorkshopError("TX_ARCHIVE_OBJECT_CORRUPT", "invalid archive object digest")
    return vault / "objects" / digest[:2] / digest


def _store(vault: Path, path: Path) -> dict[str, Any]:
    reject_link_components(path, label="archive source")
    reject_link_components(vault, label="archive vault")
    digest = hashlib.sha256()
    size = 0
    # Stream input: large source files must not occupy RAM in their entirety.
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            size += len(chunk)
    hexdigest = digest.hexdigest()
    dest = _object_path(vault, hexdigest)
    reject_link_components(dest, label="archive object")
    dest.parent.mkdir(parents=True, exist_ok=True)
    reject_link_components(dest, label="archive object")
    if not dest.exists():
        tmp = None
        try:
            # A unique temporary name makes retries safe even when a previous
            # process crashed before it could remove a staged object.
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=dest.parent, prefix=".pending-", delete=False
            ) as output:
                tmp = Path(output.name)
                with path.open("rb") as source:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
                output.flush()
                os.fsync(output.fileno())
            try:
                os.link(tmp, dest)
            except FileExistsError:
                pass
            except OSError:
                # Some Windows/network filesystems refuse hard links. Keep
                # exclusive creation and verify exact bytes before use.
                try:
                    with tmp.open("rb") as source, dest.open("xb") as output:
                        shutil.copyfileobj(source, output, length=1024 * 1024)
                        output.flush()
                        os.fsync(output.fileno())
                except FileExistsError:
                    pass
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
    if dest.is_symlink() or not dest.is_file() or _sha256_file(dest) != hexdigest:
        raise WorkshopError("TX_ARCHIVE_OBJECT_CORRUPT", f"stored object is not byte-identical: {hexdigest}")
    if _sha256_file(path) != hexdigest:
        raise WorkshopError("TX_ARCHIVE_SOURCE_CHANGED", "TX source changed while being archived")
    return {"sha256": hexdigest, "size": size}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot(engine: Any, transaction_id: str, *, include_entire_tx: bool = False) -> dict[str, Any]:
    _checked_transaction_path(engine, transaction_id)
    root, state = engine._load_transaction(transaction_id)
    if not include_entire_tx and state.get("state") != "SHADOW_VERIFIED":
        raise WorkshopError("TX_ARCHIVE_STATE_INVALID", "only a shadow-verified candidate can be snapshotted as verified")
    vault = vault_dir(engine)
    entries: dict[str, Any] = {}
    roots = [root] if include_entire_tx else [root / "work", root / "review"]
    for base in roots:
        reject_link_components(base, label="archive source root")
        if not base.is_dir():
            continue
        for path in _safe_files(base):
            relative = path.relative_to(root).as_posix()
            entries[relative] = _store(vault, path)
    if not entries:
        raise WorkshopError("TX_ARCHIVE_EMPTY", "no transaction bytes were available to archive")
    information = information_snapshot(engine, transaction_id)
    payload = {
        "information_history": information,
        "schema": "werkfaden-transaction-vault/v1",
        "transaction_id": transaction_id,
        "state": state.get("state"),
        "verified_work_package_sha256": state.get("verified_work_package_sha256"),
        "baseline_package_sha256": state.get("baseline_package_sha256"),
        "complete": include_entire_tx,
        "files": entries,
    }
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    fingerprint = sha256_bytes(canonical)
    manifest = vault / "manifests" / f"{transaction_id}-{fingerprint}.json"
    reject_link_components(manifest, label="archive manifest")
    manifest.parent.mkdir(parents=True, exist_ok=True)
    reject_link_components(manifest, label="archive manifest")
    if not manifest.exists():
        with manifest.open("xb") as out:
            out.write(canonical)
    if sha256_bytes(manifest.read_bytes()) != fingerprint:
        raise WorkshopError("TX_ARCHIVE_MANIFEST_CORRUPT", "archive manifest changed unexpectedly")
    for item in entries.values():
        blob = _object_path(vault, item["sha256"])
        reject_link_components(blob, label="archive object")
        if not blob.is_file() or _sha256_file(blob) != item["sha256"]:
            raise WorkshopError("TX_ARCHIVE_VERIFY_FAILED", "archive object could not be re-read")
    return {"manifest": str(manifest), "sha256": fingerprint, "file_count": len(entries), "complete": include_entire_tx}


def _compaction_committed(root: Path) -> bool:
    """Only a durable post-projection commit frees a TX capacity slot."""
    marker = root / "compaction-committed.json"
    for path in (root, marker, root / "compaction.json", root / "compaction-plan.json"):
        reject_link_components(path, label="compaction receipt")
    if not marker.is_file():
        return False
    try:
        record = json.loads(marker.read_text(encoding="utf-8"))
        receipt = json.loads((root / "compaction.json").read_text(encoding="utf-8"))
        plan = json.loads((root / "compaction-plan.json").read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return False
    return (record.get("schema") == "werkfaden-tx-compaction-commit/v1"
            and record.get("transaction_id") == root.name
            and record.get("manifest_sha256") == receipt.get("manifest_sha256") == plan.get("manifest_sha256")
            and record.get("status") == "COMMITTED")


def materialized_worktrees(engine: Any) -> list[Path]:
    directory = engine.config.transaction_directory
    reject_link_components(directory, label="transaction pool")
    if not directory.is_dir():
        return []
    roots = []
    for root in directory.iterdir():
        reject_link_components(root, label="transaction pool entry")
        if not root.is_dir():
            continue
        work, plan = root / "work", root / "compaction-plan.json"
        reject_link_components(work, label="transaction worktree")
        reject_link_components(plan, label="compaction plan")
        if work.is_dir() or (plan.is_file() and not _compaction_committed(root)):
            roots.append(root)
    return sorted(roots)


@contextmanager
def _retention_lock_native(engine: Any):
    """OS-released process lock; crash cannot leave a permanent lockfile."""
    path = engine.config.state_directory / "tx-retention.lock"
    reject_link_components(path, label="retention lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    reject_link_components(path, label="retention lock")
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                if not lock.read(1):
                    lock.write(b"\0")
                    lock.flush()
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BlockingIOError) as exc:
            raise WorkshopError("TX_RETENTION_BUSY", "another retention process holds the pool lock") from exc
        try:
            yield
        finally:
            if os.name == "nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)



_retention_owners = threading.local()


@contextmanager
def _retention_lock(engine: Any, *, allow_reentry: bool = True):
    """Reenter only on the same process/thread/path; retain one OS lock.

    Nested native owners (annotation -> state writer -> publication) share the
    outer lock. Other threads/processes still use the nonblocking OS boundary.
    A fork cannot inherit a synthetic authorization from its parent's thread.
    """
    key = (os.getpid(), str((engine.config.state_directory / "tx-retention.lock").resolve()))
    owners = getattr(_retention_owners, "keys", None)
    if owners is None:
        owners = _retention_owners.keys = set()
    if key in owners:
        if not allow_reentry:
            raise WorkshopError("TX_RETENTION_BUSY", "a native writer already owns the pool lock")
        yield
        return
    with _retention_lock_native(engine):
        owners.add(key)
        try:
            yield
        finally:
            owners.remove(key)


def _assert_document_projected(engine: Any, transaction_id: str) -> None:
    from .tx_documents import assert_projected
    assert_projected(engine, transaction_id)


def _verified_manifest(engine: Any, root: Path, transaction_id: str) -> tuple[dict[str, Any], Path, dict[str, Any]]:
    plan_path = root / "compaction-plan.json"
    reject_link_components(plan_path, label="compaction plan")
    if not plan_path.is_file():
        raise WorkshopError("TX_COMPACTION_PLAN_MISSING", "no durable compaction plan exists")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan.get("transaction_id") != transaction_id:
        raise WorkshopError("TX_COMPACTION_PLAN_INVALID", "compaction plan refers to a different TX")
    manifest_path = Path(str(plan.get("manifest", "")))
    trusted = vault_dir(engine) / "manifests"
    reject_link_components(manifest_path, label="compaction manifest")
    reject_link_components(trusted, label="archive manifest directory")
    manifest_path = manifest_path.resolve()
    trusted = trusted.resolve()
    if manifest_path.parent != trusted or not manifest_path.is_file():
        raise WorkshopError("TX_COMPACTION_MANIFEST_INVALID", "compaction archive manifest is missing or outside the vault")
    manifest_bytes = manifest_path.read_bytes()
    if sha256_bytes(manifest_bytes) != plan.get("manifest_sha256"):
        raise WorkshopError("TX_COMPACTION_MANIFEST_CORRUPT", "archived manifest digest differs from compaction plan")
    manifest = json.loads(manifest_bytes)
    if (manifest.get("schema") != "werkfaden-transaction-vault/v1"
            or manifest.get("transaction_id") != transaction_id or manifest.get("complete") is not True
            or not isinstance(manifest.get("files"), dict) or not manifest["files"]):
        raise WorkshopError("TX_COMPACTION_MANIFEST_INVALID", "archive is not a complete TX snapshot")
    return plan, manifest_path, manifest


def archived_evidence(engine: Any, transaction_id: str, relative: str) -> Path | None:
    """Resolve one retained payload after committed compaction; never rehydrate.

    This verifies one object, not completeness of the archive or permission to
    reclaim bytes. Compaction itself retains its full-object verification.
    """
    path = Path(relative.replace("\\", "/"))
    if (path.is_absolute() or path.root or path.drive or ".." in path.parts or not path.parts
            or ":" in relative or path.as_posix() != relative.replace("\\", "/")):
        raise WorkshopError("TX_ARCHIVE_EVIDENCE_INVALID", "invalid relative evidence path")
    _checked_transaction_path(engine, transaction_id)
    root, state = engine._load_transaction(transaction_id)
    if not _compaction_committed(root):
        return None
    plan, _, manifest = _verified_manifest(engine, root, transaction_id)
    compaction = state.get("compaction") or {}
    if (compaction.get("transaction_id") != transaction_id
            or compaction.get("manifest_sha256") != plan["manifest_sha256"]
            or manifest.get("baseline_package_sha256") != state.get("baseline_package_sha256")):
        raise WorkshopError("TX_ARCHIVE_EVIDENCE_INVALID", "compaction state and archive differ")
    record = manifest["files"].get(path.as_posix())
    if record is None:
        return None
    if (not isinstance(record, dict) or type(record.get("size")) is not int
            or record["size"] < 0):
        raise WorkshopError("TX_ARCHIVE_EVIDENCE_INVALID", "invalid archived evidence record")
    blob = _object_path(vault_dir(engine), str(record.get("sha256", "")))
    reject_link_components(blob, label="archived evidence object")
    if (not blob.is_file() or blob.stat().st_size != record["size"]
            or _sha256_file(blob) != record["sha256"]):
        raise WorkshopError("TX_ARCHIVE_EVIDENCE_CORRUPT", "archived evidence bytes differ")
    return blob


def _verified_plan(engine: Any, root: Path, transaction_id: str) -> tuple[dict[str, Any], Path]:
    plan, manifest_path, manifest = _verified_manifest(engine, root, transaction_id)
    if "information_history" in manifest:
        information = read_information_history(engine, manifest["information_history"], verify_records=True)
        if (information["transaction_id"] != transaction_id
                or information["state_reference"] != manifest["files"].get("state.json")):
            raise WorkshopError("TX_INFORMATION_INVALID", "archive information differs from its exact source state")
    for relative, record in manifest.get("files", {}).items():
        digest = str(record.get("sha256", ""))
        blob = _object_path(vault_dir(engine), digest)
        reject_link_components(blob, label="compaction archive object")
        if not blob.is_file() or _sha256_file(blob) != digest:
            raise WorkshopError("TX_COMPACTION_BLOB_CORRUPT", f"archive missing exact source bytes for {relative}")
    return plan, manifest_path


def _resume_compaction_locked(engine: Any, transaction_id: str) -> dict[str, Any]:
    """Crash-safe redo after a durable plan, including interrupted directory moves."""
    _checked_transaction_path(engine, transaction_id)
    root, state = engine._load_transaction(transaction_id)
    if state.get("state") not in TERMINAL:
        raise WorkshopError("TX_COMPACTION_STATE_INVALID", "a nonterminal TX cannot resume retirement")
    if engine.lease_path.exists():
        raise WorkshopError("TX_ARCHIVE_LEASE_ACTIVE", "recycle cannot run during any active Workshop lease")
    plan, manifest = _verified_plan(engine, root, transaction_id)
    pending = root / ".reclaim"
    reject_link_components(pending, label="compaction staging")
    pending.mkdir(exist_ok=True)
    reject_link_components(pending, label="compaction staging")
    # Check every existing tree before moving even the first directory.
    list(_safe_files(pending))
    for name in LARGE_DIRS:
        original, staged = root / name, pending / name
        reject_link_components(original, label="compaction source")
        reject_link_components(staged, label="compaction staged target")
        if original.is_dir():
            list(_safe_files(original))
    for name in LARGE_DIRS:
        original, staged = root / name, pending / name
        if original.is_dir():
            if staged.exists():
                raise WorkshopError("TX_COMPACTION_CONFLICT", f"both live and staged compaction targets exist: {name}")
            os.replace(original, staged)
    if any((root / name).exists() for name in LARGE_DIRS):
        raise WorkshopError("TX_COMPACTION_INCOMPLETE", "one or more large TX work roots remain materialized")
    record = {
        "schema": "werkfaden-tx-compaction/v1",
        "transaction_id": transaction_id, "source_state": state["state"],
        "complete_manifest": str(manifest),
        "manifest_sha256": plan["manifest_sha256"],
        "reclaimed_worktree_bytes": int(plan.get("reclaimed_worktree_bytes", 0)),
    }
    archived_information = json.loads(manifest.read_bytes()).get("information_history")
    if archived_information is not None:
        record["information_history"] = archived_information
    atomic_write_json(root / "compaction.json", record)
    if state.get("compaction") != record:
        state["compaction"] = record
        state["updated_at"] = utc_now()
        state.setdefault("journal", []).append({
            "event": "TX_COMPACTED", "at": state["updated_at"],
            "details": {"manifest_sha256": record["manifest_sha256"]},
        })
        from .tx_lifecycle import stage_lifecycle_event
        # A reviewed TX already has a required document. Its compaction event
        # must enter the outbox even when a legacy workspace made the global
        # transaction-document policy optional.
        stage_lifecycle_event(engine, root, state, event="TX_COMPACTED", required_projection=True)
        atomic_write_json(root / "state.json", state)
    from .tx_documents import update_document, assert_projected
    # The reviewed TX document and exact current event are compulsory before
    # releasing capacity, including after a restart with an existing plan.
    try:
        assert_projected(engine, transaction_id)
    except WorkshopError:
        update_document(engine, state, event="TX_COMPACTED")
    assert_projected(engine, transaction_id)
    # Release capacity only AFTER the exact document/SQL projection is verified.
    # The commit marker survives a crash before staging GC and is independent
    # of the mere disappearance of work/.
    atomic_write_json(root / "compaction-committed.json", {
        "schema": "werkfaden-tx-compaction-commit/v1",
        "transaction_id": transaction_id,
        "manifest_sha256": plan["manifest_sha256"],
        "status": "COMMITTED",
        "committed_at": utc_now(),
    })
    # The archive and SQL are verified; staging may now be garbage-collected.
    if pending.exists():
        reject_link_components(pending, label="compaction staging")
        list(_safe_files(pending))
        shutil.rmtree(pending)
    return {"transaction_id": transaction_id,
            "reclaimed_worktree_bytes": record["reclaimed_worktree_bytes"],
            "archive": {"manifest": str(manifest), "sha256": plan["manifest_sha256"], "complete": True}}


def _compact_locked(engine: Any, transaction_id: str) -> dict[str, Any]:
    _checked_transaction_path(engine, transaction_id)
    root, state = engine._load_transaction(transaction_id)
    if state.get("state") not in TERMINAL:
        raise WorkshopError("TX_ARCHIVE_ACTIVE", "nonterminal transaction cannot be compacted")
    if engine.lease_path.is_file():
        raise WorkshopError("TX_ARCHIVE_LEASE_ACTIVE", "cannot compact while any Workshop lease is held")
    if (root / "compaction-plan.json").is_file():
        if _compaction_committed(root):
            # A legacy commit may predate the projection requirement. Never
            # report success or delete remaining staging while its TX is stale.
            _assert_document_projected(engine, transaction_id)
            staged = root / ".reclaim"
            reject_link_components(staged, label="compaction staging")
            if staged.is_dir():
                list(_safe_files(staged))
                shutil.rmtree(staged)
            receipt = read_json(root / "compaction.json")
            return {"transaction_id": transaction_id,
                    "reclaimed_worktree_bytes": receipt["reclaimed_worktree_bytes"],
                    "archive": {"manifest": receipt["complete_manifest"],
                                "sha256": receipt["manifest_sha256"], "complete": True}}
        return _resume_compaction_locked(engine, transaction_id)
    from .tx_recycling import assert_reviewed
    assert_reviewed(engine, transaction_id)
    _assert_document_projected(engine, transaction_id)
    archived = snapshot(engine, transaction_id, include_entire_tx=True)
    # Archive may take a long time. Refuse retirement when the actual changed
    # candidate differs from the one the reviewer classified.
    assert_reviewed(engine, transaction_id)
    reclaimed = 0
    for name in LARGE_DIRS:
        sub = root / name
        reject_link_components(sub, label="compaction source")
        if sub.is_dir():
            reclaimed += sum(path.stat().st_size for path in _safe_files(sub))
    plan = {
        "schema": "werkfaden-tx-compaction-plan/v1",
        "transaction_id": transaction_id, "manifest": archived["manifest"],
        "manifest_sha256": archived["sha256"], "reclaimed_worktree_bytes": reclaimed,
    }
    # Plan is durable BEFORE the first destructive rename; retries never resnapshot
    # a partially moved TX and therefore never lose its original bytes.
    atomic_write_json(root / "compaction-plan.json", plan)
    return _resume_compaction_locked(engine, transaction_id)


def compact(engine: Any, transaction_id: str) -> dict[str, Any]:
    with _retention_lock(engine, allow_reentry=False):
        return _compact_locked(engine, transaction_id)


def recover_interrupted_compactions(engine: Any, *, max_items: int = 200) -> list[dict[str, Any]]:
    """Rotate through actual incomplete plans; committed plans are not rehashed."""
    results = []
    roots = engine.config.transaction_directory
    reject_link_components(roots, label="transaction recovery pool")
    if not roots.is_dir():
        return results
    cursor = engine.config.state_directory / "tx-recycling" / "recovery_cursor.json"
    reject_link_components(cursor, label="retention recovery cursor")
    with _retention_lock(engine):
        outstanding = []
        for root in roots.iterdir():
            reject_link_components(root, label="transaction recovery entry")
            if not root.is_dir():
                continue
            plan, staging = root / "compaction-plan.json", root / ".reclaim"
            reject_link_components(plan, label="compaction plan")
            reject_link_components(staging, label="compaction staging")
            if plan.is_file() and (not _compaction_committed(root) or staging.exists()):
                outstanding.append(root)
        outstanding.sort()
        if not outstanding:
            return results
        try:
            previous = json.loads(cursor.read_text(encoding="utf-8")) if cursor.is_file() else {}
        except (OSError, ValueError):
            previous = {}
        last = str(previous.get("last_tx_id") or "") if isinstance(previous, dict) else ""
        names = [item.name for item in outstanding]
        index = (names.index(last) + 1) % len(names) if last in names else 0
        ordered = outstanding[index:] + outstanding[:index]
        selected = ordered[:max_items]
        for root in selected:
            try:
                outcome = (_compact_locked(engine, root.name)
                           if _compaction_committed(root)
                           else _resume_compaction_locked(engine, root.name))
                results.append({"transaction_id": root.name, "status": "RECOVERED", "result": outcome})
            except Exception as exc:
                results.append({"transaction_id": root.name, "status": "BLOCKED",
                                "code": getattr(exc, "code", type(exc).__name__),
                                "reason": str(exc)[:300]})
        if selected:
            cursor.parent.mkdir(parents=True, exist_ok=True)
            reject_link_components(cursor, label="retention recovery cursor")
            atomic_write_json(cursor, {
                "schema": "werkfaden-tx-compaction-recovery-cursor/v1",
                "last_tx_id": selected[-1].name,
                "observed_outstanding": len(outstanding),
                "examined": len(selected),
            })
    return results


def _storage_allocation(path: Path, info: os.stat_result) -> tuple[int, str]:
    """Query file allocation, never substitute logical length for allocation."""
    if os.name != "nt":
        if not hasattr(info, "st_blocks"):
            raise OSError("file allocation is unavailable on this platform")
        return info.st_blocks * 512, "stat.st_blocks*512"
    import ctypes
    import msvcrt
    from ctypes import wintypes

    class CompressionInfo(ctypes.Structure):
        _fields_ = [("size", ctypes.c_longlong), ("format", wintypes.WORD),
                    ("unit_shift", ctypes.c_ubyte), ("chunk_shift", ctypes.c_ubyte),
                    ("cluster_shift", ctypes.c_ubyte), ("reserved", ctypes.c_ubyte * 3)]

    # FileCompressionInfo reports allocated data bytes, including sparse and
    # compressed data. GetCompressedFileSize alone returns logical length for
    # an ordinary uncompressed file and is not an allocation measurement.
    query = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
    query.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    query.restype = wintypes.BOOL
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) != (
                info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns):
            raise OSError("file identity changed before allocation query")
        data = CompressionInfo()
        if not query(msvcrt.get_osfhandle(stream.fileno()), 8, ctypes.byref(data), ctypes.sizeof(data)):
            raise ctypes.WinError(ctypes.get_last_error())
        if data.size < 0:
            raise OSError("invalid negative allocation")
        return data.size, "GetFileInformationByHandleEx.FileCompressionInfo"


def _storage_roots(config: Any) -> list[tuple[str, Path, bool]]:
    """Configured directories plus exact database leaves; no guessed temp roots."""
    names = ("codebase_root", "runtime_root", "kairos_workspace", "kairos_harness",
             "machine_root", "blueprint_root", "managed_blueprint_root",
             "state_directory", "transaction_directory")
    roots = [(name, Path(getattr(config, name)), False) for name in names]
    roots += [(f"include_roots[{i}]", Path(path), False)
              for i, path in enumerate(config.include_roots)]
    external = config.raw.get("storage_external_roots", [])
    if not isinstance(external, list):
        raise WorkshopError("TX_STORAGE_ROOTS_INVALID", "storage_external_roots must be a list of directory paths")
    from .corpus import _configured_path
    roots += [(f"storage_external_roots[{i}]",
               _configured_path(path, "storage_external_roots", base=config.machine_root), False)
              for i, path in enumerate(external)]
    # WAL/SHM are optional exact leaves, not a recursive scan of an unbound
    # external database parent. FTS pages are already inside these SQLite files.
    db = config.kairos_database
    roots += [("kairos_database", db, True), ("sqlite_wal", Path(str(db) + "-wal"), True),
              ("sqlite_shm", Path(str(db) + "-shm"), True)]
    return [(name, Path(os.path.abspath(path)), leaf) for name, path, leaf in roots]


def _storage_scan(roots: list[tuple[str, Path, bool]]) -> dict[str, Any]:
    """One non-following traversal, with errors preserved and bounded diagnostics."""
    files, directories, statuses, seen = {}, {}, [], set()
    issues, issue_count = [], 0

    def issue(path, code, detail):
        nonlocal issue_count
        issue_count += 1
        if len(issues) < 100:
            issues.append({"path": str(path), "code": code, "detail": str(detail)})

    def signature(info):
        return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
                info.st_mtime_ns, info.st_ctime_ns, info.st_nlink,
                getattr(info, "st_file_attributes", 0))

    def visit(path):
        if path in seen:
            return
        seen.add(path)
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise WorkshopError("PATH_LINK_UNSAFE", f"storage audit contains a linked path: {path}")
            if stat.S_ISDIR(info.st_mode):
                directories[str(path)] = signature(info)
                for child in sorted(path.iterdir()):
                    visit(child)
            elif stat.S_ISREG(info.st_mode):
                allocation, method = None, None
                try:
                    allocation, method = _storage_allocation(path, info)
                except OSError as exc:
                    issue(path, "ALLOCATION_UNAVAILABLE", exc)
                if not info.st_ino:
                    issue(path, "IDENTITY_UNAVAILABLE", "zero file identity cannot deduplicate hardlinks")
                if signature(path.lstat()) != signature(info):
                    issue(path, "FILE_CHANGED", "metadata changed during measurement")
                files[str(path)] = {"signature": signature(info), "allocation": allocation, "method": method}
            else:
                issue(path, "UNSUPPORTED_FILE_KIND", "not an ordinary directory or regular file")
        except (OSError, ValueError) as exc:
            issue(path, "PATH_UNAVAILABLE", exc)

    for name, path, leaf in roots:
        try:
            reject_link_components(path, label="storage audit root")
            info = path.lstat()
            if not (stat.S_ISREG(info.st_mode) if leaf else stat.S_ISDIR(info.st_mode)):
                issue(path, "ROOT_KIND_INVALID", name)
                status = "invalid"
            else:
                status = "present"
                visit(path)
        except FileNotFoundError:
            status = "absent" if name in {"sqlite_wal", "sqlite_shm"} else "missing"
            if status == "missing":
                issue(path, "ROOT_MISSING", name)
        except (OSError, ValueError) as exc:
            status = "unavailable"
            issue(path, "ROOT_UNAVAILABLE", exc)
        except WorkshopError as exc:
            if exc.code == "PATH_LINK_UNSAFE":
                raise
            status = "unavailable"
            issue(path, exc.code, str(exc))
        statuses.append({"binding": name, "path": str(path), "kind": "file" if leaf else "directory", "status": status})
    digest = sha256_bytes(json.dumps([files, directories, statuses], sort_keys=True,
                                    separators=(",", ":")).encode("utf-8"))
    return dict(files=files, roots=statuses, inventory_sha256=digest, issues=issues, issue_count=issue_count)


def storage_inventory(engine: Any) -> dict[str, Any]:
    """Two-pass, read-only all-bound-root census; no deletion or content dedup claim."""
    config = engine.config
    threshold = config.raw.get("tx_total_storage_budget_bytes")
    if "tx_total_storage_budget_bytes" in config.raw and (type(threshold) is not int or threshold < 1):
        raise WorkshopError("TX_STORAGE_BUDGET_INVALID", "tx_total_storage_budget_bytes must be a positive integer")
    roots = _storage_roots(config)
    first, second = _storage_scan(roots), _storage_scan(roots)
    stable = first["inventory_sha256"] == second["inventory_sha256"]
    issue_count = first["issue_count"] + second["issue_count"] + int(not stable)
    issues = (first["issues"] + second["issues"])[:100]
    if not stable:
        issues.insert(0, {"code": "INVENTORY_CHANGED", "detail": "the two metadata inventories differ"})
        issues = issues[:100]
    ws, state, tx = config.kairos_workspace, config.state_directory, config.transaction_directory
    classes = [
        ("state_object_bytes", state / "objects"), ("vault_unique_bytes", state / "tx-vault/objects"),
        ("vault_manifest_bytes", state / "tx-vault/manifests"), ("mirror_bytes", state / "mirrors"),
        ("reclaim_bytes", tx / ".reclaim"), ("tx_directory_bytes", tx),
        ("active_report_bytes", ws / "reports"), ("receipt_bytes", ws / ".kairos/receipts"),
        ("heartbeat_bytes", ws / ".kairos/heartbeats"), ("pending_bytes", state / "transaction-document-pending"),
        ("recycling_receipt_bytes", state / "tx-recycling"), ("backup_bytes", ws / "backups"),
        ("archive_bytes", ws / "archive"), ("state_other_bytes", state),
    ]
    # Deeper path ownership wins; explicit classes precede generic bindings at
    # equal depth. Every pathname is counted once even under overlapping roots.
    classes += [(name + "_bytes", path) for name, path, leaf in roots if not leaf]
    classes = [(name, Path(os.path.abspath(path))) for name, path in classes]
    classes.sort(key=lambda row: -len(row[1].parts))
    totals = {name: 0 for name, _ in classes}
    totals["sqlite_bytes"] = 0
    class_metrics = {name: dict(file_count=0, unique_file_logical_bytes=0, allocated_file_bytes=0)
                     for name in totals}
    db_paths = {path for _, path, leaf in roots if leaf}
    identities, methods = {}, set()
    logical, unique_logical, allocated, aliases = 0, 0, 0, 0
    cross_class_aliases = 0
    for name, row in sorted(second["files"].items()):
        path, sig = Path(name), row["signature"]
        owner = "sqlite_bytes" if path in db_paths else next(
            key for key, root in classes if path.is_relative_to(root))
        if owner == "tx_directory_bytes":
            parts = path.relative_to(tx).parts
            if len(parts) > 2 and parts[0].startswith("TXN_") and parts[1] == ".reclaim":
                owner = "reclaim_bytes"
        size = sig[3]
        totals[owner] += size
        class_metrics[owner]["file_count"] += 1
        logical += size
        identity = (sig[0], sig[1]) if sig[1] else (name,)
        facts = (size, sig[4], row["allocation"])
        if identity in identities:
            aliases += 1
            previous, previous_owner = identities[identity]
            cross_class_aliases += int(previous_owner != owner)
            if previous != facts:
                issue_count += 1
                if len(issues) < 100:
                    issues.append({"path": name, "code": "IDENTITY_CHANGED", "detail": "aliases disagree"})
        else:
            identities[identity] = (facts, owner)
            unique_logical += size
            class_metrics[owner]["unique_file_logical_bytes"] += size
            if row["allocation"] is not None:
                allocated += row["allocation"]
                class_metrics[owner]["allocated_file_bytes"] += row["allocation"]
        if row["method"]:
            methods.add(row["method"])
    complete = issue_count == 0
    for metrics in class_metrics.values():
        if not complete:
            metrics.update(unique_file_logical_bytes=None, allocated_file_bytes=None)
    totals["measured_total_bytes"] = logical if complete else None
    return {
        "schema": "werkfaden-tx-storage-audit/v2", "complete": complete, "stable": stable,
        "inventory_sha256": second["inventory_sha256"], "roots": second["roots"],
        "totals": totals, "class_metrics": class_metrics, "observed_logical_bytes": logical,
        "unique_file_logical_bytes": unique_logical if complete else None,
        "allocated_file_bytes": allocated if complete else None,
        "file_count": len(second["files"]), "unique_file_count": len(identities) if complete else None,
        "hardlink_aliases": aliases, "cross_class_hardlink_aliases": cross_class_aliases,
        "allocation_methods": sorted(methods), "issues": issues, "issue_count": issue_count,
        "issues_omitted": max(0, issue_count - len(issues)),
        "configured_budget_bytes": threshold,
        "over_budget": (logical > threshold if complete else None) if threshold is not None else None,
        "external_scope": "Only explicit storage_external_roots and existing configured roots; unbound output/temp locations remain unmeasured.",
        "scope": "Disjoint pathname classes; hardlinks deduplicated by device/file identity and unique bytes attributed to the first sorted pathname. Allocation is platform-reported file data, not exclusive volume blocks, filesystem metadata, alternate streams or content deduplication. Two matching metadata passes are not an atomic writer-locked snapshot. No reclaimed-byte or calibrated-budget claim.",
    }


def enforce_pool_limit(engine: Any) -> dict[str, Any]:
    """Independent pool and configured byte admission; maintenance remains allowed."""
    from .tx_recycling import require_budget
    result = require_budget(engine)
    if "tx_total_storage_budget_bytes" in engine.config.raw:
        space = storage_inventory(engine)
        if not space["complete"]:
            raise WorkshopError("TX_STORAGE_INVENTORY_INCOMPLETE",
                                "incomplete or changing storage evidence refuses new work; audit and recovery remain allowed",
                                details=space)
        if space["over_budget"]:
            raise WorkshopError(
                "TX_STORAGE_BUDGET_EXCEEDED",
                "total measured Workshop/KAIROS storage exceeds the configured admission budget; cleanup and recovery remain allowed",
                details=space,
            )
    return result


def assert_verified_snapshot(engine: Any, transaction_id: str) -> None:
    """Require exact recoverable bytes for the current verified Work candidate."""
    _checked_transaction_path(engine, transaction_id)
    root, state = engine._load_transaction(transaction_id)
    package = state.get("verified_work_package_sha256")
    if not isinstance(package, str) or not package:
        raise WorkshopError("TX_ARCHIVE_VERIFICATION_MISSING", "verified package hash is missing")
    base = vault_dir(engine) / "manifests"
    reject_link_components(base, label="archive manifest directory")
    found = False
    if base.is_dir():
        for path in sorted(base.glob(transaction_id + "-*.json")):
            reject_link_components(path, label="archive manifest")
            try:
                manifest_raw = path.read_bytes()
                info = json.loads(manifest_raw)
            except (OSError, ValueError):
                continue
            if (path.name != f"{transaction_id}-{sha256_bytes(manifest_raw)}.json"
                    or info.get("schema") != "werkfaden-transaction-vault/v1"
                    or info.get("transaction_id") != transaction_id):
                raise WorkshopError("TX_ARCHIVE_MANIFEST_CORRUPT", "candidate manifest identity or exact hash differs")
            if info.get("verified_work_package_sha256") != package:
                continue
            rows = info.get("files") or {}
            if not isinstance(rows, dict) or not rows:
                continue
            archived_work = {relative: entry for relative, entry in rows.items() if relative.startswith("work/")}
            if not archived_work:
                continue
            current_work = {path.relative_to(root).as_posix(): path for path in _safe_files(root / "work")}
            if set(current_work) != set(archived_work):
                continue
            if any(_sha256_file(current_work[relative]) != entry.get("sha256")
                   for relative, entry in archived_work.items()):
                continue
            for relative, entry in rows.items():
                blob = _object_path(vault_dir(engine), str(entry.get("sha256", "")))
                reject_link_components(blob, label="archive object")
                if not blob.is_file() or _sha256_file(blob) != entry.get("sha256"):
                    raise WorkshopError("TX_ARCHIVE_VERIFICATION_FAILED", "verified candidate's archival object is missing or corrupted")
            if "information_history" in info:
                information = read_information_history(engine, info["information_history"], verify_records=True)
                source_state = json.loads(_information_blob(engine, information["state_reference"]).read_bytes())
                if (information["transaction_id"] != transaction_id
                        or source_state.get("verified_work_package_sha256") != package):
                    raise WorkshopError("TX_INFORMATION_INVALID", "candidate information is not bound to its verified package")
            found = True
            break
    if not found:
        raise WorkshopError("TX_ARCHIVE_VERIFICATION_MISSING", "verified candidate has no retained immutable snapshot")


def rehydrate(engine: Any, transaction_id: str, manifest_path: Path, destination: Path) -> dict[str, Any]:
    """Restore a complete archived terminal TX into a NEW, empty directory."""
    _checked_transaction_path(engine, transaction_id)
    reject_link_components(manifest_path, label="restore manifest")
    reject_link_components(vault_dir(engine) / "manifests", label="archive manifest directory")
    manifest_path = manifest_path.resolve(strict=True)
    expected_dir = (vault_dir(engine) / "manifests").resolve()
    if manifest_path.parent != expected_dir:
        raise WorkshopError("TX_ARCHIVE_MANIFEST_INVALID", "archive manifest is outside the trusted vault")
    info = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (info.get("schema") != "werkfaden-transaction-vault/v1"
            or info.get("transaction_id") != transaction_id or info.get("complete") is not True
            or not isinstance(info.get("files"), dict) or not info["files"]):
        raise WorkshopError("TX_ARCHIVE_MANIFEST_INVALID", "manifest is not the complete requested transaction")
    reject_link_components(destination, label="restore destination")
    if destination.exists():
        raise WorkshopError("TX_ARCHIVE_DEST_EXISTS", "restore requires a new directory")
    destination.mkdir(parents=True, exist_ok=False)
    reject_link_components(destination, label="restore destination")
    written = 0
    try:
        for relative, entry in (info.get("files") or {}).items():
            relative_path = Path(relative)
            if relative_path.is_absolute() or relative_path.drive or not relative_path.parts or ".." in relative_path.parts:
                raise WorkshopError("TX_ARCHIVE_PATH_ESCAPE", "invalid path inside manifest")
            object_sha = str(entry["sha256"])
            blob = _object_path(vault_dir(engine), object_sha)
            reject_link_components(blob, label="restore archive object")
            if not blob.is_file() or _sha256_file(blob) != object_sha:
                raise WorkshopError("TX_ARCHIVE_OBJECT_CORRUPT", "restore source blob failed verification")
            output = destination / relative_path
            reject_link_components(output, label="restore output")
            output.parent.mkdir(parents=True, exist_ok=True)
            reject_link_components(output, label="restore output")
            with blob.open("rb") as src, output.open("xb") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            if _sha256_file(output) != object_sha:
                raise WorkshopError("TX_ARCHIVE_RESTORE_MISMATCH", "rehydrated bytes differ from archived source")
            written += 1
        return {"transaction_id": transaction_id, "restored_files": written, "destination": str(destination)}
    except Exception:
        # Only remove a still-ordinary partial tree; preserve it on uncertainty.
        reject_link_components(destination, label="partial restore")
        list(_safe_files(destination))
        shutil.rmtree(destination)
        raise
