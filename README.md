# 迁移智囊盘 Day 15 工程壳

这是迁移智囊盘的可启动工程壳。当前版本仍使用标准库 HTTP API 和静态前端，Day 15 在 Day 14 主流程 UI 联调基础上补齐性能修正：增量扫描会复用未变化文件指纹，缓存预热会提前填充文本缓存，诊断页会展示扫描耗时、复用率、缓存命中率和异常明细。

## Python 依赖

Day 10 检索需要额外安装：

```bash
python3 -m pip install -r requirements.txt
```

首次构建索引会下载 `BAAI/bge-small-zh-v1.5` 模型到 `data/model_cache/`。原始演示文件不会上传；网络只用于下载模型权重。

## 一键启动

```bash
make dev
```

启动后访问：

- 前端：http://127.0.0.1:5173
- API：http://127.0.0.1:8710/health

## 其他命令

```bash
make api      # 只启动 mock API
make web      # 只启动静态前端
make test     # 跑 mock 数据冒烟测试
```

## 当前能力

- `GET /health`
- `GET /dataset/summary`
- `GET /storage/summary`
- `GET /texts/summary`
- `GET /duplicates/summary`
- `GET /versions/summary`
- `GET /search/summary`
- `GET /risks/summary`
- `GET /performance/summary`
- `POST /scan/start`
- `POST /cache/prewarm`
- `POST /text/extract`
- `POST /duplicates/analyze`
- `POST /versions/analyze`
- `POST /search/index`
- `POST /risks/analyze`
- `GET /scan/{session_id}`
- `GET /files?session_id=...`
- `GET /search?q=...&session_id=...`
- `GET /recommendations?session_id=...`
- `POST /export`

## 当前能预览什么

| 区域 | 数据来源 | 说明 |
|---|---|---|
| 顶部统计 | Day 5 持久化扫描结果 | 读取 `demo_dataset_v1`，计算指纹后写入 SQLite |
| Day 5 SQLite 持久化 | `data/migration-smart-drive.sqlite3` | 展示 scan session、task、file_items 和错误数 |
| Day 6/7 文本抽取与缓存 | `document_texts`、`text_cache` 表 | 展示 extracted/cached/unsupported 状态、缓存命中和文本片段 |
| Day 8 重复/近重检测 | `duplicate_groups`、`duplicate_group_items` 表 | 展示完全重复文档、重复简历、近重截图和近重活动照片 |
| Day 9 版本冲突识别 | `version_groups`、`version_group_items` 表 | 展示简历版本组、报名表版本组和推荐保留文件 |
| Day 10 向量检索索引 | `search_index_runs`、`search_chunks`、FAISS 文件 | 构建 BGE embedding，支持中文自然语言 top-k 搜索 |
| Day 11 风险检测 | `risk_analysis_runs`、`risk_findings`、`file_items.risk_level` | 展示 PII/Secret 风险文件、脱敏命中值和检测器状态 |
| Day 12 迁移建议卡 | 重复、版本、风险、扫描结果 | 生成清理、保留、隔离、复核和重构建议，并支持采纳/暂缓/忽略 |
| Day 13 导出执行 | `data/exports/<session_id>/` | 按已采纳建议生成真实重构目录、迁移清单和 manifest |
| Day 14 UI 联调 | 静态前端 + 真实 API | 分为结果、搜索、导出、诊断四个视图，并提供一键分析入口 |
| Day 15 性能修正 | 增量扫描 + 文本缓存 + 结构化异常 | 诊断页展示扫描耗时、复用指纹、缓存命中和扫描异常；二次扫描不再重复计算未变化文件 sha256 |
| Day 4 真实扫描结果 | SQLite 中的真实扫描文件 | 展示文件路径、大小和 sha256 指纹 |
| Day 3 数据集预览 | `data/demo_dataset_v1/` 真实文件 | 用来确认数据集已经落地，包括文件数、manifest 数、类别和场景分布 |
| 搜索 | BGE + FAISS | 真实读取 `document_texts`，搜索“找最新版简历”等问句 |
| 导出预览 | 真实导出目录 + 已采纳建议 | 点击“执行真实导出”后展示复制数量、跳过数量、目录树、清单和 manifest |

直接查看数据集摘要：

```bash
curl http://127.0.0.1:8710/dataset/summary
```

直接查看真实扫描文件：

```bash
curl http://127.0.0.1:8710/files
```

直接查看 SQLite 持久化状态：

```bash
curl http://127.0.0.1:8710/storage/summary
```

触发并查看文本抽取/缓存：

```bash
curl -X POST http://127.0.0.1:8710/text/extract
curl http://127.0.0.1:8710/texts/summary
```

触发并查看重复/近重检测：

```bash
curl -X POST http://127.0.0.1:8710/duplicates/analyze
curl http://127.0.0.1:8710/duplicates/summary
```

触发并查看版本冲突：

```bash
curl -X POST http://127.0.0.1:8710/versions/analyze
curl http://127.0.0.1:8710/versions/summary
```

触发并查看向量检索：

```bash
curl -X POST http://127.0.0.1:8710/search/index
curl http://127.0.0.1:8710/search/summary
curl "http://127.0.0.1:8710/search?q=找最新版简历"
```

触发并查看风险检测：

```bash
curl -X POST http://127.0.0.1:8710/risks/analyze
curl http://127.0.0.1:8710/risks/summary
```

查看 Day 12 决策建议：

```bash
curl http://127.0.0.1:8710/recommendations
```

查看 Day 15 性能与异常：

```bash
curl http://127.0.0.1:8710/performance/summary
curl -X POST http://127.0.0.1:8710/cache/prewarm
```

执行 Day 13 导出：

```bash
curl -X POST http://127.0.0.1:8710/export
```

导出产物会写入：

```text
data/exports/scan-2026-05-25-day5-001/
```

Day 15 推荐演示路径：

```text
打开前端 -> 点击“一键分析” -> 进入“诊断”页 -> 点击“缓存预热”或“刷新扫描”查看复用率 -> 进入“导出”页 -> 全部采纳 -> 执行真实导出
```

更完整的每日效果说明见：

```text
../每日工程/每日任务效果速览.md
```

## 后续替换点

- `services/api/app/server.py` 后续替换为 FastAPI 入口。
- `apps/web/src/` 后续替换为 React + Vite。
- `scripts/dev.py` 后续可以改成同时启动 Uvicorn、Vite 和 Tauri。
