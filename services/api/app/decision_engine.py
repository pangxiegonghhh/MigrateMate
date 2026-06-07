from __future__ import annotations

from pathlib import PurePosixPath

from storage import duplicate_summary, get_scan_session, list_files, risk_summary, version_summary


PRIORITY_RANK = {"critical": 3, "high": 2, "medium": 1, "low": 0}


def _format_bytes(bytes_count: int) -> str:
    if bytes_count < 1024:
        return f"{bytes_count} B"
    if bytes_count < 1024 * 1024:
        return f"{bytes_count / 1024:.1f} KB"
    return f"{bytes_count / 1024 / 1024:.1f} MB"


def _file_name(path: str) -> str:
    return PurePosixPath(path).name


def _rec(
    rec_id: str,
    rec_type: str,
    priority: str,
    title: str,
    reason: str,
    target_path: str,
    action: str,
    source_count: int,
    evidence: list[str],
    decision_score: int,
) -> dict:
    return {
        "id": rec_id,
        "type": rec_type,
        "priority": priority,
        "title": title,
        "reason": reason,
        "target_path": target_path,
        "action": action,
        "source_count": source_count,
        "evidence": evidence[:5],
        "decision_score": decision_score,
        "status": "pending",
    }


def _duplicate_cards(session_id: str) -> list[dict]:
    summary = duplicate_summary(session_id)
    if summary["status"] == "not_started":
        return []

    cards = []
    exact = summary["exact_duplicates"]
    if exact["group_count"]:
        samples = []
        for group in summary["groups"]:
            if group["group_type"] != "exact_sha256":
                continue
            kept = next((item["path"] for item in group["items"] if item["role"] == "representative"), group["representative_path"])
            duplicates = [item["path"] for item in group["items"] if item["role"] != "representative"]
            samples.append(f"保留 {kept}；清理 {', '.join(duplicates[:2])}")
        cards.append(
            _rec(
                "rec-duplicate-exact",
                "cleanup_duplicates",
                "high",
                f"清理 {exact['duplicate_file_count']} 个完全重复文件",
                f"{exact['group_count']} 组文件 sha256 完全一致，可回收约 {_format_bytes(exact['reclaimable_bytes'])}。",
                "待清理/重复文件/",
                "保留每组代表文件，其余移入待清理目录。",
                exact["duplicate_file_count"],
                samples,
                92,
            )
        )

    near = summary["near_images"]
    if near["group_count"]:
        samples = [
            f"{group['title']}：{', '.join(item['path'] for item in group['items'][:3])}"
            for group in summary["groups"]
            if group["group_type"] == "near_image"
        ]
        cards.append(
            _rec(
                "rec-duplicate-near-image",
                "review_near_duplicates",
                "medium",
                f"复核 {near['group_count']} 组近重图片",
                f"图片结构相似度超过 {near['threshold']}，建议迁移前只保留清晰或代表版本。",
                "照片精选/待复核近重/",
                "移入复核区，由用户确认保留哪一张。",
                near["file_count"],
                samples,
                74,
            )
        )
    return cards


def _version_cards(session_id: str) -> list[dict]:
    summary = version_summary(session_id)
    if summary["status"] == "not_started":
        return []

    cards = []
    for index, group in enumerate(summary["groups"][:4], start=1):
        older = [item["path"] for item in group["items"] if item["path"] != group["recommended_path"]]
        confidence = int(round(group["confidence"] * 100))
        cards.append(
            _rec(
                f"rec-version-{index:03d}",
                "keep_latest",
                "high" if group["confidence"] >= 0.82 else "medium",
                f"保留最新版：{_file_name(group['recommended_path'])}",
                f"同组 {group['member_count']} 份文件主体相近，版本词、mtime 和内容指纹推荐保留该文件。",
                group["recommended_path"],
                "保留推荐版本，其余版本移入旧版备份。",
                max(group["member_count"] - 1, 1),
                [f"推荐置信度 {confidence}%", f"旧版/同组：{', '.join(older[:3])}"],
                min(95, 70 + confidence // 4),
            )
        )
    return cards


def _risk_cards(session_id: str) -> list[dict]:
    summary = risk_summary(session_id)
    if summary["status"] == "not_started":
        return []

    findings_by_path: dict[str, list[dict]] = {}
    for finding in summary["findings"]:
        findings_by_path.setdefault(finding["path"], []).append(finding)

    cards = []
    high_paths = sorted(
        path for path, findings in findings_by_path.items() if any(item["risk_level"] == "high" for item in findings)
    )
    if high_paths:
        cards.append(
            _rec(
                "rec-risk-high",
                "isolate_risk",
                "critical",
                f"隔离 {len(high_paths)} 个高风险文件",
                "命中 token、API key、密码或连接串等敏感凭据，迁移前应先移入隐私区确认。",
                "隐私区/待确认/高风险/",
                "默认不进入普通迁移目录，等待用户确认或脱敏。",
                len(high_paths),
                high_paths,
                98,
            )
        )

    medium_paths = sorted(
        path
        for path, findings in findings_by_path.items()
        if path not in high_paths and any(item["risk_level"] == "medium" for item in findings)
    )
    if medium_paths:
        cards.append(
            _rec(
                "rec-risk-medium",
                "review_private_files",
                "high",
                f"复核 {len(medium_paths)} 个个人信息文件",
                "命中身份证、手机号、邮箱、学号或成绩单线索，建议放入隐私区而不是普通资料目录。",
                "隐私区/待确认/个人信息/",
                "迁移前展示脱敏片段，由用户确认是否带走。",
                len(medium_paths),
                medium_paths,
                88,
            )
        )
    return cards


def _tree_card(session_id: str) -> list[dict]:
    files = list_files(session_id)
    if not files:
        return []

    buckets = {
        "学习资料": 0,
        "比赛报名": 0,
        "隐私区": 0,
        "照片精选": 0,
        "项目资料": 0,
    }
    for item in files:
        path = item["path"]
        extension = item["extension"]
        if path.startswith("sensitive_samples/") or item["risk_level"] in {"high", "medium"}:
            buckets["隐私区"] += 1
        elif "/Study/" in path or "课程" in path or "学习" in path:
            buckets["学习资料"] += 1
        elif "/Apply/" in path or "报名" in path or "简历" in path or "比赛" in path:
            buckets["比赛报名"] += 1
        elif extension in {".svg", ".png", ".jpg", ".jpeg", ".webp", ".heic"}:
            buckets["照片精选"] += 1
        elif "/Project/" in path:
            buckets["项目资料"] += 1

    evidence = [f"{name}: {count} 个文件" for name, count in buckets.items() if count]
    return [
        _rec(
            "rec-rebuild-tree",
            "rebuild_tree",
            "medium",
            "重构为 5 个迁移目录",
            "按学习、报名、隐私、照片和项目资料整理后，导出目录更接近用户真实迁移动作。",
            "学习资料/、比赛报名/、隐私区/、照片精选/、项目资料/",
            "生成目录计划，Day 13 再执行真实复制和 manifest 写回。",
            len(files),
            evidence,
            70,
        )
    ]


def build_recommendations(session_id: str | None = None) -> dict:
    session = get_scan_session(session_id)
    if not session:
        return {
            "session_id": None,
            "status": "not_started",
            "summary": {
                "total": 0,
                "critical": 0,
                "high": 0,
                "medium": 0,
                "low": 0,
            },
            "recommendations": [],
            "inputs": {
                "duplicates": "not_started",
                "versions": "not_started",
                "risks": "not_started",
            },
        }

    cards = []
    cards.extend(_risk_cards(session["session_id"]))
    cards.extend(_duplicate_cards(session["session_id"]))
    cards.extend(_version_cards(session["session_id"]))
    cards.extend(_tree_card(session["session_id"]))
    cards = sorted(
        cards,
        key=lambda item: (PRIORITY_RANK[item["priority"]], item["decision_score"], item["source_count"]),
        reverse=True,
    )

    priority_counts = {name: 0 for name in ["critical", "high", "medium", "low"]}
    for card in cards:
        priority_counts[card["priority"]] += 1

    duplicate_state = duplicate_summary(session["session_id"])["status"]
    version_state = version_summary(session["session_id"])["status"]
    risk_state = risk_summary(session["session_id"])["status"]
    return {
        "session_id": session["session_id"],
        "status": "completed" if cards else "waiting_for_analysis",
        "summary": {
            "total": len(cards),
            **priority_counts,
        },
        "recommendations": cards,
        "inputs": {
            "duplicates": duplicate_state,
            "versions": version_state,
            "risks": risk_state,
        },
    }
