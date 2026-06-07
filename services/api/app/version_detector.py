from __future__ import annotations

from collections import defaultdict
from difflib import SequenceMatcher
import re

from storage import (
    get_scan_session,
    list_files,
    save_version_analysis,
    version_summary,
)


VERSION_EXTENSIONS = [".pdf", ".doc", ".docx", ".txt", ".md"]
MIN_NAME_SIMILARITY = 0.74


def _name_without_extension(name: str) -> str:
    return re.sub(r"\.[^.]+$", "", name.strip(), flags=re.IGNORECASE)


def _normalize_name(name: str) -> str:
    value = _name_without_extension(name).lower()
    value = value.replace("resume", "简历")
    value = value.replace("cv", "简历")
    value = re.sub(r"20\d{2}[-_年.]?\d{1,2}[-_月.]?\d{0,2}日?", "", value)
    value = re.sub(r"final[-_\s]*v\d+", "", value)
    value = re.sub(r"\bv\d+\b", "", value)
    value = re.sub(r"最终版\d*", "", value)
    value = re.sub(r"提交版|定稿|最新版|最终|final|草稿|draft|旧版|old|copy|副本|备份|电脑备份", "", value)
    value = re.sub(r"[\s_\-()[\]（）【】.]+", "", value)
    return value


def _version_tokens(name: str) -> list[str]:
    lower = name.lower()
    tokens = []
    if re.search(r"final[-_\s]*v\d+", lower):
        tokens.append("final-v")
    tokens.extend(re.findall(r"\bv\d+\b", lower))
    if "最终版" in name:
        tokens.append("最终版")
    if "提交版" in name:
        tokens.append("提交版")
    if "最新版" in name:
        tokens.append("最新版")
    if "final" in lower and "final-v" not in tokens:
        tokens.append("final")
    if "草稿" in name or "draft" in lower:
        tokens.append("草稿")
    if "旧版" in name or "old" in lower:
        tokens.append("旧版")
    if "copy" in lower or "副本" in name or "备份" in name:
        tokens.append("副本/备份")
    return tokens or ["未标注版本词"]


def _version_score(item: dict) -> int:
    name = item["name"]
    lower = name.lower()
    score = 0
    if re.search(r"final[-_\s]*v2\b", lower):
        score += 70
    elif re.search(r"final[-_\s]*v\d+", lower):
        score += 58
    for version in re.findall(r"\bv(\d+)\b", lower):
        score += int(version) * 12
    final_number = re.search(r"最终版(\d+)", name)
    if final_number:
        score += 36 + int(final_number.group(1)) * 6
    elif "最终版" in name:
        score += 34
    if "提交版" in name:
        score += 72
    if "最新版" in name:
        score += 52
    if "final" in lower:
        score += 16
    if "草稿" in name or "draft" in lower:
        score -= 42
    if "旧版" in name or "old" in lower:
        score -= 28
    if "copy" in lower or "副本" in name or "备份" in name:
        score -= 18
    return score


def _is_duplicate_only(item: dict, sha_counts: dict[str, int]) -> bool:
    tokens = set(_version_tokens(item["name"]))
    return sha_counts.get(item["sha256"], 0) > 1 and bool(tokens & {"副本/备份"})


def _similarity(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    return SequenceMatcher(None, left, right).ratio()


def _cluster_items(items: list[dict]) -> list[list[dict]]:
    buckets: dict[str, list[dict]] = defaultdict(list)
    for item in items:
        normalized = _normalize_name(item["name"])
        if not normalized:
            continue
        placed = False
        for key in list(buckets):
            if _similarity(normalized, key) >= MIN_NAME_SIMILARITY:
                buckets[key].append({**item, "normalized_name": normalized})
                placed = True
                break
        if not placed:
            buckets[normalized].append({**item, "normalized_name": normalized})
    return [members for members in buckets.values() if len(members) >= 2]


def _mtime_key(item: dict) -> str:
    return item.get("mtime") or ""


def _item_role(item: dict, recommended: dict) -> str:
    if item["path"] == recommended["path"]:
        return "recommended"
    if item["sha256"] == recommended["sha256"]:
        return "same_content_duplicate"
    return "older_version"


def _version_label(item: dict) -> str:
    tokens = _version_tokens(item["name"])
    return " / ".join(tokens)


def _group_title(recommended: dict, count: int) -> str:
    return f"版本冲突：{recommended['name']} 等 {count} 份"


def _build_group(index: int, members: list[dict]) -> dict | None:
    distinct_sha = {item["sha256"] for item in members}
    if len(distinct_sha) < 2:
        return None

    ranked = sorted(
        members,
        key=lambda item: (_version_score(item), _mtime_key(item), item["size_bytes"]),
        reverse=True,
    )
    recommended = ranked[0]
    ordered = sorted(
        members,
        key=lambda item: (
            0 if item["path"] == recommended["path"] else 1,
            -_version_score(item),
            item["path"],
        ),
    )
    normalized_names = sorted({item["normalized_name"] for item in members})
    confidence = min(0.96, 0.72 + len(members) * 0.05 + (0.08 if len(distinct_sha) > 1 else 0))

    items = []
    for item in ordered:
        evidence = {
            "normalized_name": item["normalized_name"],
            "version_tokens": _version_tokens(item["name"]),
            "version_score": _version_score(item),
            "mtime": item["mtime"],
            "sha256_prefix": item["sha256"][:12],
            "same_sha_as_recommended": item["sha256"] == recommended["sha256"],
        }
        items.append(
            {
                **item,
                "role": _item_role(item, recommended),
                "version_label": _version_label(item),
                "evidence": evidence,
            }
        )

    return {
        "group_id": f"version:{index:03d}",
        "title": _group_title(recommended, len(items)),
        "reason": "文件名主体相近，但版本词、mtime 或内容指纹显示它们是同一材料的不同版本。",
        "representative_path": recommended["path"],
        "member_count": len(items),
        "recommended_path": recommended["path"],
        "confidence": round(confidence, 2),
        "normalized_names": normalized_names,
        "items": items,
    }


def analyze_versions(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return version_summary(session_id)

    files = list_files(session["session_id"])
    sha_counts: dict[str, int] = defaultdict(int)
    for item in files:
        sha_counts[item["sha256"]] += 1

    candidates = [
        item
        for item in files
        if item["extension"] in VERSION_EXTENSIONS and not _is_duplicate_only(item, sha_counts)
    ]
    groups = []
    for members in _cluster_items(candidates):
        group = _build_group(len(groups) + 1, members)
        if group:
            groups.append(group)

    policy = {
        "name_strategy": "normalized_filename_similarity",
        "min_name_similarity": MIN_NAME_SIMILARITY,
        "version_extensions": VERSION_EXTENSIONS,
        "version_tokens": ["final-v2", "v2", "最终版", "提交版", "草稿", "副本/备份"],
        "recommendation_strategy": "version_token_score_then_mtime",
    }
    analysis = {
        "session_id": session["session_id"],
        "status": "completed",
        "policy": policy,
        "groups": groups,
    }
    return save_version_analysis(session["session_id"], analysis)
