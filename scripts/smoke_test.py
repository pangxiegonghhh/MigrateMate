from __future__ import annotations

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "app"))

from mock_data import (
    analyze_duplicates,
    analyze_risks,
    analyze_versions,
    build_search_index,
    create_scan_session,
    dataset_summary,
    duplicates_summary,
    extract_document_texts,
    export_plan,
    health,
    performance_summary,
    persistence_summary,
    persisted_files,
    prewarm_caches,
    recommendations,
    risks_summary,
    search_results,
    search_summary,
    versions_summary,
)


def main() -> None:
    assert health()["status"] == "ok"
    session = create_scan_session()
    assert session["session_id"]
    assert session["storage"]["persisted"]
    assert session["stats"]["file_count"] >= 20
    assert session["stats"]["fingerprinted_files"] == session["stats"]["file_count"]
    assert "performance" in session["stats"]
    second_scan = create_scan_session()
    assert second_scan["stats"]["performance"]["reused_fingerprints"] >= 20
    assert second_scan["stats"]["performance"]["scan_error_count"] == 0
    session = second_scan
    initial_recommendations = recommendations(session["session_id"])
    assert initial_recommendations["summary"]["total"] >= 1
    assert any(item["type"] == "rebuild_tree" for item in initial_recommendations["recommendations"])
    dataset = dataset_summary()
    assert dataset["exists"]
    assert dataset["file_count"] >= 20
    assert dataset["manifest_count"] >= 20
    scanned_files = persisted_files(session["session_id"])
    assert len(scanned_files) >= 20
    assert any(item["sha256"] for item in scanned_files)
    assert any(item["scan_status"] == "reused" for item in scanned_files)
    summary = persistence_summary()
    assert summary["session_count"] >= 1
    assert summary["file_item_count"] >= 20
    assert summary["latest_session"]["session_id"] == session["session_id"]
    perf = performance_summary(session["session_id"])
    assert perf["incremental_scan"]["reused_fingerprints"] >= 20
    assert perf["exceptions"]["scan_errors"] == 0
    prewarm = prewarm_caches(session["session_id"])
    assert prewarm["status"] == "completed"
    assert prewarm["after"]["cache_records"] >= 20
    text_summary = extract_document_texts(session["session_id"])
    assert text_summary["status_counts"].get("extracted", 0) + text_summary["status_counts"].get("cached", 0) >= 20
    assert text_summary["status_counts"]["unsupported"] >= 1
    second_text_summary = extract_document_texts(session["session_id"])
    assert second_text_summary["status_counts"].get("cached", 0) >= 20
    assert second_text_summary["status_counts"]["unsupported"] >= 1
    assert second_text_summary["cache"]["cache_records"] >= 20
    initial_version_summary = versions_summary(session["session_id"])
    assert initial_version_summary["status"] == "not_started"
    duplicate_summary = analyze_duplicates(session["session_id"])
    assert duplicate_summary["status"] == "completed"
    assert duplicate_summary["exact_duplicates"]["group_count"] >= 2
    assert duplicate_summary["near_images"]["group_count"] >= 2
    assert duplicate_summary["unsupported_image_count"] >= 1
    persisted_duplicate_summary = duplicates_summary(session["session_id"])
    groups = persisted_duplicate_summary["groups"]
    assert any(
        len(group["items"]) == 3
        and {item["path"] for item in group["items"]}
        == {
            "from_phone/Download/课程通知.pdf",
            "from_laptop/Study/课程通知-电脑备份.pdf",
            "mixed_duplicates/课程通知-copy.pdf",
        }
        for group in groups
    )
    assert any(
        len(group["items"]) == 2
        and {item["path"] for item in group["items"]}
        == {
            "from_laptop/Apply/resume-final.pdf",
            "mixed_duplicates/resume-final-copy.pdf",
        }
        for group in groups
    )
    assert any(
        group["group_type"] == "near_image"
        and {
            "from_phone/Screenshots/Screenshot_2026-05-18_报名页面.svg",
            "from_phone/Screenshots/Screenshot_2026-05-18_报名页面_copy.svg",
        }.issubset({item["path"] for item in group["items"]})
        for group in groups
    )
    assert any(
        group["group_type"] == "near_image"
        and {
            "from_phone/DCIM/campus_activity_001.svg",
            "from_phone/DCIM/campus_activity_002_near.svg",
        }.issubset({item["path"] for item in group["items"]})
        for group in groups
    )
    version_summary = analyze_versions(session["session_id"])
    assert version_summary["status"] == "completed"
    persisted_version_summary = versions_summary(session["session_id"])
    version_groups = persisted_version_summary["groups"]
    assert any(
        {
            "from_laptop/Apply/resume-final.pdf",
            "from_laptop/Apply/resume-final-v2.pdf",
            "from_laptop/Apply/简历-最终版2.pdf",
        }.issubset({item["path"] for item in group["items"]})
        and group["recommended_path"] == "from_laptop/Apply/resume-final-v2.pdf"
        for group in version_groups
    )
    assert any(
        {
            "from_laptop/Apply/报名表-张三-草稿.docx",
            "from_laptop/Apply/报名表-张三-提交版.pdf",
        }.issubset({item["path"] for item in group["items"]})
        and group["recommended_path"] == "from_laptop/Apply/报名表-张三-提交版.pdf"
        for group in version_groups
    )
    search_index = build_search_index(session["session_id"])
    if search_index["status"] == "dependency_missing":
        missing_search = search_results("最新版简历", session["session_id"])
        assert missing_search["status"] == "dependency_missing"
        assert missing_search["results"] == []
    else:
        assert search_index["status"] == "completed"
        assert search_index["chunk_count"] > 0
        assert search_summary(session["session_id"])["status"] == "completed"
        latest_resume = search_results("找最新版简历", session["session_id"])
        assert latest_resume["status"] == "completed"
        assert latest_resume["results"][0]["path"] == "from_laptop/Apply/resume-final-v2.pdf"
        contest_pdf = search_results("找报名比赛用的 PDF", session["session_id"], top_k=5)
        assert {
            "from_phone/Download/京东闪迪AI移动存储比赛通知.pdf",
            "from_laptop/Apply/报名表-张三-提交版.pdf",
        } & {item["path"] for item in contest_pdf["results"]}
        ml_notes = search_results("找机器学习特征工程资料", session["session_id"], top_k=5)
        assert any(
            item["path"] == "from_laptop/Study/机器学习-第03讲-特征工程.md"
            for item in ml_notes["results"]
        )
        embedded_notes = search_results("找嵌入式复习清单", session["session_id"], top_k=5)
        assert any(
            item["path"] == "from_laptop/Study/嵌入式系统-课程复习清单.md"
            for item in embedded_notes["results"]
        )
    risk_summary = analyze_risks(session["session_id"])
    assert risk_summary["status"] == "completed"
    assert risk_summary["risk_file_count"] >= 5
    risk_paths = {finding["path"] for finding in risk_summary["findings"]}
    assert {
        "sensitive_samples/synthetic-id-card.txt",
        "sensitive_samples/synthetic-transcript.txt",
        "sensitive_samples/fake-contact-list.csv",
        "sensitive_samples/fake-token-note.txt",
        "from_laptop/Project/fake-env-sample.env",
    }.issubset(risk_paths)
    assert any(finding["risk_level"] == "high" for finding in risk_summary["findings"])
    assert any(finding["risk_level"] == "medium" for finding in risk_summary["findings"])
    assert risk_summary["detectors"]["presidio"]["status"] in {"available", "unavailable"}
    assert risk_summary["detectors"]["gitleaks"]["status"] in {"available", "unavailable"}
    persisted_risk_summary = risks_summary(session["session_id"])
    assert persisted_risk_summary["finding_count"] == risk_summary["finding_count"]
    risk_files = persisted_files(session["session_id"])
    risk_by_path = {item["path"]: item["risk_level"] for item in risk_files}
    assert risk_by_path["sensitive_samples/fake-token-note.txt"] == "high"
    assert risk_by_path["from_laptop/Project/fake-env-sample.env"] == "high"
    assert risk_by_path["sensitive_samples/synthetic-id-card.txt"] == "medium"
    decision_summary = recommendations(session["session_id"])
    recommendation_types = {item["type"] for item in decision_summary["recommendations"]}
    assert decision_summary["status"] == "completed"
    assert decision_summary["summary"]["total"] >= 6
    assert {
        "cleanup_duplicates",
        "review_near_duplicates",
        "keep_latest",
        "isolate_risk",
        "review_private_files",
        "rebuild_tree",
    }.issubset(recommendation_types)
    assert decision_summary["recommendations"][0]["priority"] in {"critical", "high"}
    accepted_ids = [item["id"] for item in decision_summary["recommendations"]]
    export = export_plan(session["session_id"], accepted_ids)
    export_root = Path(export["export_root"])
    assert export["status"] == "completed"
    assert export_root.exists()
    assert export["copied_file_count"] >= 20
    assert export["skipped_file_count"] >= 1
    assert (export_root / export["manifest_path"]).exists()
    assert (export_root / export["migration_list_path"]).exists()
    assert any(item.startswith("隐私区/待确认/高风险/") for item in export["tree"])
    assert any(item == ".sandisk_ai/manifest.json" for item in export["tree"])
    manifest = (export_root / export["manifest_path"]).read_text(encoding="utf-8")
    assert "day13-export-manifest-v1" in manifest
    empty_export = export_plan(session["session_id"], [])
    assert empty_export["status"] == "waiting_for_confirmation"
    app_html = (ROOT / "apps" / "web" / "src" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "apps" / "web" / "src" / "app.js").read_text(encoding="utf-8")
    assert 'data-view-target="results"' in app_html
    assert 'data-view-target="search"' in app_html
    assert 'data-view-target="export"' in app_html
    assert 'data-view-target="diagnostics"' in app_html
    assert 'id="runAnalysis"' in app_html
    assert 'id="prewarmCache"' in app_html
    assert 'id="performanceSummary"' in app_html
    assert "执行真实导出" in app_html
    assert "runFullAnalysis" in app_js
    assert "refreshPerformance" in app_js
    assert "setActiveView" in app_js
    print("Day 15 performance smoke test passed.")


if __name__ == "__main__":
    main()
