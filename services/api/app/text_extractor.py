from __future__ import annotations

import re
from pathlib import Path

from storage import (
    get_scan_session,
    get_text_cache,
    list_files,
    save_text_cache,
    save_text_results,
    text_summary,
)


TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".env", ".svg", ".pdf", ".docx"}
UNSUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".heic", ".webp"}


def _normalize_text(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _read_text(root: str, path: str) -> str:
    absolute = Path(root) / path
    raw = absolute.read_bytes()
    return raw.decode("utf-8", errors="ignore")


def _result_for_file(item: dict, dataset_root: str) -> dict:
    extension = item["extension"]
    base = {
        "file_id": item["file_id"],
        "path": item["path"],
        "sha256": item["sha256"],
    }

    cached = get_text_cache(item["sha256"])
    if cached and cached["text_status"] not in {"unsupported", "failed"}:
        return {
            **base,
            "text_status": "cached",
            "extractor": f"cache:{cached['extractor']}",
            "char_count": cached["char_count"],
            "text_content": cached["text_content"],
            "snippet": cached["snippet"],
            "error_code": cached["error_code"],
            "error_message": cached["error_message"],
        }

    if extension in UNSUPPORTED_EXTENSIONS:
        return {
            **base,
            "text_status": "unsupported",
            "extractor": "day6-placeholder-ocr",
            "char_count": 0,
            "text_content": "",
            "snippet": "",
            "error_code": "unsupported_binary_image",
            "error_message": "图片 OCR 留给 PaddleOCR 接入阶段；当前只登记状态。",
        }

    if extension not in TEXT_EXTENSIONS:
        return {
            **base,
            "text_status": "unsupported",
            "extractor": "day6-text-fixture",
            "char_count": 0,
            "text_content": "",
            "snippet": "",
            "error_code": "unsupported_extension",
            "error_message": f"暂不支持 {extension or '[no extension]'} 文本抽取。",
        }

    try:
        text = _normalize_text(_read_text(dataset_root, item["path"]))
    except OSError as exc:
        return {
            **base,
            "text_status": "failed",
            "extractor": "day6-text-fixture",
            "char_count": 0,
            "text_content": "",
            "snippet": "",
            "error_code": "read_failed",
            "error_message": str(exc),
        }

    return {
        **base,
        "text_status": "extracted" if text else "empty",
        "extractor": "day6-text-fixture",
        "char_count": len(text),
        "text_content": text,
        "snippet": text[:160],
        "error_code": None,
        "error_message": None,
    }


def extract_texts(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return text_summary(None)

    items = list_files(session["session_id"])
    results = []
    for item in items:
        result = _result_for_file(item, session["dataset_root"])
        if result["text_status"] in {"extracted", "empty"}:
            save_text_cache(item["sha256"], result)
        results.append(result)
    return save_text_results(session["session_id"], results)
