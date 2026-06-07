from __future__ import annotations

import csv
from datetime import datetime, timezone

from decision_engine import build_recommendations
from duplicate_detector import analyze_duplicates as run_duplicate_analysis
from export_executor import execute_export
from risk_detector import analyze_risks as run_risk_analysis
from scanner import DATASET_ROOT, scan_dataset, scan_files, scan_session as build_scan_session
from search_engine import build_search_index as run_search_index
from search_engine import search_results as run_search_results
from storage import duplicate_summary, get_scan_session, list_files, risk_summary, save_scan, storage_summary, version_summary
from storage import performance_summary as persisted_performance_summary
from storage import search_summary as persisted_search_summary
from text_extractor import extract_texts
from version_detector import analyze_versions as run_version_analysis


def health() -> dict:
    return {
        "service": "migration-smart-drive-api",
        "version": "0.15.0-day15",
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat(),
    }


def dataset_summary() -> dict:
    manifest_path = DATASET_ROOT / "manifest.csv"
    files_on_disk = sorted(
        path.relative_to(DATASET_ROOT).as_posix()
        for path in DATASET_ROOT.rglob("*")
        if path.is_file()
    )

    manifest_rows = []
    if manifest_path.exists():
        with manifest_path.open("r", encoding="utf-8", newline="") as handle:
            manifest_rows = list(csv.DictReader(handle))

    categories: dict[str, int] = {}
    scenarios: dict[str, int] = {}
    for row in manifest_rows:
        categories[row["category"]] = categories.get(row["category"], 0) + 1
        scenarios[row["scenario"]] = scenarios.get(row["scenario"], 0) + 1

    return {
        "dataset_root": str(DATASET_ROOT),
        "exists": DATASET_ROOT.exists(),
        "file_count": len(files_on_disk),
        "manifest_count": len(manifest_rows),
        "categories": categories,
        "scenarios": scenarios,
        "sample_files": files_on_disk[:12],
    }


def files() -> list[dict]:
    persisted_files = list_files()
    return persisted_files if persisted_files else scan_files()


def create_scan_session() -> dict:
    previous_items = list_files()
    scan = scan_dataset(previous_items)
    session = build_scan_session(scan["items"], scan["performance"])
    return save_scan(session, scan["items"], scan["errors"])


def scan_session(session_id: str | None = None) -> dict:
    persisted = get_scan_session(session_id)
    if persisted:
        return persisted
    return create_scan_session()


def persisted_files(session_id: str | None = None) -> list[dict]:
    saved_files = list_files(session_id)
    return saved_files if saved_files else scan_files()


def persistence_summary() -> dict:
    return storage_summary()


def performance_summary(session_id: str | None = None) -> dict:
    return persisted_performance_summary(session_id)


def prewarm_caches(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        session = create_scan_session()
    before = persisted_performance_summary(session["session_id"])
    warmed_text = extract_texts(session["session_id"])
    after = persisted_performance_summary(session["session_id"])
    return {
        "session_id": session["session_id"],
        "status": "completed",
        "prewarmed": {
            "text_cache": True,
            "search_index": after["search_index"]["status"] == "completed",
        },
        "before": {
            "cache_hits": before["cache"]["cache_hits"],
            "cache_records": before["cache"]["cache_records"],
        },
        "after": {
            "cache_hits": after["cache"]["cache_hits"],
            "cache_records": after["cache"]["cache_records"],
            "text_records": warmed_text["total"],
        },
        "notes": [
            "文本缓存会按 sha256 预热；重复内容二次抽取直接命中缓存。",
            "向量索引不在预热接口里强制构建，避免首次演示时自动下载模型。",
        ],
    }


def extract_document_texts(session_id: str | None = None) -> dict:
    return extract_texts(session_id)


def analyze_duplicates(session_id: str | None = None) -> dict:
    return run_duplicate_analysis(session_id)


def duplicates_summary(session_id: str | None = None) -> dict:
    return duplicate_summary(session_id)


def analyze_versions(session_id: str | None = None) -> dict:
    return run_version_analysis(session_id)


def versions_summary(session_id: str | None = None) -> dict:
    return version_summary(session_id)


def analyze_risks(session_id: str | None = None) -> dict:
    return run_risk_analysis(session_id)


def risks_summary(session_id: str | None = None) -> dict:
    return risk_summary(session_id)


def recommendations(session_id: str | None = None) -> dict:
    return build_recommendations(session_id)


def build_search_index(session_id: str | None = None) -> dict:
    return run_search_index(session_id)


def search_summary(session_id: str | None = None) -> dict:
    return persisted_search_summary(session_id)


def search_results(query: str, session_id: str | None = None, top_k: int = 5) -> dict:
    return run_search_results(query, session_id, top_k)


def export_plan(
    session_id: str | None = None,
    accepted_recommendation_ids: list[str] | None = None,
) -> dict:
    return execute_export(session_id, accepted_recommendation_ids)
