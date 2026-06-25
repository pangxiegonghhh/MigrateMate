from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections import defaultdict

from ai_review import (
    _configured,
    _model_name,
    _provider_status,
    _safe_error_message,
    _select_provider,
    call_provider_json_with_usage,
    redact_sensitive,
)
from decision_engine import build_recommendations
from storage import (
    ai_deep_review_summary,
    duplicate_summary,
    get_scan_session,
    list_files,
    list_text_documents,
    now_iso,
    risk_summary,
    save_ai_deep_review,
    version_summary,
)


DEEP_PROMPT_VERSION = "deep-review-v1"
DEFAULT_FILES = 10
SAMPLE_OPTIONS = {5, 10, 20, 50}
FULL_BATCH_SIZE = 50
MAX_SEGMENTS_PER_FILE = 3
MAX_SEGMENT_CHARS = 400
UNSUPPORTED_TYPES = {"review_near_duplicates"}
DEEPSEEK_INPUT_PRICE_PER_MILLION = 3.0
DEEPSEEK_OUTPUT_PRICE_PER_MILLION = 6.0


def _recommendation(session_id: str, recommendation_id: str) -> dict | None:
    return next(
        (
            item
            for item in build_recommendations(session_id).get("recommendations", [])
            if item["id"] == recommendation_id
        ),
        None,
    )


def _unique_files(items: list[dict]) -> list[dict]:
    seen = set()
    unique = []
    for item in items:
        path = item.get("path")
        if not path or path in seen:
            continue
        seen.add(path)
        unique.append(item)
    return unique


def _round_robin(groups: list[list[dict]], limit: int) -> list[dict]:
    sampled = []
    positions = [0] * len(groups)
    while len(sampled) < limit:
        advanced = False
        for index, group in enumerate(groups):
            if positions[index] >= len(group):
                continue
            sampled.append(group[positions[index]])
            positions[index] += 1
            advanced = True
            if len(sampled) >= limit:
                break
        if not advanced:
            break
    return _unique_files(sampled)[:limit]


def _tree_bucket(item: dict) -> str:
    path = item["path"]
    extension = item["extension"]
    if path.startswith("sensitive_samples/") or item["risk_level"] in {"high", "medium"}:
        return "隐私区"
    if "/Study/" in path or "课程" in path or "学习" in path:
        return "学习资料"
    if "/Apply/" in path or "报名" in path or "简历" in path or "比赛" in path:
        return "比赛报名"
    if extension in {".svg", ".png", ".jpg", ".jpeg", ".webp", ".heic"}:
        return "照片精选"
    if "/Project/" in path:
        return "项目资料"
    return "未分类"


def _associated_files(session_id: str, recommendation: dict) -> tuple[list[dict], dict]:
    rec_type = recommendation["type"]
    all_files = list_files(session_id)
    by_path = {item["path"]: item for item in all_files}

    if rec_type == "keep_latest":
        try:
            index = int(recommendation["id"].rsplit("-", 1)[-1]) - 1
        except ValueError:
            index = -1
        groups = version_summary(session_id).get("groups", [])
        items = groups[index]["items"] if 0 <= index < len(groups) else []
        files = [by_path[item["path"]] for item in items if item["path"] in by_path]
        return files, {"strategy": "all_version_members"}

    if rec_type == "cleanup_duplicates":
        groups = [
            [by_path[item["path"]] for item in group["items"] if item["path"] in by_path]
            for group in duplicate_summary(session_id).get("groups", [])
            if group["group_type"] == "exact_sha256"
        ]
        files = _unique_files([item for group in groups for item in group])
        return files, {"strategy": "round_robin_duplicate_groups", "groups": groups}

    if rec_type in {"isolate_risk", "review_private_files"}:
        expected_level = "high" if rec_type == "isolate_risk" else "medium"
        all_findings = risk_summary(session_id).get("findings", [])
        high_paths = {
            item["path"]
            for item in all_findings
            if item["risk_level"] == "high"
        }
        findings = [
            item
            for item in all_findings
            if item["risk_level"] == expected_level
            and (expected_level == "high" or item["path"] not in high_paths)
        ]
        findings.sort(key=lambda item: (-float(item.get("confidence", 0)), item["path"]))
        paths = []
        risk_types: dict[str, list[str]] = defaultdict(list)
        for finding in findings:
            if finding["path"] not in paths:
                paths.append(finding["path"])
            risk_types[finding["path"]].append(finding["risk_type"])
        files = [by_path[path] for path in paths if path in by_path]
        return files, {"strategy": "risk_confidence", "risk_types": risk_types}

    if rec_type == "rebuild_tree":
        buckets: dict[str, list[dict]] = defaultdict(list)
        for item in all_files:
            buckets[_tree_bucket(item)].append(item)
        for group in buckets.values():
            group.sort(key=lambda item: (-item["size_bytes"], item["path"]))
        ordered_names = ["学习资料", "比赛报名", "隐私区", "照片精选", "项目资料", "未分类"]
        groups = [buckets[name] for name in ordered_names if buckets[name]]
        files = _unique_files(all_files)
        return files, {
            "strategy": "stratified_directory_buckets",
            "groups": groups,
            "bucket_counts": {name: len(buckets[name]) for name in ordered_names},
        }

    paths = [str(item) for item in recommendation.get("evidence", [])]
    files = [by_path[path] for path in paths if path in by_path]
    return files, {"strategy": "evidence_paths"}


def _resolve_requested_count(value: object, total_count: int) -> tuple[int, str, bool]:
    if str(value).lower() == "all":
        return total_count, "all", True
    try:
        requested = int(value)
    except (TypeError, ValueError):
        requested = DEFAULT_FILES
    if requested not in SAMPLE_OPTIONS:
        requested = DEFAULT_FILES
    return min(requested, total_count), str(requested), False


def _sample_files(files: list[dict], metadata: dict, limit: int) -> list[dict]:
    groups = metadata.get("groups")
    if groups:
        return _round_robin(groups, limit)
    return _unique_files(files)[:limit]


def _keywords(recommendation: dict) -> set[str]:
    text = " ".join(
        str(recommendation.get(key) or "")
        for key in ("title", "reason", "action", "target_path", "type")
    ).lower()
    words = set(re.findall(r"[a-z0-9_]{2,}|[\u4e00-\u9fff]{2,}", text))
    return words


def _candidate_segments(text: str) -> list[str]:
    normalized = re.sub(r"\r\n?", "\n", text)
    paragraphs = [re.sub(r"\s+", " ", item).strip() for item in re.split(r"\n{2,}", normalized)]
    segments = []
    for paragraph in paragraphs:
        if not paragraph:
            continue
        for start in range(0, len(paragraph), MAX_SEGMENT_CHARS):
            segment = paragraph[start : start + MAX_SEGMENT_CHARS].strip()
            if segment:
                segments.append(segment)
    return segments


def _rank_segments(text: str, keywords: set[str]) -> list[str]:
    candidates = _candidate_segments(text)
    ranked = sorted(
        enumerate(candidates),
        key=lambda pair: (
            -sum(pair[1].lower().count(keyword) for keyword in keywords),
            pair[0],
        ),
    )
    return [redact_sensitive(segment) for _index, segment in ranked[:MAX_SEGMENTS_PER_FILE]]


def _estimate_cost(estimated_chars: int, sampled_count: int, batch_count: int) -> dict:
    metadata_chars = sampled_count * 180 + batch_count * 1200
    total_chars = estimated_chars + metadata_chars
    input_tokens_min = math.ceil(total_chars * 0.5)
    input_tokens_max = math.ceil(total_chars * 1.0)
    output_tokens_min = batch_count * 350 + (800 if batch_count > 1 else 0)
    output_tokens_max = batch_count * 800 + (1500 if batch_count > 1 else 0)
    cost_min = (
        input_tokens_min * DEEPSEEK_INPUT_PRICE_PER_MILLION
        + output_tokens_min * DEEPSEEK_OUTPUT_PRICE_PER_MILLION
    ) / 1_000_000
    cost_max = (
        input_tokens_max * DEEPSEEK_INPUT_PRICE_PER_MILLION
        + output_tokens_max * DEEPSEEK_OUTPUT_PRICE_PER_MILLION
    ) / 1_000_000
    return {
        "estimated_input_tokens_min": input_tokens_min,
        "estimated_input_tokens_max": input_tokens_max,
        "estimated_output_tokens_min": output_tokens_min,
        "estimated_output_tokens_max": output_tokens_max,
        "estimated_cost_min": round(cost_min, 4),
        "estimated_cost_max": round(cost_max, 4),
        "currency": "CNY",
        "pricing_basis": "DeepSeek V4 Pro 缓存未命中输入 ¥3/百万 tokens，输出 ¥6/百万 tokens",
        "pricing_checked_at": "2026-06-24",
        "pricing_url": "https://api-docs.deepseek.com/zh-cn/quick_start/pricing",
    }


def build_deep_preview(
    session_id: str | None,
    recommendation_id: str | None,
    provider_id: str | None = None,
    requested_file_count: object = DEFAULT_FILES,
    include_context: bool = False,
) -> dict:
    session = get_scan_session(session_id)
    if not session or not recommendation_id:
        return {
            "status": "not_started",
            "supported": False,
            "error_code": "scan_or_recommendation_required",
            "error_message": "请先完成扫描并选择建议卡。",
        }
    recommendation = _recommendation(session["session_id"], recommendation_id)
    if not recommendation:
        return {
            "session_id": session["session_id"],
            "recommendation_id": recommendation_id,
            "status": "not_found",
            "supported": False,
            "error_code": "recommendation_not_found",
            "error_message": "没有找到当前建议卡。",
        }
    if recommendation["type"] in UNSUPPORTED_TYPES:
        return {
            "session_id": session["session_id"],
            "recommendation_id": recommendation_id,
            "status": "unsupported",
            "supported": False,
            "error_code": "vision_model_required",
            "error_message": "当前模型不能直接查看图片，等待接入视觉模型。",
        }

    files, metadata = _associated_files(session["session_id"], recommendation)
    total_count = len(files)
    resolved_count, requested_label, full_coverage = _resolve_requested_count(
        requested_file_count,
        total_count,
    )
    sampled = _sample_files(files, metadata, resolved_count)
    documents = {item["path"]: item for item in list_text_documents(session["session_id"])}
    keywords = _keywords(recommendation)
    preview_files = []
    segment_count = 0
    estimated_chars = 0
    for item in sampled:
        document = documents.get(item["path"])
        segments = _rank_segments(document["text_content"], keywords) if document else []
        segment_count += len(segments)
        estimated_chars += sum(len(segment) for segment in segments)
        preview_files.append(
            {
                "path": redact_sensitive(item["path"]),
                "name": redact_sensitive(item["name"]),
                "extension": item["extension"],
                "size_bytes": item["size_bytes"],
                "mtime": item["mtime"],
                "sha256": item["sha256"],
                "risk_level": item["risk_level"],
                "segments": segments,
            }
        )

    provider, _notice, paid_required, _error_code = _select_provider(provider_id, allow_paid=True)
    provider_status = _provider_status(provider) if provider else {}
    sampled_count = len(sampled)
    batch_count = max(1, math.ceil(sampled_count / FULL_BATCH_SIZE))
    estimate = (
        _estimate_cost(estimated_chars, sampled_count, batch_count)
        if provider and provider["id"] == "deepseek_v4_pro"
        else {
            "estimated_input_tokens_min": 0,
            "estimated_input_tokens_max": 0,
            "estimated_output_tokens_min": 0,
            "estimated_output_tokens_max": 0,
            "estimated_cost_min": 0,
            "estimated_cost_max": 0,
            "currency": "CNY",
            "pricing_basis": "当前供应商暂不支持价格预估",
        }
    )
    preview = {
        "session_id": session["session_id"],
        "recommendation_id": recommendation_id,
        "status": "ready",
        "supported": True,
        "recommendation": {
            "type": recommendation["type"],
            "title": recommendation["title"],
            "reason": recommendation["reason"],
            "local_judgment": recommendation["action"],
            "evidence": [redact_sensitive(item) for item in recommendation.get("evidence", [])],
        },
        "provider": provider_status,
        "paid_confirmation_required": bool(provider_status.get("paid") or paid_required),
        "total_file_count": total_count,
        "sampled_file_count": sampled_count,
        "requested_file_count": requested_label,
        "full_coverage": full_coverage,
        "sample_options": [5, 10, 20, 50, "all"],
        "batch_size": FULL_BATCH_SIZE,
        "batch_count": batch_count,
        "segment_count": segment_count,
        "estimated_chars": estimated_chars,
        "uncovered_file_count": max(total_count - sampled_count, 0),
        "sampling_strategy": metadata.get("strategy"),
        "bucket_counts": metadata.get("bucket_counts", {}),
        "files": preview_files[:10],
        "preview_file_count": min(len(preview_files), 10),
        **estimate,
        "privacy_notice": "仅发送以上文件元信息和脱敏片段；不上传全文、不上传图片。",
        "coverage_notice": (
            (
                f"全量分批分析 {sampled_count}/{total_count} 个关联文件，共 {batch_count} 批。"
                if full_coverage
                else f"抽样分析 {sampled_count}/{total_count} 个关联文件，结论不能代表未抽取文件的逐项确认。"
            )
        ),
    }
    if include_context:
        preview["_context_files"] = preview_files
    return preview


def _deep_cache_key(preview: dict, provider: dict) -> str:
    raw = json.dumps(
        {
            "session_id": preview["session_id"],
            "recommendation_id": preview["recommendation_id"],
            "provider_id": provider["id"],
            "model_name": _model_name(provider),
            "prompt_version": DEEP_PROMPT_VERSION,
            "files": [
                {
                    "path": item["path"],
                    "sha256": item["sha256"],
                    "segments": item["segments"],
                }
                for item in preview.get("_context_files", preview["files"])
            ],
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _deep_system_prompt() -> str:
    return (
        "你是 MigrateMate 的单卡深度复核助手。"
        "你只能根据抽样文件、脱敏文本片段、文件元信息和完整统计复核建议，不能声称看过未抽样文件或完整原文。"
        "返回严格 JSON，不要 Markdown。字段：deep_review, deep_rationale, deep_action, confidence, coverage_notice。"
        "deep_review 只能是：同意、建议调整、建议人工确认、信息不足。"
        "deep_rationale 用2到3句中文说明；deep_action 用 agree/adjust/manual_confirm/insufficient。"
        "confidence 是0到1数字；coverage_notice 必须说明抽样限制。"
    )


def _mock_deep_result(preview: dict) -> dict:
    return {
        "deep_review": "建议人工确认",
        "deep_rationale": "已结合代表文件的脱敏片段和完整数量分布复核。抽样信息可帮助检查方向，但不足以替代用户对未抽取文件的逐项确认。",
        "deep_action": "manual_confirm",
        "confidence": 0.68,
        "coverage_notice": preview["coverage_notice"],
    }


def _provider_cost(provider: dict, prompt_tokens: int, completion_tokens: int) -> float:
    if provider["id"] != "deepseek_v4_pro":
        return 0
    return round(
        (
            prompt_tokens * DEEPSEEK_INPUT_PRICE_PER_MILLION
            + completion_tokens * DEEPSEEK_OUTPUT_PRICE_PER_MILLION
        )
        / 1_000_000,
        4,
    )


def _batch_payload(preview: dict, batch_files: list[dict], batch_index: int) -> dict:
    batch_notice = (
        f"当前仅分析全量任务的第 {batch_index + 1}/{preview['batch_count']} 批，"
        f"本批 {len(batch_files)} 个文件；最终结论将在全部批次完成后汇总。"
        if preview["batch_count"] > 1
        else preview["coverage_notice"]
    )
    return {
        "prompt_version": DEEP_PROMPT_VERSION,
        "recommendation": preview["recommendation"],
        "full_statistics": {
            "total_file_count": preview["total_file_count"],
            "sampled_file_count": preview["sampled_file_count"],
            "uncovered_file_count": preview["uncovered_file_count"],
            "bucket_counts": preview["bucket_counts"],
            "batch_index": batch_index + 1,
            "batch_count": preview["batch_count"],
        },
        "sampled_files": [
            {key: value for key, value in item.items() if key != "sha256"}
            for item in batch_files
        ],
        "coverage_notice": batch_notice,
    }


def _aggregate_prompt() -> str:
    return (
        "你是 MigrateMate 的全量深度复核汇总助手。"
        "下面提供多个文件批次的结构化复核结果。请综合所有批次，不得遗漏持不同意见的批次。"
        "返回严格 JSON：deep_review, deep_rationale, deep_action, confidence, coverage_notice。"
        "deep_review 只能是：同意、建议调整、建议人工确认、信息不足。"
        "deep_rationale 用2到3句中文说明全量结论；coverage_notice 说明已分批覆盖全部关联文件。"
    )


def run_deep_review(
    session_id: str | None,
    recommendation_id: str | None,
    provider_id: str | None,
    allow_paid: bool,
    confirmed: bool,
    requested_file_count: object = DEFAULT_FILES,
) -> dict:
    preview = build_deep_preview(
        session_id,
        recommendation_id,
        provider_id,
        requested_file_count,
        include_context=True,
    )
    if not preview.get("supported"):
        return preview
    if not confirmed:
        return {
            **preview,
            "status": "confirmation_required",
            "error_code": "deep_review_confirmation_required",
            "error_message": "请确认脱敏片段上传范围后再执行深度复核。",
        }

    provider, notice, paid_required, error_code = _select_provider(provider_id, allow_paid)
    if provider is None or paid_required:
        return {
            **preview,
            "status": "paid_confirmation_required",
            "error_code": error_code or "paid_confirmation_required",
            "error_message": "当前模型需要付费确认。",
        }
    if provider["tier"] == "paid" and not _configured(provider):
        return {
            **preview,
            "status": "not_configured",
            "error_code": "provider_not_configured",
            "error_message": f"{provider['name']} 尚未配置 API key。",
        }

    cache_key = _deep_cache_key(preview, provider)
    existing = ai_deep_review_summary(preview["session_id"], preview["recommendation_id"])
    if existing.get("status") == "completed" and existing.get("cache_key") == cache_key:
        return {**existing, "cached": True}

    base = {
        "provider_id": provider["id"],
        "model_name": _model_name(provider),
        "total_file_count": preview["total_file_count"],
        "sampled_file_count": preview["sampled_file_count"],
        "requested_file_count": preview["requested_file_count"],
        "full_coverage": preview["full_coverage"],
        "segment_count": preview["segment_count"],
        "estimated_chars": preview["estimated_chars"],
        "batch_count": preview["batch_count"],
        "completed_batches": 0,
        "estimated_cost_min": preview["estimated_cost_min"],
        "estimated_cost_max": preview["estimated_cost_max"],
        "coverage_notice": preview["coverage_notice"],
        "cache_key": cache_key,
        "started_at": now_iso(),
    }
    save_ai_deep_review(
        preview["session_id"],
        preview["recommendation_id"],
        {**base, "status": "preparing_context", "stage": "preparing_context"},
    )
    save_ai_deep_review(
        preview["session_id"],
        preview["recommendation_id"],
        {**base, "status": "calling_model", "stage": "calling_model"},
    )
    try:
        context_files = preview["_context_files"]
        batches = [
            context_files[start : start + FULL_BATCH_SIZE]
            for start in range(0, len(context_files), FULL_BATCH_SIZE)
        ] or [[]]
        batch_results = []
        prompt_tokens = 0
        completion_tokens = 0
        for batch_index, batch_files in enumerate(batches):
            if os.environ.get("MIGRATEMATE_AI_FORCE_MOCK") == "1":
                result = _mock_deep_result(preview)
                usage = {
                    "prompt_tokens": math.ceil(
                        sum(len(segment) for item in batch_files for segment in item["segments"]) * 0.7
                    ),
                    "completion_tokens": 300,
                }
            else:
                result, usage = call_provider_json_with_usage(
                    provider,
                    _deep_system_prompt(),
                    _batch_payload(preview, batch_files, batch_index),
                    timeout=120,
                    max_tokens=900,
                    thinking_disabled=True,
                )
            batch_results.append(result)
            prompt_tokens += int(usage.get("prompt_tokens") or 0)
            completion_tokens += int(usage.get("completion_tokens") or 0)
            save_ai_deep_review(
                preview["session_id"],
                preview["recommendation_id"],
                {
                    **base,
                    "status": "calling_model",
                    "stage": "calling_model",
                    "completed_batches": batch_index + 1,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "actual_cost": _provider_cost(provider, prompt_tokens, completion_tokens),
                },
            )

        result = batch_results[0]
        if len(batch_results) > 1:
            if os.environ.get("MIGRATEMATE_AI_FORCE_MOCK") == "1":
                result = _mock_deep_result(preview)
                result["coverage_notice"] = preview["coverage_notice"]
                usage = {"prompt_tokens": len(json.dumps(batch_results, ensure_ascii=False)), "completion_tokens": 500}
            else:
                result, usage = call_provider_json_with_usage(
                    provider,
                    _aggregate_prompt(),
                    {
                        "recommendation": preview["recommendation"],
                        "batch_count": len(batch_results),
                        "batch_results": batch_results,
                        "coverage_notice": preview["coverage_notice"],
                    },
                    timeout=120,
                    max_tokens=1200,
                    thinking_disabled=True,
                )
            prompt_tokens += int(usage.get("prompt_tokens") or 0)
            completion_tokens += int(usage.get("completion_tokens") or 0)
        required = {"deep_review", "deep_rationale", "deep_action", "confidence", "coverage_notice"}
        if not required <= result.keys():
            raise ValueError("Deep review response missing required fields")
        return save_ai_deep_review(
            preview["session_id"],
            preview["recommendation_id"],
            {
                **base,
                "status": "completed",
                "stage": "completed",
                "deep_review": str(result["deep_review"])[:40],
                "deep_rationale": str(result["deep_rationale"])[:500],
                "deep_action": str(result["deep_action"])[:40],
                "confidence": max(0, min(float(result["confidence"]), 1)),
                "coverage_notice": str(result["coverage_notice"])[:300] or preview["coverage_notice"],
                "completed_batches": preview["batch_count"],
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "actual_cost": _provider_cost(provider, prompt_tokens, completion_tokens),
                "switched_provider_notice": notice,
            },
        )
    except Exception as exc:  # noqa: BLE001 - persist failure without exposing request content.
        return save_ai_deep_review(
            preview["session_id"],
            preview["recommendation_id"],
            {
                **base,
                "status": "failed",
                "stage": "failed",
                "error_code": "deep_review_failed",
                "error_message": _safe_error_message(exc),
            },
        )
