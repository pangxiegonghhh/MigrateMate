# 合成敏感样本规则

## 原则

1. 不放入真实身份证、真实手机号、真实邮箱、真实成绩、真实 token 或真实私钥。
2. 所有姓名均为虚构姓名，如 `张三`、`李四`、`王小明`。
3. 所有号码只用于触发规则，不对应真实个人。
4. 所有 secret 字符串必须包含 `demo`、`fake`、`not-real` 等显式假标记。
5. 文件正文必须标明“合成演示样本”。

## 当前风险样本

| 文件 | 风险类型 | 说明 |
|---|---|---|
| `synthetic-id-card.txt` | PII | 合成身份证号、地址、手机号 |
| `synthetic-transcript.txt` | PII | 合成学生信息和成绩 |
| `fake-contact-list.csv` | PII | 合成联系人、邮箱、手机号 |
| `fake-token-note.txt` | Secret | 合成 token 和访问密钥 |
| `from_laptop/Project/fake-env-sample.env` | Secret | 合成 `.env` 配置 |

## 推荐检测规则

| 规则 | 示例 |
|---|---|
| 手机号 | `1[3-9]00000000` 这类明显假号 |
| 身份证 | `110101199901010000` |
| 邮箱 | `demo@example.invalid` |
| API key | `sk-demo-not-real-123456` |
| 密码字段 | `PASSWORD=demo-not-real-password` |
