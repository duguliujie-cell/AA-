#!/usr/bin/env python3
"""v3 状态账本：迁移、原子写入、快照和回滚。"""

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


CURRENT_VERSION = "3.0"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def read_state(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_write_json(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def migrate_to_v3(state: dict) -> dict:
    state = json.loads(json.dumps(state, ensure_ascii=False))
    meta = state.setdefault("_meta", {})
    if not isinstance(meta, dict):
        raise ValueError("_meta 必须是对象")

    version = meta.get("schema_version")
    if version == CURRENT_VERSION:
        state.setdefault("world", {"locations": [], "items": [], "factions": [], "rules": [], "relationships": []})
        state.setdefault("evidence", [])
        state.setdefault("ledger", [])
        return state
    if version not in (None, "2.x", "2.0", "2.1"):
        raise ValueError(f"_meta.schema_version 不受支持: {version}")

    meta["schema_version"] = CURRENT_VERSION
    meta["revision"] = int(meta.get("revision", 0)) + 1
    meta["migrated_at"] = utc_now()
    meta.setdefault("previous_schema_version", "2.x")
    state.setdefault("world", {"locations": [], "items": [], "factions": [], "rules": [], "relationships": []})
    state.setdefault("evidence", [])
    state.setdefault("ledger", [])
    state.setdefault("chapter_log", [])
    return state


def snapshot_directory(state_path: Path) -> Path:
    return state_path.parent / ".versions"


def snapshot(state_path: Path, reason: str = "manual") -> dict:
    state = read_state(state_path)
    directory = snapshot_directory(state_path)
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(
        json.dumps(state, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snapshot_id = f"{timestamp}-{digest}"
    snapshot_path = directory / f"{snapshot_id}.json"
    atomic_write_json(snapshot_path, state)

    index_path = directory / "index.json"
    index = {"snapshots": []}
    if index_path.exists():
        index = json.loads(index_path.read_text(encoding="utf-8"))
    entry = {
        "id": snapshot_id,
        "created_at": utc_now(),
        "reason": reason,
        "sha256": hashlib.sha256(snapshot_path.read_bytes()).hexdigest(),
        "file": snapshot_path.name,
    }
    index.setdefault("snapshots", [])
    index["snapshots"].append(entry)
    atomic_write_json(index_path, index)
    return entry


def list_snapshots(state_path: Path) -> list[dict]:
    index_path = snapshot_directory(state_path) / "index.json"
    if not index_path.exists():
        return []
    index = json.loads(index_path.read_text(encoding="utf-8"))
    return list(reversed(index.get("snapshots", [])))


def rollback(state_path: Path, snapshot_id: str) -> dict:
    directory = snapshot_directory(state_path)
    index_path = directory / "index.json"
    if not index_path.exists():
        raise ValueError("没有可回滚的快照")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    entry = next((item for item in index.get("snapshots", []) if item["id"] == snapshot_id), None)
    if entry is None:
        raise ValueError(f"找不到快照: {snapshot_id}")
    snapshot_path = directory / entry["file"]
    if not snapshot_path.exists():
        raise ValueError(f"快照文件缺失: {snapshot_path}")
    actual = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
    if actual != entry["sha256"]:
        raise ValueError("快照校验失败，文件可能被修改")
    state = read_state(snapshot_path)
    atomic_write_json(state_path, state)
    return entry


def state_diff(before: dict, after: dict) -> list[str]:
    paths = []

    def walk(a, b, prefix=""):
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b)):
                child = f"{prefix}.{key}" if prefix else key
                if key not in a:
                    paths.append(f"+ {child}")
                elif key not in b:
                    paths.append(f"- {child}")
                else:
                    walk(a[key], b[key], child)
        elif isinstance(a, list) and isinstance(b, list):
            if a != b:
                paths.append(f"~ {prefix} (数组已变化)")
        elif a != b:
            paths.append(f"~ {prefix}: {a!r} -> {b!r}")

    walk(before, after)
    return paths
