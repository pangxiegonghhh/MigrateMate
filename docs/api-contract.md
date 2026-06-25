# API Contract v0

Day 2 mock API runs at `http://127.0.0.1:8710`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/dataset/summary` | Read Day 3 dataset summary |
| GET | `/storage/summary` | Read Day 5 SQLite persistence summary |
| GET | `/texts/summary` | Read Day 6/7 text extraction and cache summary |
| GET | `/duplicates/summary` | Read Day 8 duplicate and near-image summary |
| GET | `/versions/summary` | Read Day 9 version conflict summary |
| GET | `/search/summary` | Read Day 10 BGE + FAISS search index summary |
| GET | `/risks/summary` | Read Day 11 risk detection summary |
| GET | `/performance/summary` | Read Day 15 performance and exception summary |
| GET | `/devices` | Read Day 16 mounted-device candidates |
| GET | `/recommendations?session_id=` | Read Day 12 decision engine recommendation cards |
| POST | `/scan/start` | Run dataset scan and persist session/files |
| POST | `/text/extract` | Extract text snippets into SQLite, reusing sha256 cache |
| POST | `/duplicates/analyze` | Analyze exact duplicates and near-duplicate images |
| POST | `/versions/analyze` | Analyze version conflicts and recommended latest files |
| POST | `/search/index` | Build BGE embeddings and FAISS index |
| POST | `/risks/analyze` | Analyze PII and secret risks |
| GET | `/scan/{session_id}` | Read persisted scan status |
| GET | `/files?session_id=` | Read persisted scanned files |
| GET | `/preflight/search?root_path=&q=` | Search filenames/paths before scan without hashing or AI |
| GET | `/search?q=&session_id=` | Search real BGE + FAISS results |
| GET | `/directory/locate?session_id=&q=` | Locate where a file ended up after planning/export |
| GET | `/ai/providers` | Read AI review provider status and free-quota state |
| POST | `/ai/providers/test` | Test one AI review provider without saving API keys |
| POST | `/ai/reviews/run?session_id=` | Run AI review for current recommendation cards |
| GET | `/ai/reviews/summary?session_id=` | Read persisted AI review result summary |
| GET | `/directory/plan/preview?session_id=` | Preview redacted AI directory planning context |
| POST | `/directory/plan/run?session_id=` | Generate and persist an AI/mock directory plan |
| GET | `/directory/plan/summary?session_id=` | Read persisted directory plan |
| POST | `/export` | Execute Day 13 export into `data/exports/<session_id>/` |

## Day 16 Devices and Source-Aware Scan

`GET /devices` returns mounted-device candidates. macOS checks `/Volumes/*`; Windows checks available drive letters and marks removable drives. Devices with a SanDisk-like name, `.sandisk_ai/manifest.json`, or removable-drive signal are marked as candidates.

```json
{
  "status": "completed",
  "devices": [
    {
      "id": "darwin-sandisk",
      "name": "SANDISK",
      "root_path": "/Volumes/SANDISK",
      "platform": "darwin",
      "is_sandisk_candidate": true,
      "has_manifest": true,
      "writable": true,
      "total_bytes": 128000000000,
      "free_bytes": 64000000000,
      "signals": {
        "name_contains_sandisk": true,
        "has_manifest": true,
        "writable": true,
        "removable_hint": true
      }
    }
  ]
}
```

`POST /scan/start` remains backward compatible. Empty body scans the demo dataset. A real path scan uses:

```json
{
  "source_mode": "path",
  "root_path": "/Volumes/SANDISK",
  "device_id": "darwin-sandisk"
}
```

`source_mode` can be `demo`, `path`, or `device`. Real path/device scans skip `.sandisk_ai/`, `.Spotlight-V100/`, `.Trashes/`, `System Volume Information/`, and `$RECYCLE.BIN/`. The session stores `dataset_root`, `source_mode`, and `device_id`; text extraction, risk detection, duplicate image analysis, and export read from that session root.

## Day 8 Duplicate Summary

`POST /duplicates/analyze?session_id=` runs duplicate detection for the latest or selected scan session and persists the result.

`GET /duplicates/summary?session_id=` returns the persisted result:

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "status": "completed",
  "exact_duplicates": {
    "group_count": 2,
    "duplicate_file_count": 3,
    "reclaimable_bytes": 614
  },
  "near_images": {
    "group_count": 2,
    "file_count": 4,
    "threshold": 0.82
  },
  "policy": {
    "exact_strategy": "sha256",
    "near_image_strategy": "svg_structural_fingerprint",
    "near_image_threshold": 0.82
  },
  "unsupported_image_count": 1,
  "groups": [],
  "sample_groups": []
}
```

## Day 11 Risk Summary

`POST /risks/analyze?session_id=` runs local PII/secret rules for the latest or selected scan session and persists masked findings.

`GET /risks/summary?session_id=` returns the persisted result:

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "status": "completed",
  "rule_version": "day11-local-risk-rules-v1",
  "detectors": {
    "local_rules": {"status": "available"},
    "presidio": {"status": "unavailable"},
    "gitleaks": {"status": "unavailable"}
  },
  "high_count": 2,
  "medium_count": 3,
  "risk_file_count": 5,
  "finding_count": 12,
  "findings": [],
  "sample_findings": []
}
```

Findings include masked values only. Day 11 does not expose full phone numbers, ID numbers, passwords, tokens, or keys in the UI/API sample fields.

## Day 12 Decision Recommendations

`GET /recommendations?session_id=` reads persisted Day 8 duplicate groups, Day 9 version groups, Day 11 risk findings, and Day 4 scanned file metadata. It returns recommendation cards ordered by priority and score.

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "status": "completed",
  "summary": {
    "total": 7,
    "critical": 1,
    "high": 4,
    "medium": 2,
    "low": 0
  },
  "inputs": {
    "duplicates": "completed",
    "versions": "completed",
    "risks": "completed"
  },
  "recommendations": [
    {
      "id": "rec-risk-high",
      "type": "isolate_risk",
      "priority": "critical",
      "title": "隔离 2 个高风险文件",
      "reason": "命中 token、API key、密码或连接串等敏感凭据，迁移前应先移入隐私区确认。",
      "target_path": "隐私区/待确认/高风险/",
      "action": "默认不进入普通迁移目录，等待用户确认或脱敏。",
      "source_count": 2,
      "evidence": [],
      "decision_score": 98,
      "status": "pending"
    }
  ]
}
```

The frontend confirmation state is client-side for Day 12: each card can be marked as `accepted`, `pending`, or `rejected`.

## AI Review

`POST /ai/reviews/run?session_id=` reviews only the current session's recommendation cards. The first implementation keeps local decisions as the source of truth and stores a compact model review result per recommendation. It does not save API keys or raw sensitive text. The frontend can pass a selected provider; paid providers require `allow_paid: true`.

```json
{
  "provider_id": "zhipu_glm_flash",
  "allow_paid": false
}
```

The configured default can be DeepSeek V4 Pro (`deepseek-v4-pro`). Free/trial fallbacks include 阿里百炼 Qwen trial quota and SiliconFlow free models. 智谱 GLM Air and other paid endpoints require explicit confirmation and are never called silently.

While the batch is running, `GET /ai/reviews/summary?session_id=...` returns incremental state:

```json
{
  "status": "running",
  "reviewed_count": 2,
  "total_count": 8,
  "current_item": "保留最新版：课程报告.pdf",
  "progress_percent": 25,
  "results": []
}
```

The Web client polls this endpoint once per second. Completed card results appear immediately instead of waiting for the whole batch.

### Single-card deep review

`GET /ai/reviews/deep/preview?session_id=...&recommendation_id=...&provider_id=...&requested_file_count=10` prepares an in-memory authorization preview. `requested_file_count` accepts `5`, `10`, `20`, `50`, or `all`. It returns up to 10 files for UI inspection while cost and coverage statistics reflect the full selected range. Each selected file contributes at most 3 redacted text segments.

`POST /ai/reviews/deep/run` requires explicit confirmation:

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "recommendation_id": "rec-rebuild-tree",
  "provider_id": "deepseek_v4_pro",
  "requested_file_count": "all",
  "allow_paid": true,
  "confirmed": true
}
```

`all` runs in batches of 50 files and then performs one aggregate model call. `GET /ai/reviews/deep/summary?session_id=...&recommendation_id=...` returns stage, completed/total batches, estimated price range, actual token usage, and actual DeepSeek cost. Only results and usage metadata are persisted; snippets and request content are not stored. Near-duplicate image cards return `vision_model_required` until a visual model is connected.

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "status": "completed",
  "provider_id": "zhipu_glm_flash",
  "quota_status": "unknown",
  "switched_provider_notice": null,
  "paid_confirmation_required": false,
  "results": [
    {
      "recommendation_id": "rec-rebuild-tree",
      "local_judgment": "生成目录计划，Day 13 再执行真实复制和 manifest 写回。",
      "model_review": "同意，目录重构建议可采纳",
      "model_rationale": "目标目录与文件类别匹配，作为迁移后的复查结构比较清晰。",
      "model_action": "agree",
      "confidence": 0.76
    }
  ]
}
```

`GET /ai/providers` returns `quota_remaining: null` and `quota_label: "免费额度未知"` when a provider has no official balance API available. Quota-exhausted signals such as 阿里百炼 `AllocationQuota.FreeTierOnly` are represented through `quota_status: "exhausted"` once detected. The frontend only shows local judgment and model review in suggestion cards; provider, cache, and prompt diagnostics stay in advanced diagnostics.

## AI Directory Planning

`GET /directory/plan/preview?session_id=...&provider_id=...` returns the redacted planning context and cost preview. It sends only file metadata, risk levels, duplicate/version hints, and redacted snippets.

`POST /directory/plan/run?session_id=...` requires explicit confirmation:

```json
{
  "provider_id": "aliyun_bailian_qwen",
  "allow_paid": false,
  "confirmed": true
}
```

The persisted result is reused by export. When no API key is configured, the planner uses a local mock plan so the demo remains available. High/medium risk files are always forced into privacy directories, even if a model suggests another target.

```json
{
  "status": "completed",
  "planner_version": "directory-plan-v1",
  "directory_plan_source": "mock",
  "tree": ["学习资料/机器学习/", "隐私与凭据/高风险待确认/"],
  "items": [
    {
      "source_path": "from_laptop/Study/机器学习-第03讲-特征工程.md",
      "target_path": "学习资料/机器学习/机器学习-第03讲-特征工程.md",
      "reason": "文件名或摘要显示为机器学习资料。",
      "confidence": 0.78
    }
  ],
  "unmapped_items": [],
  "actual_cost": 0
}
```

## Day 13 Export Execution

`POST /export?session_id=` executes a real copy-based export. It never deletes or mutates source files. If no JSON body is supplied, the API treats all current recommendation cards as accepted for CLI/demo convenience. If the frontend supplies an empty `accepted_recommendation_ids` array, the API returns `waiting_for_confirmation` and does not copy files.

Request body:

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "accepted_recommendation_ids": [
    "rec-risk-high",
    "rec-risk-medium",
    "rec-duplicate-exact",
    "rec-duplicate-near-image",
    "rec-version-001",
    "rec-version-002",
    "rec-rebuild-tree"
  ],
  "export_mode": "local_preview",
  "export_target_path": "/Volumes/SANDISK/MigrateMate"
}
```

Response:

```json
{
  "status": "completed",
  "session_id": "scan-2026-05-25-day5-001",
  "export_root": "data/exports/scan-2026-05-25-day5-001",
  "export_mode": "local_preview",
  "manifest_path": ".sandisk_ai/manifest.json",
  "migration_list_path": "迁移清单.md",
  "copied_file_count": 21,
  "skipped_file_count": 3,
  "used_directory_plan": true,
  "directory_plan_source": "mock",
  "accepted_recommendation_ids": [],
  "tree": [],
  "sample_items": [],
  "skipped_items": []
}
```

`export_mode` defaults to `local_preview`. `writeback` writes into `export_target_path`, which must be a subdirectory of the selected session root; if omitted it defaults to `<device_root>/MigrateMate`. If a completed directory plan exists and `rec-rebuild-tree` is accepted, export uses the persisted flat AI/mock target paths; otherwise it falls back to the legacy rule tree. The manifest includes `app_name: "MigrateMate"`, `created_by: "local-ai"`, `source_mode`, `device_root`, `export_mode`, `directory_plan_version`, `directory_plan_source`, and `planner_provider_id`.

Generated artifacts:

- `data/exports/<session_id>/学习资料/机器学习/`
- `data/exports/<session_id>/比赛材料/简历/`
- `data/exports/<session_id>/隐私与凭据/高风险待确认/`
- `data/exports/<session_id>/照片与截图/待复核近重/`
- `data/exports/<session_id>/旧版备份/`
- `data/exports/<session_id>/迁移清单.md`
- `data/exports/<session_id>/.sandisk_ai/manifest.json`

## Day 9 Version Summary

`POST /versions/analyze?session_id=` runs version conflict detection for the latest or selected scan session and persists the result.

`GET /versions/summary?session_id=` returns the persisted result:

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "status": "completed",
  "group_count": 2,
  "conflict_file_count": 5,
  "recommended_count": 2,
  "policy": {
    "name_strategy": "normalized_filename_similarity",
    "min_name_similarity": 0.74,
    "recommendation_strategy": "version_token_score_then_mtime"
  },
  "groups": [],
  "sample_groups": []
}
```

Expected Day 9 sample groups:

- Resume group: `resume-final.pdf`, `resume-final-v2.pdf`, `简历-最终版2.pdf`; recommended path is `from_laptop/Apply/resume-final-v2.pdf`.
- Application form group: `报名表-张三-草稿.docx`, `报名表-张三-提交版.pdf`; recommended path is `from_laptop/Apply/报名表-张三-提交版.pdf`.

## Day 10 Search Index and Search

MigrateMate has three search modes:

- Pre-scan quick locate: `GET /preflight/search?root_path=...&q=...` reads only filenames, paths, extensions, sizes, and mtimes. It does not create a scan session, compute sha256, extract text, build embeddings, or call AI.
- Post-scan content search: `GET /search?q=...&session_id=...` uses real BGE + FAISS results. It is not mock search data.
- Post-rebuild locate: `GET /directory/locate?session_id=...&q=...` reads saved export manifest first, then cached intelligent directory plan, then legacy rule estimates. It does not call AI or incur model cost.

Pre-scan quick locate response:

```json
{
  "status": "completed",
  "query": "简历",
  "root_path": "/Volumes/SANDISK",
  "scanned_file_count": 128,
  "truncated": false,
  "results": [
    {
      "path": "from_laptop/Apply/resume-final-v2.pdf",
      "name": "resume-final-v2.pdf",
      "extension": ".pdf",
      "size_bytes": 20480,
      "mtime": "2026-05-25T10:00:00+00:00",
      "score": 0.88,
      "reason": "文件名命中 resume",
      "source": "preflight_metadata"
    }
  ]
}
```

`POST /search/index?session_id=` builds BGE embeddings with `BAAI/bge-small-zh-v1.5`, writes a FAISS `IndexFlatIP` file, and persists searchable chunks.

`GET /search/summary?session_id=` returns index status:

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "status": "completed",
  "model_name": "BAAI/bge-small-zh-v1.5",
  "chunk_count": 23,
  "searchable_file_count": 20,
  "index_path": "data/search_index/scan-2026-05-25-day5-001.faiss",
  "error_code": null,
  "error_message": null,
  "sample_chunks": []
}
```

Post-rebuild locate response:

```json
{
  "session_id": "scan-2026-05-25-day5-001",
  "query": "简历",
  "status": "completed",
  "source": "export_manifest",
  "results": [
    {
      "source_path": "from_laptop/Apply/resume-final-v2.pdf",
      "target_path": "比赛材料/简历/resume-final-v2.pdf",
      "status": "exported",
      "source": "export_manifest",
      "confidence": 1,
      "score": 0.94,
      "match_reason": "原路径包含完整查询；目标路径命中 简历"
    }
  ]
}
```

If dependencies are missing, the same endpoint returns `status: "dependency_missing"` with `error_code: "dependency_missing"`; it does not silently return mock search data.

`GET /search?q=&session_id=&top_k=` returns real semantic top-k results. If no index exists yet, it attempts to build one first.

```json
{
  "query": "找最新版简历",
  "status": "completed",
  "results": [
    {
      "file_id": "sha256:resume-v2",
      "path": "from_laptop/Apply/resume-final-v2.pdf",
      "score": 0.94,
      "reason": "BGE embedding + FAISS top-k 命中，Day 9 版本组推荐路径提供最新版排序加权。",
      "snippet": "合成演示样本：张三简历最新版...",
      "chunk_index": 0,
      "source": "bge_faiss"
    }
  ]
}
```
