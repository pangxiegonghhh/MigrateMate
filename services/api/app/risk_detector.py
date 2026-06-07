from __future__ import annotations

import importlib.util
import re
import shutil

from storage import (
    get_scan_session,
    list_text_documents,
    risk_summary,
    save_risk_analysis,
)
from text_extractor import extract_texts


RULE_VERSION = "day11-local-risk-rules-v1"


RULES = [
    {
        "risk_type": "secret_api_key",
        "reason": "API Key 暴露",
        "risk_level": "high",
        "pattern": re.compile(r"(?:api_key|API_KEY)\s*[:=]\s*([A-Za-z0-9_\-]{10,})"),
        "detector": "local_secret_regex",
        "confidence": 0.96,
    },
    {
        "risk_type": "secret_token",
        "reason": "访问 token 暴露",
        "risk_level": "high",
        "pattern": re.compile(r"(?:token)\s*[:=]\s*([A-Za-z0-9_\-]{10,})", re.IGNORECASE),
        "detector": "local_secret_regex",
        "confidence": 0.94,
    },
    {
        "risk_type": "secret_password",
        "reason": "密码字段暴露",
        "risk_level": "high",
        "pattern": re.compile(r"(?:password|PASSWORD)\s*[:=]\s*([^\s,;]+)"),
        "detector": "local_secret_regex",
        "confidence": 0.92,
    },
    {
        "risk_type": "secret_private_key_hint",
        "reason": "私钥线索暴露",
        "risk_level": "high",
        "pattern": re.compile(r"(?:private_key_hint)\s*[:=]\s*([A-Za-z0-9_\-]+)", re.IGNORECASE),
        "detector": "local_secret_regex",
        "confidence": 0.9,
    },
    {
        "risk_type": "secret_connection_url",
        "reason": "数据库连接串暴露",
        "risk_level": "high",
        "pattern": re.compile(r"(?:DATABASE_URL)\s*=\s*([^\s]+)"),
        "detector": "local_secret_regex",
        "confidence": 0.88,
    },
    {
        "risk_type": "pii_id_card",
        "reason": "身份证号暴露",
        "risk_level": "medium",
        "pattern": re.compile(r"\b([1-9]\d{5}(?:19|20)\d{2}\d{2}\d{2}\d{4})\b"),
        "detector": "local_pii_regex",
        "confidence": 0.93,
    },
    {
        "risk_type": "pii_phone",
        "reason": "手机号暴露",
        "risk_level": "medium",
        "pattern": re.compile(r"\b(1[3-9]\d{9})\b"),
        "detector": "local_pii_regex",
        "confidence": 0.86,
    },
    {
        "risk_type": "pii_email",
        "reason": "邮箱地址暴露",
        "risk_level": "medium",
        "pattern": re.compile(r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b"),
        "detector": "local_pii_regex",
        "confidence": 0.84,
    },
    {
        "risk_type": "pii_student_id",
        "reason": "学号暴露",
        "risk_level": "medium",
        "pattern": re.compile(r"(?:学号[:：]\s*)(\d{8,12})"),
        "detector": "local_pii_regex",
        "confidence": 0.82,
    },
    {
        "risk_type": "pii_grade_report",
        "reason": "成绩单信息暴露",
        "risk_level": "medium",
        "pattern": re.compile(r"(成绩单|课程[:：].*(?:机器学习|嵌入式|产品设计).*\d{2})"),
        "detector": "local_pii_regex",
        "confidence": 0.78,
    },
]


def _detector_status() -> dict:
    return {
        "local_rules": {
            "status": "available",
            "rule_version": RULE_VERSION,
        },
        "presidio": {
            "status": "available" if importlib.util.find_spec("presidio_analyzer") else "unavailable",
            "mode": "reserved_adapter",
        },
        "gitleaks": {
            "status": "available" if shutil.which("gitleaks") else "unavailable",
            "mode": "reserved_cli_adapter",
        },
    }


def _mask_value(value: str, risk_type: str) -> str:
    value = value.strip()
    if risk_type.startswith("secret_"):
        if len(value) <= 10:
            return f"{value[:2]}******"
        return f"{value[:7]}******{value[-4:]}"
    if risk_type == "pii_phone" and len(value) >= 5:
        return f"{value[:3]}******{value[-2:]}"
    if risk_type == "pii_id_card" and len(value) >= 10:
        return f"{value[:6]}********{value[-4:]}"
    if risk_type == "pii_email" and "@" in value:
        name, domain = value.split("@", 1)
        return f"{name[:2]}***@{domain}"
    if len(value) <= 6:
        return "***"
    return f"{value[:2]}***{value[-2:]}"


def _snippet(text: str, start: int, end: int) -> str:
    left = max(0, start - 40)
    right = min(len(text), end + 40)
    return re.sub(r"\s+", " ", text[left:right]).strip()


def _finding_for_match(document: dict, rule: dict, match: re.Match[str]) -> dict:
    value = match.group(1) if match.groups() else match.group(0)
    masked_value = _mask_value(value, rule["risk_type"])
    return {
        "file_id": document["file_id"],
        "path": document["path"],
        "name": document["name"],
        "risk_type": rule["risk_type"],
        "risk_level": rule["risk_level"],
        "masked_value": masked_value,
        "snippet": f"{rule['reason']}，已脱敏显示：{masked_value}",
        "detector": rule["detector"],
        "confidence": rule["confidence"],
    }


def _dedupe_findings(findings: list[dict]) -> list[dict]:
    seen = set()
    deduped = []
    for finding in findings:
        key = (finding["path"], finding["risk_type"], finding["masked_value"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(finding)
    return deduped


def analyze_risks(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return risk_summary(session_id)

    documents = list_text_documents(session["session_id"])
    if not documents:
        extract_texts(session["session_id"])
        documents = list_text_documents(session["session_id"])

    findings = []
    for document in documents:
        text = document["text_content"]
        for rule in RULES:
            for match in rule["pattern"].finditer(text):
                findings.append(_finding_for_match(document, rule, match))

    analysis = {
        "session_id": session["session_id"],
        "status": "completed",
        "rule_version": RULE_VERSION,
        "detectors": _detector_status(),
        "findings": _dedupe_findings(findings),
    }
    return save_risk_analysis(session["session_id"], analysis)
