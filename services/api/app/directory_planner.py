from __future__ import annotations

import hashlib
import json
import math
import os
import re
import urllib.error
from pathlib import PurePosixPath

from ai_review import (
    _configured,
    _model_name,
    _provider_status,
    _safe_error_message,
    _select_provider,
    call_provider_json_with_usage,
    redact_sensitive,
)
from deep_review import DEEPSEEK_INPUT_PRICE_PER_MILLION, DEEPSEEK_OUTPUT_PRICE_PER_MILLION
from storage import (
    directory_plan_summary,
    duplicate_summary,
    get_scan_session,
    list_files,
    list_text_documents,
    risk_summary,
    save_directory_plan,
    version_summary,
)


DIRECTORY_PLAN_VERSION = "directory-plan-v1"
MAX_CONTEXT_FILES = 120
MAX_SNIPPET_CHARS = 260


def _safe_segment(value: object, fallback: str = "未命名") -> str:
    text = redact_sensitive(value).strip()
    text = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return (text or fallback)[:60]


def _safe_filename(name: str) -> str:
    stem = PurePosixPath(name).stem
    suffix = PurePosixPath(name).suffix
    return f"{_safe_segment(stem)}{suffix.lower()}"


def _unique_target(path: str, used: set[str]) -> str:
    pure = PurePosixPath(path)
    parent = pure.parent.as_posix()
    stem = pure.stem
    suffix = pure.suffix
    candidate = path
    index = 2
    while candidate in used:
        filename = f"{stem} ({index}){suffix}"
        candidate = filename if parent == "." else f"{parent}/{filename}"
        index += 1
    used.add(candidate)
    return candidate


def _confidence(value: object, default: float = 0.65) -> float:
    if isinstance(value, str):
        label = value.strip().lower()
        label_map = {
            "high": 0.86,
            "medium": 0.66,
            "low": 0.42,
            "高": 0.86,
            "中": 0.66,
            "低": 0.42,
        }
        if label in label_map:
            return label_map[label]
    try:
        return max(0, min(float(value), 1))
    except (TypeError, ValueError):
        return default


def _classify_bucket(item: dict, snippet: str = "") -> tuple[str, str]:
    path = item["path"]
    name = item["name"]
    extension = item["extension"]
    text = f"{path} {name} {snippet}".lower()
    if item["risk_level"] == "high":
        return "隐私与凭据/高风险待确认", "命中高风险凭据信息，强制进入隐私目录。"
    if item["risk_level"] == "medium" or path.startswith("sensitive_samples/"):
        return "隐私与凭据/个人信息待确认", "命中个人信息线索，强制进入隐私目录。"
    if "机器学习" in text or "特征工程" in text or "machine" in text:
        return "学习资料/机器学习", "文件名或摘要显示为机器学习资料。"
    if "嵌入式" in text:
        return "学习资料/嵌入式系统", "文件名或摘要显示为嵌入式课程资料。"
    if "课程" in text or "study" in text or "学习" in text:
        return "学习资料/课程通知与复习", "学习或课程相关文件。"
    if "简历" in text or "resume" in text:
        return "比赛材料/简历", "简历相关文件，归入报名材料。"
    if "报名" in text or "比赛" in text or "apply" in text or "contest" in text:
        return "比赛材料/报名与通知", "报名表或比赛通知相关文件。"
    if extension in {".svg", ".png", ".jpg", ".jpeg", ".webp", ".heic"}:
        if "screenshot" in text or "截图" in text:
            return "照片与截图/报名页面截图", "截图类图片，归入截图复核目录。"
        return "照片与截图/活动照片", "图片类文件，归入照片目录。"
    if "/Project/" in path or "project" in text or extension in {".env", ".md"}:
        return "项目资料/迁移智囊盘", "项目文档或配置样本。"
    return "待确认/未分类", "缺少足够语义，放入待确认目录。"


def _text_by_path(session_id: str) -> dict[str, dict]:
    return {item["path"]: item for item in list_text_documents(session_id)}


def _risk_types_by_path(session_id: str) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for finding in risk_summary(session_id).get("findings", []):
        result.setdefault(finding["path"], []).append(finding["risk_type"])
    return result


def _version_paths(session_id: str) -> set[str]:
    paths = set()
    for group in version_summary(session_id).get("groups", []):
        for item in group.get("items", []):
            if item["path"] != group.get("recommended_path"):
                paths.add(item["path"])
    return paths


def _duplicate_paths(session_id: str) -> set[str]:
    paths = set()
    for group in duplicate_summary(session_id).get("groups", []):
        if group.get("group_type") != "exact_sha256":
            continue
        representative = group.get("representative_path")
        for item in group.get("items", []):
            if item["path"] != representative:
                paths.add(item["path"])
    return paths


def _context(session_id: str) -> dict:
    files = list_files(session_id)
    documents = _text_by_path(session_id)
    risks = _risk_types_by_path(session_id)
    duplicate_paths = _duplicate_paths(session_id)
    old_version_paths = _version_paths(session_id)
    context_files = []
    for item in files[:MAX_CONTEXT_FILES]:
        document = documents.get(item["path"], {})
        snippet = document.get("snippet") or document.get("text_content", "")[:MAX_SNIPPET_CHARS]
        context_files.append(
            {
                "source_path": redact_sensitive(item["path"]),
                "name": redact_sensitive(item["name"]),
                "extension": item["extension"],
                "size_bytes": item["size_bytes"],
                "risk_level": item["risk_level"],
                "risk_types": risks.get(item["path"], []),
                "is_exact_duplicate_candidate": item["path"] in duplicate_paths,
                "is_old_version_candidate": item["path"] in old_version_paths,
                "snippet": redact_sensitive(snippet)[:MAX_SNIPPET_CHARS],
            }
        )
    return {
        "planner_version": DIRECTORY_PLAN_VERSION,
        "goal": "生成扁平化智能迁移目录，不保留 from_phone/from_laptop 等原始来源层级。",
        "constraints": [
            "高/中风险文件必须进入隐私相关目录。",
            "目标路径必须是相对路径，不能包含 .. 或绝对路径。",
            "目标路径不应以 from_phone、from_laptop、mixed_duplicates、sensitive_samples 开头。",
            "同名冲突需要通过语义化文件名或后缀区分。",
        ],
        "total_file_count": len(files),
        "context_file_count": len(context_files),
        "files": context_files,
    }


def _estimate_cost(context: dict) -> dict:
    chars = len(json.dumps(context, ensure_ascii=False))
    input_tokens_min = math.ceil(chars * 0.45)
    input_tokens_max = math.ceil(chars * 0.9)
    output_tokens_min = max(500, context["context_file_count"] * 60)
    output_tokens_max = max(1200, context["context_file_count"] * 130)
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
    }


def directory_plan_preview(
    session_id: str | None = None,
    provider_id: str | None = None,
) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "supported": False,
            "error_code": "scan_required",
            "error_message": "请先完成扫描。",
        }
    context = _context(session["session_id"])
    provider, _notice, paid_required, _error_code = _select_provider(provider_id, allow_paid=True)
    provider_status = _provider_status(provider) if provider else {}
    estimate = _estimate_cost(context) if provider and provider["id"] == "deepseek_v4_pro" else {
        "estimated_input_tokens_min": 0,
        "estimated_input_tokens_max": 0,
        "estimated_output_tokens_min": 0,
        "estimated_output_tokens_max": 0,
        "estimated_cost_min": 0,
        "estimated_cost_max": 0,
        "currency": "CNY",
        "pricing_basis": "当前供应商暂不支持价格预估",
    }
    return {
        "session_id": session["session_id"],
        "status": "ready",
        "supported": True,
        "provider": provider_status,
        "paid_confirmation_required": bool(provider_status.get("paid") or paid_required),
        "planner_version": DIRECTORY_PLAN_VERSION,
        "total_file_count": context["total_file_count"],
        "context_file_count": context["context_file_count"],
        "sample_files": context["files"][:10],
        "privacy_notice": "仅发送文件元信息、风险级别和脱敏摘要；不上传全文、不上传图片。",
        "coverage_notice": f"本次规划覆盖 {context['context_file_count']}/{context['total_file_count']} 个文件。",
        **estimate,
    }


def _system_prompt() -> str:
    return (
        "你是 MigrateMate 的智能目录规划助手。"
        "根据脱敏文件元信息和摘要生成新的扁平化迁移目录。"
        "返回严格 JSON，不要 Markdown。字段：tree, items, unmapped_items, rationale。"
        "tree 是目录字符串数组；items 是对象数组，字段 source_path,target_path,reason,confidence。"
        "unmapped_items 是无法可靠归类的 source_path 数组。"
        "target_path 必须是相对路径，必须包含文件名，不能使用 from_phone/from_laptop/mixed_duplicates/sensitive_samples 作为顶层目录。"
        "高/中风险文件必须放入隐私与凭据目录。"
    )


def _mock_plan(session_id: str) -> dict:
    files = list_files(session_id)
    documents = _text_by_path(session_id)
    used: set[str] = set()
    items = []
    unmapped = []
    for item in files:
        document = documents.get(item["path"], {})
        snippet = document.get("snippet") or document.get("text_content", "")[:MAX_SNIPPET_CHARS]
        bucket, reason = _classify_bucket(item, snippet)
        filename = _safe_filename(item["name"])
        target_path = _unique_target(f"{bucket}/{filename}", used)
        confidence = 0.92 if item["risk_level"] in {"high", "medium"} else 0.78
        if bucket == "待确认/未分类":
            unmapped.append(item["path"])
            confidence = 0.45
        items.append(
            {
                "source_path": item["path"],
                "target_path": target_path,
                "reason": reason,
                "confidence": confidence,
            }
        )
    tree = sorted({str(PurePosixPath(item["target_path"]).parent) + "/" for item in items})
    return {
        "tree": tree,
        "items": items,
        "unmapped_items": unmapped,
        "rationale": "本地 mock 规划按文件名、路径、摘要和风险等级生成扁平化智能目录，用于无 API key 时稳定演示。",
    }


def _sanitize_model_plan(session_id: str, raw: dict) -> dict:
    files = list_files(session_id)
    by_path = {item["path"]: item for item in files}
    used: set[str] = set()
    items = []
    seen_sources = set()
    raw_items = raw.get("items") if isinstance(raw.get("items"), list) else []
    for raw_item in raw_items:
        source_path = str(raw_item.get("source_path") or "")
        item = by_path.get(source_path)
        if not item or source_path in seen_sources:
            continue
        target = PurePosixPath(str(raw_item.get("target_path") or ""))
        parts = [part for part in target.parts if part not in {"", ".", ".."}]
        blocked = {"from_phone", "from_laptop", "mixed_duplicates", "sensitive_samples"}
        if not parts or parts[0] in blocked or target.is_absolute():
            bucket, _reason = _classify_bucket(item)
            parts = [*PurePosixPath(bucket).parts, _safe_filename(item["name"])]
        if len(parts) == 1:
            bucket, _reason = _classify_bucket(item)
            parts = [*PurePosixPath(bucket).parts, parts[0]]
        if item["risk_level"] == "high":
            parts = [*"隐私与凭据/高风险待确认".split("/"), parts[-1]]
        elif item["risk_level"] == "medium" or source_path.startswith("sensitive_samples/"):
            parts = [*"隐私与凭据/个人信息待确认".split("/"), parts[-1]]
        safe_parts = [_safe_segment(part) for part in parts[:-1]]
        safe_name = _safe_filename(parts[-1])
        target_path = _unique_target(PurePosixPath(*safe_parts, safe_name).as_posix(), used)
        seen_sources.add(source_path)
        items.append(
            {
                "source_path": source_path,
                "target_path": target_path,
                "reason": redact_sensitive(raw_item.get("reason") or "AI 规划目录映射。")[:180],
                "confidence": _confidence(raw_item.get("confidence")),
            }
        )
    for item in files:
        if item["path"] in seen_sources:
            continue
        bucket, reason = _classify_bucket(item)
        target_path = _unique_target(f"{bucket}/{_safe_filename(item['name'])}", used)
        items.append({"source_path": item["path"], "target_path": target_path, "reason": reason, "confidence": 0.52})
    tree = sorted({str(PurePosixPath(item["target_path"]).parent) + "/" for item in items})
    unmapped = [
        str(path)
        for path in raw.get("unmapped_items", [])
        if str(path) in by_path
    ]
    return {
        "tree": tree,
        "items": items,
        "unmapped_items": unmapped,
        "rationale": redact_sensitive(raw.get("rationale") or "AI 已生成扁平化目录规划。")[:500],
    }


def _cache_key(context: dict, provider: dict) -> str:
    raw = json.dumps(
        {
            "planner_version": DIRECTORY_PLAN_VERSION,
            "provider_id": provider["id"],
            "model_name": _model_name(provider),
            "context": context,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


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


def run_directory_plan(
    session_id: str | None = None,
    provider_id: str | None = None,
    allow_paid: bool = False,
    confirmed: bool = False,
) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "error_code": "scan_required",
            "error_message": "请先完成扫描。",
            "tree": [],
            "items": [],
            "unmapped_items": [],
        }
    preview = directory_plan_preview(session["session_id"], provider_id)
    if not confirmed:
        return {
            **preview,
            "status": "confirmation_required",
            "error_code": "directory_plan_confirmation_required",
            "error_message": "请确认脱敏规划范围后再生成智能目录。",
        }
    provider, notice, paid_required, error_code = _select_provider(provider_id, allow_paid)
    if provider is None or paid_required:
        return save_directory_plan(
            session["session_id"],
            {
                "status": "paid_confirmation_required",
                "stage": "blocked",
                "provider_id": provider_id or "",
                "error_code": error_code or "paid_confirmation_required",
                "error_message": "当前模型需要付费确认。",
                "total_file_count": preview["total_file_count"],
                "estimated_cost_min": preview["estimated_cost_min"],
                "estimated_cost_max": preview["estimated_cost_max"],
            },
        )
    if provider["tier"] == "paid" and not _configured(provider):
        return save_directory_plan(
            session["session_id"],
            {
                "status": "not_configured",
                "stage": "blocked",
                "provider_id": provider["id"],
                "model_name": _model_name(provider),
                "error_code": "provider_not_configured",
                "error_message": f"{provider['name']} 尚未配置 API key。",
                "total_file_count": preview["total_file_count"],
                "estimated_cost_min": preview["estimated_cost_min"],
                "estimated_cost_max": preview["estimated_cost_max"],
            },
        )

    context = _context(session["session_id"])
    cache_key = _cache_key(context, provider)
    existing = directory_plan_summary(session["session_id"])
    if existing.get("status") == "completed" and existing.get("cache_key") == cache_key:
        return {**existing, "cached": True}

    base = {
        "status": "running",
        "stage": "calling_model",
        "provider_id": provider["id"],
        "model_name": _model_name(provider),
        "planner_version": DIRECTORY_PLAN_VERSION,
        "directory_plan_source": "mock" if os.environ.get("MIGRATEMATE_AI_FORCE_MOCK") == "1" or not _configured(provider) else "ai",
        "total_file_count": context["total_file_count"],
        "estimated_cost_min": preview["estimated_cost_min"],
        "estimated_cost_max": preview["estimated_cost_max"],
        "cache_key": cache_key,
    }
    save_directory_plan(session["session_id"], base)
    try:
        usage = {"prompt_tokens": 0, "completion_tokens": 0}
        if os.environ.get("MIGRATEMATE_AI_FORCE_MOCK") == "1" or not _configured(provider):
            plan = _mock_plan(session["session_id"])
            usage = {
                "prompt_tokens": math.ceil(len(json.dumps(context, ensure_ascii=False)) * 0.65),
                "completion_tokens": max(600, context["total_file_count"] * 70),
            }
        else:
            raw_plan, usage = call_provider_json_with_usage(
                provider,
                _system_prompt(),
                context,
                timeout=120,
                max_tokens=4000,
                thinking_disabled=True,
            )
            plan = _sanitize_model_plan(session["session_id"], raw_plan)
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        return save_directory_plan(
            session["session_id"],
            {
                **base,
                "status": "completed",
                "stage": "completed",
                "tree": plan["tree"],
                "items": plan["items"],
                "unmapped_items": plan["unmapped_items"],
                "planned_file_count": len(plan["items"]),
                "unmapped_file_count": len(plan["unmapped_items"]),
                "rationale": plan["rationale"] + (f" {notice}" if notice else ""),
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "actual_cost": _provider_cost(provider, prompt_tokens, completion_tokens),
            },
        )
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as exc:
        return save_directory_plan(
            session["session_id"],
            {
                **base,
                "status": "failed",
                "stage": "failed",
                "error_code": "directory_plan_failed",
                "error_message": _safe_error_message(exc),
            },
        )
