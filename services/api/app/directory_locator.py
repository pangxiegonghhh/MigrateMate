from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

from export_executor import EXPORTS_ROOT, _target_category
from storage import directory_plan_summary, get_scan_session, list_files


def _tokens(value: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[A-Za-z0-9_.-]+|[\u4e00-\u9fff]{1,}", value) if token.strip()]


def _match_score(query: str, source_path: str, target_path: str) -> tuple[float, str]:
    query_lower = query.lower().strip()
    haystack = f"{source_path} {target_path}".lower()
    score = 0.0
    reasons = []
    if query_lower and query_lower in source_path.lower():
        score += 0.55
        reasons.append("原路径包含完整查询")
    if query_lower and query_lower in target_path.lower():
        score += 0.45
        reasons.append("目标路径包含完整查询")
    for token in _tokens(query):
        if token in PurePosixPath(source_path).name.lower():
            score += 0.18
            reasons.append(f"原文件名命中 {token}")
        elif token in source_path.lower():
            score += 0.1
            reasons.append(f"原路径命中 {token}")
        if token in target_path.lower():
            score += 0.12
            reasons.append(f"目标路径命中 {token}")
    return min(score, 1.0), "；".join(dict.fromkeys(reasons)) or "路径映射匹配"


def _safe_session_export_root(session_id: str) -> Path:
    safe_session = "".join(char if char.isalnum() or char in "-_" else "-" for char in session_id)
    return EXPORTS_ROOT / safe_session


def _manifest_items(session_id: str) -> list[dict]:
    manifest_path = _safe_session_export_root(session_id) / ".sandisk_ai" / "manifest.json"
    if not manifest_path.exists():
        return []
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    items = []
    for item in manifest.get("items", []):
        items.append(
            {
                "source_path": item.get("source_path", ""),
                "target_path": item.get("target_path", ""),
                "status": "exported",
                "source": "export_manifest",
                "confidence": 1.0,
                "reason": f"来自已导出的 manifest：{manifest_path.relative_to(EXPORTS_ROOT.parent).as_posix()}",
            }
        )
    return items


def _plan_items(session_id: str) -> list[dict]:
    plan = directory_plan_summary(session_id)
    if plan.get("status") != "completed":
        return []
    return [
        {
            "source_path": item.get("source_path", ""),
            "target_path": item.get("target_path", ""),
            "status": "planned",
            "source": "directory_plan",
            "confidence": item.get("confidence", 0.7),
            "reason": item.get("reason") or "来自已缓存的智能目录规划，不会再次调用模型。",
        }
        for item in plan.get("items", [])
    ]


def _fallback_items(session_id: str) -> list[dict]:
    items = []
    for file_item in list_files(session_id):
        category = _target_category(file_item)
        target_path = (PurePosixPath(category) / file_item["path"]).as_posix()
        items.append(
            {
                "source_path": file_item["path"],
                "target_path": target_path,
                "status": "estimated",
                "source": "fallback_rules",
                "confidence": 0.45,
                "reason": "没有已导出 manifest 或智能目录规划，按旧规则估算目标路径。",
            }
        )
    return items


def locate_directory_target(session_id: str | None, query: str | None, top_k: int = 10) -> dict:
    query = (query or "").strip()
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "query": query,
            "status": "not_started",
            "results": [],
            "error_code": "scan_required",
            "error_message": "请先完成扫描。",
        }

    source_name = "export_manifest"
    candidates = _manifest_items(session["session_id"])
    if not candidates:
        source_name = "directory_plan"
        candidates = _plan_items(session["session_id"])
    if not candidates:
        source_name = "fallback_rules"
        candidates = _fallback_items(session["session_id"])

    results = []
    for item in candidates:
        score, reason = _match_score(query, item["source_path"], item["target_path"])
        if score <= 0 and query:
            continue
        results.append(
            {
                **item,
                "score": round(score or float(item.get("confidence", 0.1)) * 0.2, 4),
                "match_reason": reason if score > 0 else item["reason"],
            }
        )
    results.sort(key=lambda item: (-item["score"], item["source_path"]))
    return {
        "session_id": session["session_id"],
        "query": query,
        "status": "completed",
        "source": source_name,
        "results": results[: max(1, min(top_k, 30))],
        "notes": ["重构后去向查询只读取已保存的 manifest、智能目录规划或旧规则估算，不调用 AI、不产生费用。"],
    }
