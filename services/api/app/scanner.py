from __future__ import annotations

import hashlib
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import re


DATASET_ROOT = Path(__file__).resolve().parents[3] / "data" / "demo_dataset_v1"
SESSION_ID = "scan-2026-05-25-day5-001"
SCAN_ROOTS = ("from_phone", "from_laptop", "mixed_duplicates", "sensitive_samples")
EXCLUDED_DIRS = {
    ".sandisk_ai",
    ".fseventsd",
    ".git",
    ".hg",
    ".svn",
    ".Spotlight-V100",
    ".TemporaryItems",
    ".Trashes",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "System Volume Information",
    "$RECYCLE.BIN",
}
EXCLUDED_DIR_SUFFIXES = (".dist-info", ".egg-info")
EXCLUDED_FILE_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}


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


def _slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-").lower()
    return slug or "device"


def _session_id_for_root(root: Path) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"scan-{timestamp}-{_slug(root.name)}"


def _can_reuse_fingerprint(previous: dict | None, stat: object, mtime: str) -> bool:
    return bool(
        previous
        and previous.get("sha256")
        and previous.get("size_bytes") == stat.st_size
        and previous.get("mtime") == mtime
    )


def _iter_roots(dataset_root: Path, source_mode: str) -> list[tuple[str, Path]]:
    if source_mode == "demo":
        return [(root_name, dataset_root / root_name) for root_name in SCAN_ROOTS]
    return [(dataset_root.name or "selected_root", dataset_root)]


def _should_skip(path: Path, root: Path) -> bool:
    try:
        relative_parts = path.relative_to(root).parts
    except ValueError:
        return True
    return any(
        part in EXCLUDED_DIRS
        or part.startswith("._")
        or part.endswith(EXCLUDED_DIR_SUFFIXES)
        or part in EXCLUDED_FILE_NAMES
        for part in relative_parts
    )


def _is_excluded_dir(name: str) -> bool:
    return name in EXCLUDED_DIRS or name.startswith("._") or name.endswith(EXCLUDED_DIR_SUFFIXES)


def _iter_scan_files(root: Path, dataset_root: Path) -> list[Path]:
    files: list[Path] = []
    for current_root, dir_names, file_names in os.walk(root):
        dir_names[:] = sorted(name for name in dir_names if not _is_excluded_dir(name))
        current_path = Path(current_root)
        for file_name in sorted(file_names):
            path = current_path / file_name
            if _should_skip(path, dataset_root):
                continue
            files.append(path)
    return files


def scan_dataset(
    previous_items: list[dict] | None = None,
    dataset_root: Path | str | None = None,
    source_mode: str = "demo",
) -> dict:
    dataset_root = Path(dataset_root or DATASET_ROOT).expanduser().resolve()
    items: list[dict] = []
    errors: list[dict] = []
    previous = _previous_by_path(previous_items)
    seen_paths: set[str] = set()
    started = time.perf_counter()
    reused = 0
    new_files = 0
    changed_files = 0

    for root_name, root in _iter_roots(dataset_root, source_mode):
        if not root.exists():
            continue
        for path in _iter_scan_files(root, dataset_root):
            try:
                if not path.is_file():
                    continue
                stat = path.stat()
                relative_path = path.relative_to(dataset_root).as_posix()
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
                        if path.exists() and source_mode == "demo"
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


def scan_session(
    items: list[dict] | None = None,
    performance: dict | None = None,
    dataset_root: Path | str | None = None,
    source_mode: str = "demo",
    device_id: str | None = None,
) -> dict:
    dataset_root = Path(dataset_root or DATASET_ROOT).expanduser().resolve()
    items = items or scan_files()
    session_id = SESSION_ID if source_mode == "demo" else _session_id_for_root(dataset_root)
    return {
        "session_id": session_id,
        "status": "completed",
        "scanner_version": "day16-source-aware-scan",
        "dataset_root": str(dataset_root),
        "source_mode": source_mode,
        "device_id": device_id,
        "source_roots": [str(root) for _name, root in _iter_roots(dataset_root, source_mode)],
        "started_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "stats": scan_stats(items, performance),
    }
