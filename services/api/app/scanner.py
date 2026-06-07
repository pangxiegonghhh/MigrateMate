from __future__ import annotations

import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path


DATASET_ROOT = Path(__file__).resolve().parents[3] / "data" / "demo_dataset_v1"
SESSION_ID = "scan-2026-05-25-day5-001"
SCAN_ROOTS = ("from_phone", "from_laptop", "mixed_duplicates", "sensitive_samples")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iso_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def _previous_by_path(previous_items: list[dict] | None) -> dict[str, dict]:
    return {item["path"]: item for item in previous_items or []}


def _can_reuse_fingerprint(previous: dict | None, stat: object, mtime: str) -> bool:
    return bool(
        previous
        and previous.get("sha256")
        and previous.get("size_bytes") == stat.st_size
        and previous.get("mtime") == mtime
    )


def scan_dataset(previous_items: list[dict] | None = None) -> dict:
    items: list[dict] = []
    errors: list[dict] = []
    previous = _previous_by_path(previous_items)
    seen_paths: set[str] = set()
    started = time.perf_counter()
    reused = 0
    new_files = 0
    changed_files = 0

    for root_name in SCAN_ROOTS:
        root = DATASET_ROOT / root_name
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            try:
                if not path.is_file():
                    continue
                stat = path.stat()
                relative_path = path.relative_to(DATASET_ROOT).as_posix()
                mtime = _iso_timestamp(stat.st_mtime)
                previous_item = previous.get(relative_path)
                if _can_reuse_fingerprint(previous_item, stat, mtime):
                    digest = previous_item["sha256"]
                    scan_status = "reused"
                    reused += 1
                else:
                    digest = _sha256(path)
                    scan_status = "changed" if previous_item else "new"
                    if previous_item:
                        changed_files += 1
                    else:
                        new_files += 1
            except OSError as exc:
                errors.append(
                    {
                        "path": path.relative_to(DATASET_ROOT).as_posix()
                        if path.exists()
                        else str(path),
                        "error_code": "scan_read_failed",
                        "error_message": str(exc),
                    }
                )
                continue

            seen_paths.add(relative_path)
            items.append(
                {
                    "file_id": f"sha256:{digest}",
                    "sha256": digest,
                    "path": relative_path,
                    "name": path.name,
                    "extension": path.suffix.lower(),
                    "size_bytes": stat.st_size,
                    "mtime": mtime,
                    "source_root": root_name,
                    "text_status": "not_started",
                    "risk_level": "unknown",
                    "scan_status": scan_status,
                }
            )

    removed_files = len(set(previous) - seen_paths)
    return {
        "items": items,
        "errors": errors,
        "performance": {
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            "new_files": new_files,
            "changed_files": changed_files,
            "reused_fingerprints": reused,
            "removed_files": removed_files,
            "scan_error_count": len(errors),
        },
    }


def scan_files(previous_items: list[dict] | None = None) -> list[dict]:
    return scan_dataset(previous_items)["items"]


def scan_stats(items: list[dict], performance: dict | None = None) -> dict:
    extensions: dict[str, int] = {}
    source_roots: dict[str, int] = {}
    total_bytes = 0

    for item in items:
        extension = item["extension"] or "[no extension]"
        extensions[extension] = extensions.get(extension, 0) + 1
        source_root = item["source_root"]
        source_roots[source_root] = source_roots.get(source_root, 0) + 1
        total_bytes += item["size_bytes"]

    return {
        "file_count": len(items),
        "fingerprinted_files": len(items),
        "total_bytes": total_bytes,
        "extension_counts": extensions,
        "source_root_counts": source_roots,
        "performance": performance
        or {
            "elapsed_ms": 0,
            "new_files": len(items),
            "changed_files": 0,
            "reused_fingerprints": 0,
            "removed_files": 0,
            "scan_error_count": 0,
        },
    }


def scan_session(items: list[dict] | None = None, performance: dict | None = None) -> dict:
    items = items or scan_files()
    return {
        "session_id": SESSION_ID,
        "status": "completed",
        "scanner_version": "day15-incremental-scan",
        "dataset_root": str(DATASET_ROOT),
        "source_roots": [f"data/demo_dataset_v1/{root}" for root in SCAN_ROOTS],
        "started_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "stats": scan_stats(items, performance),
    }
