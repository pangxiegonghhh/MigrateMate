# MigrateMate Day 17 工程壳

这是 MigrateMate（迁移智囊盘）的可启动工程壳。当前版本仍保留标准库 HTTP API 和静态前端，同时完成 Day 16/17 的 U 盘联动：Web 模式可自动发现移动盘、扫描真实 U 盘目录并写回 `MigrateMate/`，Tauri 开发态桌面壳可轮询设备变化，形成“插盘后提示分析”的演示体验。

## Python 依赖

Day 10 检索需要额外安装：

```bash
python3 -m pip install -r requirements.txt
```

首次构建索引会下载 `BAAI/bge-small-zh-v1.5` 模型到 `data/model_cache/`。原始演示文件不会上传；网络只用于下载模型权重。

## 本地模型 API 配置

真实 AI 复核的 API key 放在项目根目录的本地配置文件，不要提交到 Git：

```text
/Users/Zhuanz/Desktop/京东sandisk/migration-smart-drive/.env.local
```

当前默认使用 DeepSeek V4 Pro：

```bash
AI_DEFAULT_PROVIDER=deepseek_v4_pro
DEEPSEEK_API_KEY=你的DeepSeek_API_Key
DEEPSEEK_MODEL=deepseek-v4-pro
DEEPSEEK_BASE_URL=https://api.deepseek.com/chat/completions
```

`.env.local` 已加入 `.gitignore`。如果没有配置 `DEEPSEEK_API_KEY`，AI 复核会继续使用本地 mock 兜底，不影响扫描、分析和导出。DeepSeek V4 Pro 是按量计费模型，前端执行前会要求二次确认。

若 macOS 上出现 `CERTIFICATE_VERIFY_FAILED`，先重新安装项目依赖：

```bash
python3 -m pip install -r requirements.txt
```

AI 请求会使用 `certifi` 提供的可信根证书，不需要也不应关闭 SSL 校验。

## 一键启动

Web 模式：

```bash
make dev
```

启动后访问：

- 前端：http://127.0.0.1:5173
- API：http://127.0.0.1:8710/health

Tauri 桌面开发模式需要先安装 Node.js、Rust 和 Tauri 前置依赖。macOS 上如果还没有 `cargo`，先执行：

```bash
xcode-select --install
curl --proto '=https' --tlsv1.2 https://sh.rustup.rs -sSf | sh
```

安装完成后重启终端，确认：

```bash
cargo --version
npm --version
```

然后执行：

```bash
cd apps/desktop
npm install
cd ../..
make desktop-dev
```

Day17 只承诺开发态可演示，不包含跨平台安装包和 Python sidecar 打包。

## 当前暂停状态

真实 SanDisk U 盘尚未到货，当前先暂停在 Day17 开发态完成状态：

- Web/API/Tauri 代码已实现，普通回归 `make test` 已通过。
- Rust/Cargo、Tauri 编译链已跑通；`cargo check --no-default-features` 已通过。
- Tauri 默认图标缺失问题已修复，新增 `apps/desktop/src-tauri/icons/icon.png`。
- `/devices` 当前已能读取本机挂载目录；真实 SanDisk 盘插入后的卷名、可写状态、写回路径还待实物验证。

下次拿到 U 盘后，从这里继续：

```bash
cd /Users/Zhuanz/Desktop/京东sandisk/migration-smart-drive
make desktop-dev
```

插入 U 盘后在桌面壳的“诊断”页查看设备提示；若未自动出现，点击“刷新设备”，或直接输入：

```text
/Volumes/你的U盘卷名
```

然后按：

```text
扫描此设备/输入路径扫描 -> 一键分析 -> 导出页 -> 写回当前设备
```

## 其他命令

```bash
make api      # 只启动 mock API
make web      # 只启动静态前端
make desktop-dev  # 启动 API、Web 和 Tauri dev shell
make test         # 跑 Web/API/Tauri 静态冒烟测试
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
- `GET /devices`
- `POST /scan/start`
- `POST /cache/prewarm`
- `POST /text/extract`
- `POST /duplicates/analyze`
- `POST /versions/analyze`
- `POST /search/index`
- `POST /risks/analyze`
- `GET /scan/{session_id}`
- `GET /files?session_id=...`
- `GET /preflight/search?root_path=...&q=...`
- `GET /search?q=...&session_id=...`
- `GET /directory/locate?session_id=...&q=...`
- `GET /recommendations?session_id=...`
- `GET /ai/providers`
- `POST /ai/providers/test`
- `POST /ai/reviews/run?session_id=...`
- `GET /ai/reviews/summary?session_id=...`
- `GET /ai/reviews/deep/preview?session_id=...&recommendation_id=...`
- `POST /ai/reviews/deep/run`
- `GET /ai/reviews/deep/summary?session_id=...&recommendation_id=...`
- `GET /directory/plan/preview?session_id=...`
- `POST /directory/plan/run`
- `GET /directory/plan/summary?session_id=...`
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
| AI 复核 | 本地建议卡 + 免费/试用模型路由 | 对重复、版本、风险、目录重构建议做二次确认；默认只展示本地判断和模型复核结果 |
| 智能目录规划 | 文件元信息 + 脱敏文本摘要 + AI/mock 规划 | 用户确认后生成扁平化智能目录映射；无 API key 时使用本地 mock，导出优先复用已保存规划 |
| Day 13 导出执行 | `data/exports/<session_id>/` | 按已采纳建议生成真实重构目录、迁移清单和 manifest |
| Day 14 UI 联调 | 静态前端 + 真实 API | 分为结果、搜索、导出、诊断四个视图，并提供一键分析入口 |
| Day 15 性能修正 | 增量扫描 + 文本缓存 + 结构化异常 | 诊断页展示扫描耗时、复用指纹、缓存命中和扫描异常；二次扫描不再重复计算未变化文件 sha256 |
| Day 16 自动发现 U 盘 | `/devices` + source-aware scan + writeback export | 可发现 `/Volumes` 或 Windows 盘符候选，扫描真实路径，并写回 U 盘 `MigrateMate/` 子目录 |
| Day 17 Tauri 桌面壳 | `apps/desktop/` + 设备轮询 | 桌面开发态每 2 秒刷新设备列表，新增/拔出设备时在诊断页提示 |
| Day 4 真实扫描结果 | SQLite 中的真实扫描文件 | 展示文件路径、大小和 sha256 指纹 |
| Day 3 数据集预览 | `data/demo_dataset_v1/` 真实文件 | 用来确认数据集已经落地，包括文件数、manifest 数、类别和场景分布 |
| 搜索 | 元信息快速定位 + BGE/FAISS + 目录规划缓存 | 扫描前按文件名/路径找文件；扫描后用真实 BGE + FAISS 搜内容；重构后从 manifest/智能目录规划查整理后位置 |
| 导出预览 | 真实导出目录 + 已采纳建议 | 点击“执行真实导出”后展示复制数量、跳过数量、目录树、清单和 manifest |

直接查看数据集摘要：

```bash
curl http://127.0.0.1:8710/dataset/summary
```

直接查看真实扫描文件：

```bash
curl http://127.0.0.1:8710/files
```

查看移动盘/设备候选：

```bash
curl http://127.0.0.1:8710/devices
```

扫描真实 U 盘或文件夹路径：

```bash
curl -X POST http://127.0.0.1:8710/scan/start \
  -H "Content-Type: application/json" \
  -d '{"source_mode":"path","root_path":"/Volumes/SANDISK"}'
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

三类搜索边界：

```bash
# 扫描前快速定位：只读文件名、路径、扩展名、大小、mtime；不抽正文、不建索引、不调用 AI
curl "http://127.0.0.1:8710/preflight/search?root_path=/Volumes/SANDISK&q=简历"

# 扫描后内容语义搜索：真实 BGE + FAISS，不是 mock
curl "http://127.0.0.1:8710/search?q=找最新版简历&session_id=你的session_id"

# 重构后去向查询：优先读已导出 manifest，其次读智能目录规划缓存，最后旧规则估算；不调用 AI
curl "http://127.0.0.1:8710/directory/locate?session_id=你的session_id&q=简历"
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

查看并执行 AI 复核：

```bash
curl http://127.0.0.1:8710/ai/providers
curl -X POST http://127.0.0.1:8710/ai/reviews/run
curl http://127.0.0.1:8710/ai/reviews/summary
```

第一版 AI 复核优先使用免费/试用供应商配置，也可以在前端手动选择复核模型。精确剩余额度只有供应商官方 API 支持时才会显示，否则为“免费额度未知”。没有配置 API key 时会使用本地模拟复核，保证本地迁移建议和导出不受影响；所有免费/试用额度不可用时不会自动进入付费模型，手动选择付费模型也需要二次确认。建议卡只展示“本地判断、模型复核和一句简短理由”。

单卡“深度复核”会先展示授权预览。用户可选择 5、10、20、50 个文件或“全部关联文件”，每个文件最多提取 3 段、每段最多约 400 字的脱敏文本。全量模式按每批 50 个文件自动执行并汇总结论。界面会展示预计批次数和 DeepSeek V4 Pro 费用区间，完成后按 API `usage` 展示实际 token 与费用。用户逐卡确认后才调用模型；近重图片暂不开放深度复核，因为当前 DeepSeek 文本接口不会直接查看图片。

查看并生成智能目录规划：

```bash
curl "http://127.0.0.1:8710/directory/plan/preview?session_id=你的session_id"
curl -X POST "http://127.0.0.1:8710/directory/plan/run?session_id=你的session_id" \
  -H "Content-Type: application/json" \
  -d '{"provider_id":"aliyun_bailian_qwen","confirmed":true}'
curl "http://127.0.0.1:8710/directory/plan/summary?session_id=你的session_id"
```

智能目录规划会先展示脱敏授权预览，确认后才调用模型。规划结果保存到 SQLite，导出时如果已采纳 `rec-rebuild-tree` 且规划状态为 `completed`，会优先使用 AI/mock 生成的扁平化目标路径，不再保留 `from_phone/from_laptop` 等原始来源层级。高/中风险文件仍强制进入隐私目录；没有规划结果时自动回退旧规则导出，保证演示不断。已生成规划后再次打开只展示缓存结果，不会再次调用模型；只有点击“重新生成智能目录”才会重新进入费用确认流程。

查看 Day 15 性能与异常：

```bash
curl http://127.0.0.1:8710/performance/summary
curl -X POST http://127.0.0.1:8710/cache/prewarm
```

执行 Day 13 导出：

```bash
curl -X POST http://127.0.0.1:8710/export
```

如果已生成智能目录规划并采纳目录重构建议，导出响应会包含 `used_directory_plan: true`、`directory_plan_source`，manifest 会记录 `directory_plan_version`、`directory_plan_source` 和 `planner_provider_id`。

写回当前 U 盘的 `MigrateMate/` 目录：

```bash
curl -X POST http://127.0.0.1:8710/export \
  -H "Content-Type: application/json" \
  -d '{"export_mode":"writeback","export_target_path":"/Volumes/SANDISK/MigrateMate"}'
```

导出产物会写入：

```text
data/exports/scan-2026-05-25-day5-001/
```

Day 17 推荐演示路径：

```text
Web: 打开前端 -> 诊断页 -> 刷新设备 -> 扫描此设备或输入路径扫描 -> 一键分析 -> 导出页 -> 写回当前设备
Desktop: make desktop-dev -> 插入/拔出 U 盘 -> 诊断页看到设备变化提示 -> 扫描设备 -> 写回 MigrateMate/
```

更完整的每日效果说明见：

```text
../每日工程/每日任务效果速览.md
```

## 后续替换点

- `services/api/app/server.py` 后续替换为 FastAPI 入口。
- `apps/web/src/` 后续替换为 React + Vite。
- `scripts/dev.py` 后续可以改成同时启动 Uvicorn、Vite 和 Tauri。
