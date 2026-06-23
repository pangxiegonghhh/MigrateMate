from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from decision_engine import build_recommendations
from storage import duplicate_summary, get_scan_session, list_files, version_summary


EXPORTS_ROOT = Path(__file__).resolve().parents[3] / "data" / "exports"
EXPORT_SCHEMA_VERSION = "day13-export-manifest-v1"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_export_root(session_id: str) -> Path:
    safe_session = "".join(char if char.isalnum() or char in "-_" else "-" for char in session_id)
    export_root = EXPORTS_ROOT / safe_session
    resolved_exports = EXPORTS_ROOT.resolve()
    resolved_export = export_root.resolve()
    if resolved_exports not in resolved_export.parents and resolved_export != resolved_exports:
        raise ValueError("export root escaped data/exports")
    return export_root


def _safe_writeback_root(session: dict, export_target_path: str | None = None) -> Path:
    source_root = Path(session["dataset_root"]).resolve()
    target = Path(export_target_path).expanduser() if export_target_path else source_root / "MigrateMate"
    target = target.resolve()
    if target == source_root:
        raise ValueError("writeback target must be a subdirectory of the device root")
    if source_root not in target.parents:
        raise ValueError("writeback target must stay inside the selected device root")
    return target


def _target_category(item: dict) -> str:
    path = item["path"]
    extension = item["extension"]
    if item["risk_level"] == "high":
        return "隐私区/待确认/高风险"
    if item["risk_level"] == "medium" or path.startswith("sensitive_samples/"):
        return "隐私区/待确认/个人信息"
    if "/Study/" in path or "课程" in path or "学习" in path:
        return "学习资料"
    if "/Apply/" in path or "报名" in path or "简历" in path or "比赛" in path:
        return "比赛报名"
    if extension in {".svg", ".png", ".jpg", ".jpeg", ".webp", ".heic"}:
        return "照片精选"
    if "/Project/" in path:
        return "项目资料"
    return "其他资料"


def _copy_file(source_root: Path, export_root: Path, item: dict, relative_target: str) -> dict:
    source = source_root / item["path"]
    target = export_root / relative_target
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return {
        "file_id": item["file_id"],
        "sha256": item["sha256"],
        "source_path": item["path"],
        "target_path": relative_target,
        "size_bytes": item["size_bytes"],
        "risk_level": item["risk_level"],
    }


def _accepted_ids(session_id: str, accepted_recommendation_ids: list[str] | None) -> set[str]:
    recommendations = build_recommendations(session_id)["recommendations"]
    if accepted_recommendation_ids is None:
        return {item["id"] for item in recommendations}
    return set(accepted_recommendation_ids)


def _duplicate_skip_paths(session_id: str, accepted: set[str]) -> tuple[set[str], list[dict]]:
    if "rec-duplicate-exact" not in accepted:
        return set(), []
    skip_paths = set()
    skipped = []
    for group in duplicate_summary(session_id)["groups"]:
        if group["group_type"] != "exact_sha256":
            continue
        representative = next(
            (item["path"] for item in group["items"] if item["role"] == "representative"),
            group["representative_path"],
        )
        for item in group["items"]:
            if item["path"] == representative:
                continue
            skip_paths.add(item["path"])
            skipped.append(
                {
                    "source_path": item["path"],
                    "action": "skip_exact_duplicate",
                    "reason": f"与 {representative} sha256 完全一致，已按建议清理重复。",
                }
            )
    return skip_paths, skipped


def _version_actions(session_id: str, accepted: set[str]) -> tuple[set[str], dict[str, str]]:
    old_version_paths = set()
    recommended_by_path = {}
    groups = version_summary(session_id)["groups"]
    for index, group in enumerate(groups[:4], start=1):
        if f"rec-version-{index:03d}" not in accepted:
            continue
        recommended_by_path[group["recommended_path"]] = group["group_id"]
        for item in group["items"]:
            if item["path"] != group["recommended_path"]:
                old_version_paths.add(item["path"])
    return old_version_paths, recommended_by_path


def _near_review_paths(session_id: str, accepted: set[str]) -> set[str]:
    if "rec-duplicate-near-image" not in accepted:
        return set()
    review_paths = set()
    for group in duplicate_summary(session_id)["groups"]:
        if group["group_type"] == "near_image":
            review_paths.update(item["path"] for item in group["items"])
    return review_paths


def _write_markdown(export_root: Path, manifest: dict) -> str:
    relative_path = "迁移清单.md"
    lines = [
        "# 迁移清单",
        "",
        f"- session: `{manifest['session_id']}`",
        f"- created_at: `{manifest['created_at']}`",
        f"- copied files: {manifest['copied_file_count']}",
        f"- skipped files: {manifest['skipped_file_count']}",
        "",
        "## 已复制文件",
        "",
        "| 来源 | 目标 | 风险 |",
        "|---|---|---|",
    ]
    for item in manifest["items"]:
        lines.append(f"| `{item['source_path']}` | `{item['target_path']}` | {item['risk_level']} |")
    lines.extend(["", "## 未复制/待处理文件", "", "| 来源 | 动作 | 原因 |", "|---|---|---|"])
    for item in manifest["skipped_items"]:
        lines.append(f"| `{item['source_path']}` | {item['action']} | {item['reason']} |")
    (export_root / relative_path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return relative_path


def _write_manifest(export_root: Path, manifest: dict) -> str:
    relative_path = ".sandisk_ai/manifest.json"
    path = export_root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return relative_path


def execute_export(
    session_id: str | None = None,
    accepted_recommendation_ids: list[str] | None = None,
    export_mode: str = "local_preview",
    export_target_path: str | None = None,
) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "status": "not_started",
            "session_id": None,
            "error_code": "missing_session",
            "error_message": "Run scan before export.",
        }

    accepted = _accepted_ids(session["session_id"], accepted_recommendation_ids)
    if accepted_recommendation_ids == []:
        return {
            "status": "waiting_for_confirmation",
            "session_id": session["session_id"],
            "export_root": str(_safe_export_root(session["session_id"])),
            "copied_file_count": 0,
            "skipped_file_count": 0,
            "accepted_recommendation_ids": [],
            "tree": [],
        }

    source_root = Path(session["dataset_root"]).resolve()
    if export_mode not in {"local_preview", "writeback"}:
        export_mode = "local_preview"
    export_root = (
        _safe_writeback_root(session, export_target_path)
        if export_mode == "writeback"
        else _safe_export_root(session["session_id"])
    )
    if export_root.exists():
        shutil.rmtree(export_root)
    for folder in [
        "学习资料",
        "比赛报名",
        "隐私区/待确认/高风险",
        "隐私区/待确认/个人信息",
        "照片精选/待复核近重",
        "项目资料",
        "其他资料",
        "待清理/旧版备份",
        ".sandisk_ai",
    ]:
        (export_root / folder).mkdir(parents=True, exist_ok=True)

    duplicate_skip_paths, skipped_items = _duplicate_skip_paths(session["session_id"], accepted)
    old_version_paths, _recommended_by_path = _version_actions(session["session_id"], accepted)
    near_review_paths = _near_review_paths(session["session_id"], accepted)
    items = []

    for item in list_files(session["session_id"]):
        source_path = item["path"]
        if source_path in duplicate_skip_paths:
            continue
        if source_path in old_version_paths:
            target = PurePosixPath("待清理/旧版备份") / source_path
            copied = _copy_file(source_root, export_root, item, target.as_posix())
            copied["action"] = "copy_old_version_to_backup"
            items.append(copied)
            continue
        if source_path in near_review_paths:
            target = PurePosixPath("照片精选/待复核近重") / source_path
            copied = _copy_file(source_root, export_root, item, target.as_posix())
            copied["action"] = "copy_near_duplicate_for_review"
            items.append(copied)
            continue

        category = _target_category(item)
        target = PurePosixPath(category) / source_path
        copied = _copy_file(source_root, export_root, item, target.as_posix())
        copied["action"] = "copy_to_rebuilt_tree"
        items.append(copied)

    manifest = {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "app_name": "MigrateMate",
        "created_by": "local-ai",
        "session_id": session["session_id"],
        "created_at": _now_iso(),
        "dataset_root": session["dataset_root"],
        "device_root": session["dataset_root"] if session.get("source_mode") in {"device", "path"} else None,
        "source_mode": session.get("source_mode", "demo"),
        "export_mode": export_mode,
        "accepted_recommendation_ids": sorted(accepted),
        "copied_file_count": len(items),
        "skipped_file_count": len(skipped_items),
        "items": items,
        "skipped_items": skipped_items,
    }
    manifest_path = _write_manifest(export_root, manifest)
    migration_list_path = _write_markdown(export_root, manifest)
    tree = sorted(
        path.relative_to(export_root).as_posix() + ("/" if path.is_dir() else "")
        for path in export_root.rglob("*")
    )
    return {
        "status": "completed",
        "session_id": session["session_id"],
        "export_root": str(export_root),
        "export_mode": export_mode,
        "manifest_path": manifest_path,
        "migration_list_path": migration_list_path,
        "copied_file_count": len(items),
        "skipped_file_count": len(skipped_items),
        "accepted_recommendation_ids": sorted(accepted),
        "tree": tree,
        "sample_items": items[:8],
        "skipped_items": skipped_items[:8],
    }
