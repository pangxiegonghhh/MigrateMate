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
| GET | `/search?q=&session_id=` | Search real BGE + FAISS results |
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

The frontend confirmation state is client-side for Day 12: each card can be marked as `accepted`, `pending`, or `rejected`. Day 13 will replace the mock export preview with persisted export execution.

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
  "accepted_recommendation_ids": [],
  "tree": [],
  "sample_items": [],
  "skipped_items": []
}
```

`export_mode` defaults to `local_preview`. `writeback` writes into `export_target_path`, which must be a subdirectory of the selected session root; if omitted it defaults to `<device_root>/MigrateMate`. The manifest includes `app_name: "MigrateMate"`, `created_by: "local-ai"`, `source_mode`, `device_root`, and `export_mode`.

Generated artifacts:

- `data/exports/<session_id>/学习资料/`
- `data/exports/<session_id>/比赛报名/`
- `data/exports/<session_id>/隐私区/待确认/高风险/`
- `data/exports/<session_id>/隐私区/待确认/个人信息/`
- `data/exports/<session_id>/照片精选/待复核近重/`
- `data/exports/<session_id>/待清理/旧版备份/`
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
