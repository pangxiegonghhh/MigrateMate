# demo_dataset_v1

Day 3 种子数据集用于支撑迁移智囊盘后续扫描、重复检测、版本冲突、风险提醒、搜索和导出目录演示。

## 目录

```text
demo_dataset_v1/
  from_phone/
    DCIM/
    Screenshots/
    Download/
  from_laptop/
    Study/
    Apply/
    Project/
  mixed_duplicates/
  sensitive_samples/
  expected_outputs/
```

## 使用说明

- Day 4 扫描器从 `from_phone/`、`from_laptop/`、`mixed_duplicates/`、`sensitive_samples/` 开始遍历。
- `manifest.csv` 是样本真值表，记录每个文件的用途和预期命中能力。
- `.svg` 文件用于替代图片/截图样本，保持文本可读和可版本化。
- 少量 `.pdf` 后缀文件是 MVP fixture，内容为纯文本，先服务文件名、版本和风险演示；Day 6 接 OCR 时可替换为真实 PDF。
- 所有敏感样本均为合成演示数据，不对应真实个人或真实密钥。

## 覆盖能力

| 能力 | 样本来源 |
|---|---|
| 扫描统计 | 全目录 |
| 完全重复 | `mixed_duplicates/` 和跨目录 copy 样本 |
| 近重复图片 | `from_phone/DCIM/*.svg`、`from_phone/Screenshots/*.svg` |
| 版本冲突 | `from_laptop/Apply/` |
| 风险提醒 | `sensitive_samples/`、`from_laptop/Project/` |
| 语义搜索 | 学习资料、比赛通知、简历版本 |
| 导出预期 | `expected_outputs/expected_export_tree.md` |
