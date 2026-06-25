from __future__ import annotations

import io
import os
from pathlib import Path
import sys
import tempfile
import urllib.error


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "api" / "app"))

from mock_data import (
    ai_providers,
    ai_reviews_summary,
    analyze_duplicates,
    analyze_risks,
    analyze_versions,
    build_search_index,
    create_scan_session,
    dataset_summary,
    deep_review_preview,
    deep_reviews_summary,
    directory_plan_preview,
    directory_plan_summary,
    devices,
    duplicates_summary,
    extract_document_texts,
    export_plan,
    health,
    directory_locate,
    performance_summary,
    persistence_summary,
    persisted_files,
    preflight_search,
    prewarm_caches,
    recommendations,
    risks_summary,
    search_results,
    search_summary,
    run_ai_reviews,
    run_deep_reviews,
    run_directory_plans,
    versions_summary,
)
from ai_review import _classify_provider_error, build_review_payload, redact_sensitive
from web_server import render_index


def main() -> None:
    os.environ["MIGRATEMATE_AI_FORCE_MOCK"] = "1"
    os.environ["AI_DEFAULT_PROVIDER"] = "aliyun_bailian_qwen"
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
    provider_status = ai_providers()
    assert any(item["id"] == "zhipu_glm_flash" for item in provider_status["providers"])
    assert any(
        item["id"] == "deepseek_v4_pro" and item["model"] == "deepseek-v4-pro"
        for item in provider_status["providers"]
    )
    quota_error = _classify_provider_error(
        urllib.error.HTTPError(
            "https://open.bigmodel.cn",
            429,
            "Too Many Requests",
            {},
            io.BytesIO('{"error":{"code":"1113","message":"余额不足或无可用资源包"}}'.encode()),
        )
    )
    assert quota_error[0] == "quota_exhausted"
    sensitive = "手机号 13800138000 身份证 110101199003074512 email test@example.com API_KEY=abc123456789"
    redacted = redact_sensitive(sensitive)
    assert "13800138000" not in redacted
    assert "110101199003074512" not in redacted
    assert "test@example.com" not in redacted
    assert "abc123456789" not in redacted
    payload = build_review_payload({**initial_recommendations["recommendations"][0], "evidence": [sensitive]})
    assert "13800138000" not in str(payload)
    ai_review = run_ai_reviews(session["session_id"])
    assert ai_review["status"] == "completed"
    assert ai_review["reviewed_count"] >= 1
    assert ai_review["reviewed_count"] == ai_review["total_count"]
    assert ai_review["progress_percent"] == 100
    assert ai_review["current_item"] is None
    assert all(item["model_review"] for item in ai_review["results"])
    assert all(item["model_rationale"] for item in ai_review["results"])
    cached_ai_review = run_ai_reviews(session["session_id"])
    assert cached_ai_review["cache_hit_count"] >= len(ai_review["results"])
    persisted_ai_review = ai_reviews_summary(session["session_id"])
    assert persisted_ai_review["status"] == "completed"
    selected_ai_review = run_ai_reviews(session["session_id"], "aliyun_bailian_qwen")
    assert selected_ai_review["provider_id"] == "aliyun_bailian_qwen"
    paid_model_blocked = run_ai_reviews(session["session_id"], "generic_openai_compatible", False)
    assert paid_model_blocked["paid_confirmation_required"] is True
    deepseek_blocked = run_ai_reviews(session["session_id"], "deepseek_v4_pro", False)
    assert deepseek_blocked["paid_confirmation_required"] is True
    deepseek_key = os.environ.pop("DEEPSEEK_API_KEY", None)
    deepseek_unconfigured = run_ai_reviews(session["session_id"], "deepseek_v4_pro", True)
    assert deepseek_unconfigured["status"] == "not_configured"
    assert deepseek_unconfigured["error_code"] == "provider_not_configured"
    if deepseek_key is not None:
        os.environ["DEEPSEEK_API_KEY"] = deepseek_key
    os.environ["MIGRATEMATE_AI_FORCE_FREE_EXHAUSTED"] = "1"
    switched_ai_review = run_ai_reviews(session["session_id"])
    assert switched_ai_review["switched_provider_notice"]
    assert switched_ai_review["provider_id"] == "siliconflow_free_qwen"
    os.environ.pop("MIGRATEMATE_AI_FORCE_FREE_EXHAUSTED", None)
    os.environ["MIGRATEMATE_AI_FORCE_ALL_FREE_EXHAUSTED"] = "1"
    paid_required = run_ai_reviews(session["session_id"])
    assert paid_required["paid_confirmation_required"] is True
    assert paid_required["status"] == "paid_confirmation_required"
    assert paid_required["results"] == []
    os.environ.pop("MIGRATEMATE_AI_FORCE_ALL_FREE_EXHAUSTED", None)
    assert run_ai_reviews(session["session_id"])["status"] == "completed"
    os.environ.pop("MIGRATEMATE_AI_FORCE_MOCK", None)
    dataset = dataset_summary()
    assert dataset["exists"]
    assert dataset["file_count"] >= 20
    preflight_resume = preflight_search(dataset["dataset_root"], "简历", 5)
    assert preflight_resume["status"] == "completed"
    assert any("简历" in item["path"] or "resume" in item["path"].lower() for item in preflight_resume["results"])
    preflight_pdf = preflight_search(dataset["dataset_root"], "pdf", 5)
    assert preflight_pdf["status"] == "completed"
    assert all("sha256" not in item for item in preflight_pdf["results"])
    assert any(item["extension"] == ".pdf" for item in preflight_pdf["results"])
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
    with tempfile.TemporaryDirectory(prefix="SANDISK_MigrateMate_") as tmp:
        device_root = Path(tmp)
        (device_root / ".sandisk_ai").mkdir()
        (device_root / ".sandisk_ai" / "manifest.json").write_text("{}", encoding="utf-8")
        (device_root / "Study").mkdir()
        (device_root / "Study" / "notes.txt").write_text("机器学习 课程资料\n", encoding="utf-8")
        (device_root / "secret.env").write_text("API_KEY=abc1234567890\n", encoding="utf-8")
        (device_root / ".Trashes").mkdir()
        (device_root / ".Trashes" / "ignored.txt").write_text("ignored\n", encoding="utf-8")
        detected = devices([str(device_root)])
        resolved_device_root = str(device_root.resolve())
        assert any(item["has_manifest"] and item["root_path"] == resolved_device_root for item in detected["devices"])
        path_session = create_scan_session(
            {
                "source_mode": "path",
                "root_path": str(device_root),
                "device_id": "test-sandisk",
            }
        )
        assert path_session["source_mode"] == "path"
        assert path_session["dataset_root"] == resolved_device_root
        path_files = persisted_files(path_session["session_id"])
        assert {item["path"] for item in path_files} == {"Study/notes.txt", "secret.env"}
        path_text = extract_document_texts(path_session["session_id"])
        assert path_text["status_counts"].get("extracted", 0) + path_text["status_counts"].get("cached", 0) == 2
        path_risks = analyze_risks(path_session["session_id"])
        assert path_risks["risk_file_count"] == 1
        os.environ["MIGRATEMATE_AI_FORCE_MOCK"] = "1"
        path_directory_plan = run_directory_plans(path_session["session_id"], "aliyun_bailian_qwen", False, True)
        assert path_directory_plan["status"] == "completed"
        path_located_from_plan = directory_locate(path_session["session_id"], "secret", 5)
        assert path_located_from_plan["status"] == "completed"
        assert path_located_from_plan["source"] == "directory_plan"
        assert any(item["target_path"].startswith("隐私与凭据/高风险待确认/") for item in path_located_from_plan["results"])
        os.environ.pop("MIGRATEMATE_AI_FORCE_MOCK", None)
        path_recs = recommendations(path_session["session_id"])
        writeback = export_plan(
            path_session["session_id"],
            [item["id"] for item in path_recs["recommendations"]],
            "writeback",
            str(device_root / "MigrateMate"),
        )
        assert writeback["status"] == "completed"
        assert writeback["export_mode"] == "writeback"
        assert (device_root / "MigrateMate" / writeback["manifest_path"]).exists()
        try:
            export_plan(path_session["session_id"], None, "writeback", str(device_root.parent / "escape"))
        except ValueError as exc:
            assert "inside the selected device root" in str(exc)
        else:
            raise AssertionError("writeback escape path should be rejected")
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
    tree_preview = deep_review_preview(
        session["session_id"],
        "rec-rebuild-tree",
        "deepseek_v4_pro",
    )
    assert tree_preview["supported"] is True
    assert tree_preview["total_file_count"] == session["stats"]["file_count"]
    assert tree_preview["sampled_file_count"] <= 10
    assert tree_preview["requested_file_count"] == "10"
    assert tree_preview["estimated_cost_max"] >= tree_preview["estimated_cost_min"] > 0
    assert "抽样分析" in tree_preview["coverage_notice"]
    assert tree_preview["uncovered_file_count"] == (
        tree_preview["total_file_count"] - tree_preview["sampled_file_count"]
    )
    for sampled_file in tree_preview["files"]:
        assert len(sampled_file["segments"]) <= 3
        assert all(len(segment) <= 400 for segment in sampled_file["segments"])
        assert "13800138000" not in str(sampled_file["segments"])
        assert "abc123456789" not in str(sampled_file["segments"])
    five_file_preview = deep_review_preview(
        session["session_id"],
        "rec-rebuild-tree",
        "deepseek_v4_pro",
        5,
    )
    assert five_file_preview["sampled_file_count"] == 5
    assert five_file_preview["estimated_cost_max"] <= tree_preview["estimated_cost_max"]
    full_preview = deep_review_preview(
        session["session_id"],
        "rec-rebuild-tree",
        "deepseek_v4_pro",
        "all",
    )
    assert full_preview["full_coverage"] is True
    assert full_preview["sampled_file_count"] == full_preview["total_file_count"]
    assert full_preview["uncovered_file_count"] == 0
    assert full_preview["batch_count"] >= 1
    version_card = next(
        item for item in decision_summary["recommendations"] if item["type"] == "keep_latest"
    )
    version_preview = deep_review_preview(
        session["session_id"],
        version_card["id"],
        "aliyun_bailian_qwen",
    )
    assert version_preview["supported"] is True
    assert version_preview["total_file_count"] >= 2
    image_preview = deep_review_preview(
        session["session_id"],
        "rec-duplicate-near-image",
        "aliyun_bailian_qwen",
    )
    assert image_preview["supported"] is False
    assert image_preview["error_code"] == "vision_model_required"
    unconfirmed_deep = run_deep_reviews(
        session["session_id"],
        "rec-rebuild-tree",
        "aliyun_bailian_qwen",
        False,
        False,
    )
    assert unconfirmed_deep["status"] == "confirmation_required"
    paid_deep_blocked = run_deep_reviews(
        session["session_id"],
        "rec-rebuild-tree",
        "deepseek_v4_pro",
        False,
        True,
    )
    assert paid_deep_blocked["status"] == "paid_confirmation_required"
    os.environ["MIGRATEMATE_AI_FORCE_MOCK"] = "1"
    completed_deep = run_deep_reviews(
        session["session_id"],
        "rec-rebuild-tree",
        "aliyun_bailian_qwen",
        False,
        True,
        "all",
    )
    assert completed_deep["status"] == "completed"
    assert completed_deep["deep_review"]
    assert completed_deep["sampled_file_count"] == completed_deep["total_file_count"]
    assert completed_deep["full_coverage"] is True
    assert completed_deep["completed_batches"] == completed_deep["batch_count"]
    assert completed_deep["prompt_tokens"] >= 0
    cached_deep = run_deep_reviews(
        session["session_id"],
        "rec-rebuild-tree",
        "aliyun_bailian_qwen",
        False,
        True,
        "all",
    )
    assert cached_deep["cached"] is True
    persisted_deep = deep_reviews_summary(session["session_id"], "rec-rebuild-tree")
    assert persisted_deep["status"] == "completed"
    assert "segments" not in persisted_deep
    os.environ.pop("MIGRATEMATE_AI_FORCE_MOCK", None)
    failed_deep = run_deep_reviews(
        session["session_id"],
        version_card["id"],
        "siliconflow_free_qwen",
        False,
        True,
    )
    assert failed_deep["status"] == "failed"
    assert failed_deep["error_code"] == "deep_review_failed"
    assert ai_reviews_summary(session["session_id"])["status"] == "completed"
    directory_preview = directory_plan_preview(session["session_id"], "aliyun_bailian_qwen")
    assert directory_preview["status"] == "ready"
    assert directory_preview["total_file_count"] == session["stats"]["file_count"]
    unconfirmed_directory_plan = run_directory_plans(
        session["session_id"],
        "aliyun_bailian_qwen",
        False,
        False,
    )
    assert unconfirmed_directory_plan["status"] == "confirmation_required"
    paid_directory_plan = run_directory_plans(
        session["session_id"],
        "deepseek_v4_pro",
        False,
        True,
    )
    assert paid_directory_plan["status"] == "paid_confirmation_required"
    os.environ["MIGRATEMATE_AI_FORCE_MOCK"] = "1"
    completed_directory_plan = run_directory_plans(
        session["session_id"],
        "aliyun_bailian_qwen",
        False,
        True,
    )
    assert completed_directory_plan["status"] == "completed"
    assert completed_directory_plan["directory_plan_source"] == "mock"
    assert completed_directory_plan["items"]
    assert all(
        not item["target_path"].startswith(("from_phone/", "from_laptop/", "mixed_duplicates/", "sensitive_samples/"))
        for item in completed_directory_plan["items"]
    )
    high_risk_targets = [
        item["target_path"]
        for item in completed_directory_plan["items"]
        if item["source_path"] == "from_laptop/Project/fake-env-sample.env"
    ]
    assert high_risk_targets and high_risk_targets[0].startswith("隐私与凭据/高风险待确认/")
    assert directory_plan_summary(session["session_id"])["status"] == "completed"
    located_from_plan = directory_locate(session["session_id"], "简历", 5)
    assert located_from_plan["status"] == "completed"
    assert located_from_plan["source"] in {"directory_plan", "export_manifest"}
    assert any("简历" in item["target_path"] or "resume" in item["target_path"].lower() for item in located_from_plan["results"])
    os.environ.pop("MIGRATEMATE_AI_FORCE_MOCK", None)
    accepted_ids = [item["id"] for item in decision_summary["recommendations"]]
    export = export_plan(session["session_id"], accepted_ids)
    export_root = Path(export["export_root"])
    assert export["status"] == "completed"
    assert export["used_directory_plan"] is True
    assert export_root.exists()
    assert export["copied_file_count"] >= 20
    assert export["skipped_file_count"] >= 1
    assert (export_root / export["manifest_path"]).exists()
    assert (export_root / export["migration_list_path"]).exists()
    assert any(item.startswith("隐私与凭据/高风险待确认/") for item in export["tree"])
    assert not any(
        item.startswith(("学习资料/from_laptop/", "比赛报名/from_laptop/", "照片精选/from_phone/"))
        for item in export["tree"]
    )
    assert "比赛报名/" not in export["tree"]
    assert "隐私区/待确认/高风险/" not in export["tree"]
    assert "照片精选/待复核近重/" not in export["tree"]
    assert any(item == ".sandisk_ai/manifest.json" for item in export["tree"])
    manifest = (export_root / export["manifest_path"]).read_text(encoding="utf-8")
    assert "day13-export-manifest-v1" in manifest
    assert "directory_plan_version" in manifest
    assert "planner_provider_id" in manifest
    located_from_manifest = directory_locate(session["session_id"], "简历", 5)
    assert located_from_manifest["status"] == "completed"
    assert located_from_manifest["source"] == "export_manifest"
    assert any(item["status"] == "exported" for item in located_from_manifest["results"])
    empty_export = export_plan(session["session_id"], [])
    assert empty_export["status"] == "waiting_for_confirmation"
    app_html = (ROOT / "apps" / "web" / "src" / "index.html").read_text(encoding="utf-8")
    app_js = (ROOT / "apps" / "web" / "src" / "app.js").read_text(encoding="utf-8")
    assert 'data-view="search"' in app_html
    assert 'data-view="export"' in app_html
    assert 'data-view="diagnostics"' in app_html
    assert "扫描来源" in app_html
    assert "语义搜索" in app_html
    assert "导出确认" in app_html
    assert "高级诊断" in app_html
    assert 'id="runAnalysis"' in app_html
    assert 'id="prewarmCache"' in app_html
    assert 'id="performanceSummary"' in app_html
    assert 'id="refreshDevices"' in app_html
    assert 'id="manualRootPath"' in app_html
    assert 'id="appStatus"' in app_html
    assert 'id="scanCtaStatus"' in app_html
    assert 'id="reviewWithAi"' in app_html
    assert 'id="aiProviderSelect"' in app_html
    assert 'id="aiReviewStatus"' in app_html
    assert 'id="deepReviewDialog"' in app_html
    assert 'id="confirmDeepReview"' in app_html
    assert 'id="aiProviderSummary"' in app_html
    assert "AI 复核" in app_html
    assert "aiReviewStatus" in app_html
    assert "__MIGRATEMATE_APP_READY" in app_html
    assert "__MIGRATEMATE_APP_JS_LOADED" in app_html
    assert "__MIGRATEMATE_BOOT_STEP" in app_html
    assert 'src="./app.js?v=' in app_html
    desktop_html = render_index(inline_app_js=True).decode("utf-8")
    assert 'src="./app.js?v=' not in desktop_html
    assert "__MIGRATEMATE_DESKTOP_INLINE_APP_JS" in desktop_html
    assert "window.__MIGRATEMATE_APP_JS_LOADED = true" in desktop_html
    assert 'id="exportMode"' in app_html
    assert "执行真实导出" in app_html
    assert "runFullAnalysis" in app_js
    assert "startRealScan" in app_js
    assert "setScanStatus" in app_js
    assert "10 * 60 * 1000" in app_js
    assert '|| "/api"' in app_js
    assert "__MIGRATEMATE_APP_JS_LOADED" in app_js
    assert "markBoot" in app_js
    assert "scheduleAiReviewPolling" in app_js
    assert "ai-progress" in app_js
    assert "20 * 60 * 1000" in app_js
    assert "refreshPerformance" in app_js
    assert "refreshDevices" in app_js
    assert "scanDevice" in app_js
    assert "setActiveView" in app_js
    assert "runAiReview" in app_js
    assert "模型复核" in app_js
    assert "本地判断" in app_js
    assert "model_rationale" in app_js
    assert "allow_paid" in app_js
    assert "openDeepReview" in app_js
    assert "refreshDeepReviewSummary" in app_js
    assert "深度复核" in app_js
    tauri_conf = ROOT / "apps" / "desktop" / "src-tauri" / "tauri.conf.json"
    assert tauri_conf.exists()
    assert "desktop-dev" in (ROOT / "Makefile").read_text(encoding="utf-8")
    web_server_source = (ROOT / "scripts" / "web_server.py").read_text(encoding="utf-8")
    desktop_dev_source = (ROOT / "scripts" / "desktop_dev.py").read_text(encoding="utf-8")
    assert "_proxy_api" in web_server_source
    assert "backend_unavailable" in web_server_source
    assert "process exited unexpectedly" in desktop_dev_source
    assert "MigrateMate" in tauri_conf.read_text(encoding="utf-8")
    assert "?mode=desktop" in tauri_conf.read_text(encoding="utf-8")
    print("Day 17 USB linkage smoke test passed.")


if __name__ == "__main__":
    main()
