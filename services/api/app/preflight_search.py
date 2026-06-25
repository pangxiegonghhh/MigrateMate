from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from scanner import _is_excluded_dir


MAX_RESULTS = 30
MAX_SCANNED_FILES = 20000


def _tokens(value: str) -> list[str]:
    return [token.lower() for token in re.findall(r"[A-Za-z0-9_.-]+|[\u4e00-\u9fff]{1,}", value) if token.strip()]


def _score(query: str, relative_path: str, name: str, extension: str) -> tuple[float, list[str]]:
    query_lower = query.lower().strip()
    haystack = f"{relative_path} {name} {extension}".lower()
    reasons = []
    score = 0.0
    if query_lower and query_lower in name.lower():
        score += 0.72
        reasons.append("文件名包含完整查询")
    if query_lower and query_lower in relative_path.lower():
        score += 0.42
        reasons.append("路径包含完整查询")
    for token in _tokens(query):
        if token in name.lower():
            score += 0.16
            reasons.append(f"文件名命中 {token}")
        elif token in haystack:
            score += 0.08
            reasons.append(f"路径命中 {token}")
        if token.startswith(".") and extension == token:
            score += 0.25
            reasons.append(f"扩展名匹配 {token}")
        elif extension and token.lstrip(".") == extension.lstrip("."):
            score += 0.2
            reasons.append(f"扩展名匹配 {extension}")
    return min(score, 1.0), reasons


def preflight_search(root_path: str | None, query: str | None, top_k: int = 10) -> dict:
    query = (query or "").strip()
    if not root_path:
        return {
            "status": "root_required",
            "query": query,
            "root_path": "",
            "results": [],
            "error_code": "root_required",
            "error_message": "请先选择 U 盘或输入要搜索的目录。",
        }
    root = Path(root_path).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return {
            "status": "not_found",
            "query": query,
            "root_path": str(root),
            "results": [],
            "error_code": "root_not_found",
            "error_message": "搜索目录不存在或不是文件夹。",
        }
    results = []
    scanned = 0
    for current_root, dir_names, file_names in os.walk(root):
        dir_names[:] = sorted(name for name in dir_names if not _is_excluded_dir(name))
        current_path = Path(current_root)
        for file_name in sorted(file_names):
            if file_name.startswith("._") or file_name in {".DS_Store", "Thumbs.db", "desktop.ini"}:
                continue
            path = current_path / file_name
            if not path.is_file():
                continue
            scanned += 1
            if scanned > MAX_SCANNED_FILES:
                break
            relative_path = path.relative_to(root).as_posix()
            extension = path.suffix.lower()
            score, reasons = _score(query, relative_path, file_name, extension)
            if score <= 0:
                continue
            try:
                stat = path.stat()
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
                size_bytes = stat.st_size
            except OSError:
                mtime = ""
                size_bytes = 0
            results.append(
                {
                    "path": relative_path,
                    "name": file_name,
                    "extension": extension,
                    "size_bytes": size_bytes,
                    "mtime": mtime,
                    "score": round(score, 4),
                    "reason": "；".join(dict.fromkeys(reasons)) or "轻量路径匹配",
                    "source": "preflight_metadata",
                }
            )
        if scanned > MAX_SCANNED_FILES:
            break
    results.sort(key=lambda item: (-item["score"], item["path"]))
    return {
        "status": "completed",
        "query": query,
        "root_path": str(root),
        "scanned_file_count": min(scanned, MAX_SCANNED_FILES),
        "truncated": scanned > MAX_SCANNED_FILES,
        "results": results[: max(1, min(top_k, MAX_RESULTS))],
        "notes": ["扫描前快速定位只读取文件名、路径、扩展名、大小和修改时间；不抽正文、不建索引、不调用 AI。"],
    }
