from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import urllib.error
import urllib.request
from pathlib import Path

import certifi

from decision_engine import build_recommendations
from storage import ai_review_summary, get_scan_session, now_iso, save_ai_review


PROMPT_VERSION = "ai-review-v1"
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILES = (PROJECT_ROOT / ".env", PROJECT_ROOT / ".env.local")
REVIEWABLE_TYPES = {
    "cleanup_duplicates",
    "review_near_duplicates",
    "keep_latest",
    "isolate_risk",
    "review_private_files",
    "rebuild_tree",
}


PROVIDERS = [
    {
        "id": "deepseek_v4_pro",
        "name": "DeepSeek V4 Pro",
        "model": "deepseek-v4-pro",
        "tier": "paid",
        "env_key": "DEEPSEEK_API_KEY",
        "model_env": "DEEPSEEK_MODEL",
        "base_url_env": "DEEPSEEK_BASE_URL",
        "base_url": "https://api.deepseek.com/chat/completions",
        "quota_query": "unsupported",
        "quota_status": "unknown",
    },
    {
        "id": "zhipu_glm_flash",
        "name": "智谱 GLM Air",
        "model": "glm-4.5-air",
        "tier": "paid",
        "env_key": "ZHIPU_API_KEY",
        "model_env": "ZHIPU_MODEL",
        "base_url_env": "ZHIPU_BASE_URL",
        "base_url": "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "quota_query": "unsupported",
        "quota_status": "unknown",
        "quota_exhausted_codes": ["1113"],
    },
    {
        "id": "aliyun_bailian_qwen",
        "name": "阿里百炼 Qwen",
        "model": "qwen-plus",
        "tier": "trial_quota",
        "env_key": "DASHSCOPE_API_KEY",
        "quota_query": "unsupported",
        "quota_status": "unknown",
        "quota_exhausted_codes": ["AllocationQuota.FreeTierOnly"],
    },
    {
        "id": "siliconflow_free_qwen",
        "name": "SiliconFlow Qwen Free",
        "model": "Qwen/Qwen2.5-7B-Instruct",
        "tier": "free_model",
        "env_key": "SILICONFLOW_API_KEY",
        "quota_query": "unsupported",
        "quota_status": "unknown",
    },
    {
        "id": "generic_openai_compatible",
        "name": "自定义 OpenAI-compatible",
        "model": "custom",
        "tier": "paid",
        "env_key": "OPENAI_COMPATIBLE_API_KEY",
        "base_url_env": "OPENAI_COMPATIBLE_BASE_URL",
        "quota_query": "unsupported",
        "quota_status": "unknown",
    },
]


def _load_local_env() -> None:
    for path in ENV_FILES:
        if not path.exists():
            continue
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip("\"'")
            if key and key not in os.environ:
                os.environ[key] = value


_load_local_env()


SENSITIVE_PATTERNS = [
    (re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"), "[PHONE]"),
    (re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"), "[CN_ID]"),
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL]"),
    (re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|secret|bearer)\s*[:=]\s*['\"]?[A-Za-z0-9._\-]{8,}"), r"\1=[REDACTED]"),
    (re.compile(r"sk-[A-Za-z0-9]{12,}"), "[API_KEY]"),
]


def redact_sensitive(value: object) -> str:
    text = "" if value is None else str(value)
    for pattern, replacement in SENSITIVE_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _configured(provider: dict) -> bool:
    key_name = provider.get("env_key")
    if not key_name:
        return False
    return bool(os.environ.get(key_name))


def _provider_status(provider: dict) -> dict:
    configured = _configured(provider)
    quota_status = provider.get("quota_status", "unknown")
    paid = provider["tier"] == "paid"
    model_name = os.environ.get(provider.get("model_env", ""), provider["model"])
    if os.environ.get("MIGRATEMATE_AI_FORCE_ALL_FREE_EXHAUSTED") == "1" and provider["tier"] != "paid":
        quota_status = "exhausted"
    elif os.environ.get("MIGRATEMATE_AI_FORCE_FREE_EXHAUSTED") == "1" and provider["id"] == "zhipu_glm_flash":
        quota_status = "exhausted"
    return {
        "id": provider["id"],
        "name": provider["name"],
        "model": model_name,
        "tier": provider["tier"],
        "configured": configured,
        "quota_status": quota_status,
        "quota_remaining": None,
        "quota_label": (
            "额度状态未知"
            if paid and quota_status == "unknown"
            else "免费额度未知"
            if quota_status == "unknown"
            else "额度已耗尽"
        ),
        "paid": paid,
        "default": provider["id"] == os.environ.get("AI_DEFAULT_PROVIDER"),
    }


def providers_status() -> dict:
    providers = [_provider_status(provider) for provider in PROVIDERS]
    return {
        "status": "completed",
        "providers": providers,
        "notes": [
            "精确剩余额度只有供应商官方 API 支持时才会显示。",
            "API key 仅从环境变量读取，不写入 SQLite 或日志。",
        ],
    }


def test_provider(provider_id: str | None = None) -> dict:
    default_provider_id = os.environ.get("AI_DEFAULT_PROVIDER")
    provider = next(
        (item for item in PROVIDERS if item["id"] == (provider_id or default_provider_id)),
        PROVIDERS[0],
    )
    status = _provider_status(provider)
    if provider["tier"] == "paid" and not status["configured"]:
        return {**status, "status": "not_configured", "ok": False, "message": "付费模型未配置，且不会自动调用。"}
    if status["quota_status"] == "exhausted":
        return {**status, "status": "quota_exhausted", "ok": False, "message": "免费额度不可用。"}
    if not status["configured"]:
        return {**status, "status": "local_mock", "ok": True, "message": "未配置 API key，将使用本地模拟复核。"}
    if provider["id"] in {"zhipu_glm_flash", "deepseek_v4_pro"} and os.environ.get("MIGRATEMATE_AI_FORCE_MOCK") != "1":
        try:
            _call_openai_compatible(
                provider,
                {
                    "id": "provider-test",
                    "type": "rebuild_tree",
                    "priority": "low",
                    "title": "模型连接测试",
                    "action": "确认模型能返回结构化 JSON。",
                    "target_path": "测试/",
                    "source_count": 1,
                    "decision_score": 50,
                    "evidence": ["这是脱敏后的连接测试，不包含真实文件内容。"],
                },
            )
        except Exception as exc:  # noqa: BLE001 - surfaced as local diagnostic.
            error_status, message = _classify_provider_error(exc, provider)
            return {
                **status,
                "status": error_status,
                "ok": False,
                "quota_status": "exhausted" if error_status == "quota_exhausted" else status["quota_status"],
                "quota_label": "免费额度已耗尽" if error_status == "quota_exhausted" else status["quota_label"],
                "message": message,
            }
    return {**status, "status": "ready", "ok": True, "message": "供应商已配置。"}


def _find_provider(provider_id: str | None) -> dict | None:
    if not provider_id:
        return None
    return next((item for item in PROVIDERS if item["id"] == provider_id), None)


def _select_provider(
    provider_id: str | None = None,
    allow_paid: bool = False,
) -> tuple[dict | None, str | None, bool, str | None]:
    if os.environ.get("MIGRATEMATE_AI_FORCE_ALL_FREE_EXHAUSTED") == "1":
        return None, None, True, "all_free_quota_exhausted"
    if not provider_id and os.environ.get("MIGRATEMATE_AI_FORCE_FREE_EXHAUSTED") == "1":
        provider = next(item for item in PROVIDERS if item["id"] == "siliconflow_free_qwen")
        return provider, "智谱免费模型额度不可用，已切换到 SiliconFlow 免费模型", False, None
    provider_id = provider_id or os.environ.get("AI_DEFAULT_PROVIDER")
    requested = _find_provider(provider_id)
    if requested:
        status = _provider_status(requested)
        if requested["tier"] == "paid" and not allow_paid:
            return None, None, True, "paid_confirmation_required"
        if status["quota_status"] == "exhausted":
            return None, f"{requested['name']} 免费额度不可用，请切换模型。", False, "quota_exhausted"
        return requested, None, False, None
    for provider in PROVIDERS:
        if provider["tier"] != "paid":
            return provider, None, False, None
    return None, None, True, "paid_confirmation_required"


def build_review_payload(recommendation: dict) -> dict:
    evidence = [redact_sensitive(item) for item in recommendation.get("evidence", [])[:6]]
    return {
        "recommendation_id": recommendation["id"],
        "type": recommendation["type"],
        "priority": recommendation["priority"],
        "title": redact_sensitive(recommendation["title"]),
        "local_judgment": redact_sensitive(recommendation.get("action") or recommendation["title"]),
        "target_path": redact_sensitive(recommendation.get("target_path")),
        "source_count": recommendation.get("source_count", 0),
        "decision_score": recommendation.get("decision_score", 0),
        "evidence": evidence,
        "prompt_version": PROMPT_VERSION,
    }


def _cache_key(session_id: str, recommendation: dict, provider: dict) -> str:
    payload = build_review_payload(recommendation)
    raw = json.dumps(
        {
            "session_id": session_id,
            "recommendation_id": recommendation["id"],
            "provider": provider["id"],
            "model": _model_name(provider),
            "payload": payload,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _model_name(provider: dict) -> str:
    return os.environ.get(provider.get("model_env", ""), provider["model"])


def _base_url(provider: dict) -> str:
    env_name = provider.get("base_url_env")
    if env_name and os.environ.get(env_name):
        return os.environ[env_name]
    return provider.get("base_url", "")


def _ai_system_prompt() -> str:
    return (
        "你是 MigrateMate 的迁移建议复核助手。"
        "只根据脱敏摘要、文件元信息和本地算法判断进行二次确认，不假设你看过完整原文。"
        "请返回严格 JSON，不要 Markdown。字段：model_review, model_rationale, model_action, confidence。"
        "model_review 只能是：同意、建议人工确认、建议保留两份、建议深度复核。"
        "model_rationale 用一句中文说明理由，避免暴露隐私。model_action 用 agree/manual_confirm/keep_both/deep_review。"
        "confidence 是 0 到 1 的数字。"
    )


def _parse_model_json(text: str) -> dict:
    data = parse_json_content(text)
    required = {"model_review", "model_rationale", "model_action", "confidence"}
    if not isinstance(data, dict) or not required <= data.keys():
        raise ValueError("AI response missing required fields")
    return data


def parse_json_content(text: str) -> dict:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("AI response must be a JSON object")
    return data


def _safe_error_message(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        body = ""
        try:
            body = exc.read().decode("utf-8")[:240]
        except Exception:  # noqa: BLE001 - best-effort diagnostics only.
            body = ""
        return f"HTTP {exc.code} {exc.reason}: {body}".strip()
    if isinstance(exc, urllib.error.URLError):
        return f"URLError: {exc.reason}"
    return f"{type(exc).__name__}: {exc}"


def _classify_provider_error(exc: BaseException, provider: dict | None = None) -> tuple[str, str]:
    provider_name = provider["name"] if provider else "模型"
    if isinstance(exc, urllib.error.HTTPError):
        body = ""
        try:
            body = exc.read().decode("utf-8")[:500]
        except Exception:  # noqa: BLE001 - best-effort diagnostics only.
            pass
        error_code = ""
        error_message = ""
        try:
            error = json.loads(body).get("error", {})
            error_code = str(error.get("code", ""))
            error_message = str(error.get("message", ""))
        except (json.JSONDecodeError, AttributeError):
            pass
        if exc.code == 429 or error_code == "1113":
            return "quota_exhausted", f"{provider_name} 额度或速率限制不可用：{error_message or '请检查账户余额或稍后重试'}"
        if exc.code == 402 or "insufficient balance" in error_message.lower():
            return "quota_exhausted", f"{provider_name} 余额不足：{error_message or '请充值后重试'}"
        if error_code == "1211":
            return "invalid_model", f"智谱模型配置无效：{error_message or '请检查模型代码'}"
        detail = error_message or body or str(exc.reason)
        return "request_failed", f"{provider_name} 请求失败：HTTP {exc.code} {detail}"
    return "request_failed", f"{provider_name} 连接失败：{_safe_error_message(exc)}"


def _https_context() -> ssl.SSLContext:
    ca_file = os.environ.get("SSL_CERT_FILE") or certifi.where()
    return ssl.create_default_context(cafile=ca_file)


def _call_openai_compatible(provider: dict, recommendation: dict) -> dict:
    data = call_provider_json(provider, _ai_system_prompt(), build_review_payload(recommendation))
    required = {"model_review", "model_rationale", "model_action", "confidence"}
    if not required <= data.keys():
        raise ValueError("AI response missing required fields")
    return data


def call_provider_json(provider: dict, system_prompt: str, payload: dict, timeout: int = 30) -> dict:
    result, _usage = call_provider_json_with_usage(provider, system_prompt, payload, timeout=timeout)
    return result


def call_provider_json_with_usage(
    provider: dict,
    system_prompt: str,
    payload: dict,
    timeout: int = 30,
    max_tokens: int | None = None,
    thinking_disabled: bool = False,
) -> tuple[dict, dict]:
    api_key = os.environ.get(provider["env_key"])
    if not api_key:
        raise RuntimeError(f"{provider['env_key']}_missing")
    request_body = {
        "model": _model_name(provider),
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": json.dumps(payload, ensure_ascii=False),
            },
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    if max_tokens:
        request_body["max_tokens"] = max_tokens
    if thinking_disabled and provider["id"] == "deepseek_v4_pro":
        request_body["thinking"] = {"type": "disabled"}
    request = urllib.request.Request(
        _base_url(provider),
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout, context=_https_context()) as response:
        body = json.loads(response.read().decode("utf-8"))
    content = body["choices"][0]["message"]["content"]
    return parse_json_content(content), body.get("usage") or {}


def _mock_review(recommendation: dict) -> tuple[str, str, str, float]:
    rec_type = recommendation.get("type")
    score = recommendation.get("decision_score", 0)
    if rec_type in {"cleanup_duplicates", "review_near_duplicates"}:
        if score >= 90:
            return "同意", "本地相似度和关联数量都较高，适合作为清理候选，但执行前仍保留用户确认。", "agree", 0.88
        return "建议人工确认", "相似度处在灰区，仅凭摘要不足以确认两份文件可合并或删除。", "manual_confirm", 0.63
    if rec_type == "keep_latest":
        return "同意，建议保留最新版", "文件名版本词和修改时间支持本地判断，旧版建议进入备份而非直接删除。", "agree", 0.82
    if rec_type in {"isolate_risk", "review_private_files"}:
        return "同意，建议隔离后人工确认", "命中敏感信息线索，模型不读取原文，因此更适合作隔离提醒而不是自动处置。", "manual_confirm", 0.78
    if rec_type == "rebuild_tree":
        return "同意，目录重构建议可采纳", "目标目录与文件类别匹配，作为迁移后的复查结构比较清晰。", "agree", 0.76
    return "建议人工确认", "当前摘要信息有限，建议用户打开文件或执行深度复核后再决定。", "manual_confirm", 0.58


def _real_review(provider: dict, recommendation: dict) -> tuple[str, str, str, float]:
    if os.environ.get("MIGRATEMATE_AI_FORCE_MOCK") == "1":
        return _mock_review(recommendation)
    if provider["id"] in {"zhipu_glm_flash", "deepseek_v4_pro"} and _configured(provider):
        try:
            data = _call_openai_compatible(provider, recommendation)
            return (
                str(data["model_review"])[:40],
                str(data["model_rationale"])[:180],
                str(data["model_action"])[:40],
                max(0, min(float(data["confidence"]), 1)),
            )
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as exc:
            fallback_review, fallback_reason, fallback_action, fallback_confidence = _mock_review(recommendation)
            return (
                fallback_review,
                f"{fallback_reason}（{provider['name']} 调用失败，已回退本地解释：{_safe_error_message(exc)}）",
                fallback_action,
                min(fallback_confidence, 0.52),
            )
    return _mock_review(recommendation)


def _result_for(session_id: str, recommendation: dict, provider: dict, cached: bool = False) -> dict:
    model_review, model_rationale, model_action, confidence = _real_review(provider, recommendation)
    return {
        "recommendation_id": recommendation["id"],
        "local_judgment": redact_sensitive(recommendation.get("action") or recommendation["title"]),
        "model_review": model_review,
        "model_rationale": model_rationale,
        "model_action": model_action,
        "confidence": confidence,
        "provider_id": provider["id"],
        "model_name": _model_name(provider),
        "cache_key": _cache_key(session_id, recommendation, provider),
        "cached": cached,
    }


def run_ai_review(session_id: str | None = None, provider_id: str | None = None, allow_paid: bool = False) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "error_code": "scan_required",
            "error_message": "Run scan before AI review.",
            "results": [],
        }

    recommendations = [
        item
        for item in build_recommendations(session["session_id"]).get("recommendations", [])
        if item.get("type") in REVIEWABLE_TYPES
    ]
    existing = ai_review_summary(session["session_id"])
    existing_ids = {item["recommendation_id"] for item in existing.get("results", [])}
    recommendation_ids = {item["id"] for item in recommendations}
    force_route = os.environ.get("MIGRATEMATE_AI_FORCE_FREE_EXHAUSTED") == "1" or os.environ.get(
        "MIGRATEMATE_AI_FORCE_ALL_FREE_EXHAUSTED"
    ) == "1"
    same_provider = not provider_id or existing.get("provider_id") == provider_id
    if (
        recommendation_ids
        and recommendation_ids <= existing_ids
        and existing.get("status") == "completed"
        and same_provider
        and not force_route
    ):
        cached_results = [{**item, "cached": 1} for item in existing["results"]]
        return {**existing, "cache_hit_count": len(cached_results), "results": cached_results}

    provider, notice, paid_required, error_code = _select_provider(provider_id, allow_paid)
    if error_code == "quota_exhausted":
        return save_ai_review(
            session["session_id"],
            {
                "status": "quota_exhausted",
                "provider_id": provider_id or "",
                "model_name": "",
                "quota_status": "exhausted",
                "switched_provider_notice": notice,
                "paid_confirmation_required": False,
                "error_code": error_code,
                "error_message": notice or "当前模型免费额度不可用，请切换模型。",
            },
            [],
        )
    if paid_required or provider is None:
        return save_ai_review(
            session["session_id"],
            {
                "status": "paid_confirmation_required",
                "provider_id": "",
                "model_name": "",
                "quota_status": "exhausted",
                "paid_confirmation_required": True,
                "error_code": error_code or "paid_confirmation_required",
                "error_message": "免费/试用模型额度不可用，未自动进入付费模型。",
            },
            [],
        )
    if provider["tier"] == "paid" and not _configured(provider):
        return save_ai_review(
            session["session_id"],
            {
                "status": "not_configured",
                "provider_id": provider["id"],
                "model_name": _model_name(provider),
                "quota_status": "unknown",
                "paid_confirmation_required": False,
                "error_code": "provider_not_configured",
                "error_message": f"{provider['name']} 尚未配置 API key，请先填写 {provider['env_key']}。",
            },
            [],
        )

    started_at = now_iso()
    total_count = len(recommendations)
    run_state = {
        "status": "running",
        "provider_id": provider["id"],
        "model_name": _model_name(provider),
        "quota_status": _provider_status(provider)["quota_status"],
        "switched_provider_notice": notice,
        "paid_confirmation_required": False,
        "cache_hit_count": 0,
        "reviewed_count": 0,
        "total_count": total_count,
        "current_item": recommendations[0]["title"] if recommendations else None,
        "started_at": started_at,
    }
    results: list[dict] = []
    save_ai_review(session["session_id"], run_state, results)
    try:
        for index, recommendation in enumerate(recommendations):
            results.append(_result_for(session["session_id"], recommendation, provider))
            next_item = recommendations[index + 1]["title"] if index + 1 < total_count else None
            save_ai_review(
                session["session_id"],
                {
                    **run_state,
                    "reviewed_count": index + 1,
                    "current_item": next_item,
                },
                results,
            )
    except Exception as exc:  # noqa: BLE001 - persist progress before surfacing failure.
        return save_ai_review(
            session["session_id"],
            {
                **run_state,
                "status": "failed",
                "reviewed_count": len(results),
                "current_item": None,
                "error_code": "review_failed",
                "error_message": _safe_error_message(exc),
            },
            results,
        )
    return save_ai_review(
        session["session_id"],
        {
            **run_state,
            "status": "completed",
            "reviewed_count": total_count,
            "current_item": None,
        },
        results,
    )
